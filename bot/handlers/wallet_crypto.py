"""Wallet Crypto (TON, TRX, POL) payment invoices and verification."""
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import get_store_settings
from bot.services.crypto.chains import CHAIN_GATEWAY_SPECS
from bot.services.crypto.ton import fetch_ton_transactions
from bot.services.menu import render_menu
from bot.services.render import render_wallet
from bot.states.wallet import TopupStates

logger = logging.getLogger(__name__)
router = Router(name="wallet_crypto")

_render_wallet = render_wallet


async def _render_ton_invoice(
    bot: Bot, user, user_repo: UserRepository, session: AsyncSession, invoice,
) -> None:
    from urllib.parse import quote
    lang = user.language or "fa"
    clean_addr = (invoice.pay_address or "").strip()
    deep_link = f"ton://transfer/{clean_addr}?amount={invoice.nanotons}&text={quote(str(invoice.comment or ''), safe='')}"

    kb = InlineKeyboardBuilder()
    tonkeeper_label = "🚀 پرداخت با Tonkeeper / ولت" if lang == "fa" else "🚀 Pay in Tonkeeper"
    check_label = "🔄 بررسی وضعیت پرداخت" if lang == "fa" else "🔄 Check Payment Status"
    cancel_label = "❌ لغو فاکتور" if lang == "fa" else "❌ Cancel Invoice"

    kb.button(text=tonkeeper_label, url=deep_link)
    kb.button(text=check_label, callback_data=f"wallet:ton:check:{invoice.id}")
    kb.button(text=cancel_label, callback_data=f"wallet:ton:cancel:{invoice.id}")
    kb.adjust(1)

    if lang == "fa":
        text = (
            f"💎 <b>فاکتور پرداخت با تون (TON)</b>\n"
            f"{SEPARATOR}\n"
            f"💰 مبلغ شارژ : <b>{invoice.amount_toman:,}</b> تومان\n"
            f"💎 مقدار قابل پرداخت : <code>{invoice.amount_ton} TON</code>\n\n"
            f"📬 <b>آدرس والت مقصد (لمس برای کپی):</b>\n"
            f"<code>{invoice.pay_address}</code>\n\n"
            f"⚠️ <b>بسیار مهم — شناسه پرداخت (Comment / Memo):</b>\n"
            f"<code>{invoice.comment}</code>\n"
            f"حتماً در بخش Comment یا پیام والت خود این شناسه را وارد کنید تا شارژ به‌طور خودکار انجام شود.\n\n"
            f"⏳ مهلت پرداخت : <b>60 دقیقه</b>\n\n"
            f"💡 در صورت داشتن تونکیپر یا والت تلگرام، کافیست روی دکمه «پرداخت با Tonkeeper» کلیک کنید تا تمام فیلدها خودبه‌خود پر شوند."
        )
    else:
        text = (
            f"💎 <b>TON Payment Invoice</b>\n"
            f"{SEPARATOR}\n"
            f"💰 Top-up Amount : <b>{invoice.amount_toman:,}</b> Toman\n"
            f"💎 Payable Amount : <code>{invoice.amount_ton} TON</code>\n\n"
            f"📬 <b>Destination Wallet Address:</b>\n"
            f"<code>{invoice.pay_address}</code>\n\n"
            f"⚠️ <b>Important — Payment Memo / Comment:</b>\n"
            f"<code>{invoice.comment}</code>\n"
            f"You must include this comment in your transfer so your wallet is credited automatically.\n\n"
            f"⏳ Valid for : <b>60 minutes</b>"
        )

    await render_menu(bot, user, user_repo, text, kb.as_markup())


