"""Automated Card-to-Card payment service.

Manages unique amount suffix allocation, expiration, collision prevention,
and processing incoming bank SMS messages to credit user wallets instantly.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from datetime import datetime, timezone
from html import escape
from typing import Any

from aiogram import Bot
from aiogram.exceptions import TelegramRetryAfter
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import admin_thread_kwargs
from bot.db.models import AppSetting, CardAutoInvoice
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.db.repositories.card_auto_repo import CardAutoRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import StoreSettings
from bot.services.formatting import ltr_frag
from bot.services.payment.bank_sms_parser import normalize_sms_digits, parse_bank_sms

logger = logging.getLogger(__name__)

_ADMIN_CHAT_THROTTLE: dict[tuple[int, int | str], float] = {}
CARD_AUTO_LATE_SMS_GRACE_MINUTES = 360  # 6h recovery window matching suffix cooldown
_C2C_ADMIN_MSG_PREFIX = "c2c_admin_msg:"


async def _send_admin_message_with_retry(
    bot: Bot,
    chat_id: int | str,
    text: str,
    *,
    parse_mode: str = "HTML",
    max_attempts: int = 3,
    min_interval_sec: float = 0.9,
    **kwargs: Any,
) -> Any:
    """Send message to admin chat with light pacing and TelegramRetryAfter backoff."""
    is_mock = type(bot).__name__ in ("MagicMock", "AsyncMock", "Mock")
    if not is_mock:
        try:
            loop_key = (id(asyncio.get_running_loop()), chat_id)
            now = time.monotonic()
            next_allowed = _ADMIN_CHAT_THROTTLE.get(loop_key, 0.0)
            wait_sec = next_allowed - now
            _ADMIN_CHAT_THROTTLE[loop_key] = max(now, next_allowed) + min_interval_sec
            if len(_ADMIN_CHAT_THROTTLE) > 256:
                stale_keys = [k for k, ts in _ADMIN_CHAT_THROTTLE.items() if ts < now]
                for k in stale_keys:
                    _ADMIN_CHAT_THROTTLE.pop(k, None)
            if wait_sec > 0:
                await asyncio.sleep(wait_sec)
        except RuntimeError:
            pass

    for attempt in range(max_attempts):
        try:
            return await bot.send_message(
                chat_id=chat_id,
                text=text,
                parse_mode=parse_mode,
                **kwargs,
            )
        except TelegramRetryAfter as exc:
            if attempt >= max_attempts - 1:
                raise
            delay = min(max(float(getattr(exc, "retry_after", 5.0)), 1.0) + 0.5, 30.0)
            logger.warning(
                "Flood control on admin chat %s; retrying after %.1fs (attempt %d/%d)",
                chat_id,
                delay,
                attempt + 1,
                max_attempts,
            )
            await asyncio.sleep(delay)
    return None


async def generate_card_auto_invoice(
    session: AsyncSession,
    telegram_id: int,
    base_amount: int,
    store: StoreSettings,
    ttl_minutes: int = 60,
) -> CardAutoInvoice:
    """Generate a card-to-card invoice with an exact amount suffix avoiding collisions."""
    repo = CardAutoRepository(session)

    card_number = getattr(store, "card_number", "") or ""
    card_holder = getattr(store, "card_holder", "") or ""

    if not card_number or not card_number.strip():
        raise ValueError("شماره کارت مقصد تنظیم نشده است. امکان ایجاد فاکتور کارت به کارت وجود ندارد.")

    # 1. If user already has an active pending invoice for the exact same base_amount AND current card, reuse it
    active_inv = await repo.get_active_invoice_by_user(telegram_id)
    if active_inv and active_inv.base_amount == base_amount:
        if active_inv.card_number == card_number:
            return active_inv
        await repo.cancel_invoice(active_inv.invoice_uuid, telegram_id)

    # 2. Build candidate suffixes between 10 and 990 Tomans (step of 10)
    # Using random offsets ending in 0 for bank and user clarity
    candidates = [delta for delta in range(10, 990, 10)]
    random.shuffle(candidates)

    min_val = base_amount + 10
    max_val = base_amount + 9990
    used_amounts = await repo.get_pending_amounts_in_range(min_val, max_val)
    cooldown_amounts = await repo.get_recently_used_amounts_in_range(min_val, max_val, cooldown_hours=6)

    def _pick_delta(blocked: set[int]) -> int | None:
        for delta in candidates:
            if (base_amount + delta) not in blocked:
                return delta
        fallback_candidates = [d for d in range(1000, 9991, 10)]
        random.shuffle(fallback_candidates)
        for fallback_delta in fallback_candidates:
            if (base_amount + fallback_delta) not in blocked:
                return fallback_delta
        return None

    for attempt in range(8):
        selected_delta = _pick_delta(used_amounts | cooldown_amounts)
        if selected_delta is None:
            selected_delta = _pick_delta(used_amounts)
        if selected_delta is None:
            raise RuntimeError("تمامی پسوندهای مجاز برای این مبلغ در حال حاضر پر هستند.")

        exact_amount = base_amount + selected_delta

        try:
            async with session.begin_nested():
                invoice = await repo.create_invoice(
                    telegram_id=telegram_id,
                    base_amount=base_amount,
                    exact_amount=exact_amount,
                    card_number=card_number,
                    card_holder=card_holder,
                    ttl_minutes=ttl_minutes,
                )
            logger.info(
                "Created card-auto invoice: uuid=%s telegram_id=%s base_amount=%s exact_amount=%s ttl_min=%s",
                invoice.invoice_uuid, telegram_id, base_amount, exact_amount, ttl_minutes,
            )
            return invoice
        except IntegrityError:
            logger.warning(
                "Collision on exact_amount=%s, retrying with new suffix (attempt %s/8)",
                exact_amount, attempt + 1,
            )
            used_amounts.add(exact_amount)
            fresh = await repo.get_pending_amounts_in_range(min_val, max_val)
            used_amounts.update(fresh)

    raise RuntimeError("امکان تخصیص مبلغ یکتا در شلوغی لحظه‌ای وجود نداشت. لطفاً چند لحظه بعد تلاش کنید.")


async def notify_admin_card_auto_created(
    session: AsyncSession,
    bot: Bot | None,
    settings: Any,
    store: StoreSettings,
    invoice: CardAutoInvoice,
    *,
    user_name: str | None = None,
    username: str | None = None,
) -> int | None:
    """Post a live card-auto invoice tracker card to admin Topups topic with manual approval controls."""
    if not bot or not settings or not getattr(settings, "ADMIN_CHAT_ID", None):
        return None
    inv_uuid = str(getattr(invoice, "invoice_uuid", "") or "").strip()
    if not inv_uuid:
        return None

    setting_key = f"{_C2C_ADMIN_MSG_PREFIX}{inv_uuid}"
    setting_repo = AppSettingRepository(session)
    try:
        existing_raw = await setting_repo.get(setting_key)
        if existing_raw:
            existing_meta = json.loads(existing_raw)
            if isinstance(existing_meta, dict) and existing_meta.get("message_id"):
                return int(existing_meta["message_id"])
    except Exception as exc:
        logger.debug("Could not read existing card-auto admin msg meta for %s: %s", inv_uuid, exc)

    clean_uname = (username or "").strip().lstrip("@")
    clean_name = (user_name or "").strip()
    if not clean_uname:
        try:
            u_obj = await UserRepository(session).get_by_telegram_id(int(invoice.telegram_id))
            if u_obj:
                clean_uname = str(getattr(u_obj, "username", "") or "").strip().lstrip("@")
                if not clean_name:
                    clean_name = str(getattr(u_obj, "full_name", "") or "").strip()
        except Exception as exc:
            logger.debug("Could not resolve user profile for card-auto invoice %s: %s", inv_uuid, exc)

    user_parts: list[str] = []
    if clean_name:
        user_parts.append(escape(clean_name))
    if clean_uname:
        user_parts.append(ltr_frag(f"@{escape(clean_uname)}"))
    user_label = " · ".join(user_parts) if user_parts else "کاربر"

    exact_amt = int(getattr(invoice, "exact_amount", 0) or 0)
    exact_rial = int(getattr(invoice, "exact_rial", exact_amt * 10) or (exact_amt * 10))
    base_amt = int(getattr(invoice, "base_amount", exact_amt) or exact_amt)
    card_num = str(getattr(invoice, "card_number", "") or "").strip()
    card_last4 = re.sub(r"\D", "", card_num)[-4:] if card_num else ""
    card_line = f"💳 کارت مقصد: <code>****{card_last4}</code>\n" if card_last4 else ""

    text = (
        "🧾 <b>فاکتور کارت‌به‌کارت آنی ایجاد شد</b>\n"
        "──────────────────\n"
        f"🆔 شناسه فاکتور: {ltr_frag(f'<code>#{escape(inv_uuid)}</code>')}\n"
        f"👤 کاربر: <b>{user_label}</b> — <code>{int(invoice.telegram_id)}</code>\n"
        f"💰 مبلغ دقیق واریزی: <b>{exact_amt:,} تومان</b> ({exact_rial:,} ریال)\n"
        f"💵 مبلغ پایه: <b>{base_amt:,} تومان</b>\n"
        f"{card_line}"
        "⏳ مهلت تایید خودکار: <b>1 ساعت</b> (پنجره تطبیق تاخیر پیامک: <b>6 ساعت</b>)\n"
        "📌 وضعیت: ⏳ در انتظار پیامک بانکی..."
    )

    kb = InlineKeyboardBuilder()
    kb.button(text="✅ تأیید و شارژ دستی", callback_data=f"adm:c2c:ok:{inv_uuid}")
    kb.button(text="❌ لغو فاکتور", callback_data=f"adm:c2c:no:{inv_uuid}")
    kb.adjust(2)

    thread_kwargs = admin_thread_kwargs(store, settings, kind="topups")
    try:
        sent = await _send_admin_message_with_retry(
            bot,
            settings.ADMIN_CHAT_ID,
            text,
            parse_mode="HTML",
            reply_markup=kb.as_markup(),
            **thread_kwargs,
        )
        msg_id = getattr(sent, "message_id", None)
        if msg_id:
            await setting_repo.set(
                setting_key,
                json.dumps({"chat_id": int(settings.ADMIN_CHAT_ID), "message_id": int(msg_id)}),
            )
            return int(msg_id)
    except Exception as exc:
        logger.warning("Failed to post card-auto creation tracker for %s: %s", inv_uuid, exc)
    return None


async def delete_admin_card_auto_message(
    session: AsyncSession,
    bot: Bot | None,
    invoice_uuid: str,
) -> bool:
    """Delete the admin Topups topic tracker message for a cancelled or auto-paid card-auto invoice."""
    inv_uuid = str(invoice_uuid or "").strip()
    if not inv_uuid:
        return False
    setting_key = f"{_C2C_ADMIN_MSG_PREFIX}{inv_uuid}"
    setting_repo = AppSettingRepository(session)
    raw_meta = None
    try:
        raw_meta = await setting_repo.get(setting_key)
    except Exception:
        raw_meta = None

    deleted = False
    if raw_meta and bot and hasattr(bot, "delete_message"):
        try:
            meta = json.loads(raw_meta)
            chat_id = meta.get("chat_id")
            message_id = meta.get("message_id")
            if chat_id and message_id:
                await bot.delete_message(chat_id=int(chat_id), message_id=int(message_id))
                deleted = True
        except Exception as exc:
            logger.debug("Could not delete admin card-auto tracker msg for %s: %s", inv_uuid, exc)

    if raw_meta is not None:
        try:
            await session.execute(delete(AppSetting).where(AppSetting.key == setting_key))
        except Exception as exc:
            logger.debug("Could not delete card-auto tracker setting %s: %s", setting_key, exc)
    return deleted


async def sync_expired_admin_card_auto_messages(
    session: AsyncSession,
    bot: Bot | None,
) -> int:
    """Update admin Topups topic cards once their 1-hour card-auto invoice expires, keeping manual-approve buttons."""
    if not bot or not hasattr(bot, "edit_message_text"):
        return 0
    rows = list(
        (
            await session.execute(
                select(AppSetting).where(AppSetting.key.like(f"{_C2C_ADMIN_MSG_PREFIX}%"))
            )
        ).scalars().all()
    )
    if not rows:
        return 0

    now = datetime.now(timezone.utc)
    repo = CardAutoRepository(session)
    updated = 0
    for row in rows:
        inv_uuid = str(row.key or "")[len(_C2C_ADMIN_MSG_PREFIX):].strip()
        if not inv_uuid:
            continue
        try:
            meta = json.loads(row.value or "{}")
        except Exception:
            meta = {}
        if not isinstance(meta, dict):
            continue
        if meta.get("expired_notified"):
            continue
        chat_id = meta.get("chat_id")
        message_id = meta.get("message_id")
        if not chat_id or not message_id:
            continue

        invoice = await repo.get_invoice_by_uuid(inv_uuid)
        if not invoice or invoice.status in ("paid", "cancelled"):
            await session.execute(delete(AppSetting).where(AppSetting.key == row.key))
            continue

        exp_at = invoice.expires_at
        if exp_at and exp_at.tzinfo is None:
            exp_at = exp_at.replace(tzinfo=timezone.utc)
        is_overdue = invoice.status == "expired" or (exp_at is not None and exp_at <= now)
        if not is_overdue:
            continue

        if invoice.status == "pending":
            invoice.status = "expired"

        exact_amt = int(getattr(invoice, "exact_amount", 0) or 0)
        exact_rial = int(getattr(invoice, "exact_rial", exact_amt * 10) or (exact_amt * 10))
        base_amt = int(getattr(invoice, "base_amount", exact_amt) or exact_amt)
        card_num = str(getattr(invoice, "card_number", "") or "").strip()
        card_last4 = re.sub(r"\D", "", card_num)[-4:] if card_num else ""
        card_line = f"💳 کارت مقصد: <code>****{card_last4}</code>\n" if card_last4 else ""

        clean_uname = ""
        clean_name = ""
        try:
            u_obj = await UserRepository(session).get_by_telegram_id(int(invoice.telegram_id))
            if u_obj:
                clean_uname = str(getattr(u_obj, "username", "") or "").strip().lstrip("@")
                clean_name = str(getattr(u_obj, "full_name", "") or "").strip()
        except Exception as exc:
            logger.debug("Could not resolve user for expired card-auto invoice %s: %s", inv_uuid, exc)
        user_parts = [p for p in (escape(clean_name) if clean_name else "", ltr_frag(f"@{escape(clean_uname)}") if clean_uname else "") if p]
        user_label = " · ".join(user_parts) if user_parts else "کاربر"

        expired_text = (
            "⌛ <b>فاکتور کارت‌به‌کارت آنی منقضی شد</b>\n"
            "──────────────────\n"
            f"🆔 شناسه فاکتور: {ltr_frag(f'<code>#{escape(inv_uuid)}</code>')}\n"
            f"👤 کاربر: <b>{user_label}</b> — <code>{int(invoice.telegram_id)}</code>\n"
            f"💰 مبلغ دقیق واریزی: <b>{exact_amt:,} تومان</b> ({exact_rial:,} ریال)\n"
            f"💵 مبلغ پایه: <b>{base_amt:,} تومان</b>\n"
            f"{card_line}"
            "📌 وضعیت: ⌛ مهلت 1 ساعته تمام شد (پنجره پیامک تا 6 ساعت باز است؛ در صورت واریز، با دکمه زیر تأیید دستی کنید)"
        )
        kb = InlineKeyboardBuilder()
        kb.button(text="✅ تأیید و شارژ دستی", callback_data=f"adm:c2c:ok:{inv_uuid}")
        kb.button(text="❌ لغو فاکتور", callback_data=f"adm:c2c:no:{inv_uuid}")
        kb.adjust(2)

        try:
            await bot.edit_message_text(
                chat_id=int(chat_id),
                message_id=int(message_id),
                text=expired_text,
                parse_mode="HTML",
                reply_markup=kb.as_markup(),
            )
            updated += 1
        except Exception as exc:
            logger.debug("Could not edit expired card-auto admin card %s: %s", inv_uuid, exc)

        meta["expired_notified"] = True
        row.value = json.dumps(meta)

    return updated


async def admin_decide_card_auto_invoice(
    session: AsyncSession,
    bot: Bot | None,
    settings: Any,
    store: StoreSettings,
    invoice_uuid: str,
    *,
    approve: bool,
    admin_id: int,
    cache: Any = None,
) -> tuple[bool, str, dict[str, Any]]:
    """Atomically approve (crediting wallet) or cancel a pending/expired card-auto invoice from admin controls."""
    inv_uuid = str(invoice_uuid or "").strip()
    repo = CardAutoRepository(session)
    existing = await repo.get_invoice_by_uuid(inv_uuid)
    if not existing:
        return False, "فاکتور یافت نشد.", {}

    if not approve:
        if existing.status == "paid":
            return False, "این فاکتور قبلاً تأیید و شارژ شده است.", {}
        if existing.status == "cancelled":
            await delete_admin_card_auto_message(session, bot, inv_uuid)
            return True, "فاکتور قبلاً لغو شده بود.", {"status": "cancelled"}
        cancelled = await repo.admin_cancel_invoice(inv_uuid)
        if not cancelled:
            return False, "امکان لغو این فاکتور وجود ندارد.", {}
        if cache and hasattr(cache, "invalidate_user"):
            try:
                await cache.invalidate_user(existing.telegram_id)
            except Exception as exc:
                logger.debug("Failed to invalidate user cache after card-auto cancel (%s): %s", existing.telegram_id, exc)
        await delete_admin_card_auto_message(session, bot, inv_uuid)
        logger.info("Admin %s cancelled card-auto invoice %s (tg_id=%s)", admin_id, inv_uuid, existing.telegram_id)
        return True, "فاکتور لغو و پیام حذف شد.", {"status": "cancelled", "telegram_id": existing.telegram_id}

    claimed = await repo.claim_invoice_by_uuid_manual(inv_uuid)
    if not claimed:
        if existing.status == "paid":
            return False, "این فاکتور قبلاً تأیید و شارژ شده است.", {}
        if existing.status == "cancelled":
            return False, "این فاکتور قبلاً لغو شده است.", {}
        return False, "امکان تأیید این فاکتور وجود ندارد.", {}

    from bot.services.promotions import credit_topup_with_happy_hour

    wallet_repo = WalletRepository(session)
    credited_amount = int(claimed.exact_amount or 0)
    new_bal, bonus_amt = await credit_topup_with_happy_hour(
        session,
        wallet_repo,
        claimed.telegram_id,
        credited_amount,
        tz_name=getattr(settings, "TIMEZONE", "Asia/Tehran"),
        reason="topup_card_auto_manual",
        reference=f"card_auto:{claimed.id}",
    )

    setting_key = f"{_C2C_ADMIN_MSG_PREFIX}{inv_uuid}"
    try:
        await session.execute(delete(AppSetting).where(AppSetting.key == setting_key))
    except Exception as exc:
        logger.debug("Could not remove card-auto admin msg setting %s: %s", setting_key, exc)

    if cache and hasattr(cache, "invalidate_user"):
        try:
            await cache.invalidate_user(claimed.telegram_id)
        except Exception as exc:
            logger.debug("Failed to invalidate user cache after card-auto approve (%s): %s", claimed.telegram_id, exc)

    if bot:
        try:
            from bot.services.menu import build_tma_open_markup

            user_msg = (
                "✅ <b>شارژ کارت‌به‌کارت شما تأیید شد!</b>\n"
                "──────────────────\n"
                f"💰 مبلغ شارژ: <b>{credited_amount:,} تومان</b>\n"
                f"💳 موجودی جدید کیف پول: <b>{new_bal:,} تومان</b>\n"
                f"🆔 شناسه فاکتور: <code>{escape(inv_uuid)}</code>\n\n"
                "🎉 حساب شما با موفقیت شارژ شد."
            )
            tma_kb = build_tma_open_markup("fa", path="/app?tab=wallet")
            await bot.send_message(
                chat_id=claimed.telegram_id,
                text=user_msg,
                parse_mode="HTML",
                **({"reply_markup": tma_kb} if tma_kb is not None else {}),
            )
        except Exception as exc:
            logger.warning("Failed sending manual card-auto approval DM to %s: %s", claimed.telegram_id, exc)

    logger.info(
        "Admin %s manually approved card-auto invoice %s: tg_id=%s amount=%s new_bal=%s",
        admin_id, inv_uuid, claimed.telegram_id, credited_amount, new_bal,
    )
    return True, "✅ واریز تأیید و کیف پول کاربر شارژ شد.", {
        "status": "paid",
        "telegram_id": claimed.telegram_id,
        "amount_toman": credited_amount,
        "new_balance": new_bal,
        "bonus_amount": bonus_amt,
        "invoice_uuid": inv_uuid,
    }


async def notify_admin_sms_webhook_log(
    bot: Bot | None,
    settings: Any,
    store: StoreSettings,
    sender: str,
    raw_message: str,
    action: str,
    parsed: Any,
    invoice: CardAutoInvoice | None = None,
    new_balance: int | None = None,
    reason: str = "",
    username: str | None = None,
) -> None:
    """Send real-time incoming SMS notification and bot decision to admin SMS topic."""
    if not bot or not settings or not getattr(settings, "ADMIN_CHAT_ID", None):
        return

    topic_id = (
        getattr(store, "topic_sms_logs", None)
        or getattr(settings, "ADMIN_TOPIC_SMS_LOGS", None)
        or getattr(store, "topic_sms_manual", None)
        or getattr(settings, "ADMIN_TOPIC_SMS_MANUAL", None)
    )
    if not topic_id:
        return

    thread_kwargs = admin_thread_kwargs(topic_id=topic_id)
    bank_label = escape(parsed.bank_name or "نامشخص")
    clean_sender = str(sender or "").strip()
    sender_label = f"\u200e<code>\u2066{escape(clean_sender)}\u2069</code>\u200e"
    clean_preview = escape(raw_message.strip()[:400])

    amount_str = f"<b>{parsed.amount_toman:,} تومان</b> ({parsed.amount_rial:,} ریال)" if getattr(parsed, "amount_toman", 0) else "تشخیص داده نشد"

    if action == "credited" and invoice:
        status_header = "🟢 <b>تأیید و شارژ خودکار کیف پول</b>"
        missing_card_warn = (
            "\n⚠️ توجه: شماره کارت مقصد در متن پیامک درج نشده بود؛ مطابقت بر اساس مبلغ یکتا انجام شد."
            if not getattr(parsed, "card_last4", None)
            else ""
        )
        clean_uname = (username or "").strip().lstrip("@")
        username_line = (
            f"▫️ یوزرنیم کاربر: {ltr_frag(f'@{escape(clean_uname)}')}\n"
            if clean_uname
            else "▫️ یوزرنیم کاربر: ندارد\n"
        )
        decision_details = (
            f"▫️ شناسه فاکتور: {ltr_frag(f'<code>#{invoice.invoice_uuid}</code>')}\n"
            f"▫️ شناسه کاربر: <code>{invoice.telegram_id}</code>\n"
            f"{username_line}"
            f"▫️ مبلغ شارژ: <b>{invoice.exact_amount:,} تومان</b>\n"
            f"▫️ موجودی جدید: <b>{new_balance:,} تومان</b>{missing_card_warn}"
        )
    elif action == "unmatched_deposit":
        status_header = "🟡 <b>واریزی بدون فاکتور منطبق</b>"
        decision_details = (
            "▫️ وضعیت: واریز به حساب تشخیص داده شد اما هیچ فاکتور بازی با این مبلغ یافت نشد.\n"
            "▫️ اقدام: در انتظار بررسی دستی یا ثبت فاکتور توسط کاربر."
        )
    elif action == "card_mismatch":
        status_header = "🔴 <b>عدم تطابق شماره کارت مقصد</b>"
        store_card = getattr(store, "card_number", None) or "—"
        decision_details = (
            f"▫️ کارت پیامک: <code>{escape(parsed.card_last4 or '—')}</code>\n"
            f"▫️ کارت فروشگاه: <code>{escape(str(store_card))}</code>\n"
            "▫️ اقدام: نادیده گرفته شد (واریزی به کارت شخصی ادمین یا حساب دیگر)."
        )
    elif action == "ignored_non_deposit":
        status_header = "⚪️ <b>نادیده گرفته شد (پیامک غیرواریزی)</b>"
        decision_details = (
            "▫️ وضعیت: پیامک تراکنش واریز به حساب تشخیص داده نشد.\n"
            f"▫️ علت: {escape(reason or 'تراکنش برداشت، انتقال ناموفق، پیامک خدمات یا اطلاع‌رسانی')}"
        )
    else:
        status_header = f"ℹ️ <b>نتیجه پردازش: {escape(action)}</b>"
        decision_details = f"▫️ توضیحات: {escape(reason or '—')}"

    text = (
        f"📥 <b>پیامک دریافتی از وب‌هوک</b>\n"
        "──────────────────\n"
        f"📱 فرستنده: {sender_label}\n"
        f"🏦 بانک: <b>{bank_label}</b>\n"
        f"💰 مبلغ استخراج‌شده: {amount_str}\n\n"
        "📝 <b>متن پیامک:</b>\n"
        f"<code>{clean_preview}</code>\n\n"
        f"🤖 <b>تصمیم ربات:</b>\n"
        f"{status_header}\n"
        f"{decision_details}"
    )

    try:
        await _send_admin_message_with_retry(
            bot,
            settings.ADMIN_CHAT_ID,
            text,
            parse_mode="HTML",
            **thread_kwargs,
        )
    except Exception as exc:
        logger.warning("Failed to deliver SMS webhook log to admin topic %s: %s", topic_id, exc)


async def process_incoming_sms(
    session: AsyncSession,
    bot: Bot | None,
    settings: Any,
    store: StoreSettings,
    sender: str,
    raw_message: str,
    cache: Any = None,
    forapp_amount_toman: int | None = None,
    idempotency_key: str | None = None,
) -> dict[str, Any]:
    """Process forwarded bank SMS, match to pending invoice, and credit user wallet."""
    raw_message = (raw_message or "")[:1000]
    repo = CardAutoRepository(session)
    wallet_repo = WalletRepository(session)

    parsed = parse_bank_sms(raw_message, sender)
    if (not parsed.amount_toman or not parsed.is_deposit) and forapp_amount_toman:
        # Fallback to ForApp parsed deposit amount only if:
        # 1. Raw parser has NO reject reason (never allow withdrawals, outbound transfers, or explicit rejects)
        # 2. Raw message text actually contains the digits of the claimed amount (prevents external amount injection)
        clean_digits = re.sub(r"\D", "", normalize_sms_digits(raw_message))
        amt_str = str(forapp_amount_toman)
        amt_rial_str = str(forapp_amount_toman * 10)
        has_amount_in_body = bool(amt_str in clean_digits or amt_rial_str in clean_digits)

        is_safe_amount_missing = (
            not parsed.reject_reason
            or "مبلغ یا واحد پول" in str(parsed.reject_reason)
        )
        if is_safe_amount_missing and has_amount_in_body:
            parsed.amount_toman = forapp_amount_toman
            parsed.amount_rial = forapp_amount_toman * 10
            parsed.is_deposit = True
            parsed.reject_reason = None
        else:
            logger.warning(
                "Rejected external amount fallback: reject_reason=%r has_amount_in_body=%s forapp_amount=%s",
                parsed.reject_reason, has_amount_in_body, forapp_amount_toman,
            )

    # Idempotency key deduplication: check committed marker + short in-flight lock so transient
    # failures never lock out legitimate webhook retries for 24h.
    idemp_done_key = f"sms:idemp:{idempotency_key}" if idempotency_key else None
    idemp_lock_key = f"sms:idemp:lock:{idempotency_key}" if idempotency_key else None
    idemp_lock_token = None
    idemp_lock_acquired = False
    if idempotency_key and cache:
        if hasattr(cache, "get") and await cache.get(idemp_done_key):
            logger.warning("Duplicate idempotency key ignored: %s", idempotency_key)
            return {
                "ok": True,
                "action": "duplicate_ignored",
                "reason": "درخواست تکراری با کلید یکتا نادیده گرفته شد",
            }
        if hasattr(cache, "set_nx"):
            import secrets as _secrets
            idemp_lock_token = _secrets.token_hex(8)
            idemp_lock_acquired = await cache.set_nx(idemp_lock_key, idemp_lock_token, ttl_seconds=30)
            if not idemp_lock_acquired:
                logger.warning("Concurrent/duplicate idempotency key ignored: %s", idempotency_key)
                return {
                    "ok": True,
                    "action": "duplicate_ignored",
                    "reason": "درخواست تکراری با کلید یکتا نادیده گرفته شد",
                }

    async def _mark_idemp_done() -> None:
        if idemp_done_key and cache and hasattr(cache, "set"):
            try:
                await cache.set(idemp_done_key, "1", ttl_seconds=86400)
            except Exception as exc:
                logger.debug("Failed setting idempotency completion key %s: %s", idemp_done_key, exc)

    try:
        return await _process_incoming_sms_inner(
            session=session,
            repo=repo,
            wallet_repo=wallet_repo,
            bot=bot,
            settings=settings,
            store=store,
            sender=sender,
            raw_message=raw_message,
            parsed=parsed,
            cache=cache,
            mark_idemp_done=_mark_idemp_done,
        )
    finally:
        if idemp_lock_acquired and idemp_lock_key and cache:
            try:
                if hasattr(cache, "release_lock") and idemp_lock_token:
                    await cache.release_lock(idemp_lock_key, idemp_lock_token)
                elif hasattr(cache, "delete"):
                    await cache.delete(idemp_lock_key)
            except Exception as exc:
                logger.debug("Failed to release SMS idempotency lock %s: %s", idemp_lock_key, exc)


async def _process_incoming_sms_inner(
    *,
    session: AsyncSession,
    repo: CardAutoRepository,
    wallet_repo: WalletRepository,
    bot: Bot | None,
    settings: Any,
    store: StoreSettings,
    sender: str,
    raw_message: str,
    parsed: Any,
    cache: Any,
    mark_idemp_done: Any,
) -> dict[str, Any]:
    masked_preview = re.sub(r"\b(\d{4})\d{6,8}(\d{4})\b", r"\1******\2", raw_message[:80])
    logger.debug(
        "Bank SMS parsed result: sender=%r is_deposit=%s amount_rial=%s amount_toman=%s bank=%s raw_preview=%r",
        sender, parsed.is_deposit, parsed.amount_rial, parsed.amount_toman, parsed.bank_name, masked_preview,
    )

    # Log incoming SMS atomically with replay deduplication (excluding idempotency_key from sms_hash)
    sms_hash = repo.compute_sms_hash(
        sender,
        raw_message,
        tracking_code=parsed.tracking_code,
    )
    log_entry = await repo.log_bank_sms(
        sender=sender,
        raw_message=raw_message,
        amount_toman=parsed.amount_toman,
        bank_detected=parsed.bank_name,
        processed=False,
        sms_hash=sms_hash,
    )
    if log_entry is None:
        logger.warning("Duplicate SMS replay ignored from sender=%s hash=%s", sender, sms_hash[:12])
        await mark_idemp_done()
        return {
            "ok": True,
            "action": "duplicate_ignored",
            "reason": "پیامک تکراری نادیده گرفته شد",
        }

    if not parsed.is_deposit or not parsed.amount_toman:
        logger.info("Ignored non-deposit or unparsed SMS from %s: %s", sender, masked_preview[:60])
        reason = getattr(parsed, "reject_reason", None) or "تراکنش واریز بانکی تشخیص داده نشد"
        await notify_admin_sms_webhook_log(
            bot=bot, settings=settings, store=store, sender=sender,
            raw_message=raw_message, action="ignored_non_deposit", parsed=parsed, reason=reason
        )
        await mark_idemp_done()
        return {
            "ok": True,
            "action": "ignored_non_deposit",
            "reason": reason,
        }

    # Card destination check: If store has a designated card number and SMS specifies card_last4,
    # verify that the SMS actually belongs to the store's card rather than personal admin cards.
    if store and getattr(store, "card_number", None):
        clean_store_card = re.sub(r"\D", "", str(store.card_number))
        if len(clean_store_card) >= 4:
            store_card_last4 = clean_store_card[-4:]
            if parsed.card_last4 and parsed.card_last4 != store_card_last4:
                logger.warning(
                    "Bank deposit card mismatch: SMS card_last4=%s does not match store card_last4=%s (sender=%s)",
                    parsed.card_last4, store_card_last4, sender,
                )
                reason = f"شماره کارت پیامک ({parsed.card_last4}) با کارت فروشگاه ({store_card_last4}) مطابقت ندارد"
                await notify_admin_sms_webhook_log(
                    bot=bot, settings=settings, store=store, sender=sender,
                    raw_message=raw_message, action="card_mismatch", parsed=parsed, reason=reason
                )
                await mark_idemp_done()
                return {
                    "ok": True,
                    "action": "card_mismatch",
                    "reason": reason,
                }

    amount_toman = parsed.amount_toman
    invoice = await repo.claim_and_mark_paid(
        amount_toman,
        sms_log_id=log_entry.id,
        expired_grace_minutes=CARD_AUTO_LATE_SMS_GRACE_MINUTES,
    )

    if not invoice:
        logger.warning(
            "Unmatched bank deposit SMS: %s Toman (%s) from %s",
            amount_toman, parsed.bank_name, sender
        )
        # 1. Notify SMS logs topic
        await notify_admin_sms_webhook_log(
            bot=bot, settings=settings, store=store, sender=sender,
            raw_message=raw_message, action="unmatched_deposit", parsed=parsed
        )

        # 2. Notify topups topic if distinct from SMS logs topic or if SMS logs topic not set
        sms_topic = (
            getattr(store, "topic_sms_logs", None)
            or getattr(settings, "ADMIN_TOPIC_SMS_LOGS", None)
            or getattr(store, "topic_sms_manual", None)
            or getattr(settings, "ADMIN_TOPIC_SMS_MANUAL", None)
        )
        topups_topic = getattr(store, "topic_topups", None) or getattr(settings, "ADMIN_TOPIC_TOPUPS", None)
        if bot and settings and getattr(settings, "ADMIN_CHAT_ID", None) and (not sms_topic or sms_topic != topups_topic):
            try:
                thread_kwargs = admin_thread_kwargs(store, settings, kind="topups")
                admin_text = (
                    "⚠️ <b>پیامک واریزی بدون فاکتور منطبق!</b>\n"
                    "──────────────────\n"
                    f"💰 مبلغ واریز: <b>{amount_toman:,} تومان</b> ({parsed.amount_rial:,} ریال)\n"
                    f"🏦 بانک: <b>{escape(parsed.bank_name or 'نامشخص')}</b>\n"
                    f"📱 فرستنده: \u200e<code>\u2066{escape(sender.strip())}\u2069</code>\u200e\n\n"
                    f"📝 متن پیامک:\n<code>{escape(raw_message[:300])}</code>\n\n"
                    "ℹ️ علت: کاربر فاکتوری با این مبلغ ثبت نکرده یا مهلت فاکتور به پایان رسیده بود."
                )
                await _send_admin_message_with_retry(
                    bot,
                    settings.ADMIN_CHAT_ID,
                    admin_text,
                    parse_mode="HTML",
                    **thread_kwargs,
                )
            except Exception as exc:
                logger.error("Failed to notify admin of unmatched SMS: %s", exc)

        await mark_idemp_done()
        return {
            "ok": True,
            "action": "unmatched_deposit",
            "amount_toman": amount_toman,
            "bank": parsed.bank_name,
        }

    # Invoice matched! Update log
    log_entry.matched_invoice_id = invoice.id
    log_entry.processed = True

    # Credit user wallet atomically (including any active Happy Hour bonus)
    from bot.services.promotions import credit_topup_with_happy_hour

    credited_amount = invoice.exact_amount
    new_bal, _bonus_amt = await credit_topup_with_happy_hour(
        session,
        wallet_repo,
        invoice.telegram_id,
        int(credited_amount or 0),
        tz_name=getattr(settings, "TIMEZONE", "Asia/Tehran"),
        reason="topup_card_auto",
        reference=f"card_auto:{invoice.id}",
    )
    await mark_idemp_done()
    logger.info(
        "Card-auto deposit credited successfully: invoice_uuid=%s sms_log_id=%s telegram_id=%s amount=%s new_balance=%s bank=%s",
        invoice.invoice_uuid, log_entry.id, invoice.telegram_id, credited_amount, new_bal, parsed.bank_name,
    )

    # Invalidate user TMA cache
    if cache and hasattr(cache, "delete"):
        try:
            if hasattr(cache, "invalidate_user"):
                await cache.invalidate_user(invoice.telegram_id)
            else:
                await cache.delete(f"tma:user:{invoice.telegram_id}")
                await cache.delete(f"tma:user:{invoice.telegram_id}:profile")
                await cache.delete(f"tma:user:{invoice.telegram_id}:topup_info")
        except Exception as exc:
            logger.debug("Failed invalidating user cache for %s: %s", invoice.telegram_id, exc)

    # Fetch user's Telegram username for admin reporting
    user_username: str | None = None
    try:
        user_obj = await UserRepository(session).get_by_telegram_id(invoice.telegram_id)
        if user_obj:
            user_username = getattr(user_obj, "username", None)
    except Exception:
        user_username = None

    # 1. Notify user in Telegram
    if bot:
        try:
            user_msg = (
                "⚡️ <b>شارژ خودکار کارت‌به‌کارت با موفقیت تأیید شد!</b>\n"
                "──────────────────\n"
                f"💰 مبلغ شارژ: <b>{credited_amount:,} تومان</b> ({invoice.exact_rial:,} ریال)\n"
                f"💳 موجودی جدید کیف پول: <b>{new_bal:,} تومان</b>\n"
                f"🆔 شناسه فاکتور: <code>{invoice.invoice_uuid}</code>\n\n"
                "🎉 حساب شما به‌صورت آنی شارژ شد و می‌توانید از خدمات استفاده نمایید."
            )
            from bot.services.menu import build_tma_open_markup

            tma_kb = build_tma_open_markup("fa", path="/app?tab=wallet")
            await bot.send_message(
                chat_id=invoice.telegram_id,
                text=user_msg,
                parse_mode="HTML",
                **({"reply_markup": tma_kb} if tma_kb is not None else {}),
            )
        except Exception as exc:
            logger.warning("Failed to send user confirmation msg for invoice %s: %s", invoice.invoice_uuid, exc)

    # Remove initial pending Topups tracker message so topic stays clean with the final confirmation
    await delete_admin_card_auto_message(session, bot, invoice.invoice_uuid)

    # 2. Notify SMS logs topic
    await notify_admin_sms_webhook_log(
        bot=bot, settings=settings, store=store, sender=sender,
        raw_message=raw_message, action="credited", parsed=parsed,
        invoice=invoice, new_balance=new_bal, username=user_username,
    )

    # 3. Notify admin topups topic if distinct from SMS logs topic or if SMS logs topic not set
    sms_topic = (
        getattr(store, "topic_sms_logs", None)
        or getattr(settings, "ADMIN_TOPIC_SMS_LOGS", None)
        or getattr(store, "topic_sms_manual", None)
        or getattr(settings, "ADMIN_TOPIC_SMS_MANUAL", None)
    )
    topups_topic = getattr(store, "topic_topups", None) or getattr(settings, "ADMIN_TOPIC_TOPUPS", None)
    if bot and settings and getattr(settings, "ADMIN_CHAT_ID", None) and (not sms_topic or sms_topic != topups_topic):
        try:
            thread_kwargs = admin_thread_kwargs(store, settings, kind="topups")
            clean_uname = (user_username or "").strip().lstrip("@")
            uname_line = f"🏷 یوزرنیم کاربر: {ltr_frag(f'@{escape(clean_uname)}')}\n" if clean_uname else "🏷 یوزرنیم کاربر: ندارد\n"
            admin_msg = (
                "✅ <b>واریز خودکار کارت‌به‌کارت تأیید شد</b>\n"
                "──────────────────\n"
                f"🆔 شناسه فاکتور: {ltr_frag(f'<code>#{invoice.invoice_uuid}</code>')}\n"
                f"👤 شناسه کاربر: <code>{invoice.telegram_id}</code>\n"
                f"{uname_line}"
                f"💰 مبلغ واریزی: <b>{credited_amount:,} تومان</b>\n"
                f"🏦 بانک: <b>{escape(parsed.bank_name or 'بانک')}</b>\n"
                f"📱 فرستنده: \u200e<code>\u2066{escape(sender.strip())}\u2069</code>\u200e\n"
                f"💳 موجودی جدید کاربر: <b>{new_bal:,} تومان</b>"
            )
            await _send_admin_message_with_retry(
                bot,
                settings.ADMIN_CHAT_ID,
                admin_msg,
                parse_mode="HTML",
                **thread_kwargs,
            )
        except Exception as exc:
            logger.warning("Failed to send admin notification for invoice %s: %s", invoice.invoice_uuid, exc)

    return {
        "ok": True,
        "action": "credited",
        "invoice_uuid": invoice.invoice_uuid,
        "amount_toman": credited_amount,
        "telegram_id": invoice.telegram_id,
        "user_id": invoice.telegram_id,
        "bank": parsed.bank_name,
    }
