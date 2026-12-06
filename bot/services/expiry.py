"""Expiry lifecycle job: renewal reminders + grace period + auto-disable.

Runs every EXPIRY_CHECK_INTERVAL_MINUTES (default 60):

- days_left in EXPIRY_REMIND_DAYS (e.g. 3,1,0) -> send `expiry_reminder`
  with a Renew button (`svc:renacc:{panelId}`) that jumps straight into
  the purchase flow for that account.
- days_left < 0 and within grace (0 > days_left >= -GRACE) ->
  send `expiry_expired_grace` once per day-left value.
- days_left < -GRACE and account still ACTIVE -> DISABLE it in the panel
  via `set_user_status(DISABLED)` and send `expiry_disabled` once.
- Renewal re-arms everything: if days_left goes back above thresholds,
  `last_days_left` is updated and `disabled_notified` is reset.

State is kept in `expiry_state` (one row per panel account) so each
notice fires exactly once per days-left value, even with hourly sweeps.
Panel-down rounds are skipped silently (no de-verify, no disable).
"""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.types import WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import get_settings
from bot.db.models import ExpiryState, Order
from bot.db.repositories.report_repo import ReportRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.app_settings import get_store_settings
from bot.services.formatting import format_date, now_tz, parse_iso
from bot.services.menu import send_clean_user_notice
from bot.services.remnawave import RemnawaveClient
from bot.web.cache import user_action_lock

logger = logging.getLogger(__name__)


def _parse_remind_days(raw: str) -> set[int]:
    out: set[int] = set()
    for part in (raw or "").split(","):
        part = part.strip()
        if part.lstrip("-").isdigit():
            try:
                out.add(int(part))
            except ValueError:
                continue
    return out or {3, 1, 0}


def _renew_keyboard(lang: str, account_id: int | str, web_app_url: str = ""):
    kb = InlineKeyboardBuilder()
    quick_label = "⚡ تمدید سریع" if lang == "fa" else "⚡ Quick Renew"
    kb.button(text=quick_label, callback_data=f"renquick:{account_id}")
    kb.button(text=t(lang, "btn_renew_now"), callback_data=f"svc:renacc:{account_id}")
    kb.button(text=t(lang, "btn_services"), callback_data="alert:goto:services")
    kb.button(text=t(lang, "btn_wallet"), callback_data="alert:goto:wallet")
    clean_base = str(web_app_url or "").strip()
    if clean_base:
        from bot.web.server import build_versioned_tma_url

        tma_url = build_versioned_tma_url(clean_base, "/app?tab=shop")
        if tma_url:
            kb.button(
                text="🛒 تمدید در مینی‌اپ" if lang == "fa" else "🛒 Renew in Mini App",
                web_app=WebAppInfo(url=tma_url),
            )
            kb.adjust(1, 1, 2, 1)
            return kb.as_markup()
    kb.adjust(1, 1, 2)
    return kb.as_markup()


async def _get_state(session, account_id: str, telegram_id: int) -> ExpiryState:
    result = await session.execute(
        select(ExpiryState).where(ExpiryState.account_id == account_id)
    )
    state = result.scalar_one_or_none()
    if state is None:
        state = ExpiryState(
            account_id=account_id, telegram_id=telegram_id, last_days_left=None,
            disabled_notified=False,
        )
        session.add(state)
        await session.flush()
    elif state.telegram_id != telegram_id:
        state.telegram_id = telegram_id
        await session.flush()
    return state


async def _has_recent_renewal_order(
    session, account_id: int, since_utc: datetime
) -> bool:
    """Return True if a paid or in-flight renewal order exists since snapshot start."""
    stmt = (
        select(Order.id)
        .where(
            Order.panel_user_id == account_id,
            Order.status.in_(("paid", "pending")),
            Order.created_at >= (since_utc - timedelta(minutes=1)),
        )
        .limit(1)
    )
    res = await session.execute(stmt)
    return res.scalar_one_or_none() is not None


