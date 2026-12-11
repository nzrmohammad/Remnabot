"""Smart multi-stage win-back retention loop with unique single-use bound coupons."""
from __future__ import annotations

import asyncio
import logging
import secrets
from datetime import datetime, timedelta, timezone

from aiogram import Bot
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.db.models import AdminLog, BankSmsLog, RetentionState, User
from bot.db.repositories.coupon_repo import CouponRepository
from bot.locales.texts import t
from bot.services.formatting import parse_iso
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)

CHECK_INTERVAL_SECONDS = 6 * 3600  # Check every 6 hours
RETENTION_COUPON_CODE = "COMEBACK20"  # Legacy symbol preserved for backwards test/import compatibility

# Multi-stage win-back schedule: (stage_num, min_days_expired, max_days_expired, discount_percent)
_RETENTION_STAGES: tuple[tuple[int, float, float, int], ...] = (
    (1, 2.0, 4.5, 10),
    (2, 6.5, 9.0, 20),
)


def _extract_panel_tid(p_user: dict) -> int | None:
    """Resolve Telegram ID from Remnawave user payload (telegramId or tg_<id> username)."""
    raw_tid = p_user.get("telegramId") or p_user.get("telegram_id")
    if raw_tid is not None:
        try:
            return int(str(raw_tid).strip())
        except (ValueError, TypeError):
            pass
    uname = str(p_user.get("username") or "").strip().lower()
    if uname.startswith("tg_") and uname[3:].isdigit():
        return int(uname[3:])
    return None


def _generate_bound_retention_code(stage: int) -> str:
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"RET{stage}-{suffix}"


async def ensure_retention_coupon(session) -> None:
    """Legacy helper preserved cleanly as no-op to stop minting exploitable global unlimited codes."""
    _ = session


async def check_retention_for_session(
    bot: Bot, session, remnawave: RemnawaveClient
) -> None:
    panel_users = await remnawave.get_all_panel_users()
    if not panel_users:
        return

    now = datetime.now(timezone.utc)
    coupon_repo = CouponRepository(session)

    # Group non-deleted accounts per Telegram ID so we never bug users who already have another active account
    accounts_by_tid: dict[int, list[dict]] = {}
    for p_user in panel_users:
        if not isinstance(p_user, dict):
            continue
        if str(p_user.get("status") or "").upper() == "DELETED":
            continue
        tid = _extract_panel_tid(p_user)
        if tid:
            accounts_by_tid.setdefault(tid, []).append(p_user)

    for telegram_id, accs in accounts_by_tid.items():
        has_active_account = False
        min_days_expired: float | None = None

        for acc in accs:
            expire_iso = acc.get("expireAt")
            if not expire_iso:
                if str(acc.get("status") or "").upper() == "ACTIVE":
                    has_active_account = True
                    break
                continue
            expire_dt = parse_iso(str(expire_iso))
            if not expire_dt:
                continue
            days_exp = (now - expire_dt).total_seconds() / 86400.0
            if days_exp < 0 and str(acc.get("status") or "").upper() in ("ACTIVE", "LIMITED"):
                has_active_account = True
                break
            if days_exp > 0 and (min_days_expired is None or days_exp < min_days_expired):
                min_days_expired = days_exp

        if has_active_account or min_days_expired is None:
            continue

        matched_stage: tuple[int, float, float, int] | None = None
        for st_num, lo_days, hi_days, pct in _RETENTION_STAGES:
            if lo_days <= min_days_expired <= hi_days:
                matched_stage = (st_num, lo_days, hi_days, pct)
                break
        if matched_stage is None:
            continue

        stage_num, _, _, discount_pct = matched_stage
        existing_state = await session.get(RetentionState, telegram_id)
        if existing_state is not None:
            prev_stage = int(getattr(existing_state, "stage", 1) or 1)
            prev_dt = existing_state.notified_at
            if prev_dt and prev_dt.tzinfo is None:
                prev_dt = prev_dt.replace(tzinfo=timezone.utc)
            # Re-arm if user went through a new cycle > 30 days later; otherwise advance stage monotonically
            if prev_dt and (now - prev_dt).total_seconds() > 30 * 86400:
                prev_stage = 0
            if stage_num <= prev_stage:
                continue

        user_res = await session.execute(select(User).where(User.telegram_id == telegram_id))
        user = user_res.scalar_one_or_none()
        if user and user.is_banned:
            continue

        lang = (user.language if user else None) or "fa"
        code = _generate_bound_retention_code(stage_num)
        expires_at = now + timedelta(hours=48)
        await coupon_repo.create(
            code=code,
            discount_percent=discount_pct,
            discount_amount=0,
            max_uses=1,
            expires_at=expires_at,
            kind="discount",
            bound_telegram_id=telegram_id,
        )

        days_display = max(1, int(round(min_days_expired)))
        from bot.services.menu import append_tma_open_button

        kb = InlineKeyboardBuilder()
        quick_btn_text = (
            f"⚡ تمدید با تخفیف {discount_pct}٪"
            if lang == "fa"
            else f"⚡ Renew with {discount_pct}% Off"
        )
        kb.button(text=quick_btn_text, callback_data=f"svc:ret:{code}")
        kb.button(text=t(lang, "btn_services"), callback_data="menu:services")
        kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
        if append_tma_open_button(kb, lang, path="/app?tab=shop"):
            kb.adjust(1, 2, 1)
        else:
            kb.adjust(1, 2)

        if lang == "fa":
            msg = (
                f"🎉 <b>{t(lang, 'retention_title')}</b>\n\n"
                f"⏳ {days_display} روز از پایان اعتبار سرویس شما گذشته است.\n"
                f"برای همراهی مجدد، یک <b>کد تخفیف اختصاصی یک‌بارمصرف ({discount_pct}٪)</b> با اعتبار <b>۴۸ ساعته</b> فقط برای حساب شما صادر شد:\n\n"
                f"🏷 <b>{t(lang, 'retention_code_label')}:</b> <code>{code}</code>\n\n"
                f"👇 روی دکمه زیر بزنید تا کد به‌صورت خودکار روی سبد خریدتان اعمال شود:"
            )
        else:
            msg = (
                f"🎉 <b>{t(lang, 'retention_title')}</b>\n\n"
                f"⏳ Your subscription expired {days_display} days ago.\n"
                f"We issued a personal <b>single-use {discount_pct}% discount code</b> valid for <b>48 hours</b>:\n\n"
                f"🏷 <b>{t(lang, 'retention_code_label')}:</b> <code>{code}</code>\n\n"
                f"👇 Tap below to open plans with this discount automatically pre-applied:"
            )

        try:
            from bot.db.repositories.report_repo import ReportRepository
            from bot.services.menu import is_clean_scope_enabled, send_clean_user_notice

            rep_prefs = await ReportRepository(session).get_settings(telegram_id)
            await send_clean_user_notice(
                bot,
                telegram_id,
                msg,
                reply_markup=kb.as_markup(),
                cache=getattr(bot, "__dict__", {}).get("cache"),
                cache_key=f"clean:retention:{telegram_id}",
                clean_enabled=is_clean_scope_enabled(rep_prefs, "promotions"),
                positional=True,
            )
            if existing_state is None:
                session.add(RetentionState(telegram_id=telegram_id, stage=stage_num, last_coupon_code=code))
            else:
                existing_state.stage = stage_num
                existing_state.last_coupon_code = code
                existing_state.notified_at = now
            await session.commit()
            logger.info("Sent stage-%s retention offer (%s%% code=%s) to user %s", stage_num, discount_pct, code, telegram_id)
        except Exception as exc:
            await session.rollback()
            logger.debug("Could not send retention alert to %s: %s", telegram_id, exc)