@router.callback_query(F.data.startswith("wallet:ton:check:"))
async def ton_invoice_check(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, cache=None,
):
    try:
        inv_id = int(call.data.split(":", 3)[3])
    except (ValueError, IndexError):
        await call.answer()
        return

    crypto_repo = CryptoRepository(session)
    inv = await crypto_repo.get_by_id(inv_id)
    if not inv:
        await call.answer("❌ فاکتور یافت نشد.", show_alert=True)
        return

    if inv.telegram_id != call.from_user.id:
        await call.answer("❌ این فاکتور متعلق به حساب شما نیست.", show_alert=True)
        return

    if getattr(inv, "currency", "TON") != "TON":
        await call.answer("❌ این فاکتور مربوط به شبکه تون (TON) نمی‌باشد.", show_alert=True)
        return

    if inv.status == "paid":
        wallet_repo = WalletRepository(session)
        w = await wallet_repo.get_wallet(inv.telegram_id)
        user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
        lang = user.language or "fa"
        kb = InlineKeyboardBuilder()
        kb.button(text="🛍 خرید سرویس" if lang == "fa" else "🛍 Buy Service", callback_data="menu:services")
        kb.button(text="🏠 منوی اصلی" if lang == "fa" else "🏠 Main Menu", callback_data="nav:main_menu")
        kb.adjust(1)
        msg = (
            f"🎉 <b>این فاکتور با موفقیت پرداخت و کیف پول شما شارژ شده است!</b>\n\n"
            f"💰 مبلغ : <b>{inv.amount_toman:,}</b> تومان\n"
            f"👛 موجودی فعلی : <b>{w.balance:,}</b> تومان"
        )
        await render_menu(bot, user, user_repo, msg, kb.as_markup())
        await call.answer()
        return

    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    inv_exp = getattr(inv, "expires_at", None)
    exp_utc = (inv_exp if inv_exp.tzinfo else inv_exp.replace(tzinfo=timezone.utc)) if inv_exp else now
    is_recently_expired = inv.status == "expired" and (now - exp_utc) <= timedelta(hours=2)
    if inv.status in ("expired", "cancelled") and not is_recently_expired:
        await call.answer("⚠️ این فاکتور منقضی یا لغو شده است.", show_alert=True)
        return

    # Check on-chain immediately against the invoice's bound pay_address (supports rotated wallets)
    store = await get_store_settings(session)
    target_ton_addr = (getattr(inv, "pay_address", None) or "").strip() or (store.ton_wallet_address or "").strip()
    txs = await fetch_ton_transactions(target_ton_addr)
    from bot.services.crypto.ton import notify_ton_payment_admin, verify_and_credit_ton_invoice
    matched, new_bal, tx_hash = await verify_and_credit_ton_invoice(
        session, inv, txs, allow_expired=True, bot=bot, polled_address=target_ton_addr,
    )
    if matched:
        await session.commit()
        await notify_ton_payment_admin(bot, session, inv, new_bal, tx_hash, store=store)
        eff_cache = cache or getattr(bot, "cache", None)
        if eff_cache:
            try:
                if hasattr(eff_cache, "invalidate_user"):
                    await eff_cache.invalidate_user(inv.telegram_id)
                elif hasattr(eff_cache, "delete"):
                    await eff_cache.delete(f"tma:user:{inv.telegram_id}")
                if hasattr(eff_cache, "delete"):
                    await eff_cache.delete("tma:admin:overview")
            except Exception as cache_exc:
                logger.debug("Failed invalidating cache after manual TON check: %s", cache_exc)
        user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
        lang = user.language or "fa"
        kb = InlineKeyboardBuilder()
        kb.button(text="🛍 خرید سرویس" if lang == "fa" else "🛍 Buy Service", callback_data="menu:services")
        kb.button(text="🏠 منوی اصلی" if lang == "fa" else "🏠 Main Menu", callback_data="nav:main_menu")
        kb.adjust(1)
        bonus_amt = int(getattr(inv, "_credited_bonus_toman", 0) or 0)
        bonus_line = f"🎁 پاداش ساعت طلایی : <b>+{bonus_amt:,}</b> تومان\n" if bonus_amt > 0 else ""
        msg = (
            f"🎉 <b>کیف پول شما با موفقیت شارژ شد!</b>\n"
            f"{SEPARATOR}\n"
            f"💎 دریافتی : <code>{inv.amount_ton} TON</code>\n"
            f"💰 مبلغ شارژ : <b>{inv.amount_toman:,}</b> تومان\n"
            f"{bonus_line}"
            f"👛 موجودی جدید : <b>{new_bal:,}</b> تومان"
        )
        await render_menu(bot, user, user_repo, msg, kb.as_markup())
        await call.answer("✅ پرداخت تایید و کیف پول شارژ شد!", show_alert=True)
        return

    if not matched:
        await call.answer(
            "⏳ هنوز تراکنشی با این شناسه در شبکه ثبت نشده است. لطفاً پس از ارسال کمی صبر کنید و دوباره امتحان نمایید.",
            show_alert=True,
        )


