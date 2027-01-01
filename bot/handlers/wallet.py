"""Wallet section: balance, methods picker, and transactions history."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from html import escape
from typing import Any

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, fmt, parse_int
from bot.config import get_settings
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.handlers.wallet_card import (
    MAX_PENDING_TOPUPS,
    MAX_RECEIPT_BYTES,
    MAX_TOPUP,
    topup_decide,
    topup_receipt,
)
from bot.handlers.wallet_card import (
    router as card_router,
)
from bot.handlers.wallet_crypto import (
    _render_chain_invoice,
    _render_ton_invoice,
    ton_invoice_cancel,
    ton_invoice_check,
)
from bot.handlers.wallet_crypto import (
    router as crypto_router,
)
from bot.locales.texts import t
from bot.services.app_settings import get_store_settings, is_maintenance
from bot.services.crypto.chains import (
    CHAIN_GATEWAY_SPECS,
    CHAIN_ORDER,
    allocate_chain_invoice_amount,
)
from bot.services.formatting import format_datetime
from bot.services.menu import delete_message_silently, render_menu
from bot.services.render import render_wallet
from bot.services.wallet_history import fetch_user_transactions
from bot.states.wallet import TopupStates
from bot.web.cache import FastCache

logger = logging.getLogger(__name__)

router = Router(name="wallet")
router.include_router(crypto_router)
router.include_router(card_router)

_parse_amount = parse_int
_fmt = fmt
_render_wallet = render_wallet


def _format_service_title_with_badge(name: str) -> str:
    clean = escape(name.strip())
    # Strip existing medal/trophy emojis to prevent duplicates
    for m in ("🥇", "🥈", "🥉", "💎", "👑"):
        clean = clean.replace(m, "").strip()
    lower = clean.lower()
    medal = ""
    if "طلا" in clean or "gold" in lower:
        medal = "🥇"
    elif "نقره" in clean or "silver" in lower:
        medal = "🥈"
    elif "برنز" in clean or "bronze" in lower:
        medal = "🥉"
    elif "الماس" in clean or "diamond" in lower:
        medal = "💎"
    elif "ویژه" in clean or "vip" in lower:
        medal = "👑"

    if medal:
        return f"\u200e{medal} {clean}\u200e"
    return clean


@router.callback_query(F.data == "wallet:history")
async def topup_history(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
):
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    currency = t(lang, "svc_currency")
    tz_name = getattr(get_settings(), "TIMEZONE", "Asia/Tehran")

    transactions = await fetch_user_transactions(
        session,
        user.telegram_id,
        tz_name,
        include_failed_orders=False,
        limit=15,
        lang=lang,
    )
    transactions = transactions[:15]

    lines = [
        "📜 <b>تاریخچه تراکنش‌های کیف پول</b>" if lang == "fa" else t(lang, "topups_history_title"),
        SEPARATOR,
    ]
    if not transactions:
        lines.append(t(lang, "topups_history_empty"))
    else:
        for tx in transactions:
            ts = tx.get("timestamp") or 0
            when = (
                format_datetime(datetime.fromtimestamp(ts, tz=timezone.utc), lang)
                if ts
                else (tx.get("date_jalali") or "—")
            )
            amt_str = _fmt(tx["amount"]) if tx.get("amount") else "—"
            tx_type = tx.get("type")
            entry_text: str | None = None

            if tx_type == "topup":
                raw_st = tx.get("raw_status", "pending")
                method_name = tx.get("method_label") or "💳 کارت به کارت"
                if raw_st == "approved":
                    badge, sign, icon = "✅ تایید شده", "+", "🟢"
                elif raw_st == "pending":
                    badge, sign, icon = "⏳ در انتظار بررسی", "", "🟡"
                else:
                    badge, sign, icon = "❌ رد شده", "", "🔴"

                entry_text = (
                    f"{icon} <b>{badge}</b> ({method_name})\n"
                    f"   💰 مبلغ: <b>\u200e{sign}{amt_str}\u200e {currency}</b>\n"
                    f"   🕒 زمان: <code>{when}</code>\n"
                    f"   🔖 شناسه: <code>\u200e#{tx['id']}\u200e</code>"
                )
            elif tx_type == "card_auto":
                entry_text = (
                    f"🟢 <b>✅ تایید خودکار</b> (⚡️ کارت‌به‌کارت آنی)\n"
                    f"   💰 مبلغ: <b>\u200e+{amt_str}\u200e {currency}</b>\n"
                    f"   🕒 زمان: <code>{when}</code>\n"
                    f"   🔖 شناسه: <code>\u200e#{tx['id']}\u200e</code>"
                )
            elif tx_type == "crypto":
                curr = tx.get("currency", "TON")
                entry_text = (
                    f"🟢 <b>✅ تایید شده</b> (💎 رمزارز {curr})\n"
                    f"   💰 مبلغ: <b>\u200e+{amt_str}\u200e {currency}</b>\n"
                    f"   🕒 زمان: <code>{when}</code>\n"
                    f"   🔖 شناسه: <code>\u200e#{tx['id']}\u200e</code>"
                )
            elif tx_type == "admin_adjust":
                icon = "🟢" if tx.get("is_positive") else "🔴"
                sign = "+" if tx.get("is_positive") else "-"
                amt_disp = f"\u200e{sign}{amt_str}\u200e {currency}" if tx.get("amount") else "—"
                entry_text = (
                    f"{icon} <b>{escape(tx.get('title') or 'تغییر دستی موجودی')}</b>\n"
                    f"   💰 مبلغ: <b>{amt_disp}</b>\n"
                    f"   🕒 زمان: <code>{when}</code>\n"
                    f"   🔖 شناسه: <code>\u200e#{tx['id']}\u200e</code>"
                )
            elif tx_type == "order":
                raw_name = tx.get("service_name") or t(lang, "services_title")
                svc_title = _format_service_title_with_badge(raw_name)
                if tx.get("raw_status") == "refunded":
                    entry_text = (
                        f"🔵 <b>↩️ بازگشت وجه {svc_title}</b>\n"
                        f"   💰 مبلغ: <b>\u200e+{amt_str}\u200e {currency}</b>\n"
                        f"   🕒 زمان: <code>{when}</code>\n"
                        f"   🔖 سفارش: <code>\u200e#{tx['id']}\u200e</code>"
                    )
                else:
                    entry_text = (
                        f"🟣 <b>🛒 خرید سرویس {svc_title}</b>\n"
                        f"   💰 مبلغ: <b>\u200e-{amt_str}\u200e {currency}</b>\n"
                        f"   🕒 زمان: <code>{when}</code>\n"
                        f"   🔖 سفارش: <code>\u200e#{tx['id']}\u200e</code>"
                    )
            elif tx_type == "p2p_transfer":
                is_pos = bool(tx.get("is_positive"))
                icon = "🟢" if is_pos else "🔵"
                sign = "+" if is_pos else "-"
                title = escape(str(tx.get("title") or ("انتقال کیف پول" if lang == "fa" else "Wallet Transfer")))
                entry_text = (
                    f"{icon} <b>{title}</b>\n"
                    f"   💰 مبلغ: <b>\u200e{sign}{amt_str}\u200e {currency}</b>\n"
                    f"   🕒 زمان: <code>{when}</code>\n"
                    f"   🔖 شناسه: <code>\u200e#{tx['id']}\u200e</code>"
                )
            elif tx_type == "red_packet_send":
                is_refunded = tx.get("raw_status") == "refunded"
                icon = "🔵" if is_refunded else "🧧"
                title = escape(str(tx.get("title") or ("پاکت شانس گروهی" if lang == "fa" else "Group Red Packet")))
                st_label = escape(str(tx.get("status") or ""))
                st_suffix = f" ({st_label})" if st_label else ""
                entry_text = (
                    f"{icon} <b>{title}</b>{st_suffix}\n"
                    f"   💰 مبلغ: <b>\u200e-{amt_str}\u200e {currency}</b>\n"
                    f"   🕒 زمان: <code>{when}</code>\n"
                    f"   🔖 شناسه: <code>\u200e#{tx['id']}\u200e</code>"
                )
            elif tx_type == "red_packet_claim":
                title = escape(str(tx.get("title") or ("دریافت پاکت شانس گروهی" if lang == "fa" else "Claimed Red Packet")))
                entry_text = (
                    f"🟢 <b>🎁 {title}</b>\n"
                    f"   💰 مبلغ: <b>\u200e+{amt_str}\u200e {currency}</b>\n"
                    f"   🕒 زمان: <code>{when}</code>\n"
                    f"   🔖 شناسه: <code>\u200e#{tx['id']}\u200e</code>"
                )

            if entry_text:
                lines.append(entry_text)
                lines.append("──────────────────")

    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_back"), callback_data="menu:wallet")
    kb.adjust(1)
    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "menu:wallet")
async def wallet_entry(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
):
    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await _render_wallet(bot, user, user_repo, WalletRepository(session), user.language)
    await call.answer()


def _is_stars_available(store: Any) -> bool:
    from bot.services.crypto.nobitex import resolve_stars_rate

    return bool(
        getattr(store, "stars_enabled", False)
        and resolve_stars_rate(getattr(store, "stars_rate_toman", 0), getattr(store, "usdt_rate_toman", 0)) > 0
    )


def _build_topup_methods_kb(
    store: Any,
    lang: str,
    *,
    cb_prefix: str = "wallet:method:",
    include_voucher: bool = True,
) -> InlineKeyboardBuilder | None:
    """Build inline payment-method keyboard cleanly for standard or shortage topups."""
    has_card = bool(
        store.card_enabled
        and store.card_number
        and store.card_number.strip()
        and (getattr(store, "card_auto_enabled", False) or getattr(store, "card_manual_receipt_enabled", True))
    )
    has_stars = _is_stars_available(store)
    has_ton = bool(store.crypto_enabled and store.ton_wallet_address and store.ton_wallet_address.strip() and store.ton_rate_toman > 0)
    enabled_chains = [
        CHAIN_GATEWAY_SPECS[code]
        for code in CHAIN_ORDER
        if getattr(store, CHAIN_GATEWAY_SPECS[code].enabled_field, False)
        and str(getattr(store, CHAIN_GATEWAY_SPECS[code].wallet_field, "") or "").strip()
    ]
    if not has_card and not has_stars and not has_ton and not enabled_chains:
        return None

    kb = InlineKeyboardBuilder()
    if has_card:
        kb.button(text="💳 کارت به کارت", callback_data=f"{cb_prefix}card")
    if has_stars:
        kb.button(text="⭐️ تلگرام استارز (Stars)", callback_data=f"{cb_prefix}stars")
    if has_ton:
        kb.button(text="💎 شبکه تون (TON)", callback_data=f"{cb_prefix}ton")
    for spec in enabled_chains:
        kb.button(
            text=f"{spec.emoji} {spec.name_fa} ({spec.code})",
            callback_data=f"{cb_prefix}{spec.slug}",
        )
    if include_voucher:
        kb.button(text="🎟 کارت شارژ / گیفت‌کارت", callback_data="wallet:voucher")
    kb.button(text=t(lang, "btn_cancel"), callback_data="menu:wallet")
    kb.adjust(2)
    return kb


@router.callback_query(F.data == "wallet:topup")
async def topup_start(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext,
):
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    store = await get_store_settings(session)

    if await is_maintenance(session):
        await call.answer(t(lang, "maintenance_user"), show_alert=True)
        return

    kb = _build_topup_methods_kb(store, lang, cb_prefix="wallet:method:", include_voucher=True)
    if kb is None:
        await call.answer(t(lang, "topup_no_card"), show_alert=True)
        return

    gateway_warn = (
        "\n\n⚠️ <b>توجه مهم پیش از پرداخت:</b> همیشه پیش از واریز، همین بخش را بررسی کنید و از فعال بودن درگاه و اطلاعات مقصد فعلی مطمئن شوید تا در صورت غیرفعال بودن درگاه متضرر نشوید."
        if lang == "fa"
        else "\n\n⚠️ <b>Important Pre-Payment Notice:</b> Always verify active gateways and destination details here before sending funds to avoid paying to a disabled gateway."
    )
    await render_menu(bot, user, user_repo, t(lang, "topup_select_method") + gateway_warn, kb.as_markup())
    await call.answer()
    return


@router.callback_query(F.data.startswith("wallet:short:"))
async def topup_shortage_start(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
):
    """Jump straight from auto-renew shortfall notice into payment method selection with pre-filled amount."""
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    store = await get_store_settings(session)
    if await is_maintenance(session):
        await call.answer(t(lang, "maintenance_user"), show_alert=True)
        return

    try:
        shortage = int(call.data.rsplit(":", 1)[1])
    except (ValueError, IndexError):
        shortage = store.topup_min_amount
    eff_amount = max(shortage, int(store.topup_min_amount or 0))
    max_amt = getattr(store, "topup_max_amount", 0) or MAX_TOPUP
    if eff_amount > max_amt:
        eff_amount = max_amt

    kb = _build_topup_methods_kb(store, lang, cb_prefix=f"wallet:short_m:{eff_amount}:", include_voucher=False)
    if kb is None:
        await call.answer(t(lang, "topup_no_card"), show_alert=True)
        return

    text = (
        f"💳 <b>شارژ فوری کسری تمدید خودکار</b>\n{SEPARATOR}\n"
        f"💰 مبلغ انتخاب‌شده: <b>{_fmt(eff_amount)} {t(lang, 'svc_currency')}</b>\n\n"
        f"روش پرداخت را انتخاب کنید تا فاکتور بلافاصله صادر شود:"
        if lang == "fa"
        else f"💳 <b>Quick Auto-Renew Shortfall Top-Up</b>\n{SEPARATOR}\n"
        f"💰 Selected amount: <b>{_fmt(eff_amount)} {t(lang, 'svc_currency')}</b>\n\n"
        f"Choose a payment method to create your invoice immediately:"
    )
    await render_menu(bot, user, user_repo, text, kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("wallet:short_m:"))
async def topup_shortage_method_execute(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext, cache: FastCache | None = None,
):
    parts = call.data.split(":", 3)
    if len(parts) < 4 or not parts[2].isdigit():
        await call.answer()
        return
    amount = int(parts[2])
    method = parts[3]
    await _dispatch_topup_method_amount(call, bot, user_repo, session, state, method, amount, cache=cache)


@router.callback_query(F.data == "wallet:voucher")
async def voucher_prompt(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    state: FSMContext,
):
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(TopupStates.waiting_voucher)
    kb = InlineKeyboardBuilder()
    kb.button(text=t(user.language, "btn_cancel"), callback_data="menu:wallet")
    kb.adjust(1)
    msg = (
        "🎟 <b>فعال‌سازی کارت شارژ / گیفت‌کارت</b>\n\n"
        "لطفاً کد شارژ دریافتی را ارسال نمایید:"
    )
    await render_menu(bot, user, user_repo, msg, kb.as_markup())
    await call.answer()


@router.message(TopupStates.waiting_voucher)
async def voucher_redeem_message(
    message: Message, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
    remnawave: Any = None, cache: Any = None,
):
    await delete_message_silently(bot, message.chat.id, message.message_id)
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    code = (message.text or "").strip()
    if not code:
        return

    from bot.services.gift_service import redeem_code_to_wallet
    res = await redeem_code_to_wallet(
        session=session,
        code=code,
        telegram_id=user.telegram_id,
        username=user.username,
        remnawave=remnawave,
        bot=bot,
        session_factory=getattr(bot, "session_factory", None),
        cache=cache,
    )
    if not res.get("ok"):
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_cancel"), callback_data="menu:wallet")
        kb.adjust(1)
        err_text = f"⚠️ <b>خطا در فعال‌سازی:</b>\n{escape(str(res.get('message', 'کد نامعتبر است.')))}\n\nلطفاً مجدداً کد صحیح را ارسال فرمایید:"
        await render_menu(bot, user, user_repo, err_text, kb.as_markup())
        return

    await state.clear()
    if cache and hasattr(cache, "invalidate_user"):
        await cache.invalidate_user(user.telegram_id)
    wallet_repo = WalletRepository(session)
    await _render_wallet(bot, user, user_repo, wallet_repo, lang)


@router.callback_query(F.data.startswith("wallet:method:"))
async def topup_method_pick(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext,
):
    method = call.data.split(":", 2)[2]
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await _render_topup_amount_prompt(bot, user, user_repo, session, state, method)
    await call.answer()


async def _render_topup_amount_prompt(
    bot: Bot, user, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext, method: str,
) -> None:
    lang = user.language or "fa"
    store = await get_store_settings(session)

    if method == "card" and store.card_require_phone_verification and not getattr(user, "phone_number", None):
        kb = InlineKeyboardBuilder()
        kb.button(text="📱 احراز هویت و ارسال شماره تماس", callback_data="user:verify_phone_prompt")
        kb.button(text=t(lang, "btn_back"), callback_data="menu:wallet")
        kb.adjust(1)
        notice_text = (
            "🔒 <b>احراز هویت شماره همراه الزامی است</b>\n\n"
            "جهت استفاده از درگاه پرداخت کارت‌به‌کارت و جلوگیری از سوءاستفاده‌های بانکی (فیشینگ)، تأیید شماره تماس در ربات الزامی است.\n\n"
            "لطفاً بر روی دکمه زیر کلیک کرده و شماره همراه خود را ارسال فرمایید."
            if lang == "fa"
            else
            "🔒 <b>Phone Verification Required</b>\n\n"
            "To use Card-to-Card payment, you must verify your phone number first.\n"
            "Please tap the button below to share your contact."
        )
        await render_menu(bot, user, user_repo, notice_text, kb.as_markup())
        return

    if method == "card" and not getattr(store, "card_auto_enabled", False):
        if not getattr(store, "card_manual_receipt_enabled", True):
            kb_disabled = InlineKeyboardBuilder()
            kb_disabled.button(text=t(lang, "btn_back"), callback_data="menu:wallet")
            kb_disabled.adjust(1)
            await render_menu(
                bot, user, user_repo,
                "❌ ارسال دستی تصویر فیش واریزی در حال حاضر غیرفعال است."
                if lang == "fa"
                else "❌ Manual receipt upload is temporarily disabled.",
                kb_disabled.as_markup(),
            )
            return

        from bot.db.repositories.card_auto_repo import (
            CardAutoRepository,
            format_manual_card_block_message,
        )
        block_info = await CardAutoRepository(session).get_manual_card_block_info(user.telegram_id)
        if block_info:
            kb_block = InlineKeyboardBuilder()
            kb_block.button(text=t(lang, "btn_back"), callback_data="menu:wallet")
            kb_block.adjust(1)
            await render_menu(
                bot, user, user_repo,
                format_manual_card_block_message(block_info["remaining_seconds"], lang),
                kb_block.as_markup(),
            )
            return

    await state.set_state(TopupStates.waiting_amount)
    await state.update_data(topup_method=method)

    min_amt = store.topup_min_amount
    presets = [min_amt, min_amt * 2, min_amt * 3, min_amt * 5]

    kb = InlineKeyboardBuilder()
    if lang == "fa":
        row1 = (presets[1], presets[0])
        row2 = (presets[3], presets[2])
    else:
        row1 = (presets[0], presets[1])
        row2 = (presets[2], presets[3])

    for amt in row1:
        price_raw = f"{_fmt(amt)} {t(lang, 'svc_currency')}"
        label = f"💰 \u2067{price_raw}\u2069" if lang == "fa" else f"💰 {price_raw}"
        kb.button(text=label, callback_data=f"wallet:amt:{amt}")
    for amt in row2:
        price_raw = f"{_fmt(amt)} {t(lang, 'svc_currency')}"
        label = f"💰 \u2067{price_raw}\u2069" if lang == "fa" else f"💰 {price_raw}"
        kb.button(text=label, callback_data=f"wallet:amt:{amt}")
    kb.button(text=t(lang, "btn_cancel"), callback_data="menu:wallet")
    kb.adjust(2, 2, 1)

    hint_crypto = ""
    if method == "ton" and store.ton_rate_toman > 0:
        hint_crypto = (
            f"\n\n💎 <b>نرخ محاسبه:</b> هر تون = <b>{store.ton_rate_toman:,}</b> تومان"
            if lang == "fa"
            else f"\n\n💎 <b>Conversion rate:</b> 1 TON = <b>{store.ton_rate_toman:,}</b> Toman"
        )
    elif method == "stars":
        from bot.services.crypto.nobitex import resolve_stars_rate
        s_rate = resolve_stars_rate(getattr(store, "stars_rate_toman", 0), getattr(store, "usdt_rate_toman", 0))
        if s_rate > 0:
            hint_crypto = f"\n\n⭐️ <b>نرخ محاسبه:</b> هر استارز = <b>{s_rate:,}</b> تومان"
        else:
            hint_crypto = "\n\n⭐️ <b>تلگرام استارز:</b> نرخ تبدیل در حال حاضر تنظیم نشده است."
    elif method.upper() in CHAIN_GATEWAY_SPECS:
        spec = CHAIN_GATEWAY_SPECS[method.upper()]
        hint_crypto = f"\n\n{spec.emoji} <b>{spec.network_fa}:</b> محاسبه نرخ لحظه‌ای معادل ریال / تتر"

    prompt_text = t(lang, "topup_amount_prompt", min=_fmt(store.topup_min_amount)) + hint_crypto
    await render_menu(bot, user, user_repo, prompt_text, kb.as_markup())


async def _create_and_render_stars_invoice(
    bot: Bot,
    user: Any,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
    store: Any,
    amount: int,
) -> None:
    lang = user.language or "fa"
    from bot.services.crypto.nobitex import resolve_stars_rate
    stars_rate = resolve_stars_rate(getattr(store, "stars_rate_toman", 0), getattr(store, "usdt_rate_toman", 0))
    if stars_rate <= 0:
        await bot.send_message(user.telegram_id, "⚠️ نرخ تبدیل تلگرام استارز هنوز توسط مدیریت تنظیم نشده است.")
        return
    stars_count = max(1, math.ceil(amount / stars_rate))
    import secrets
    import time
    exp_ts = int(time.time()) + 3600
    nonce = secrets.token_hex(8)
    payload = f"stars_topup:{user.telegram_id}:{amount}:{stars_count}:{exp_ts}:{nonce}"

    link = None
    try:
        from aiogram.types import LabeledPrice
        link = await bot.create_invoice_link(
            title=f"شارژ کیف پول ({amount:,} تومان)",
            description=f"افزایش موجودی کیف پول به مبلغ {amount:,} تومان از طریق تلگرام استارز",
            payload=payload,
            provider_token="",
            currency="XTR",
            prices=[LabeledPrice(label="شارژ کیف پول", amount=stars_count)],
        )
    except Exception as exc:
        logger.error("Failed creating Stars invoice link: %s", exc)

    await state.clear()
    kb = InlineKeyboardBuilder()
    if link:
        kb.button(text=f"⭐️ پرداخت \u2067{stars_count} استارز\u2069", url=link)
        text = (
            f"⭐️ <b>فاکتور پرداخت با تلگرام استارز (Stars)</b>\n"
            f"{SEPARATOR}\n"
            f"💰 مبلغ شارژ : <b>{amount:,} تومان</b>\n"
            f"⭐️ تعداد استارز : <b>{stars_count} XTR</b>\n"
            f"💎 نرخ محاسبه : <b>{stars_rate:,} تومان</b> به‌ازای هر استارز\n\n"
            f"⚡️ پس از کلیک روی دکمه پرداخت زیر و تکمیل فرآیند، کیف پول شما به‌طور آنی شارژ خواهد شد."
        )
    else:
        text = (
            "❌ <b>خطا در ساخت لینک پرداخت تلگرام استارز</b>\n"
            f"{SEPARATOR}\n"
            "در حال حاضر امکان ایجاد فاکتور استارز وجود ندارد. لطفاً لحظاتی بعد دوباره تلاش کنید یا از درگاه دیگری استفاده نمایید."
        )
    kb.button(text=t(lang, "btn_cancel"), callback_data="menu:wallet")
    kb.adjust(1)

    await render_menu(bot, user, user_repo, text, kb.as_markup())


async def _create_and_render_chain_invoice(
    bot: Bot,
    user: Any,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
    store: Any,
    amount: int,
    currency: str,
) -> None:
    from bot.db.repositories.crypto_repo import CryptoRepository

    spec = CHAIN_GATEWAY_SPECS[currency]
    crypto_repo = CryptoRepository(session)
    rate_val = int(getattr(store, spec.rate_field, 0) or 0)
    if rate_val <= 0:
        if currency == "TRX":
            from bot.services.crypto.trx import fetch_trx_rate as _fetch_rate
        elif currency == "POL":
            from bot.services.crypto.pol import fetch_pol_rate as _fetch_rate
        elif currency == "BNB":
            from bot.services.crypto.bnb import fetch_bnb_rate as _fetch_rate
        elif currency == "DOGE":
            from bot.services.crypto.doge import fetch_doge_rate as _fetch_rate
        elif currency == "SOL":
            from bot.services.crypto.sol import fetch_sol_rate as _fetch_rate
        elif currency == "XRP":
            from bot.services.crypto.xrp import fetch_xrp_rate as _fetch_rate
        else:
            from bot.services.crypto.xlm import fetch_xlm_rate as _fetch_rate
        rate_val = await _fetch_rate(0)
    if rate_val <= 0:
        await bot.send_message(
            user.telegram_id,
            f"⚠️ نرخ {spec.name_fa} در حال حاضر در دسترس نیست. لطفاً دقایقی دیگر تلاش کنید یا از روش‌های دیگر پرداخت استفاده نمایید.",
        )
        return

    units, amt_str = await allocate_chain_invoice_amount(crypto_repo, spec, amount, rate_val)
    wallet_addr = str(getattr(store, spec.wallet_field, "") or "").strip()
    invoice = await crypto_repo.create_invoice(
        telegram_id=user.telegram_id,
        amount_toman=amount,
        amount_ton=amt_str,
        nanotons=units,
        pay_address=wallet_addr,
        expires_minutes=60,
        currency=spec.code,
    )
    await session.commit()
    await state.clear()
    await _render_chain_invoice(bot, user, user_repo, session, invoice)


async def _create_and_render_ton_invoice(
    bot: Bot,
    user: Any,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
    store: Any,
    amount: int,
) -> None:
    from bot.db.repositories.crypto_repo import CryptoRepository

    crypto_repo = CryptoRepository(session)
    existing = await crypto_repo.get_pending_by_user(user.telegram_id)
    if existing:
        await state.clear()
        if getattr(existing, "currency", "TON") == "TON":
            await _render_ton_invoice(bot, user, user_repo, session, existing)
        else:
            await _render_chain_invoice(bot, user, user_repo, session, existing)
        return
    ton_addr = (store.ton_wallet_address or "").strip()
    ton_amount = max(0.01, math.ceil((amount / store.ton_rate_toman) * 10_000) / 10_000)
    nanotons = int(round(ton_amount * 1_000_000_000))
    invoice = await crypto_repo.create_invoice(
        telegram_id=user.telegram_id,
        amount_toman=amount,
        amount_ton=f"{ton_amount:.4f}",
        nanotons=nanotons,
        pay_address=ton_addr,
        expires_minutes=60,
    )
    await session.commit()
    await state.clear()
    await _render_ton_invoice(bot, user, user_repo, session, invoice)


async def _create_and_render_card_auto_invoice(
    bot: Bot,
    user: Any,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
    store: Any,
    amount: int,
    cache: FastCache | None = None,
) -> None:
    from bot.services.payment.card_auto_service import (
        generate_card_auto_invoice,
        notify_admin_card_auto_created,
    )
    lang = user.language or "fa"
    invoice = await generate_card_auto_invoice(
        session=session,
        telegram_id=user.telegram_id,
        base_amount=amount,
        store=store,
        ttl_minutes=60,
    )
    await session.commit()
    try:
        from bot.config import get_settings as _get_cfg

        await notify_admin_card_auto_created(
            session=session,
            bot=bot,
            settings=_get_cfg(),
            store=store,
            invoice=invoice,
            user_name=getattr(user, "full_name", None),
            username=getattr(user, "username", None),
        )
        await session.commit()
    except Exception as exc:
        logger.debug("Card-auto bot admin notify skipped for %s: %s", invoice.invoice_uuid, exc)
    if cache and hasattr(cache, "invalidate_user"):
        await cache.invalidate_user(user.telegram_id)
    await state.clear()

    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 استعلام وضعیت پرداخت", callback_data=f"wallet:c2c_check:{invoice.invoice_uuid}")
    kb.button(text=t(lang, "btn_cancel"), callback_data=f"wallet:c2c_cancel:{invoice.invoice_uuid}")
    kb.adjust(1)

    c2c_text = (
        "⚡️ <b>فاکتور پرداخت هوشمند کارت‌به‌کارت (تأیید آنی)</b>\n"
        "──────────────────\n"
        f"💰 مبلغ به تومان: <code>{invoice.exact_amount:,}</code> تومان\n"
        f"💰 مبلغ به ریال: <code>{invoice.exact_rial:,}</code> ریال\n\n"
        f"💳 شماره کارت مقصد:\n<code>{escape(store.card_number)}</code>\n"
        f"👤 بنام: <b>{escape(store.card_holder or 'مدیریت')}</b>\n"
        f"⏳ مهلت پرداخت: <b>1 ساعت</b>\n\n"
        "⚠️ <b>توجه مهم:</b> لطفاً هنگام واریز از همراه‌بانک، <u>دقیقاً همین رقم</u> را وارد نمایید و مبلغ را رند نکنید. بلافاصله پس از واریز، کیف پول شما به صورت اتوماتیک شارژ خواهد شد."
    )
    await render_menu(bot, user, user_repo, c2c_text, kb.as_markup())


async def _dispatch_topup_method_amount(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
    method: str,
    amount: int,
    cache: FastCache | None = None,
) -> None:
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language
    if await is_maintenance(session):
        await call.answer(t(lang, "maintenance_user"), show_alert=True)
        return
    store = await get_store_settings(session)

    max_amt = getattr(store, "topup_max_amount", 0) or MAX_TOPUP
    if amount < store.topup_min_amount or amount > max_amt:
        await call.answer(
            t(lang, "topup_amount_invalid", min=_fmt(store.topup_min_amount)),
            show_alert=True,
        )
        return

    if method == "card" and store.card_require_phone_verification and not getattr(user, "phone_number", None):
        kb_phone = InlineKeyboardBuilder()
        kb_phone.button(text="📱 احراز هویت و ارسال شماره تماس", callback_data="user:verify_phone_prompt")
        kb_phone.button(text=t(lang, "btn_back"), callback_data="menu:wallet")
        kb_phone.adjust(1)
        notice_text = (
            "🔒 <b>احراز هویت شماره همراه الزامی است</b>\n\n"
            "جهت استفاده از درگاه پرداخت کارت‌به‌کارت و جلوگیری از سوءاستفاده‌های بانکی (فیشینگ)، تأیید شماره تماس در ربات الزامی است.\n\n"
            "لطفاً بر روی دکمه زیر کلیک کرده و شماره همراه خود را ارسال فرمایید."
            if lang == "fa"
            else
            "🔒 <b>Phone Verification Required</b>\n\n"
            "To use Card-to-Card payment, you must verify your phone number first.\n"
            "Please tap the button below to share your contact."
        )
        await render_menu(bot, user, user_repo, notice_text, kb_phone.as_markup())
        await call.answer()
        return

    if method == "stars":
        if not _is_stars_available(store):
            await call.answer("❌ پرداخت استارز موقتاً غیرفعال است.", show_alert=True)
            return
        await _create_and_render_stars_invoice(bot, user, user_repo, session, state, store, amount)
        await call.answer()
        return

    if method == "ton":
        if not (store.crypto_enabled and store.ton_wallet_address and store.ton_rate_toman > 0):
            await call.answer("❌ پرداخت کریپتو موقتاً غیرفعال است.", show_alert=True)
            return

        await _create_and_render_ton_invoice(bot, user, user_repo, session, state, store, amount)
        await call.answer()
        return

    if method.upper() in CHAIN_GATEWAY_SPECS:
        spec = CHAIN_GATEWAY_SPECS[method.upper()]
        if not (getattr(store, spec.enabled_field, False) and str(getattr(store, spec.wallet_field, "") or "").strip()):
            await call.answer(f"❌ پرداخت با {spec.name_fa} ({spec.code}) موقتاً غیرفعال است.", show_alert=True)
            return

        await _create_and_render_chain_invoice(bot, user, user_repo, session, state, store, amount, spec.code)
        await call.answer()
        return

    if getattr(store, "card_auto_enabled", False):
        await _create_and_render_card_auto_invoice(
            bot, user, user_repo, session, state, store, amount, cache=cache
        )
        await call.answer()
        return

    if not (store.card_enabled and store.card_number and store.card_number.strip()):
        err_msg = "❌ پرداخت کارت به کارت موقتاً غیرفعال است." if lang == "fa" else "❌ Card payment is temporarily disabled."
        await call.answer(err_msg, show_alert=True)
        return

    if not getattr(store, "card_manual_receipt_enabled", True):
        err_msg = (
            "❌ ارسال دستی تصویر فیش واریزی در حال حاضر غیرفعال است."
            if lang == "fa"
            else "❌ Manual receipt upload is temporarily disabled."
        )
        await call.answer(err_msg, show_alert=True)
        return

    from bot.db.repositories.card_auto_repo import (
        CardAutoRepository,
        format_manual_card_block_message,
    )
    block_info = await CardAutoRepository(session).get_manual_card_block_info(user.telegram_id)
    if block_info:
        await call.answer(
            format_manual_card_block_message(block_info["remaining_seconds"], lang),
            show_alert=True,
        )
        return

    await state.update_data(amount=amount)
    await state.set_state(TopupStates.waiting_receipt)

    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_cancel"), callback_data="menu:wallet")
    kb.adjust(1)

    await render_menu(
        bot, user, user_repo,
        t(
            lang, "topup_card_info",
            amount=_fmt(amount),
            card=escape(store.card_number),
            holder=escape(store.card_holder or "—"),
        ),
        kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("wallet:amt:"))
async def topup_preset_amount(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext, cache: FastCache | None = None,
):
    try:
        amount = int(call.data.split(":", 2)[2])
    except (ValueError, IndexError):
        await call.answer()
        return

    data = await state.get_data()
    method = data.get("topup_method", "card")
    await _dispatch_topup_method_amount(call, bot, user_repo, session, state, method, amount, cache=cache)


@router.message(TopupStates.waiting_amount, F.text)
async def topup_amount(
    message: Message, bot: Bot, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext, cache: FastCache | None = None,
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    if await is_maintenance(session):
        await render_menu(bot, user, user_repo, t(lang, "maintenance_user"), None)
        return
    store = await get_store_settings(session)

    await delete_message_silently(bot, message.chat.id, message.message_id)

    amount = _parse_amount(message.text)
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_cancel"), callback_data="menu:wallet")

    max_amt = getattr(store, "topup_max_amount", 0) or MAX_TOPUP
    if amount is None or amount < store.topup_min_amount or amount > max_amt:
        await render_menu(
            bot, user, user_repo,
            t(lang, "topup_amount_invalid", min=_fmt(store.topup_min_amount)),
            kb.as_markup(),
        )
        return

    data = await state.get_data()
    method = data.get("topup_method", "card")

    if method == "card" and store.card_require_phone_verification and not getattr(user, "phone_number", None):
        kb_phone = InlineKeyboardBuilder()
        kb_phone.button(text="📱 احراز هویت و ارسال شماره تماس", callback_data="user:verify_phone_prompt")
        kb_phone.button(text=t(lang, "btn_back"), callback_data="menu:wallet")
        kb_phone.adjust(1)
        notice_text = (
            "🔒 <b>احراز هویت شماره همراه الزامی است</b>\n\n"
            "جهت استفاده از درگاه پرداخت کارت‌به‌کارت و جلوگیری از سوءاستفاده‌های بانکی (فیشینگ)، تأیید شماره تماس در ربات الزامی است.\n\n"
            "لطفاً بر روی دکمه زیر کلیک کرده و شماره همراه خود را ارسال فرمایید."
            if lang == "fa"
            else
            "🔒 <b>Phone Verification Required</b>\n\n"
            "To use Card-to-Card payment, you must verify your phone number first.\n"
            "Please tap the button below to share your contact."
        )
        await render_menu(bot, user, user_repo, notice_text, kb_phone.as_markup())
        return

    if method == "stars":
        if not _is_stars_available(store):
            await render_menu(bot, user, user_repo, "❌ پرداخت استارز موقتاً غیرفعال است.", kb.as_markup())
            return
        await _create_and_render_stars_invoice(bot, user, user_repo, session, state, store, amount)
        return

    if method == "ton":
        if not (store.crypto_enabled and store.ton_wallet_address and store.ton_rate_toman > 0):
            await render_menu(bot, user, user_repo, "❌ پرداخت کریپتو موقتاً غیرفعال است.", kb.as_markup())
            return

        await _create_and_render_ton_invoice(bot, user, user_repo, session, state, store, amount)
        return

    if method.upper() in CHAIN_GATEWAY_SPECS:
        spec = CHAIN_GATEWAY_SPECS[method.upper()]
        if not (getattr(store, spec.enabled_field, False) and str(getattr(store, spec.wallet_field, "") or "").strip()):
            await render_menu(bot, user, user_repo, f"❌ پرداخت با {spec.name_fa} ({spec.code}) موقتاً غیرفعال است.", kb.as_markup())
            return

        await _create_and_render_chain_invoice(bot, user, user_repo, session, state, store, amount, spec.code)
        return

    if getattr(store, "card_auto_enabled", False):
        await _create_and_render_card_auto_invoice(
            bot, user, user_repo, session, state, store, amount, cache=cache
        )
        return

    if not (store.card_enabled and store.card_number and store.card_number.strip()):
        err_msg = "❌ پرداخت کارت به کارت موقتاً غیرفعال است." if lang == "fa" else "❌ Card payment is temporarily disabled."
        await render_menu(bot, user, user_repo, err_msg, kb.as_markup())
        return

    if not getattr(store, "card_manual_receipt_enabled", True):
        err_msg = (
            "❌ ارسال دستی تصویر فیش واریزی در حال حاضر غیرفعال است."
            if lang == "fa"
            else "❌ Manual receipt upload is temporarily disabled."
        )
        await render_menu(bot, user, user_repo, err_msg, kb.as_markup())
        return

    from bot.db.repositories.card_auto_repo import (
        CardAutoRepository,
        format_manual_card_block_message,
    )
    block_info = await CardAutoRepository(session).get_manual_card_block_info(user.telegram_id)
    if block_info:
        await render_menu(
            bot, user, user_repo,
            format_manual_card_block_message(block_info["remaining_seconds"], lang),
            kb.as_markup(),
        )
        return

    await state.update_data(amount=amount)
    await state.set_state(TopupStates.waiting_receipt)

    await render_menu(
        bot, user, user_repo,
        t(
            lang, "topup_card_info",
            amount=_fmt(amount),
            card=escape(store.card_number),
            holder=escape(store.card_holder or "—"),
        ),
        kb.as_markup(),
    )


@router.callback_query(F.data == "user:verify_phone_prompt")
async def verify_phone_prompt_cb(call: CallbackQuery, bot: Bot):
    from bot.services.menu import send_verify_phone_prompt

    await send_verify_phone_prompt(bot, call.from_user.id)
    await call.answer()


__all__ = [
    "router",
    "MAX_TOPUP",
    "MAX_PENDING_TOPUPS",
    "MAX_RECEIPT_BYTES",
    "_parse_amount",
    "_fmt",
    "_render_wallet",
    "render_menu",
    "delete_message_silently",
    "topup_history",
    "wallet_entry",
    "topup_start",
    "topup_method_pick",
    "_render_topup_amount_prompt",
    "_render_ton_invoice",
    "topup_preset_amount",
    "topup_amount",
    "ton_invoice_check",
    "ton_invoice_cancel",
    "topup_receipt",
    "topup_decide",
]


@router.callback_query(F.data.startswith("wallet:c2c_check:"))
async def c2c_check_callback(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
):
    uuid_str = call.data.split(":", 2)[2]
    from bot.db.repositories.card_auto_repo import CardAutoRepository
    repo = CardAutoRepository(session)
    inv = await repo.get_invoice_by_uuid(uuid_str)
    if not inv or inv.telegram_id != call.from_user.id:
        await call.answer("فاکتور یافت نشد.", show_alert=True)
        return

    if inv.status == "paid":
        user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
        kb = InlineKeyboardBuilder()
        kb.button(text="🛍 مشاهده سرویس‌ها", callback_data="menu:services")
        kb.button(text="💳 کیف پول من", callback_data="menu:wallet")
        kb.adjust(2)
        await render_menu(
            bot, user, user_repo,
            f"✅ <b>پرداخت کارت‌به‌کارت شما با موفقیت تأیید شد!</b>\n\nمبلغ {inv.exact_amount:,} تومان به حساب شما منظور گردید.",
            kb.as_markup(),
        )
        await call.answer()
    elif inv.status == "expired":
        await call.answer("مهلت پرداخت این فاکتور به پایان رسیده است.", show_alert=True)
    else:
        await call.answer("هنوز پیامک واریز از بانک دریافت نشده است؛ لطفاً پس از واریز صبور باشید.", show_alert=True)


@router.callback_query(F.data.startswith("wallet:c2c_cancel:"))
async def c2c_cancel_callback(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext, cache: FastCache | None = None,
):
    uuid_str = call.data.split(":", 2)[2]
    from bot.db.repositories.card_auto_repo import CardAutoRepository
    repo = CardAutoRepository(session)
    cancelled = await repo.cancel_invoice(uuid_str, call.from_user.id)
    if cancelled:
        try:
            from bot.services.payment.card_auto_service import delete_admin_card_auto_message

            await delete_admin_card_auto_message(session, bot, uuid_str)
        except Exception as exc:
            logger.debug("Card-auto admin msg delete skipped for %s: %s", uuid_str, exc)
    await session.commit()
    if cache and hasattr(cache, "invalidate_user"):
        await cache.invalidate_user(call.from_user.id)
    await state.clear()
    await call.answer("فاکتور پرداخت لغو گردید." if cancelled else "فاکتور فعال یافت نشد یا قبلاً پردازش شده است.")
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await _render_wallet(bot, user, user_repo, WalletRepository(session), user.language)


@router.callback_query(F.data.startswith("wallet:manual_receipt:"))
async def c2c_manual_receipt_callback(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
    state: FSMContext,
):
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    uuid_str = call.data.split(":", 2)[2]
    store = await get_store_settings(session)
    if not getattr(store, "card_manual_receipt_enabled", True):
        await call.answer(
            "❌ ارسال دستی تصویر فیش واریزی در حال حاضر غیرفعال است."
            if lang == "fa"
            else "❌ Manual receipt upload is temporarily disabled.",
            show_alert=True,
        )
        return

    from bot.db.repositories.card_auto_repo import (
        CardAutoRepository,
        format_manual_card_block_message,
    )
    repo = CardAutoRepository(session)
    block_info = await repo.get_manual_card_block_info(user.telegram_id)
    if block_info:
        await call.answer(
            format_manual_card_block_message(block_info["remaining_seconds"], lang),
            show_alert=True,
        )
        return

    invoice = await repo.get_invoice_by_uuid(uuid_str)
    if not invoice or int(invoice.telegram_id) != int(user.telegram_id):
        await call.answer(
            "❌ فاکتور مورد نظر یافت نشد یا متعلق به شما نیست." if lang == "fa" else "❌ Invoice not found.",
            show_alert=True,
        )
        return
    if invoice.status == "paid":
        await call.answer("این فاکتور پیش‌تر به‌صورت خودکار توسط سیستم پیامک بانکی تأیید شده است.", show_alert=True)
        return

    amount = invoice.exact_amount if invoice else 0
    if not amount:
        data = await state.get_data()
        amount = data.get("amount", 0)

    store = await get_store_settings(session)
    await state.update_data(amount=amount, auto_invoice_uuid=uuid_str)
    await state.set_state(TopupStates.waiting_receipt)

    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_cancel"), callback_data="menu:wallet")
    kb.adjust(1)

    await render_menu(
        bot, user, user_repo,
        t(
            lang, "topup_card_info",
            amount=_fmt(amount),
            card=escape(store.card_number),
            holder=escape(store.card_holder or "—"),
        ),
        kb.as_markup(),
    )
    await call.answer("اکنون تصویر فیش واریزی خود را ارسال فرمایید.")
