"""Report background schedulers and sweep loops."""
import asyncio
import logging
from datetime import timedelta

from aiogram import Bot
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import get_settings
from bot.db.repositories.report_repo import ReportRepository
from bot.db.repositories.user_repo import UserRepository
from bot.services.formatting import now_tz
from bot.services.remnawave import RemnawaveClient
from bot.services.reports.admin_summaries import (
    _send_admin_monthly_summary,
    _send_admin_nightly_summary,
    _send_admin_weekly_summary,
)
from bot.services.reports.common import (
    FRIDAY,
    MONTHLY_HOUR,
    MONTHLY_MINUTE,
    NIGHTLY_HOUR,
    NIGHTLY_MINUTE,
    WEEKLY_HOUR,
    WEEKLY_MINUTE,
)
from bot.services.reports.jalali import is_last_jalali_day
from bot.services.reports.monthly import _send_monthly_for_user
from bot.services.reports.nightly import _send_nightly_for_user
from bot.services.reports.weekly import _send_weekly_for_user

logger = logging.getLogger(__name__)


_REPORT_SEND_CONCURRENCY = 5


def _index_panel_accounts(raw_panel: object) -> tuple[dict[int, list[dict]], bool] | None:
    """Index bulk panel accounts by telegram_id so report sweeps avoid per-user panel lookups."""
    if not isinstance(raw_panel, list) or not raw_panel:
        return None
    by_tid: dict[int, list[dict]] = {}
    all_mapped = True
    for acc in raw_panel:
        if not isinstance(acc, dict):
            continue
        raw_tid = acc.get("telegramId") or acc.get("telegram_id")
        if not raw_tid:
            uname = str(acc.get("username") or "").lower()
            if uname.startswith("tg_") and uname[3:].isdigit():
                raw_tid = uname[3:]
        if raw_tid and str(raw_tid).isdigit():
            by_tid.setdefault(int(raw_tid), []).append(acc)
        else:
            all_mapped = False
    return by_tid, all_mapped


async def _fetch_panel_accounts_snapshot(remnawave: RemnawaveClient | None) -> tuple[dict[int, list[dict]], bool] | None:
    """Fetch a single bulk panel snapshot safely, returning None when fallback per-user lookup is needed."""
    if remnawave is None or not hasattr(remnawave, "get_all_panel_users"):
        return None
    try:
        raw_panel = await remnawave.get_all_panel_users()
    except Exception as exc:
        logger.debug("Bulk panel snapshot unavailable for report sweep: %s", exc)
        return None
    return _index_panel_accounts(raw_panel)


async def _sweep(
    bot: Bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
    kind: str,  # "nightly" | "weekly" | "monthly"
) -> None:
    now = now_tz(get_settings().TIMEZONE)
    sender_map = {
        "nightly": _send_nightly_for_user,
        "weekly": _send_weekly_for_user,
        "monthly": _send_monthly_for_user,
    }
    send_fn = sender_map[kind]

    async with session_factory() as session:
        users = await UserRepository(session).all_users()
        report_repo = ReportRepository(session)
        prefs_map = await report_repo.get_or_create_settings_map([u.telegram_id for u in users])
        eligible = [
            (u, prefs_map[int(u.telegram_id)])
            for u in users
            if bool(getattr(prefs_map.get(int(u.telegram_id)), kind, False))
        ]

        panel_snap = await _fetch_panel_accounts_snapshot(remnawave) if eligible else None
        sem = asyncio.Semaphore(_REPORT_SEND_CONCURRENCY)

        async def _deliver(user, prefs):
            preloaded = None
            if panel_snap is not None:
                by_tid, all_mapped = panel_snap
                if user.telegram_id in by_tid:
                    preloaded = by_tid[user.telegram_id]
                elif all_mapped:
                    preloaded = []
            async with sem:
                try:
                    await send_fn(bot, user, remnawave, now, prefs, accounts=preloaded)
                except Exception as exc:  # noqa: BLE001 — one bad user must not stop the sweep
                    logger.exception("%s report failed for %s: %s", kind, user.telegram_id, exc)

        if eligible:
            await asyncio.gather(*(_deliver(u, p) for u, p in eligible))
            await session.commit()

        # Deliver dedicated executive report to admin
        if kind == "nightly":
            try:
                await _send_admin_nightly_summary(bot, session, remnawave, now)
            except Exception as exc:
                logger.exception("Admin nightly summary sweep failed: %s", exc)
        elif kind == "weekly":
            try:
                await _send_admin_weekly_summary(bot, session, remnawave, now)
            except Exception as exc:
                logger.exception("Admin weekly summary sweep failed: %s", exc)
        elif kind == "monthly":
            try:
                await _send_admin_monthly_summary(bot, session, remnawave, now)
            except Exception as exc:
                logger.exception("Admin monthly summary sweep failed: %s", exc)

        await session.commit()