@router.callback_query(F.data.startswith("wallet:ton:cancel:"))
async def ton_invoice_cancel(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
):
    try:
        inv_id = int(call.data.split(":", 3)[3])
    except (ValueError, IndexError):
        await call.answer()
        return

    crypto_repo = CryptoRepository(session)
    inv = await crypto_repo.get_by_id(inv_id)
    if not inv or inv.telegram_id != call.from_user.id:
        await call.answer("❌ فاکتور یافت نشد یا متعلق به شما نیست.", show_alert=True)
        return

    if inv.status != "pending":
        msg = "✅ این فاکتور قبلاً پرداخت شده است و قابل لغو نیست." if inv.status == "paid" else "⚠️ این فاکتور دیگر فعال نیست."
        await call.answer(msg, show_alert=True)
        return

    cancelled = await crypto_repo.mark_cancelled(inv_id, call.from_user.id)
    await session.commit()

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    wallet_repo = WalletRepository(session)
    await _render_wallet(bot, user, user_repo, wallet_repo, lang)
    await call.answer("❌ فاکتور پرداخت لغو شد." if cancelled else "⚠️ این فاکتور قابل لغو نبود.")


def _get_chain_verifier_and_notifier(currency: str):
    code = (currency or "TRX").strip().upper()
    if code == "TRX":
        from bot.services.crypto.trx import notify_trx_credit, verify_and_credit_trx_invoice
        return verify_and_credit_trx_invoice, notify_trx_credit
    if code == "POL":
        from bot.services.crypto.pol import notify_pol_credit, verify_and_credit_pol_invoice
        return verify_and_credit_pol_invoice, notify_pol_credit
    if code == "BNB":
        from bot.services.crypto.bnb import notify_bnb_credit, verify_and_credit_bnb_invoice
        return verify_and_credit_bnb_invoice, notify_bnb_credit
    if code == "DOGE":
        from bot.services.crypto.doge import notify_doge_credit, verify_and_credit_doge_invoice
        return verify_and_credit_doge_invoice, notify_doge_credit
    if code == "SOL":
        from bot.services.crypto.sol import notify_sol_credit, verify_and_credit_sol_invoice
        return verify_and_credit_sol_invoice, notify_sol_credit
    if code == "XRP":
        from bot.services.crypto.xrp import notify_xrp_credit, verify_and_credit_xrp_invoice
        return verify_and_credit_xrp_invoice, notify_xrp_credit
    from bot.services.crypto.xlm import notify_xlm_credit, verify_and_credit_xlm_invoice
    return verify_and_credit_xlm_invoice, notify_xlm_credit


