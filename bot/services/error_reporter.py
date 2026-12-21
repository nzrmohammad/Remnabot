"""Service for reporting exceptions and system errors to the dedicated Error Logs topic."""
import asyncio
import contextvars
import html
import logging
import re
import time
import traceback
from typing import Any

from aiogram import Bot
from aiogram.types import ErrorEvent, Update
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.common import admin_thread_kwargs
from bot.config import get_settings
from bot.services.app_settings import get_store_settings
from bot.services.formatting import format_datetime, now_tz

logger = logging.getLogger(__name__)

# Re-entrancy guard to 100% prevent recursive logging loops
_is_reporting_var: contextvars.ContextVar[bool] = contextvars.ContextVar("_is_reporting_var", default=False)

# In-memory resilient cache for topic_errors (persists across transient DB connection drops)
_cached_topic_errors: int | None = None
_cached_auto_clean_reports: bool = True
_SENTRY_ACTIVE: bool = False


def init_sentry_if_configured() -> bool:
    """Optionally initialize Sentry SDK when SENTRY_DSN is set in configuration."""
    global _SENTRY_ACTIVE
    try:
        dsn = (getattr(get_settings(), "SENTRY_DSN", "") or "").strip()
        if not dsn:
            return False
        import sentry_sdk
        sentry_sdk.init(dsn=dsn, traces_sample_rate=0.05)
        _SENTRY_ACTIVE = True
        logger.info("Sentry SDK initialized for error reporting.")
        return True
    except ImportError:
        logger.warning("SENTRY_DSN is configured, but sentry-sdk package is not installed.")
        return False
    except Exception as exc:
        logger.warning("Failed to initialize Sentry SDK: %s", exc)
        return False


def update_cached_topic_errors(topic_id: int | None) -> None:
    """Updates the in-memory cached topic ID for error logs."""
    global _cached_topic_errors
    _cached_topic_errors = int(topic_id) if topic_id is not None else None


def get_cached_topic_errors() -> int | None:
    """Returns the in-memory cached topic ID for error logs."""
    return _cached_topic_errors


def attach_request_error(request: Any, exc: BaseException | str, note: str | None = None) -> None:
    """Attach the original exception and optional diagnostic note onto a web request for rich 5xx alerts."""
    try:
        request["_error_exc"] = exc
        if note:
            request["_error_note"] = note
    except Exception:
        pass


def safe_html_truncate(html_text: str, max_chars: int = 3900) -> str:
    """Safely truncate HTML text ensuring that all opened tags are properly closed."""
    if len(html_text) <= max_chars:
        return html_text

    # Take slice allowing room for closing tags and ellipsis
    truncated = html_text[: max_chars - 30]

    # If cut mid-tag (e.g. "<pre" or "<b"), strip the incomplete tag
    last_open = truncated.rfind("<")
    last_close = truncated.rfind(">")
    if last_open > last_close:
        truncated = truncated[:last_open]

    # Supported formatting tags in Telegram HTML
    tag_pattern = re.compile(r"<\/?([a-zA-Z0-9]+)(?:\s+[^>]*)?>")
    open_tags: list[str] = []

    for match in tag_pattern.finditer(truncated):
        full_tag = match.group(0)
        tag_name = match.group(1).lower()
        if full_tag.startswith("</"):
            if open_tags and open_tags[-1] == tag_name:
                open_tags.pop()
        elif not full_tag.endswith("/>"):
            open_tags.append(tag_name)

    # Append ellipsis and close any dangling open tags in reverse order
    closing = "".join(f"</{t}>" for t in reversed(open_tags))
    return truncated + "..." + closing


# Error throttle: error_signature -> last_sent_epoch
_recent_errors: dict[str, float] = {}
# Tracks last Telegram message(s) per normalized error signature so repeated errors replace previous alert
_last_error_msgs: dict[str, list[tuple[int, int]]] = {}
_error_clean_locks: dict[str, asyncio.Lock] = {}
THROTTLE_SECONDS = 30.0

_HEX_UUID_RE = re.compile(r"\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|\b[0-9a-f]{16,}\b", re.IGNORECASE)
_IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_NUM_RE = re.compile(r"\d+")