def _seconds_until(hour: int, minute: int, weekday: int | None = None, grace_seconds: int = 120) -> float:
    """Seconds until the next occurrence of HH:MM (optionally on a given
    python weekday) in the configured timezone.
    If restarted within grace_seconds after trigger time, fires immediately.
    """
    now = now_tz(get_settings().TIMEZONE)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if weekday is None:
        if target <= now:
            if (now - target).total_seconds() <= grace_seconds:
                return 1.0
            target += timedelta(days=1)
    else:
        target += timedelta(days=(weekday - now.weekday()) % 7)
        if target <= now:
            if (now - target).total_seconds() <= grace_seconds:
                return 1.0
            target += timedelta(days=7)
    return max(1.0, (target - now).total_seconds())


async def nightly_report_loop(
    bot: Bot, session_factory: async_sessionmaker, remnawave: RemnawaveClient
) -> None:
    while True:
        wait = _seconds_until(NIGHTLY_HOUR, NIGHTLY_MINUTE)
        logger.info("nightly report in %.0f s", wait)
        await asyncio.sleep(wait)
        now = now_tz(get_settings().TIMEZONE)
        # Skip on Friday (handled by weekly report) and on the last day of Jalali month (handled by monthly report)
        if now.weekday() == FRIDAY:
            logger.info("Skipping nightly report on Friday (covered by weekly report).")
        elif is_last_jalali_day(now):
            logger.info("Skipping nightly report on last day of Jalali month (covered by monthly report).")
        else:
            try:
                await _sweep(bot, session_factory, remnawave, "nightly")
            except Exception as exc:  # noqa: BLE001
                logger.exception("nightly sweep failed: %s", exc)
        await asyncio.sleep(120)  # make sure we roll past 23:59


async def weekly_report_loop(
    bot: Bot, session_factory: async_sessionmaker, remnawave: RemnawaveClient
) -> None:
    while True:
        wait = _seconds_until(WEEKLY_HOUR, WEEKLY_MINUTE, weekday=FRIDAY)
        logger.info("weekly report in %.0f s", wait)
        await asyncio.sleep(wait)
        now = now_tz(get_settings().TIMEZONE)
        # Skip weekly report if Friday happens to be the last day of the Jalali month
        if is_last_jalali_day(now):
            logger.info("Skipping weekly report on last day of Jalali month (covered by monthly report).")
        else:
            try:
                await _sweep(bot, session_factory, remnawave, "weekly")
            except Exception as exc:  # noqa: BLE001
                logger.exception("weekly sweep failed: %s", exc)
        await asyncio.sleep(120)  # make sure we roll past 23:59


def _seconds_until_month_end() -> float:
    """Seconds until 23:59 on the next LAST day of the Jalali month.

    Scans the coming days and picks the nearest future 23:59 whose date
    is the last day of its Jalali month (Esfand 29/30 handled by jdatetime,
    so leap years just work).
    """
    now = now_tz(get_settings().TIMEZONE)
    for delta in range(0, 32):
        day = (now + timedelta(days=delta)).replace(
            hour=MONTHLY_HOUR, minute=MONTHLY_MINUTE, second=0, microsecond=0
        )
        if day <= now:
            continue
        if is_last_jalali_day(day):
            return max(1.0, (day - now).total_seconds())
    return 24 * 3600.0  # unreachable in practice; retry tomorrow


