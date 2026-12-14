"""Admin Top-up Approvals and Rejections."""
import logging

from aiogram import Bot, F, Router
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, authorize_callback, fmt, is_admin, is_authorized_admin
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.locales.texts import t
from bot.services.menu import render_menu
from bot.services.topups import decide_topup

logger = logging.getLogger(__name__)
router = Router(name="admin_topups")

_is_admin = is_admin


async def _render_topups(
    bot: Bot, user, user_repo: UserRepository, session: AsyncSession,
) -> None:
    lang = user.language or "fa"
    pending = await WalletRepository(session).list_pending_topups()

    lines = [t(lang, "topups_title"), SEPARATOR]
    if not pending:
        lines.append(t(lang, "topups_empty"))
    else:
        for tp in pending:
            lines.append(
                f"#{tp.id} — <code>{tp.telegram_id}</code> — "
                f"<b>{fmt(tp.amount)}</b> {t(lang, 'svc_currency')}"
            )

    kb = InlineKeyboardBuilder()
    for tp in pending:
        kb.button(text=t(lang, "btn_approve"), callback_data=f"adm:topup:ok:{tp.id}")
        kb.button(text=t(lang, "btn_reject"), callback_data=f"adm:topup:no:{tp.id}")
        kb.adjust(2)
    kb.button(text=t(lang, "btn_back"), callback_data="menu:admin")
    kb.adjust(1)

    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())