def _normalize_error_sig(exc_type: str, exc_msg: str, context: str = "") -> str:
    """Normalize dynamic numbers, IDs, UUIDs, and IPs so repeated identical error patterns share one signature."""
    msg_norm = _HEX_UUID_RE.sub("#", exc_msg[:140])
    msg_norm = _IP_RE.sub("#IP", msg_norm)
    msg_norm = _NUM_RE.sub("#", msg_norm)
    ctx_raw = str(context or "").strip()
    if ctx_raw.startswith("Logger: "):
        ctx_norm = ctx_raw[:100]
    else:
        ctx_norm = _NUM_RE.sub("#", ctx_raw[:80])
    return f"{exc_type}:{ctx_norm}:{msg_norm[:100]}"


def _get_error_lock(sig: str) -> asyncio.Lock:
    lock = _error_clean_locks.get(sig)
    if lock is None:
        if len(_error_clean_locks) > 250:
            _error_clean_locks.clear()
        lock = asyncio.Lock()
        _error_clean_locks[sig] = lock
    return lock


def _clean_cache() -> None:
    now = time.time()
    for sig, ts in list(_recent_errors.items()):
        if now - ts > 300:
            _recent_errors.pop(sig, None)
    while len(_last_error_msgs) > 250:
        _last_error_msgs.pop(next(iter(_last_error_msgs)), None)


def _error_msg_cache_key(sig: str) -> str:
    import hashlib
    return f"err_reporter:last_msg:{hashlib.sha256(sig.encode()).hexdigest()[:24]}"


async def _load_previous_error_messages(bot: Bot, sig: str) -> list[tuple[int, int]]:
    recs = _last_error_msgs.get(sig)
    if recs:
        return list(recs)
    cache = getattr(bot, "cache", None)
    if cache and hasattr(cache, "get"):
        try:
            raw = await cache.get(_error_msg_cache_key(sig))
            if isinstance(raw, list):
                return [(int(pair[0]), int(pair[1])) for pair in raw if isinstance(pair, (list, tuple)) and len(pair) == 2]
        except Exception:
            pass
    return []


async def _save_previous_error_messages(bot: Bot, sig: str, recs: list[tuple[int, int]]) -> None:
    if not recs:
        return
    _last_error_msgs[sig] = recs
    cache = getattr(bot, "cache", None)
    if cache and hasattr(cache, "set"):
        try:
            await cache.set(_error_msg_cache_key(sig), [[c, m] for c, m in recs], ttl_seconds=86400 * 7)
        except Exception:
            pass