_check_retention = check_retention_for_session


async def cleanup_old_logs(
    session,
    *,
    sms_retention_days: int = 30,
    admin_log_retention_days: int = 180,
) -> dict[str, int]:
    """Prune stale BankSmsLog and AdminLog rows periodically to bound DB growth."""
    now = datetime.now(timezone.utc)
    sms_cutoff = now - timedelta(days=max(1, int(sms_retention_days)))
    admin_cutoff = now - timedelta(days=max(7, int(admin_log_retention_days)))

    sms_res = await session.execute(
        delete(BankSmsLog)
        .where(BankSmsLog.created_at < sms_cutoff)
        .execution_options(synchronize_session=False)
    )
    admin_res = await session.execute(
        delete(AdminLog)
        .where(AdminLog.created_at < admin_cutoff)
        .execution_options(synchronize_session=False)
    )
    await session.commit()
    deleted_sms = int(getattr(sms_res, "rowcount", 0) or 0)
    deleted_admin = int(getattr(admin_res, "rowcount", 0) or 0)
    if deleted_sms or deleted_admin:
        logger.info("Pruned stale logs: bank_sms_logs=%s admin_logs=%s", deleted_sms, deleted_admin)
    return {"bank_sms_logs": deleted_sms, "admin_logs": deleted_admin}


async def check_and_send_retention_alerts(
    bot: Bot, session_factory: async_sessionmaker, remnawave: RemnawaveClient
) -> None:
    async with session_factory() as session:
        await check_retention_for_session(bot, session, remnawave)
        await cleanup_old_logs(session)


async def retention_loop(
    bot: Bot, session_factory: async_sessionmaker, remnawave: RemnawaveClient
) -> None:
    logger.info("Starting smart multi-stage retention loop (interval: %s s)", CHECK_INTERVAL_SECONDS)
    await asyncio.sleep(60)
    while True:
        try:
            await check_and_send_retention_alerts(bot, session_factory, remnawave)
        except Exception as exc:
            logger.exception("Error in retention loop: %s", exc)
        await asyncio.sleep(CHECK_INTERVAL_SECONDS)
