"""Background job: usage / expiry alerts.

Runs every ALERT_CHECK_INTERVAL_MINUTES. For every known bot user it
fetches the panel accounts and sends a warning when

  * used traffic crossed the user's configured percentage, or
  * the expiry date is closer than the user's configured number of days.

Each alert fires exactly once per crossing: the sent-flag is stored in
`alert_state` and re-armed automatically when the account is renewed
(usage drops below the threshold / expiry moves away again).
"""
import asyncio
import logging
from datetime import datetime
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import get_settings
from bot.db.models import User
from bot.db.repositories.alert_repo import AlertRepository
from bot.db.repositories.report_repo import ReportRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.formatting import format_date, human_bytes, now_tz, parse_iso
from bot.services.menu import send_clean_user_notice
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)


def _alert_keyboard(lang: str, account_id: int | str | None = None, web_app_url: str = ""):
    """سرویس‌ها | کیف پول (+ مینی‌اپ در صورت تنظیم)."""
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_services"), callback_data="alert:goto:services", style="success")
    kb.button(text=t(lang, "btn_wallet"), callback_data="alert:goto:wallet", style="success")
    clean_base = str(web_app_url or "").strip()
    if clean_base:
        from bot.web.server import build_versioned_tma_url

        tma_url = build_versioned_tma_url(clean_base, "/app?tab=shop")
        if tma_url:
            kb.button(
                text="🚀 مشاهده در مینی‌اپ" if lang == "fa" else "🚀 Open Mini App",
                web_app=WebAppInfo(url=tma_url),
                style="primary",
            )
            kb.adjust(2, 1)
            return kb.as_markup()
    kb.adjust(2)
    return kb.as_markup()


async def _send_alert(
    bot: Bot, telegram_id: int, lang: str, text: str,
    account_id: int | str | None = None,
    *,
    web_app_url: str = "",
    clean_enabled: bool = True,
) -> bool:
    try:
        cache = getattr(bot, "cache", None)
        cache_key = f"clean:alert:{telegram_id}:{account_id}" if account_id is not None else None
        await send_clean_user_notice(
            bot,
            telegram_id,
            text,
            reply_markup=_alert_keyboard(lang, account_id, web_app_url=web_app_url),
            cache=cache,
            cache_key=cache_key,
            clean_enabled=clean_enabled,
        )
        return True
    except TelegramAPIError as exc:
        # user blocked the bot, deleted the chat, ...
        logger.warning("alert not delivered to %s: %s", telegram_id, exc)
        return False


def extract_account_traffic_bytes(account: dict) -> tuple[int, int]:
    """Extract normalized (used_bytes, limit_bytes) from a Remnawave user payload."""
    limit = int(account.get("trafficLimitBytes") or account.get("trafficLimit") or 0)
    traffic = account.get("userTraffic") or {}
    used = int(
        traffic.get("usedTrafficBytes")
        or account.get("usedTrafficBytes")
        or account.get("trafficUsedBytes")
        or account.get("trafficUsed")
        or 0
    )
    return used, limit