async def report_error(
    bot: Bot,
    session_factory: async_sessionmaker | Any | None = None,
    exc: Exception | str = "",
    context: str = "",
    user_id: int | None = None,
    username: str | None = None,
    traceback_str: str | None = None,
    session: Any = None,
) -> None:
    """Dispatches a formatted error alert to the dedicated admin error topic."""
    settings = get_settings()
    if not settings.ADMIN_CHAT_ID and not settings.ADMIN_IDS:
        return

    # Error deduplication / throttle
    is_exc = isinstance(exc, Exception)
    exc_type = type(exc).__name__ if is_exc else "Error"
    exc_msg = str(exc) or "—"

    if _SENTRY_ACTIVE:
        try:
            import sentry_sdk
            if is_exc:
                sentry_sdk.capture_exception(exc)
            else:
                sentry_sdk.capture_message(f"[{context}] {exc_msg}", level="error")
        except Exception:
            pass

    # Ignore client-side protocol/scanner noise & transient polling network drops
    if exc_type in (
        "BadHttpMessage",
        "HttpProcessingError",
        "PayloadEncodingError",
        "LineTooLong",
        "InvalidHeader",
        "ClientPayloadError",
        "ClientConnectionResetError",
        "ConnectionResetError",
        "BrokenPipeError",
    ) or "Pause on PRI/Upgrade" in exc_msg:
        return

    # Filter out normal Telegram long-polling socket timeouts, network blips, 502/504 Bad Gateway, and polling conflict errors
    exc_msg_lower = exc_msg.lower()
    ctx_lower = str(context).lower()
    if "failed to fetch updates" in exc_msg_lower or "getupdates" in exc_msg_lower:
        return
    if exc_type == "TelegramNetworkError" and any(
        p in exc_msg_lower for p in ("connection reset by peer", "server disconnected")
    ):
        return

    is_polling_or_aiogram = any(
        k in ctx_lower for k in ("dispatcher", "getupdates", "polling", "aiogram")
    )
    if is_polling_or_aiogram:
        if (
            exc_type in (
                "TelegramNetworkError",
                "TelegramServerError",
                "TelegramRetryAfter",
                "ClientConnectorError",
                "ClientOSError",
                "ServerDisconnectedError",
                "TimeoutError",
                "TelegramConflictError",
            )
            or any(
                phrase in exc_msg_lower
                for phrase in (
                    "request timeout error",
                    "cannot connect to host api.telegram.org",
                    "server disconnected",
                    "conflict: terminated by other getupdates request",
                    "bad gateway",
                    "gateway timeout",
                    "internal server error",
                    "service unavailable",
                    "telegramservererror",
                    "telegramnetworkerror",
                    "telegramconflicterror",
                    "failed to fetch updates",
                )
            )
        ):
            return

    # Deduplicate throttle by exact exception type + message prefix;
    # clean previous topic alert by normalized signature (masking dynamic IDs/numbers/counts).
    sig = f"{exc_type}:{exc_msg[:100]}"
    clean_sig = _normalize_error_sig(exc_type, exc_msg, context)
    now_epoch = time.time()
    last_sent = _recent_errors.get(sig, 0.0)
    if now_epoch - last_sent < THROTTLE_SECONDS:
        logger.debug("Suppressing duplicate error report: %s", sig)
        return
    _recent_errors[sig] = now_epoch
    _clean_cache()

    global _cached_auto_clean_reports
    topic_id = None
    auto_clean = _cached_auto_clean_reports
    try:
        if session is not None:
            store = await get_store_settings(session)
            update_cached_topic_errors(store.topic_errors)
            auto_clean = bool(getattr(store, "auto_clean_reports", True))
            _cached_auto_clean_reports = auto_clean
            topic_id = store.topic_errors if store.topic_errors is not None else settings.ADMIN_TOPIC_ERRORS
        elif session_factory is not None:
            if hasattr(session_factory, "execute") and not callable(session_factory):
                store = await get_store_settings(session_factory)
                update_cached_topic_errors(store.topic_errors)
                auto_clean = bool(getattr(store, "auto_clean_reports", True))
                _cached_auto_clean_reports = auto_clean
                topic_id = store.topic_errors if store.topic_errors is not None else settings.ADMIN_TOPIC_ERRORS
            else:
                async with session_factory() as sess:
                    store = await get_store_settings(sess)
                    update_cached_topic_errors(store.topic_errors)
                    auto_clean = bool(getattr(store, "auto_clean_reports", True))
                    _cached_auto_clean_reports = auto_clean
                    topic_id = store.topic_errors if store.topic_errors is not None else settings.ADMIN_TOPIC_ERRORS
        else:
            topic_id = _cached_topic_errors or settings.ADMIN_TOPIC_ERRORS
    except Exception as db_exc:
        logger.warning("Could not fetch topic_errors from DB, using cached fallback: %s", db_exc)
        topic_id = _cached_topic_errors or settings.ADMIN_TOPIC_ERRORS

    if topic_id is None:
        topic_id = _cached_topic_errors or settings.ADMIN_TOPIC_ERRORS

    # Format timestamp
    now = now_tz(settings.TIMEZONE)
    time_str = format_datetime(now, "fa")

    # Format traceback tail (keep safe under Telegram's 4096 char limit)
    if traceback_str:
        tb_str = traceback_str
    elif is_exc and getattr(exc, "__traceback__", None):
        try:
            tb_str = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
        except Exception as exc_fmt:
            logger.warning("Failed to format traceback: %s", exc_fmt)
            tb_str = ""
    else:
        tb_str = ""
    tb_tail = tb_str[-1800:] if len(tb_str) > 1800 else tb_str

    user_info = f"<code>{user_id}</code>" if user_id else "—"
    if username:
        user_info += f" (@{html.escape(username)})"

    context_info = html.escape(context[:150]) if context else "سیستم / پس‌زمینه"
    exc_msg_safe = html.escape(exc_msg[:400])

    traceback_section = (
        f"\n\n🔍 <b>ردیابی خطا (Traceback) :</b>\n<pre><code>{html.escape(tb_tail)}</code></pre>"
        if tb_tail
        else ""
    )

    raw_html = (
        "⚠️ <b>سیستم هشدار خطای ربات (Error Log)</b>\n"
        "──────────────────\n"
        f"⏰ <b>زمان :</b> {time_str}\n"
        f"📍 <b>محل وقوع :</b> {context_info}\n"
        f"👤 <b>کاربر :</b> {user_info}\n"
        f"💥 <b>کلاس خطا :</b> <code>{html.escape(exc_type)}</code>\n"
        f"📝 <b>پیام خطا :</b> <code>{exc_msg_safe}</code>"
        f"{traceback_section}"
    )

    text = safe_html_truncate(raw_html, 4000)

    plain_text = (
        "⚠️ سیستم هشدار خطای ربات (Error Log)\n"
        "──────────────────\n"
        f"⏰ زمان : {time_str}\n"
        f"📍 محل وقوع : {context[:150] or 'سیستم'}\n"
        f"👤 کاربر : {user_id or '—'}\n"
        f"💥 کلاس خطا : {exc_type}\n"
        f"📝 پیام خطا : {exc_msg[:400]}\n\n"
        f"🔍 Traceback:\n{tb_tail}"
    )[:3900]

    token = _is_reporting_var.set(True)
    try:
        async with _get_error_lock(clean_sig):
            if auto_clean:
                prev_records = await _load_previous_error_messages(bot, clean_sig)
                for prev_cid, prev_mid in prev_records:
                    try:
                        await bot.delete_message(chat_id=prev_cid, message_id=prev_mid)
                    except Exception:
                        pass

            thread_kwargs = admin_thread_kwargs(topic_id=topic_id)
            new_records: list[tuple[int, int]] = []

            if settings.ADMIN_CHAT_ID:
                sent_msg = None
                try:
                    sent_msg = await bot.send_message(settings.ADMIN_CHAT_ID, text, **thread_kwargs)
                except Exception as send_exc:
                    logger.warning(
                        "Failed sending HTML error alert to admin chat %s (topic %s): %s",
                        settings.ADMIN_CHAT_ID,
                        topic_id,
                        send_exc,
                    )
                    # Retry plain text with the exact same thread_kwargs (preserving topic)
                    try:
                        sent_msg = await bot.send_message(settings.ADMIN_CHAT_ID, plain_text, parse_mode=None, **thread_kwargs)
                    except Exception as retry_exc:
                        logger.warning("Failed retry with thread to admin chat %s (topic %s): %s", settings.ADMIN_CHAT_ID, topic_id, retry_exc)
                        # NOTE: Do NOT retry without thread_kwargs if topic_id is set!
                        # In Telegram forum supergroups, sending without message_thread_id dumps directly
                        # into the General topic (Topic #1), which corrupts forum topic organization.
                        if not topic_id:
                            try:
                                sent_msg = await bot.send_message(settings.ADMIN_CHAT_ID, plain_text, parse_mode=None)
                            except Exception:
                                pass
                if sent_msg and getattr(sent_msg, "message_id", None):
                    new_records.append((int(settings.ADMIN_CHAT_ID), int(sent_msg.message_id)))

            # Only fall back to direct admin messaging (ADMIN_IDS) if no ADMIN_CHAT_ID group is configured.
            # When an admin group is configured, errors must stay isolated to the group/topic and not spam private chats.
            elif settings.ADMIN_IDS:
                for aid in settings.ADMIN_IDS:
                    sent_msg = None
                    try:
                        sent_msg = await bot.send_message(aid, text)
                    except Exception:
                        try:
                            sent_msg = await bot.send_message(aid, plain_text, parse_mode=None)
                        except Exception as exc_fallback:
                            logger.warning("Failed to send error fallback to admin %s: %s", aid, exc_fallback)
                    if sent_msg and getattr(sent_msg, "message_id", None):
                        new_records.append((int(aid), int(sent_msg.message_id)))

            if new_records:
                await _save_previous_error_messages(bot, clean_sig, new_records)
    finally:
        _is_reporting_var.reset(token)


