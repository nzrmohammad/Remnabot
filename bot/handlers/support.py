"""Support section.

User flow:
1. «پشتیبانی» in the main menu → bot asks for the question.
2. Whatever the user sends (text / photo / file) is copied to the admin
   chat, with an info header attached as a reply to it.
3. The admin replies to that message → the bot routes the reply back to
   the user's chat as a «پاسخ پشتیبانی» message.

The mapping admin-chat-message-id → telegram-id is stored in the
`support_messages` table, so replies keep working after restarts.
"""
import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.common import admin_thread_kwargs
from bot.config import get_settings
from bot.db.repositories.support_repo import SupportMessageRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.app_settings import get_store_settings
from bot.services.menu import delete_message_silently, render_menu
from bot.services.support_chat import append_support_message
from bot.states.support import SupportStates

logger = logging.getLogger(__name__)
router = Router(name="support")


@router.callback_query(F.data == "menu:support")
async def support_entry(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, state: FSMContext,
):
    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    await state.set_state(SupportStates.waiting_message)
    store = await get_store_settings(user_repo.session)

    kb = InlineKeyboardBuilder()
    kb.button(
        text="🩺 عیب‌یابی خودکار اتصال" if lang == "fa" else "🩺 Auto Connection Check",
        callback_data="support:diagnose",
    )
    if store.support_direct_enabled and store.support_contact:
        contact = store.support_contact.strip()
        url = contact if contact.startswith("http") else f"https://t.me/{contact.lstrip('@')}"
        kb.button(
            text="💬 ارتباط مستقیم با پشتیبانی" if lang == "fa" else "💬 Direct Support",
            url=url,
        )
    kb.button(text=t(lang, "btn_cancel"), callback_data="nav:main_menu")
    kb.adjust(1)

    prompt_text = t(lang, "support_prompt")
    if store.support_direct_enabled and store.support_contact:
        prompt_text = (
            "💬 <b>پشتیبانی و ارتباط با ما</b>\n\n"
            "می‌توانید از طریق دکمه زیر مستقیماً با پشتیبان در ارتباط باشید، یا پیام خود را همین‌جا ارسال کنید تا پاسخ داده شود:"
            if lang == "fa"
            else "💬 <b>Support</b>\n\nYou can contact support directly using the button below, or send your message here:"
        )

    await render_menu(bot, user, user_repo, prompt_text, kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "support:diagnose")
async def support_diagnose_connection(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    state: FSMContext,
    remnawave=None,
):
    """Run instant connection troubleshooting before user writes a support ticket."""
    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    if remnawave is None:
        remnawave = getattr(bot, "remnawave", None)

    await call.answer("🔎 در حال بررسی..." if lang == "fa" else "🔎 Checking...")

    if remnawave is None:
        kb = InlineKeyboardBuilder()
        kb.button(text="💬 ارسال پیام به پشتیبانی" if lang == "fa" else "💬 Message Support", callback_data="menu:support")
        kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "acc_error"), kb.as_markup())
        return

    from bot.services.connection_check import diagnose_user_connection

    diag = await diagnose_user_connection(
        remnawave,
        user.telegram_id,
        lang=lang,
        tz_name=getattr(get_settings(), "TIMEZONE", "Asia/Tehran"),
    )

    kb = InlineKeyboardBuilder()
    if diag.get("needs_renew"):
        ren_id = diag.get("renew_account_id")
        if ren_id is not None:
            kb.button(text=t(lang, "btn_renew_now"), callback_data=f"svc:renacc:{ren_id}")
        else:
            kb.button(text=t(lang, "btn_services"), callback_data="menu:services")
    if diag.get("needs_devices"):
        dev_id = diag.get("device_account_id")
        cb = f"acc:devices:{dev_id}" if dev_id is not None else "menu:devices"
        kb.button(text=t(lang, "btn_devices"), callback_data=cb)
    if diag.get("has_account"):
        kb.button(text=t(lang, "btn_single_configs"), callback_data="menu:single_configs")
        if not diag.get("needs_renew") and diag.get("primary_account_id") is not None:
            kb.button(text=t(lang, "btn_revoke"), callback_data=f"acc:revoke:{diag['primary_account_id']}")
        kb.button(text=t(lang, "btn_connection_guide"), callback_data="menu:guide")

    kb.button(
        text="💬 مشکل حل نشد — پیام به پشتیبانی" if lang == "fa" else "💬 Still need help — Message Support",
        callback_data="menu:support",
    )
    kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
    kb.adjust(1)

    await render_menu(bot, user, user_repo, diag["text"], kb.as_markup())