@router.callback_query(F.data == "adm:topups")
async def topups_list(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
):
    if not await authorize_callback(call, "topups", session=session, bot=bot, sync_check=_is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await _render_topups(bot, user, user_repo, session)
    await call.answer()


@router.callback_query(F.data.startswith("adm:topup:"))
async def topup_decide_from_panel(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession,
):
    if not await authorize_callback(call, "topups", session=session, bot=bot, sync_check=_is_admin):
        return
    try:
        _, _, action, topup_id_s = call.data.split(":")
        topup_id = int(topup_id_s)
    except (ValueError, TypeError):
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    changed, note = await decide_topup(
        bot, session, int(topup_id), approved=(action == "ok"),
        admin_id=call.from_user.id,
    )
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    if changed:
        await _render_topups(bot, user, user_repo, session)
    await call.answer(note, show_alert=not changed)


@router.callback_query(F.data.startswith("adm:c2c:"))
async def card_auto_admin_decide(
    call: CallbackQuery, bot: Bot, session: AsyncSession, cache=None,
):
    if not await authorize_callback(call, "topups", session=session, bot=bot, sync_check=_is_admin):
        return
    try:
        _, _, action, inv_uuid = call.data.split(":", 3)
    except (ValueError, TypeError):
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    if action not in ("ok", "no") or not inv_uuid:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return

    from bot.config import get_settings
    from bot.services.app_settings import get_store_settings
    from bot.services.payment.card_auto_service import admin_decide_card_auto_invoice

    cfg = get_settings()
    store = await get_store_settings(session)
    ok, note, meta = await admin_decide_card_auto_invoice(
        session=session,
        bot=bot,
        settings=cfg,
        store=store,
        invoice_uuid=inv_uuid,
        approve=(action == "ok"),
        admin_id=call.from_user.id,
        cache=cache or getattr(bot, "cache", None),
    )
    await session.commit()

    if ok and action == "ok" and call.message:
        try:
            base_text = call.message.html_text or call.message.text or ""
            status_footer = (
                f"\n\n✅ <b>تأیید و شارژ دستی انجام شد</b> توسط ادمین <code>{call.from_user.id}</code>"
                f"\n💳 موجودی جدید کاربر: <b>{int(meta.get('new_balance', 0)):,} تومان</b>"
            )
            await call.message.edit_text(
                f"{base_text}{status_footer}",
                parse_mode="HTML",
                reply_markup=None,
            )
        except Exception as exc:
            logger.debug("Could not edit approved card-auto admin msg %s: %s", inv_uuid, exc)
    elif ok and action == "no" and call.message:
        try:
            await call.message.delete()
        except Exception:
            pass

    await call.answer(note, show_alert=not ok)


from aiogram.filters import StateFilter


def _is_admin_sms_message(message: Message) -> bool:
    if not message.text or not message.from_user:
        return False
    raw_text = message.text.strip()
    is_sms_cmd = raw_text.startswith("/sms")
    if not is_sms_cmd and message.chat.type == "private":
        return False
    if not is_sms_cmd:
        bank_keywords = ("واریز", "انتقال", "مانده", "بانک", "بانك", "حساب", "شبا", "پایا", "ساتنا", "پل")
        if not (any(kw in raw_text for kw in bank_keywords) and any(c.isdigit() for c in raw_text)):
            return False
    is_custom_patch = not (
        getattr(_is_admin, "__name__", "") == "is_admin"
        and getattr(_is_admin, "__module__", "") in ("bot.common", "bot.common.guards")
    )
    if is_custom_patch:
        return bool(_is_admin(message.from_user.id))
    if _is_admin(message.from_user.id):
        return True
    from bot.config import get_settings
    return bool(get_settings().ADMIN_CHAT_ID and message.chat.id == get_settings().ADMIN_CHAT_ID)


@router.message(StateFilter(None), F.text, _is_admin_sms_message)
async def handle_manual_bank_sms(
    message: Message, bot: Bot, session: AsyncSession,
) -> None:
    """Process bank deposit SMS pasted directly by an admin in a dedicated topic or chat."""
    if not message.text or not message.from_user:
        return

    if not await is_authorized_admin(
        message.from_user.id,
        "topups",
        session=session,
        cache=getattr(bot, "cache", None),
        sync_check=_is_admin,
    ):
        return

    from bot.config import get_settings
    from bot.services.app_settings import get_store_settings
    from bot.services.payment.card_auto_service import process_incoming_sms

    cfg = get_settings()
    store = await get_store_settings(session)
    admin_chat_id = getattr(cfg, "ADMIN_CHAT_ID", None)

    target_topic = store.topic_sms_manual or getattr(cfg, "ADMIN_TOPIC_SMS_MANUAL", None)
    msg_topic = getattr(message, "message_thread_id", None)

    is_target_topic = bool(
        target_topic
        and msg_topic
        and int(msg_topic) == int(target_topic)
        and (message.chat.id == admin_chat_id or message.chat.type in ("group", "supergroup"))
    )

    raw_text = message.text.strip()
    is_sms_command = raw_text.startswith("/sms")
    if is_sms_command:
        raw_text = raw_text[4:].strip()

    if not (is_target_topic or is_sms_command):
        return

    if not raw_text:
        await message.reply("⚠️ لطفاً متن پیامک واریز بانکی را ارسال فرمایید.")
        return

    sender_label = f"ADMIN_{message.from_user.id}"
    res = await process_incoming_sms(
        session=session,
        bot=bot,
        settings=cfg,
        store=store,
        sender=sender_label,
        raw_message=raw_text,
    )
    await session.commit()

    action = res.get("action")
    if action == "ignored_non_deposit":
        await message.reply(
            "ℹ️ <b>پیامک به عنوان واریز بانکی شناسایی نشد.</b>\n"
            "الگوی واریز یا مبلغ مشخصی در متن یافت نشد. لطفاً متن کامل پیامک دریافتی از بانک را بدون تغییر پیست نمایید.",
            parse_mode="HTML",
        )
    elif action == "unmatched_deposit":
        amt = res.get("amount_toman", 0)
        bank = res.get("bank") or "نامشخص"
        await message.reply(
            "⚠️ <b>پیامک واریز خوانده شد، اما فاکتور معلق منطبقی یافت نشد!</b>\n"
            "──────────────────\n"
            f"💰 مبلغ تشخیص‌داده‌شده: <b>{amt:,} تومان</b>\n"
            f"🏦 بانک: <b>{bank}</b>\n\n"
            "💡 علت: کاربر هنوز فاکتوری با این رقم ثبت نکرده یا مهلت 1 ساعته پرداخت سپری شده است.",
            parse_mode="HTML",
        )
    else:
        await message.reply(
            "✅ <b>شارژ خودکار با موفقیت انجام شد!</b>\n"
            "──────────────────\n"
            f"👤 شناسه کاربر: <code>{res.get('user_id')}</code>\n"
            f"💰 مبلغ شارژ: <b>{res.get('amount_toman', 0):,} تومان</b>\n"
            f"🏦 بانک: <b>{res.get('bank') or 'کارت بانکی'}</b>\n"
            f"🆔 شناسه فاکتور: <code>#{res.get('invoice_uuid')}</code>\n\n"
            "🎉 حساب کاربر شارژ شد و پیام تأیید نیز برای وی ارسال گردید.",
            parse_mode="HTML",
        )