async def report_error_event(
    bot: Bot,
    session_factory: async_sessionmaker,
    event: ErrorEvent,
) -> None:
    """Helper to report an unhandled aiogram ErrorEvent."""
    exc = event.exception
    update: Update | None = event.update
    user_id: int | None = None
    username: str | None = None
    context = "Unhandled Update"

    if update:
        if update.message:
            u = update.message.from_user
            if u:
                user_id = u.id
                username = u.username
            context = f"Message: {update.message.text[:40]}" if update.message.text else "Message"
        elif update.callback_query:
            u = update.callback_query.from_user
            if u:
                user_id = u.id
                username = u.username
            context = f"Callback: {update.callback_query.data}"
        elif update.inline_query:
            u = update.inline_query.from_user
            if u:
                user_id = u.id
                username = u.username
            context = "Inline Query"

    await report_error(
        bot=bot,
        session_factory=session_factory,
        exc=exc,
        context=context,
        user_id=user_id,
        username=username,
    )


class TelegramErrorLogHandler(logging.Handler):
    """Logging handler that forwards ERROR and CRITICAL logs directly to the Telegram error topic."""

    def __init__(self, bot: Bot, session_factory: async_sessionmaker, loop: asyncio.AbstractEventLoop | None = None) -> None:
        super().__init__(level=logging.ERROR)
        self.bot = bot
        self.session_factory = session_factory
        try:
            self.loop = loop or asyncio.get_running_loop()
        except RuntimeError:
            self.loop = None
        self._recent_errors: dict[str, float] = {}
        self._active_tasks: set[Any] = set()

    def emit(self, record: logging.LogRecord) -> None:
        # Check re-entrancy / infinite loop guard
        if _is_reporting_var.get():
            return

        # Prevent recursion and noise from error reporter itself or raw HTTP client
        if record.name.startswith((
            "bot.services.error_reporter",
            "aiogram.client",
            "aiohttp.access",
            "urllib3",
            "asyncio",
        )):
            return

        # Ignore shutdown / cancellation signals
        if record.exc_info and record.exc_info[0] in (KeyboardInterrupt, SystemExit, asyncio.CancelledError):
            return

        rec_name_lower = record.name.lower()
        rec_msg = str(record.getMessage())
        rec_msg_lower = rec_msg.lower()

        # Completely ignore any polling update fetch errors from aiogram / dispatcher
        if "failed to fetch updates" in rec_msg_lower:
            return

        is_aiogram_or_dispatcher = "dispatcher" in rec_name_lower or "aiogram" in rec_name_lower

        # Ignore client-side connection/parsing exceptions
        if record.exc_info and record.exc_info[0]:
            exc_name = record.exc_info[0].__name__
            if exc_name in (
                "BadHttpMessage",
                "HttpProcessingError",
                "PayloadEncodingError",
                "LineTooLong",
                "InvalidHeader",
                "ClientPayloadError",
                "ClientConnectionResetError",
                "ConnectionResetError",
                "BrokenPipeError",
            ):
                return
            if is_aiogram_or_dispatcher and exc_name in (
                "TelegramNetworkError",
                "TelegramServerError",
                "TelegramRetryAfter",
                "ClientConnectorError",
                "ClientOSError",
                "ServerDisconnectedError",
                "TimeoutError",
                "TelegramConflictError",
            ):
                return

        # Also check message string if exc_info was stripped or formatted into message
        if is_aiogram_or_dispatcher:
            if any(
                p in rec_msg_lower
                for p in (
                    "failed to fetch updates",
                    "getupdates",
                    "telegramconflicterror",
                    "conflict: terminated by other getupdates request",
                    "telegramnetworkerror",
                    "telegramservererror",
                    "telegramretryafter",
                    "clientconnectorerror",
                    "clientoserror",
                    "serverdisconnectederror",
                    "timeouterror",
                    "bad gateway",
                    "gateway timeout",
                    "internal server error",
                    "service unavailable",
                    "request timeout",
                    "cannot connect to host api.telegram.org",
                    "server disconnected",
                )
            ):
                return

        # Ensure we have a valid event loop (either current running loop or captured main loop from worker threads)
        loop = None
        current_running_loop = None
        try:
            current_running_loop = asyncio.get_running_loop()
            loop = current_running_loop
        except RuntimeError:
            loop = self.loop

        if not loop or not loop.is_running():
            return

        # Throttle repetitive errors to prevent log storms
        now = time.monotonic()
        if len(self._recent_errors) > 100:
            self._recent_errors = {k: ts for k, ts in self._recent_errors.items() if now - ts < 60.0}

        dedup_key = f"{record.name}:{record.lineno}:{str(record.getMessage())[:80]}"
        last_seen = self._recent_errors.get(dedup_key)
        if last_seen and now - last_seen < 30.0:
            return
        self._recent_errors[dedup_key] = now

        # Limit concurrent alert tasks to at most 10, purging completed tasks
        self._active_tasks = {t for t in self._active_tasks if not t.done()}
        if len(self._active_tasks) >= 10:
            return

        tb_str = ""
        if record.exc_info and record.exc_info[1]:
            exc_obj: Exception | str = record.exc_info[1]
            try:
                tb_str = "".join(traceback.format_exception(*record.exc_info))
            except Exception as exc:
                logger.warning("Failed to format record exc_info: %s", exc)
                tb_str = ""
        else:
            exc_obj = record.getMessage()

        context = f"Logger: {record.name} ({record.filename}:{record.lineno})"
        coro = report_error(
            bot=self.bot,
            session_factory=self.session_factory,
            exc=exc_obj,
            context=context,
            traceback_str=tb_str,
        )

        if current_running_loop is loop:
            task = loop.create_task(coro)
            self._active_tasks.add(task)
            task.add_done_callback(self._active_tasks.discard)
        else:
            # Safely schedule error dispatch onto main event loop from background/worker threads
            try:
                future = asyncio.run_coroutine_threadsafe(coro, loop)
                self._active_tasks.add(future)
                future.add_done_callback(self._active_tasks.discard)
            except Exception as sched_err:
                logger.debug("Failed scheduling error report from worker thread: %s", sched_err)


