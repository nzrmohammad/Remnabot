"""Entry point:  python -m bot.main"""
import asyncio
import hashlib
import logging
import os
import signal
import sys
import tempfile
import time
import uuid
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

from bot.config import get_settings
from bot.db.base import create_engine_and_sessionmaker, init_db
from bot.handlers import get_main_router
from bot.middlewares.ban_check import BanCheckMiddleware
from bot.middlewares.db import DbSessionMiddleware
from bot.middlewares.rate_limit import RateLimitMiddleware
from bot.services.alerts import alerts_loop
from bot.services.auto_renew import auto_renew_sweep_loop
from bot.services.backup import auto_backup_loop
from bot.services.birthday import birthday_sweep_loop
from bot.services.crypto.nobitex import nobitex_rate_loop
from bot.services.crypto.ton import ton_watcher_loop
from bot.services.crypto.watcher import multi_chain_watcher_loop
from bot.services.devices import devices_loop
from bot.services.expiry import expiry_loop
from bot.services.node_monitor import nodes_monitor_loop
from bot.services.reconcile import reconcile_loop
from bot.services.remnawave import RemnawaveClient
from bot.services.reports import (
    monthly_report_loop,
    nightly_report_loop,
    weekly_report_loop,
    wheel_reminder_loop,
)
from bot.services.retention import retention_loop
from bot.services.traffic_monitor import traffic_monitor_loop
from bot.web.cache import FastCache

_initial_settings = get_settings()
log_level_name = (os.getenv("LOG_LEVEL") or getattr(_initial_settings, "LOG_LEVEL", "INFO") or "INFO").upper()
log_level = getattr(logging, log_level_name, logging.INFO)
log_handlers: list[logging.Handler] = [logging.StreamHandler()]

log_file_path = (os.getenv("LOG_FILE") or getattr(_initial_settings, "LOG_FILE", "") or "").strip()
if log_file_path:
    try:
        from logging.handlers import RotatingFileHandler
        from pathlib import Path
        Path(log_file_path).parent.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_file_path,
            maxBytes=20 * 1024 * 1024,  # 20 MB
            backupCount=5,
            encoding="utf-8",
        )
        log_handlers.append(file_handler)
    except Exception as exc:
        print(f"Failed setting up RotatingFileHandler for {log_file_path}: {exc}")

logging.basicConfig(
    level=log_level,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=log_handlers,
)
logger = logging.getLogger(__name__)


def _build_storage(settings):
    """RedisStorage when REDIS_URL is set, else MemoryStorage (dev)."""
    if getattr(settings, "REDIS_URL", ""):
        try:
            from aiogram.fsm.storage.redis import RedisStorage
            from redis.asyncio import Redis

            redis = Redis.from_url(settings.REDIS_URL, decode_responses=False)
            logger.info("Using RedisStorage for FSM.")
            return RedisStorage(redis)
        except Exception:
            logger.exception("Redis init failed, falling back to MemoryStorage")
    return MemoryStorage()


HEARTBEAT_FILE = os.path.join(tempfile.gettempdir(), "bot_heartbeat")


def _write_heartbeat(path: str) -> None:
    with open(path, "w") as f:
        f.write(str(int(time.time())))


async def heartbeat_loop() -> None:
    """Touch a file every 60s so the Docker HEALTHCHECK can see liveness."""
    while True:
        try:
            await asyncio.to_thread(_write_heartbeat, HEARTBEAT_FILE)
        except OSError:
            logger.exception("heartbeat write failed")
        await asyncio.sleep(60)



async def _monitor_instance_lock(
    redis_client,
    lock_key: str,
    lock_val: str,
    on_lock_lost,
    *,
    interval_seconds: float = 10.0,
    max_errors: int = 2,
) -> bool:
    """Refresh Redis singleton polling lock periodically; invoke on_lock_lost if lost or unreachable."""
    consecutive_errors = 0
    try:
        while True:
            await asyncio.sleep(interval_seconds)
            try:
                current_holder = await redis_client.get(lock_key)
                if isinstance(current_holder, bytes):
                    current_holder = current_holder.decode("utf-8", errors="ignore")
                if current_holder == lock_val:
                    await redis_client.expire(lock_key, 30)
                    consecutive_errors = 0
                else:
                    logger.critical(
                        "Redis instance lock lost or replaced (holder=%s); stopping polling to prevent split-brain.",
                        current_holder,
                    )
                    await on_lock_lost()
                    return True
            except asyncio.CancelledError:
                raise
            except Exception as ex:
                consecutive_errors += 1
                logger.warning(
                    "Instance lock refresh failed (%d/%d): %s",
                    consecutive_errors,
                    max_errors,
                    ex,
                )
                if consecutive_errors >= max_errors:
                    logger.critical(
                        "Redis instance lock unreachable before 30s lease expiry; stopping polling to prevent split-brain."
                    )
                    await on_lock_lost()
                    return True
    except asyncio.CancelledError:
        return False
    except Exception as ex:
        logger.critical("Instance lock monitor crashed (%s); stopping polling.", ex)
        try:
            await on_lock_lost()
        except Exception as stop_exc:
            logger.debug("on_lock_lost callback failed: %s", stop_exc)
        return True