async def process_panel_account_alerts(
    bot: Bot,
    telegram_id: int,
    lang: str,
    prefs,
    account: dict,
    alert_repo: AlertRepository,
    now: datetime,
    *,
    web_app_url: str = "",
    clean_enabled: bool = True,
    is_depleted_event: bool = False,
    cache=None,
    user_prefs: dict | None = None,
) -> bool:
    """Evaluate traffic and expiry alerts for one Remnawave account (shared by poller and webhook)."""
    account_id = account.get("id")
    if account_id is None:
        return False
    status_upper = str(account.get("status") or "").upper()
    if status_upper == "DISABLED":
        return False

    state = await alert_repo.get_state(str(account_id), telegram_id)
    username = escape(str(account.get("username", "—")))
    effective_cache = cache if cache is not None else getattr(bot, "cache", None)
    if user_prefs is None and getattr(alert_repo, "session", None) is not None:
        try:
            from bot.services.user_preferences import get_user_prefs

            user_prefs = await get_user_prefs(alert_repo.session, telegram_id, cache=effective_cache)
        except Exception:
            user_prefs = None
    from bot.services.user_preferences import resolve_account_alert_thresholds

    eff_traffic_percent, eff_expire_days = resolve_account_alert_thresholds(user_prefs, prefs, account_id)
    sent_any = False

    # ---- traffic ------------------------------------------------- #
    used, limit = extract_account_traffic_bytes(account)
    depleted_cache_key = f"alerts:depleted:{account_id}"
    is_fully_used = is_depleted_event or (status_upper == "LIMITED") or (limit > 0 and used >= limit)

    if is_fully_used and limit > 0:
        already_depleted = False
        if effective_cache and hasattr(effective_cache, "get"):
            try:
                already_depleted = bool(await effective_cache.get(depleted_cache_key))
            except Exception:
                already_depleted = False
        if not already_depleted and (not state.traffic_alerted or is_depleted_event or status_upper == "LIMITED"):
            text = t(lang, "alert_traffic_depleted", username=username)
            if await _send_alert(
                bot,
                telegram_id,
                lang,
                text,
                account_id=account_id,
                web_app_url=web_app_url,
                clean_enabled=clean_enabled,
            ):
                state.traffic_alerted = True
                sent_any = True
                if effective_cache and hasattr(effective_cache, "set"):
                    try:
                        await effective_cache.set(depleted_cache_key, 1, ttl_seconds=86400 * 7)
                    except Exception:
                        pass
    elif eff_traffic_percent > 0 and limit > 0:
        percent = used / limit * 100
        if percent >= eff_traffic_percent:
            if not state.traffic_alerted:
                text = t(
                    lang,
                    "alert_traffic",
                    username=username,
                    percent=f"{min(100.0, percent):.0f}",
                    remaining=human_bytes(max(0, limit - used)),
                )
                if await _send_alert(
                    bot,
                    telegram_id,
                    lang,
                    text,
                    account_id=account_id,
                    web_app_url=web_app_url,
                    clean_enabled=clean_enabled,
                ):
                    state.traffic_alerted = True
                    sent_any = True
        else:
            # renewed / traffic reset → re-arm
            state.traffic_alerted = False
            if effective_cache and hasattr(effective_cache, "delete"):
                try:
                    await effective_cache.delete(depleted_cache_key)
                except Exception:
                    pass
    elif limit > 0 and used < limit and effective_cache and hasattr(effective_cache, "delete"):
        try:
            await effective_cache.delete(depleted_cache_key)
        except Exception:
            pass

    # ---- expiry --------------------------------------------------- #
    expire_at = parse_iso(account.get("expireAt"))
    if eff_expire_days > 0 and expire_at is not None:
        diff_sec = (expire_at - now).total_seconds()
        days_left = int(diff_sec // 86400) if diff_sec >= 0 else int(diff_sec / 86400)
        if 0 <= days_left <= eff_expire_days:
            if not state.expire_alerted:
                date_str = format_date(expire_at.astimezone(now.tzinfo), lang)
                if days_left >= 1:
                    text = t(
                        lang,
                        "alert_expire",
                        username=username,
                        days=days_left,
                        date=date_str,
                    )
                else:
                    text = t(
                        lang,
                        "alert_expire_now",
                        username=username,
                        date=date_str,
                    )
                if await _send_alert(
                    bot,
                    telegram_id,
                    lang,
                    text,
                    account_id=account_id,
                    web_app_url=web_app_url,
                    clean_enabled=clean_enabled,
                ):
                    state.expire_alerted = True
                    sent_any = True
        elif days_left > eff_expire_days:
            # renewed → re-arm
            state.expire_alerted = False

    return sent_any


async def _check_user(
    bot: Bot,
    user: User,
    alert_repo: AlertRepository,
    remnawave: RemnawaveClient,
    now: datetime,
    accounts: list[dict] | None = None,
    *,
    web_app_url: str = "",
    clean_enabled: bool = True,
) -> None:
    prefs = await alert_repo.get_settings(user.telegram_id)
    user_prefs = None
    if getattr(alert_repo, "session", None) is not None:
        try:
            from bot.services.user_preferences import get_user_prefs

            user_prefs = await get_user_prefs(alert_repo.session, user.telegram_id, cache=getattr(bot, "cache", None))
        except Exception:
            user_prefs = None
    has_acc_overrides = bool(isinstance(user_prefs, dict) and user_prefs.get("account_alerts"))
    if prefs.traffic_percent <= 0 and prefs.expire_days <= 0 and not has_acc_overrides:
        return

    if accounts is None:
        accounts = await remnawave.get_users_by_telegram_id(user.telegram_id)
    if accounts is None:
        return  # panel down — skip this round, keep is_verified untouched
    lang = user.language or "fa"

    for account in accounts:
        await process_panel_account_alerts(
            bot,
            user.telegram_id,
            lang,
            prefs,
            account,
            alert_repo,
            now,
            web_app_url=web_app_url,
            clean_enabled=clean_enabled,
            user_prefs=user_prefs,
        )


async def run_alert_check(
    bot: Bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
) -> None:
    now = now_tz(get_settings().TIMEZONE)
    panel_users = await remnawave.get_all_panel_users()
    panel_by_tid: dict[int, list[dict]] = {}
    if panel_users is not None:
        for acc in panel_users:
            tg_id = acc.get("telegramId") or acc.get("telegram_id")
            if tg_id:
                try:
                    panel_by_tid.setdefault(int(tg_id), []).append(acc)
                except (ValueError, TypeError):
                    pass

    async with session_factory() as session:
        user_repo = UserRepository(session)
        alert_repo = AlertRepository(session)
        users = await user_repo.all_users()
        prefs_map = await ReportRepository(session).get_or_create_settings_map([u.telegram_id for u in users])
        web_app_url = str(getattr(get_settings(), "WEB_APP_URL", "") or "").strip()
        from bot.services.menu import is_clean_scope_enabled

        for user in users:
            try:
                user_accounts = panel_by_tid.get(user.telegram_id) if panel_users is not None else None
                clean_enabled = is_clean_scope_enabled(prefs_map.get(int(user.telegram_id)), "alerts")
                await _check_user(
                    bot, user, alert_repo, remnawave, now,
                    accounts=user_accounts, web_app_url=web_app_url, clean_enabled=clean_enabled,
                )
            except Exception as exc:  # noqa: BLE001 — one bad user must not stop the sweep
                logger.exception("alert check failed for user %s: %s", user.telegram_id, exc)
        await session.commit()


async def alerts_loop(
    bot: Bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
) -> None:
    interval = max(5, get_settings().ALERT_CHECK_INTERVAL_MINUTES) * 60
    await asyncio.sleep(30)  # let startup finish first
    logger.info("alerts loop started (every %s s)", interval)
    while True:
        try:
            await run_alert_check(bot, session_factory, remnawave)
        except Exception as exc:  # noqa: BLE001
            logger.exception("alert sweep failed: %s", exc)
        await asyncio.sleep(interval)