def setup_telegram_error_logging(bot: Bot, session_factory: async_sessionmaker) -> TelegramErrorLogHandler:
    """Attaches TelegramErrorLogHandler to the root logger and initializes optional Sentry."""
    init_sentry_if_configured()
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    handler = TelegramErrorLogHandler(bot, session_factory, loop=loop)
    logging.getLogger().addHandler(handler)
    return handler


async def send_test_error_report(
    bot: Bot,
    session_factory: async_sessionmaker | None = None,
    session: Any = None,
) -> tuple[bool, str, int | None]:
    """Sends a test log message to verify topic configuration.
    Returns (success, message, topic_id).
    """
    settings = get_settings()
    if not settings.ADMIN_CHAT_ID:
        return False, "ADMIN_CHAT_ID در تنظیمات ربات خالی است.", None

    topic_id = None
    try:
        if session is not None:
            store = await get_store_settings(session)
            if store.topic_errors is not None:
                update_cached_topic_errors(store.topic_errors)
            topic_id = store.topic_errors if store.topic_errors is not None else settings.ADMIN_TOPIC_ERRORS
        elif session_factory is not None:
            async with session_factory() as sess:
                store = await get_store_settings(sess)
                if store.topic_errors is not None:
                    update_cached_topic_errors(store.topic_errors)
                topic_id = store.topic_errors if store.topic_errors is not None else settings.ADMIN_TOPIC_ERRORS
        else:
            topic_id = _cached_topic_errors or settings.ADMIN_TOPIC_ERRORS
    except Exception as db_exc:
        logger.warning("Failed to fetch topic_errors from store, using cached fallback: %s", db_exc)
        topic_id = _cached_topic_errors or settings.ADMIN_TOPIC_ERRORS

    if not topic_id:
        topic_id = _cached_topic_errors or settings.ADMIN_TOPIC_ERRORS

    if not topic_id:
        return False, "شناسه تاپیک لاگ‌های ارور (topic_errors) هنوز تنظیم نشده است.", None

    now = now_tz(settings.TIMEZONE)
    time_str = format_datetime(now, "fa")

    text = (
        "🧪 <b>تست موفق اتصال به تاپیک لاگ‌های ارور</b>\n"
        "──────────────────\n"
        f"⏰ <b>زمان :</b> {time_str}\n"
        f"📌 <b>شناسه تاپیک :</b> <code>{topic_id}</code>\n"
        f"🤖 <b>وضعیت ربات :</b> دسترسی ارسال پیام در این تاپیک تایید شد ✅\n\n"
        "از این پس تمام خطاها، کرش‌ها و استثنائات سیستمی در این تاپیک ثبت خواهند شد."
    )

    thread_kwargs = admin_thread_kwargs(topic_id=topic_id)
    try:
        await bot.send_message(settings.ADMIN_CHAT_ID, text, **thread_kwargs)
        return True, f"پیام تست با موفقیت به تاپیک {topic_id} ارسال شد ✅", topic_id
    except Exception as exc:
        logger.warning("Failed to send test error report: %s", exc)
        return False, f"خطا در ارسال پیام به تاپیک {topic_id}: {exc}", topic_id