@router.message(SupportStates.waiting_message)
async def support_forward(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext,
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    settings = get_settings()

    # Rate limiting: max 5 support messages per minute to prevent flood
    redis = getattr(state.storage, "redis", None)
    if redis:
        try:
            rate_key = f"support:rate:{message.from_user.id}"
            cnt = await redis.incr(rate_key)
            if cnt == 1:
                await redis.expire(rate_key, 60)
            elif cnt > 5:
                await message.reply(
                    "⚠️ شما پیام‌های زیادی ارسال کرده‌اید. لطفاً 1 دقیقه صبر کنید."
                    if lang == "fa"
                    else "⚠️ You have sent too many messages. Please wait 1 minute."
                )
                return
        except Exception:
            pass

    sent_to_admin = False
    store = await get_store_settings(user_repo.session)
    thread_kwargs = admin_thread_kwargs(store, settings, kind="support")
    try:
        # 1) copy the raw content so nothing is lost (media, captions, ...)
        content = await bot.copy_message(
            chat_id=settings.ADMIN_CHAT_ID,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            **thread_kwargs,
        )
        # 2) header attached as a reply → replying to either one works
        tg_username = f"@{message.from_user.username}" if message.from_user.username else "—"
        target = await UserRepository(user_repo.session).get_by_telegram_id(user.telegram_id)
        header_lang = (target.language if target else None) or lang or "fa"
        vip_prefix = ""
        try:
            from bot.services.loyalty import get_user_loyalty
            loy = await get_user_loyalty(user_repo.session, user.telegram_id, cache=getattr(bot, "cache", None))
            if (loy.get("perks") or {}).get("vip_support") or (loy.get("reseller") or {}).get("is_reseller"):
                icon = "🤝" if (loy.get("reseller") or {}).get("is_reseller") else (loy.get("icon") or "💎")
                badge_lbl = "همکار فروش" if (loy.get("reseller") or {}).get("is_reseller") else f"اولویت VIP ({loy.get('name', 'VIP')})"
                vip_prefix = f"{icon} <b>[{escape(badge_lbl)}]</b>\n"
        except Exception:
            vip_prefix = ""
        header = await bot.send_message(
            settings.ADMIN_CHAT_ID,
            vip_prefix
            + t(
                header_lang, "support_admin_header",
                name=escape(message.from_user.full_name),
                tid=user.telegram_id,
                username=escape(tg_username),
            ),
            reply_parameters={"message_id": content.message_id},
            **thread_kwargs,
        )
        repo = SupportMessageRepository(user_repo.session)
        await repo.map_message(content.message_id, user.telegram_id)
        await repo.map_message(header.message_id, user.telegram_id)
        sent_to_admin = True

        # Persist message in PostgreSQL + Redis cache via shared atomic helper
        try:
            cache = getattr(bot, "cache", None)
            redis = getattr(state.storage, "redis", None) or getattr(state.storage, "_redis", None)
            from bot.services.formatting import now_tz

            await append_support_message(
                user.telegram_id,
                sender="user",
                text=message.text or message.caption or "[تصویر / فایل]",
                msg_id=str(message.message_id),
                created_dt=now_tz(getattr(get_settings(), "TIMEZONE", "Asia/Tehran")),
                cache=cache,
                redis=redis,
                session=user_repo.session,
            )
        except Exception:
            pass
    except Exception:
        logger.exception("failed to deliver support message to admin chat")

    await delete_message_silently(bot, message.chat.id, message.message_id)
    await state.clear()

    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
    kb.adjust(1)

    key = "support_sent" if sent_to_admin else "support_failed"
    await render_menu(bot, user, user_repo, t(lang, key), kb.as_markup())


# --------------------------------------------------------------------- #
# Admin side: reply to a support message → routed back to the user
# --------------------------------------------------------------------- #
@router.message(F.reply_to_message)
async def admin_support_reply(
    message: Message, bot: Bot, session, state: FSMContext,
):
    """Route admin replies (text AND media) back to the user.

    Only messages inside ADMIN_CHAT_ID from an admin are routed.
    Anything else is ignored (never delete user messages here —
    the menu-cleanup handler owns that job and only for known states).
    """
    from aiogram.exceptions import TelegramAPIError as _TGError

    settings = get_settings()
    if message.chat.id != settings.ADMIN_CHAT_ID:
        return
    from bot.common import is_authorized_admin

    if not await is_authorized_admin(
        message.from_user.id,
        "tickets",
        session=session,
        cache=getattr(bot, "cache", None),
    ):
        return

    replied_id = message.reply_to_message.message_id
    repo = SupportMessageRepository(session)
    telegram_id = await repo.get_user(replied_id)
    if telegram_id is None:
        return  # not a support message (purchase log, receipt, ...)

    target = await UserRepository(session).get_by_telegram_id(telegram_id)
    user_lang = (target.language if target else None) or "fa"
    header = t(user_lang, "support_reply_header")

    try:
        if message.text:
            await bot.send_message(telegram_id, f"{header}\n\n{escape(message.text)}")
        elif message.photo or message.video or message.document or message.voice:
            await bot.copy_message(
                chat_id=telegram_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )
            # Header as a follow-up so the user knows it's from support.
            try:
                await bot.send_message(telegram_id, header)
            except _TGError:
                pass
        else:
            await bot.copy_message(
                chat_id=telegram_id,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )

        # Persist admin reply in PostgreSQL + Redis cache via shared atomic helper
        try:
            cache = getattr(bot, "cache", None)
            redis = getattr(state.storage, "redis", None) or getattr(state.storage, "_redis", None)
            reply_text = message.text or message.caption or (
                "📷 [تصویر]" if message.photo else ("🎙 [پیام صوتی]" if message.voice else "📎 [فایل]")
            )
            if reply_text:
                from bot.services.formatting import now_tz

                await append_support_message(
                    telegram_id,
                    sender="admin",
                    text=reply_text,
                    msg_id=str(message.message_id),
                    created_dt=now_tz(getattr(get_settings(), "TIMEZONE", "Asia/Tehran")),
                    cache=cache,
                    redis=redis,
                    session=session,
                )
        except Exception:
            pass
    except Exception:
        logger.exception("could not deliver support reply to %s", telegram_id)
        return

    # GC: one support thread can create many rows — keep the table bounded.
    try:
        await repo.prune_old(limit=5000)
    except Exception:
        pass