async def _webhook_watchdog_loop(
    bot: Bot,
    webhook_url: str,
    webhook_secret: str,
    allowed_updates: list[str],
    *,
    cache: Any = None,
    interval_seconds: float = 120.0,
) -> None:
    """Periodically verify Telegram webhook URL stays registered, auto-heal if cleared, and alert on stuck queues."""
    try:
        while True:
            await asyncio.sleep(interval_seconds)
            status = "ok"
            detail = ""
            try:
                info = await bot.get_webhook_info()
                current_url = (getattr(info, "url", "") or "").strip()
                pending = int(getattr(info, "pending_update_count", 0) or 0)
                last_err = getattr(info, "last_error_message", None)

                if current_url != webhook_url:
                    status = "error"
                    detail = f"mismatch current={current_url!r} pending={pending}"
                    logger.error(
                        "Telegram webhook mismatch detected (current=%r, expected=%r, pending=%s); re-registering.",
                        current_url,
                        webhook_url,
                        pending,
                    )
                    try:
                        await bot.set_webhook(
                            url=webhook_url,
                            secret_token=webhook_secret,
                            drop_pending_updates=False,
                            allowed_updates=allowed_updates,
                        )
                        status = "ok"
                        detail = f"recovered pending={pending}"
                        logger.info("Telegram webhook successfully re-registered: %s", webhook_url)
                    except Exception as restore_exc:
                        detail = f"restore_failed: {restore_exc}"
                        logger.critical(
                            "Failed to re-register Telegram webhook (%s): %s",
                            webhook_url,
                            restore_exc,
                        )
                elif last_err or pending >= 10:
                    detail = f"pending={pending} last_error={last_err!r}"
                    if pending >= 10:
                        status = "error"
                        logger.error(
                            "Telegram webhook queue backlog (url=%s, pending=%s, last_error_message=%r)",
                            current_url,
                            pending,
                            last_err,
                        )
                    else:
                        logger.warning(
                            "Telegram webhook reports last_error_message=%r (pending=%s)",
                            last_err,
                            pending,
                        )
                else:
                    detail = f"pending={pending}"
            except asyncio.CancelledError:
                raise
            except Exception as check_exc:
                status = "error"
                detail = str(check_exc)
                logger.warning("Telegram webhook watchdog check failed: %s", check_exc)

            try:
                from bot.services.panel_snapshot import record_subsystem_heartbeat
                await record_subsystem_heartbeat(cache, "telegram_webhook", status=status, detail=detail)
            except Exception as hb_exc:
                logger.debug("Webhook watchdog heartbeat update failed: %s", hb_exc)
    except asyncio.CancelledError:
        return