async def monthly_report_loop(
    bot: Bot, session_factory: async_sessionmaker, remnawave: RemnawaveClient
) -> None:
    while True:
        wait = _seconds_until_month_end()
        logger.info("monthly report in %.0f s", wait)
        await asyncio.sleep(wait)
        try:
            await _sweep(bot, session_factory, remnawave, "monthly")
        except Exception as exc:  # noqa: BLE001
            logger.exception("monthly sweep failed: %s", exc)
        # Roll past 23:59 so the same month-end is not picked twice.
        await asyncio.sleep(120)


async def wheel_reminder_loop(
    bot: Bot, session_factory: async_sessionmaker, remnawave: RemnawaveClient | None = None
) -> None:
    """Check every 60 seconds if any user's 24h wheel cooldown has elapsed,
    and send a Telegram reminder if enabled and user has an active subscription."""
    from aiogram.types import WebAppInfo
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    from bot.db.repositories.user_repo import UserRepository
    from bot.locales.texts import t

    while True:
        try:
            await asyncio.sleep(60)
            async with session_factory() as session:
                rep_repo = ReportRepository(session)
                user_repo = UserRepository(session)
                due_prefs = await rep_repo.get_users_due_for_wheel_reminder()
                if due_prefs:
                    settings = get_settings()
                    web_app_url = (settings.WEB_APP_URL or "").strip()
                    if web_app_url and not web_app_url.startswith(("http://", "https://")):
                        web_app_url = f"https://{web_app_url}"

                    panel_snap = await _fetch_panel_accounts_snapshot(remnawave) if len(due_prefs) > 1 else None
                    due_tids = [int(p.telegram_id) for p in due_prefs]
                    users_by_tid = {
                        u.telegram_id: u for u in await user_repo.all_users() if u.telegram_id in set(due_tids)
                    } if len(due_tids) > 1 else {}

                    for prefs in due_prefs:
                        try:
                            if remnawave:
                                try:
                                    panel_users = None
                                    if panel_snap is not None:
                                        by_tid, all_mapped = panel_snap
                                        if prefs.telegram_id in by_tid:
                                            panel_users = by_tid[prefs.telegram_id]
                                        elif all_mapped:
                                            panel_users = []
                                    if panel_users is None:
                                        panel_users = await remnawave.get_users_by_telegram_id(prefs.telegram_id) or []
                                    has_active_sub = any(
                                        (u.get("status") or "").upper() == "ACTIVE" for u in panel_users
                                    )
                                    if not has_active_sub:
                                        prefs.wheel_notified = True
                                        continue
                                except Exception as sub_err:
                                    logger.debug("Failed checking active sub for wheel reminder: %s", sub_err)

                            user = users_by_tid.get(prefs.telegram_id) or await user_repo.get_by_telegram_id(prefs.telegram_id)
                            lang = (user.language if user else None) or "fa"
                            text = t(lang, "wheel_ready_notify")

                            kb = InlineKeyboardBuilder()
                            if web_app_url:
                                wheel_btn = "🎡 Spin Lucky Wheel" if lang == "en" else "🎡 چرخاندن گردونه شانس"
                                kb.button(text=wheel_btn, web_app=WebAppInfo(url=web_app_url))
                            else:
                                menu_btn = "🏠 Main Menu" if lang == "en" else "🏠 منوی اصلی"
                                kb.button(text=menu_btn, callback_data="nav:main_menu")

                            from bot.services.menu import is_clean_scope_enabled

                            wheel_clean = is_clean_scope_enabled(prefs, "wheel")
                            if wheel_clean and prefs.last_wheel_message_id:
                                try:
                                    await bot.delete_message(
                                        chat_id=prefs.telegram_id,
                                        message_id=prefs.last_wheel_message_id,
                                    )
                                except Exception:
                                    pass

                            sent_msg = await bot.send_message(
                                prefs.telegram_id,
                                text,
                                reply_markup=kb.as_markup(),
                            )
                            if wheel_clean and sent_msg:
                                prefs.last_wheel_message_id = sent_msg.message_id
                            prefs.wheel_notified = True
                        except Exception as exc:
                            logger.warning(
                                "Failed to send wheel reminder to %s: %s",
                                prefs.telegram_id,
                                exc,
                            )
                            prefs.wheel_notified = True  # Prevent endless retry flood
                    await session.commit()
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.exception("Error in wheel_reminder_loop: %s", exc)
            await asyncio.sleep(10)