async def _render_chain_invoice(
    bot: Bot, user, user_repo: UserRepository, session: AsyncSession, invoice,
) -> None:
    """Unified invoice renderer for extra blockchain gateways."""
    code = (getattr(invoice, "currency", "TRX") or "TRX").strip().upper()
    spec = CHAIN_GATEWAY_SPECS.get(code, CHAIN_GATEWAY_SPECS["TRX"])

    kb = InlineKeyboardBuilder()
    kb.button(text=f"🔍 ثبت {spec.hash_label_fa}", callback_data=f"wallet:{spec.slug}:submit_tx:{invoice.id}")
    kb.button(text="❌ لغو فاکتور", callback_data=f"wallet:{spec.slug}:cancel:{invoice.id}")
    kb.adjust(1)

    text = (
        f"{spec.emoji} <b>فاکتور پرداخت با {spec.name_fa} ({spec.code})</b>\n"
        f"{SEPARATOR}\n"
        f"💰 مبلغ شارژ : <b>{invoice.amount_toman:,}</b> تومان\n"
        f"{spec.emoji} مقدار دقیق قابل پرداخت : <code>{invoice.amount_ton} {spec.code}</code>\n\n"
        f"📬 <b>آدرس والت مقصد ({spec.network_fa} — لمس برای کپی):</b>\n"
        f"<code>{invoice.pay_address}</code>\n\n"
        f"⚠️ <b>توجه بسیار مهم:</b> لطفاً <u>دقیقاً</u> رقم <code>{invoice.amount_ton} {spec.code}</code> را انتقال دهید تا سیستم به‌صورت خودکار تراکنش را تأیید نماید.\n\n"
        f"⏳ مهلت پرداخت : <b>60 دقیقه</b>\n\n"
        f"💡 پس از واریز از والت، روی دکمه «ثبت {spec.hash_label_fa}» کلیک فرمایید."
    )
    await render_menu(bot, user, user_repo, text, kb.as_markup())


async def _render_trx_invoice(bot: Bot, user, user_repo: UserRepository, session: AsyncSession, invoice) -> None:
    await _render_chain_invoice(bot, user, user_repo, session, invoice)


async def _render_pol_invoice(bot: Bot, user, user_repo: UserRepository, session: AsyncSession, invoice) -> None:
    await _render_chain_invoice(bot, user, user_repo, session, invoice)


@router.callback_query(F.data.regexp(r"^wallet:(trx|pol|bnb|doge|sol|xrp|xlm):submit_tx:\d+$"))
async def chain_invoice_submit_tx(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, state: FSMContext,
):
    parts = call.data.split(":", 3)
    if len(parts) < 4:
        await call.answer()
        return
    slug = parts[1].lower()
    try:
        inv_id = int(parts[3])
    except ValueError:
        await call.answer()
        return

    code = slug.upper()
    spec = CHAIN_GATEWAY_SPECS.get(code, CHAIN_GATEWAY_SPECS["TRX"])
    await state.set_state(TopupStates.waiting_tx_hash)
    await state.update_data(crypto_inv_id=inv_id, crypto_curr=spec.code)
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)

    kb = InlineKeyboardBuilder()
    kb.button(text="❌ لغو", callback_data=f"wallet:{spec.slug}:cancel:{inv_id}")
    kb.adjust(1)
    msg = (
        f"{spec.emoji} <b>ثبت {spec.hash_label_fa} — {spec.name_fa} ({spec.code})</b>\n\n"
        f"{spec.hash_prompt_fa}"
    )
    await render_menu(bot, user, user_repo, msg, kb.as_markup())
    await call.answer()