async def main() -> None:
    settings = get_settings()
    engine, session_factory = create_engine_and_sessionmaker()

    # Automatic database initialization: create all tables on boot and apply migrations.
    await init_db(engine)

    remnawave = RemnawaveClient(
        base_url=settings.REMNAWAVE_BASE_URL,
        token=settings.REMNAWAVE_TOKEN,
    )

    bot = Bot(
        token=settings.BOT_TOKEN,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    from bot.services.error_reporter import setup_telegram_error_logging
    setup_telegram_error_logging(bot, session_factory)

    # NOTE: MemoryStorage loses all FSM states (top-up flow, admin wizards,
    # broadcast drafts) on every restart. For production, switch to
    # aiogram.fsm.storage.redis.RedisStorage(redis) — no code changes
    # needed beyond this line.
    dp = Dispatcher(storage=_build_storage(settings))
    redis_client = getattr(dp.storage, "redis", None)
    fast_cache = FastCache(redis_client=redis_client)

    # dependency injection
    dp["remnawave"] = remnawave
    dp["session_factory"] = session_factory
    dp["cache"] = fast_cache
    bot.session_factory = session_factory
    bot.cache = fast_cache
    # Rate-limit first (drops floods before DB sessions are opened).
    dp.update.outer_middleware(RateLimitMiddleware(redis_client=redis_client, cache=fast_cache))
    dp.update.outer_middleware(DbSessionMiddleware(session_factory))
    dp.update.outer_middleware(BanCheckMiddleware())

    dp.include_router(get_main_router())

    @dp.error()
    async def global_error_handler(event: ErrorEvent):
        logger.exception("Global unhandled error: %s", event.exception)
        try:
            from bot.services.error_reporter import report_error_event
            await report_error_event(bot, session_factory, event)
        except Exception as exc:
            logger.warning("Failed to dispatch error report: %s", exc)

    # ── Startup Single-Instance Lock (Prevents TelegramConflictError) ──
    token_hash = hashlib.sha256(settings.BOT_TOKEN.encode()).hexdigest()[:12]
    lock_key = f"remnabot:instance_lock:{token_hash}"
    lock_val = f"{os.getpid()}_{uuid.uuid4().hex[:8]}"
    lock_refresh_task = None
    file_lock_fd = None

    # 1. OS Host File Lock (Prevents multiple processes on the same host)
    lock_dir = "/app/data" if os.path.isdir("/app/data") and os.access("/app/data", os.W_OK) else tempfile.gettempdir()
    file_lock_path = os.path.join(lock_dir, f"remnabot_{token_hash}.lock")
    try:
        file_lock_fd = open(file_lock_path, "a+")
        if os.name == "posix":
            import fcntl
            fcntl.flock(file_lock_fd.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif os.name == "nt":
            import msvcrt
            file_lock_fd.seek(0)
            msvcrt.locking(file_lock_fd.fileno(), msvcrt.LK_NBLCK, 1)
        file_lock_fd.seek(0)
        file_lock_fd.truncate()
        file_lock_fd.write(f"pid={os.getpid()}\ntime={int(time.time())}\n")
        file_lock_fd.flush()
    except (BlockingIOError, OSError) as flock_err:
        logger.critical(
            "STARTUP ABORTED: Another bot instance is ALREADY running on this host with the same token! "
            "(Lock file: %s, Details: %s). Stop the previous instance before starting a new one to prevent TelegramConflictError.",
            file_lock_path,
            flock_err,
        )
        if file_lock_fd:
            try:
                file_lock_fd.close()
            except Exception as close_exc:
                logger.debug("Failed to close lock file during startup abort: %s", close_exc)
        await remnawave.close()
        await bot.session.close()
        try:
            from bot.services.http_client import close_http_sessions
            await close_http_sessions()
        except Exception as http_exc:
            logger.debug("Failed to close HTTP sessions during startup abort: %s", http_exc)
        await engine.dispose()
        sys.exit(1)

    # 2. Redis Distributed Lock (Prevents multiple containers/nodes with same token)
    lock_lost = False
    webhook_stop_event = asyncio.Event()
    if redis_client:
        try:
            acquired = await redis_client.set(lock_key, lock_val, nx=True, ex=30)
            if not acquired:
                holder = await redis_client.get(lock_key)
                logger.critical(
                    "STARTUP ABORTED: Another bot instance is holding the active instance lock (%s)! "
                    "Ensure only ONE bot instance is running to prevent split updates and duplicate jobs.",
                    holder,
                )
                if file_lock_fd:
                    try:
                        file_lock_fd.close()
                    except Exception as close_exc:
                        logger.debug("Failed to close lock file after Redis lock conflict: %s", close_exc)
                await remnawave.close()
                await bot.session.close()
                await engine.dispose()
                sys.exit(1)

            async def _refresh_instance_lock():
                nonlocal lock_lost

                async def _handle_loss():
                    nonlocal lock_lost
                    lock_lost = True
                    webhook_stop_event.set()
                    if settings.BOT_UPDATE_MODE == "polling":
                        try:
                            await dp.stop_polling()
                        except RuntimeError:
                            pass

                await _monitor_instance_lock(
                    redis_client,
                    lock_key,
                    lock_val,
                    _handle_loss,
                )

            lock_refresh_task = asyncio.create_task(_refresh_instance_lock(), name="instance-lock-refresh")
        except Exception as lock_err:
            logger.warning("Redis instance lock unavailable (falling back gracefully): %s", lock_err)

    background_tasks = [
        asyncio.create_task(
            alerts_loop(bot, session_factory, remnawave), name="alerts-loop"
        ),
        asyncio.create_task(
            devices_loop(bot, session_factory, remnawave), name="devices-loop"
        ),
        asyncio.create_task(
            expiry_loop(bot, session_factory, remnawave), name="expiry-loop"
        ),
        asyncio.create_task(
            reconcile_loop(bot, session_factory, remnawave), name="reconcile-loop"
        ),
        asyncio.create_task(heartbeat_loop(), name="heartbeat"),
        asyncio.create_task(
            nightly_report_loop(bot, session_factory, remnawave), name="nightly-report"
        ),
        asyncio.create_task(
            weekly_report_loop(bot, session_factory, remnawave), name="weekly-report"
        ),
        asyncio.create_task(
            monthly_report_loop(bot, session_factory, remnawave), name="monthly-report"
        ),
        asyncio.create_task(
            retention_loop(bot, session_factory, remnawave), name="retention-loop"
        ),
        asyncio.create_task(
            auto_backup_loop(bot, session_factory), name="auto-backup-loop"
        ),
        asyncio.create_task(
            nobitex_rate_loop(bot, session_factory), name="nobitex-rate-loop"
        ),
        asyncio.create_task(
            ton_watcher_loop(bot, session_factory), name="ton-watcher-loop"
        ),
        asyncio.create_task(
            multi_chain_watcher_loop(bot, session_factory), name="multi-chain-watcher-loop"
        ),
        asyncio.create_task(
            nodes_monitor_loop(bot, remnawave, session_factory=session_factory, cache=fast_cache),
            name="nodes-monitor-loop",
        ),
        asyncio.create_task(
            traffic_monitor_loop(remnawave, session_factory), name="traffic-monitor-loop"
        ),
        asyncio.create_task(
            wheel_reminder_loop(bot, session_factory, remnawave), name="wheel-reminder-loop"
        ),
        asyncio.create_task(
            birthday_sweep_loop(bot, session_factory, remnawave, cache=fast_cache),
            name="birthday-sweep-loop",
        ),
        asyncio.create_task(
            auto_renew_sweep_loop(bot, session_factory, remnawave, cache=fast_cache),
            name="auto-renew-sweep-loop",
        ),
    ]

    try:
        from bot.services.giveaway_service import giveaway_sweep_loop
        background_tasks.append(
            asyncio.create_task(
                giveaway_sweep_loop(bot, session_factory, cache=fast_cache),
                name="giveaway-sweep-loop",
            )
        )
    except Exception as exc:
        logger.warning("Could not schedule giveaway_sweep_loop: %s", exc)

    try:
        from bot.services.panel_snapshot import remnawave_snapshot_loop
        background_tasks.append(
            asyncio.create_task(
                remnawave_snapshot_loop(remnawave, fast_cache),
                name="remnawave-snapshot-loop",
            )
        )
    except Exception as exc:
        logger.warning("Could not schedule remnawave_snapshot_loop: %s", exc)

    try:
        from bot.services.task_queue import recover_pending_broadcasts
        background_tasks.append(
            asyncio.create_task(
                recover_pending_broadcasts(bot, session_factory=session_factory, cache=fast_cache),
                name="recover-pending-broadcasts",
            )
        )
    except Exception as exc:
        logger.warning("Could not schedule broadcast queue recovery: %s", exc)

    web_runner = None
    try:
        # Warm bot._me so webhook mode & TMA deep links immediately know bot_username
        try:
            from bot.common.links import resolve_bot_username
            await resolve_bot_username(bot, settings)
        except Exception as exc:
            logger.debug("Could not pre-resolve bot username at startup: %s", exc)

        if settings.WEB_ENABLED:
            try:
                from bot.web.server import create_web_app, start_web_server
                web_app = create_web_app(
                    bot=bot,
                    session_factory=session_factory,
                    remnawave=remnawave,
                    settings=settings,
                    redis_client=redis_client,
                    cache=fast_cache,
                    dp=dp,
                )
                web_runner = await start_web_server(
                    web_app, host=settings.WEB_HOST, port=settings.WEB_PORT
                )
            except Exception:
                logger.critical("Failed to start TMA web server; aborting startup")
                raise

        if settings.BOT_UPDATE_MODE == "webhook":
            webhook_url = settings.resolved_telegram_webhook_url
            webhook_secret = settings.resolved_telegram_webhook_secret
            loop = asyncio.get_running_loop()
            for sig in (signal.SIGTERM, signal.SIGINT):
                try:
                    loop.add_signal_handler(sig, webhook_stop_event.set)
                except NotImplementedError:
                    pass
            workflow_data = {"dispatcher": dp, "bots": (bot,), **dp.workflow_data}
            await dp.emit_startup(bot=bot, **workflow_data)
            try:
                allowed_updates = dp.resolve_used_update_types()
                await bot.set_webhook(
                    url=webhook_url,
                    secret_token=webhook_secret,
                    drop_pending_updates=settings.TELEGRAM_WEBHOOK_DROP_PENDING,
                    allowed_updates=allowed_updates,
                )
                logger.info(
                    "Bot started in WEBHOOK mode (url=%s, path=%s, allowed_updates=%s).",
                    webhook_url,
                    settings.TELEGRAM_WEBHOOK_PATH,
                    allowed_updates,
                )
                try:
                    wh_info = await bot.get_webhook_info()
                    logger.info(
                        "Verified Telegram webhook on boot (url=%r, pending=%s, last_error=%r).",
                        getattr(wh_info, "url", ""),
                        getattr(wh_info, "pending_update_count", 0),
                        getattr(wh_info, "last_error_message", None),
                    )
                except Exception as info_exc:
                    logger.warning("Could not verify Telegram webhook info on boot: %s", info_exc)
                background_tasks.append(
                    asyncio.create_task(
                        _webhook_watchdog_loop(
                            bot,
                            webhook_url,
                            webhook_secret,
                            allowed_updates,
                            cache=fast_cache,
                        ),
                        name="webhook-watchdog-loop",
                    )
                )
                await webhook_stop_event.wait()
            finally:
                try:
                    wait_tasks = getattr(dp, "_wait_for_handle_update_tasks", None)
                    if callable(wait_tasks):
                        await wait_tasks(timeout=10.0)
                except Exception as wait_exc:
                    logger.debug("Waiting for webhook update tasks failed: %s", wait_exc)
                await dp.emit_shutdown(bot=bot, **workflow_data)
        else:
            logger.info("Bot started in POLLING mode.")
            # Keep pending updates: dropping them would silently lose top-up
            # receipts / support messages sent while the bot was restarting.
            await bot.delete_webhook(drop_pending_updates=False)
            await dp.start_polling(bot)
    finally:
        if file_lock_fd:
            try:
                if os.name == "posix":
                    import fcntl
                    fcntl.flock(file_lock_fd.fileno(), fcntl.LOCK_UN)
                elif os.name == "nt":
                    import msvcrt
                    file_lock_fd.seek(0)
                    msvcrt.locking(file_lock_fd.fileno(), msvcrt.LK_UNLCK, 1)
                file_lock_fd.close()
            except Exception as unlock_exc:
                logger.debug("Failed to unlock/close instance lock file: %s", unlock_exc)
            try:
                if os.path.exists(file_lock_path):
                    os.remove(file_lock_path)
            except Exception as rm_exc:
                logger.debug("Failed to remove instance lock file: %s", rm_exc)
        if lock_refresh_task:
            lock_refresh_task.cancel()
        if redis_client and not lock_lost:
            try:
                current_holder = await redis_client.get(lock_key)
                if isinstance(current_holder, bytes):
                    current_holder = current_holder.decode("utf-8", errors="ignore")
                if current_holder == lock_val:
                    await redis_client.delete(lock_key)
            except Exception as redis_exc:
                logger.debug("Failed to release Redis instance lock: %s", redis_exc)

        extra_tasks: list[asyncio.Task] = []
        try:
            from bot.web.admin_campaigns import _BACKGROUND_TASKS as _CAMP_TASKS
            extra_tasks.extend(_CAMP_TASKS)
        except Exception as camp_exc:
            logger.debug("Could not inspect campaign background tasks: %s", camp_exc)
        try:
            from bot.handlers.admin_broadcast import _BACKGROUND_TASKS as _BCAST_TASKS
            extra_tasks.extend(_BCAST_TASKS)
        except Exception as bcast_exc:
            logger.debug("Could not inspect broadcast background tasks: %s", bcast_exc)
        try:
            from bot.services.task_queue import _ACTIVE_TASK_REGISTRY as _QUEUE_TASKS
            extra_tasks.extend(_QUEUE_TASKS)
        except Exception as q_exc:
            logger.debug("Could not inspect task queue background tasks: %s", q_exc)

        tasks_to_drain: list[asyncio.Task] = []
        if lock_refresh_task:
            tasks_to_drain.append(lock_refresh_task)
        tasks_to_drain.extend(background_tasks)
        tasks_to_drain.extend(t for t in extra_tasks if not t.done())
        for task in tasks_to_drain:
            task.cancel()
        if tasks_to_drain:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*tasks_to_drain, return_exceptions=True),
                    timeout=10.0,
                )
            except TimeoutError:
                logger.warning("Timed out waiting for %d background tasks to cancel", len(tasks_to_drain))

        if web_runner:
            await web_runner.cleanup()
        await remnawave.close()
        await bot.session.close()
        try:
            from bot.services.http_client import close_http_sessions
            await close_http_sessions()
        except Exception as http_exc:
            logger.debug("Failed to close HTTP sessions on shutdown: %s", http_exc)
        await engine.dispose()
    if lock_lost:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