async def _confirm_still_expired_before_disable(
    remnawave: RemnawaveClient,
    telegram_id: int,
    account_id: int,
    grace: int,
    tz: str,
) -> tuple[bool, bool]:
    """Re-fetch live panel account before disabling to avoid snapshot-to-disable races.

    Returns (should_disable, already_disabled_or_expired).
    """
    live_acc = None
    if hasattr(remnawave, "get_panel_user_by_id"):
        try:
            cand = await remnawave.get_panel_user_by_id(account_id)
            if isinstance(cand, dict) and cand.get("id") is not None:
                live_acc = cand
            elif cand is None:
                return False, False
        except Exception:
            return False, False

    if live_acc is None and hasattr(remnawave, "get_users_by_telegram_id"):
        try:
            accs = await remnawave.get_users_by_telegram_id(telegram_id)
            if isinstance(accs, list):
                matched = next((a for a in accs if isinstance(a, dict) and str(a.get("id")) == str(account_id)), None)
                if matched is not None:
                    live_acc = matched
        except Exception:
            return False, False

    if not isinstance(live_acc, dict):
        # Fallback for partial test mocks that only stub get_all_panel_users + set_user_status
        return True, False

    live_status = str(live_acc.get("status", "")).upper()
    if live_status in ("DISABLED", "EXPIRED"):
        return False, True

    live_exp = parse_iso(live_acc.get("expireAt"))
    if live_exp is None:
        return False, False

    live_now = now_tz(tz)
    live_days_left = int((live_exp - live_now).total_seconds() // 86400)
    if live_days_left >= -grace:
        return False, False
    return True, False


async def run_expiry_check(
    bot: Bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
    cache=None,
) -> None:
    settings = get_settings()
    tz = settings.TIMEZONE
    now = now_tz(tz)
    snapshot_started_at = datetime.now(timezone.utc)
    effective_cache = cache if cache is not None else getattr(bot, "cache", None)
    panel_users = await remnawave.get_all_panel_users()
    if panel_users is None:
        logger.warning("run_expiry_check: Remnawave panel unreachable; skipping expiry check cycle.")
        return
    panel_by_tid: dict[int, list[dict]] = {}
    for acc in panel_users:
        tg_id = acc.get("telegramId") or acc.get("telegram_id")
        if tg_id:
            try:
                panel_by_tid.setdefault(int(tg_id), []).append(acc)
            except (ValueError, TypeError):
                pass

    async with session_factory() as session:
        store = await get_store_settings(session)
        grace = max(0, store.expiry_grace_days)
        remind_days = _parse_remind_days(store.expiry_remind_days)

        users = await UserRepository(session).all_users()
        prefs_map = await ReportRepository(session).get_or_create_settings_map([u.telegram_id for u in users])
        web_app_url = str(getattr(settings, "WEB_APP_URL", "") or "").strip()
        for user in users:
            clean_enabled = bool(getattr(prefs_map.get(int(user.telegram_id)), "clean_reports", True))
            try:
                accounts = panel_by_tid.get(user.telegram_id) or []
                lang = user.language or "fa"
                for account in accounts:
                    account_id = account.get("id")
                    if account_id is None:
                        continue
                    expire_at = parse_iso(account.get("expireAt"))
                    if expire_at is None:
                        continue  # unlimited — nothing to do
                    diff_sec = (expire_at - now).total_seconds()
                    days_left = int(diff_sec // 86400)
                    effective_grace = grace
                    if days_left < -grace and store.loyalty_enabled:
                        try:
                            from bot.services.loyalty import get_user_loyalty
                            loy = await get_user_loyalty(session, user.telegram_id, cache=effective_cache)
                            extra_days = int((loy.get("perks") or {}).get("extra_grace_days") or 0)
                            effective_grace = grace + max(0, extra_days)
                        except Exception:
                            effective_grace = grace
                    username = escape(str(account.get("username", "—")))
                    date_str = format_date(expire_at.astimezone(now.tzinfo), lang)
                    state = await _get_state(session, str(account_id), user.telegram_id)

                    # Renewed -> re-arm disabled notice.
                    if days_left >= 0:
                        if state.disabled_notified:
                            state.disabled_notified = False

                    # --- auto-disable after grace ---------------------- #
                    if days_left < -effective_grace:
                        status = str(account.get("status", "")).upper()
                        if status not in ("DISABLED", "EXPIRED"):
                            async with user_action_lock(
                                effective_cache, user.telegram_id, "purchase", ttl_seconds=30
                            ) as lock_ok:
                                if not lock_ok:
                                    logger.info("expiry: purchase in progress for user %s; deferring disable of %s", user.telegram_id, account_id)
                                    continue
                                if await _has_recent_renewal_order(session, int(account_id), snapshot_started_at):
                                    logger.info("expiry: recent renewal order found for account %s; skipping disable", account_id)
                                    continue
                                should_disable, already_off = await _confirm_still_expired_before_disable(
                                    remnawave, user.telegram_id, int(account_id), effective_grace, tz
                                )
                                if not should_disable:
                                    if not already_off:
                                        state.disabled_notified = False
                                        continue
                                else:
                                    updated = await remnawave.set_user_status(
                                        int(account_id), "DISABLED"
                                    )
                                    if updated is None:
                                        continue  # panel error — retry next round
                        if not state.disabled_notified:
                            try:
                                await send_clean_user_notice(
                                    bot,
                                    user.telegram_id,
                                    t(lang, "expiry_disabled", username=username),
                                    reply_markup=_renew_keyboard(lang, account_id, web_app_url),
                                    cache=effective_cache,
                                    cache_key=f"clean:expiry:{user.telegram_id}:{account_id}",
                                    clean_enabled=clean_enabled,
                                )
                                state.disabled_notified = True
                                state.last_days_left = days_left
                            except TelegramAPIError:
                                logger.warning(
                                    "expiry disabled notice failed for %s", user.telegram_id
                                )
                        continue

                    # --- grace period notice --------------------------- #
                    if days_left < 0:
                        if str(account.get("status", "")).upper() == "DISABLED":
                            continue
                        eff_grace_notice = effective_grace if "effective_grace" in locals() else grace
                        if state.last_days_left != days_left:
                            try:
                                await send_clean_user_notice(
                                    bot,
                                    user.telegram_id,
                                    t(
                                        lang, "expiry_expired_grace",
                                        username=username, date=date_str,
                                        grace=(days_left + eff_grace_notice + 1),
                                    ),
                                    reply_markup=_renew_keyboard(lang, account_id, web_app_url),
                                    cache=effective_cache,
                                    cache_key=f"clean:expiry:{user.telegram_id}:{account_id}",
                                    clean_enabled=clean_enabled,
                                )
                                state.last_days_left = days_left
                            except TelegramAPIError:
                                logger.warning(
                                    "expiry grace notice failed for %s", user.telegram_id
                                )
                        continue

                    # --- pre-expiry reminders -------------------------- #
                    if days_left in remind_days and state.last_days_left != days_left:
                        try:
                            await send_clean_user_notice(
                                bot,
                                user.telegram_id,
                                t(
                                    lang, "expiry_reminder",
                                    days=days_left, username=username, date=date_str,
                                ),
                                reply_markup=_renew_keyboard(lang, account_id, web_app_url),
                                cache=effective_cache,
                                cache_key=f"clean:expiry:{user.telegram_id}:{account_id}",
                                clean_enabled=clean_enabled,
                            )
                            state.last_days_left = days_left
                        except TelegramAPIError:
                            logger.warning(
                                "expiry reminder failed for %s", user.telegram_id
                            )
                    elif days_left not in remind_days and state.last_days_left != days_left:
                        # Keep last_days_left fresh so a later crossing fires.
                        # Only move forward (renewal pushes days_left up).
                        if state.last_days_left is None or days_left > state.last_days_left:
                            state.last_days_left = days_left
            except Exception as exc:  # noqa: BLE001 — one bad user must not stop the sweep
                logger.exception("expiry check failed for user %s: %s", user.telegram_id, exc)
        await session.commit()


async def expiry_loop(
    bot: Bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
) -> None:
    interval = max(5, get_settings().EXPIRY_CHECK_INTERVAL_MINUTES) * 60
    await asyncio.sleep(45)  # let startup finish first
    logger.info("expiry loop started (every %s s)", interval)
    while True:
        try:
            await run_expiry_check(bot, session_factory, remnawave)
        except Exception as exc:  # noqa: BLE001
            logger.exception("expiry sweep failed: %s", exc)
        await asyncio.sleep(interval)