@router.message(TopupStates.waiting_tx_hash)
async def crypto_tx_hash_message(
    message: Message,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
    cache=None,
):
    data = await state.get_data()
    inv_id = data.get("crypto_inv_id")
    tx_hash = (message.text or "").strip()

    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)

    if not inv_id:
        await state.clear()
        await message.reply("❌ اطلاعات فاکتور یافت نشد. لطفاً دوباره از کیف پول اقدام کنید.")
        return
    if not tx_hash:
        await message.reply("⚠️ لطفاً شناسه تراکنش (TxHash) معتبر ارسال کنید.")
        return

    crypto_repo = CryptoRepository(session)
    inv = await crypto_repo.get_by_id(inv_id)
    if not inv or inv.telegram_id != message.from_user.id:
        await state.clear()
        await message.reply("❌ فاکتور مورد نظر یافت نشد.")
        return

    if inv.status in ("cancelled", "expired"):
        await state.clear()
        kb_canc = InlineKeyboardBuilder()
        kb_canc.button(text="💳 کیف پول من", callback_data="menu:wallet")
        kb_canc.adjust(1)
        await render_menu(
            bot, user, user_repo,
            "⚠️ <b>این فاکتور پرداخت قبلاً لغو یا منقضی شده است.</b>\n\nامکان ارسال شناسه برای این فاکتور وجود ندارد.",
            kb_canc.as_markup(),
        )
        return

    if inv.status == "paid":
        await state.clear()
        kb_paid = InlineKeyboardBuilder()
        kb_paid.button(text="🛍 خرید سرویس", callback_data="menu:services")
        kb_paid.button(text="💳 کیف پول من", callback_data="menu:wallet")
        kb_paid.adjust(2)
        await render_menu(
            bot, user, user_repo,
            "🎉 <b>این فاکتور قبلاً با موفقیت پرداخت و کیف پول شما شارژ شده است.</b>",
            kb_paid.as_markup(),
        )
        return

    curr = (getattr(inv, "currency", None) or data.get("crypto_curr", "TRX")).strip().upper()
    spec = CHAIN_GATEWAY_SPECS.get(curr, CHAIN_GATEWAY_SPECS["TRX"])
    verify_fn, notify_fn = _get_chain_verifier_and_notifier(spec.code)

    ok, new_bal, msg = await verify_fn(session, inv, tx_hash, bot=bot, notify=False)
    if ok:
        await session.commit()
        await notify_fn(bot, session, inv, new_bal, tx_hash, send_user=False)
        await state.clear()
        if cache and hasattr(cache, "invalidate_user"):
            await cache.invalidate_user(user.telegram_id)
        kb = InlineKeyboardBuilder()
        kb.button(text="🛍 خرید سرویس", callback_data="menu:services")
        kb.button(text="💳 کیف پول من", callback_data="menu:wallet")
        kb.adjust(2)
        success_text = (
            f"🎉 <b>پرداخت با موفقیت تأیید شد و کیف پول شما شارژ گردید!</b>\n"
            f"{SEPARATOR}\n"
            f"💰 مبلغ شارژ : <b>{inv.amount_toman:,}</b> تومان\n"
            f"👛 موجودی جدید : <b>{new_bal:,}</b> تومان"
        )
        await render_menu(bot, user, user_repo, success_text, kb.as_markup())
    else:
        kb_retry = InlineKeyboardBuilder()
        kb_retry.button(text="❌ لغو پرداخت", callback_data=f"wallet:{spec.slug}:cancel:{inv.id}")
        kb_retry.adjust(1)
        err_text = f"⚠️ <b>خطا در بررسی تراکنش:</b>\n{msg}\n\nلطفاً مجدداً هش صحیح تراکنش را ارسال کنید یا لغو نمایید:"
        await render_menu(bot, user, user_repo, err_text, kb_retry.as_markup())


@router.callback_query(F.data.regexp(r"^wallet:(trx|pol|bnb|doge|sol|xrp|xlm):cancel:\d+$"))
async def chain_invoice_cancel(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext | None = None,
):
    parts = call.data.split(":", 3)
    if len(parts) < 4:
        await call.answer()
        return
    try:
        inv_id = int(parts[3])
    except ValueError:
        await call.answer()
        return

    if state:
        await state.clear()

    crypto_repo = CryptoRepository(session)
    inv = await crypto_repo.get_by_id(inv_id)
    if not inv or inv.telegram_id != call.from_user.id:
        await call.answer("❌ فاکتور یافت نشد یا متعلق به شما نیست.", show_alert=True)
        return

    if inv.status != "pending":
        msg = "✅ این فاکتور قبلاً پرداخت شده است و قابل لغو نیست." if inv.status == "paid" else "⚠️ این فاکتور دیگر فعال نیست."
        await call.answer(msg, show_alert=True)
        return

    cancelled = await crypto_repo.mark_cancelled(inv_id, call.from_user.id)
    await session.commit()

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    wallet_repo = WalletRepository(session)
    await _render_wallet(bot, user, user_repo, wallet_repo, lang)
    await call.answer("❌ فاکتور پرداخت لغو شد." if cancelled else "⚠️ این فاکتور قابل لغو نبود.")
