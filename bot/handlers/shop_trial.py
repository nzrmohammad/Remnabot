"""Shop free trial and new service requests."""
import logging
import re
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, CopyTextButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, admin_thread_kwargs, parse_int
from bot.config import get_settings
from bot.db.repositories.support_repo import SupportMessageRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.app_settings import get_store_settings
from bot.services.formatting import format_datetime, ltr_frag, now_tz
from bot.services.menu import delete_message_silently, render_menu
from bot.services.remnawave import RemnawaveClient
from bot.states.service_request import ServiceRequestStates

logger = logging.getLogger(__name__)
router = Router(name="shop_trial")

_safe_int = parse_int
_REQUEST_DONE_NOTIFIED: set[int] = set()


def _request_done_kb(telegram_id: int) -> InlineKeyboardMarkup:
    kb = InlineKeyboardBuilder()
    kb.button(
        text=t("fa", "btn_request_done"),
        callback_data=f"svc:reqdone:{telegram_id}",
    )
    kb.adjust(1)
    return kb.as_markup()


@router.callback_query(F.data.startswith("svc:reqdone:"))
async def request_done_notify(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession,
):
    """Admin pressed «سرویس ساخته شد» under a service request → tell the
    user their account is ready and they can hit «ورود» in the bot."""
    from bot.common import authorize_callback

    if not await authorize_callback(call, "users", session=session, bot=bot):
        return

    telegram_id = _safe_int(call.data.rsplit(":", 1)[1])
    if telegram_id is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return

    if telegram_id in _REQUEST_DONE_NOTIFIED:
        await call.answer(t("fa", "request_done_already"), show_alert=True)
        return
    _REQUEST_DONE_NOTIFIED.add(telegram_id)
    if len(_REQUEST_DONE_NOTIFIED) > 2000:
        _REQUEST_DONE_NOTIFIED.clear()

    target = await UserRepository(session).get_by_telegram_id(telegram_id)
    if target is not None and not target.is_verified:
        await UserRepository(session).set_verified(target, True)
    lang = (target.language if target else None) or "fa"

    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:welcome")
    kb.adjust(1)
    notified = False
    try:
        await bot.send_message(
            telegram_id,
            t(lang, "request_done_user"),
            reply_markup=kb.as_markup(),
        )
        notified = True
    except Exception:
        logger.exception("could not notify user %s about created service", telegram_id)
        _REQUEST_DONE_NOTIFIED.discard(telegram_id)

    if call.message is not None:
        try:
            await call.message.edit_reply_markup(reply_markup=None)
        except Exception:
            pass
    await call.answer(t("fa", "request_done_admin") if notified else t("fa", "support_failed"))


async def _render_trial_join_gate(
    bot: Bot,
    user: Any,
    user_repo: UserRepository,
    channel: str,
    lang: str,
) -> None:
    from bot.common.helpers import build_join_gate_keyboard, set_pending_join_gate

    await set_pending_join_gate(getattr(bot, "cache", None), user.telegram_id, "trial")
    markup = build_join_gate_keyboard(
        channel,
        lang,
        check_cb="service:check_join",
        back_cb="nav:welcome",
        back_label=t(lang, "btn_back"),
    )
    msg_text = (
        "⚠️ <b>Channel Membership Required</b>\n\nPlease join our official channel first to receive your free trial account, then tap Verify below."
        if (lang or "fa").lower().startswith("en")
        else "⚠️ <b>عضویت در کانال الزامی است</b>\n\nجهت دریافت اکانت تست رایگان، لطفاً ابتدا در کانال رسمی ما عضو شوید؛ پس از عضویت این مرحله به‌صورت خودکار باز می‌شود یا دکمه «بررسی عضویت» را بزنید."
    )
    await render_menu(bot, user, user_repo, msg_text, markup)


async def advance_after_trial_join(
    bot: Bot,
    user: Any,
    user_repo: UserRepository,
    store: Any,
    state: FSMContext | None = None,
) -> None:
    """Render the trial username prompt (or already-claimed notice) once channel membership is confirmed."""
    lang = user.language or "fa"
    if user.has_claimed_trial:
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_services"), callback_data="menu:services")
        kb.button(text=t(lang, "btn_back"), callback_data="nav:welcome")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "trial_already_claimed"), kb.as_markup())
        return

    if state is not None:
        await state.set_state(ServiceRequestStates.waiting_trial_username)
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_cancel"), callback_data="nav:welcome")
    kb.adjust(1)
    text = t(
        lang,
        "trial_prompt_username",
        traffic=store.trial_traffic_gb,
        days=store.trial_duration_days,
    )
    await render_menu(bot, user, user_repo, text, kb.as_markup())


async def _start_direct_trial_flow(
    call: CallbackQuery,
    bot: Bot,
    user: Any,
    user_repo: UserRepository,
    store: Any,
    state: FSMContext,
) -> None:
    """Run the existing free-trial flow (join gate -> username prompt or text fallback)."""
    lang = user.language or "fa"
    if store.trial_enabled:
        if getattr(store, "join_gate_enabled", False) and getattr(store, "join_gate_channel", ""):
            from bot.common.helpers import check_channel_membership
            is_member = await check_channel_membership(bot, store.join_gate_channel, user.telegram_id)
            if not is_member:
                await _render_trial_join_gate(bot, user, user_repo, store.join_gate_channel, lang)
                await call.answer()
                return

        await advance_after_trial_join(bot, user, user_repo, store, state)
        await call.answer()
        return

    # Fallback to free-text request if trial is disabled in settings
    await state.set_state(ServiceRequestStates.waiting_text)
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_cancel"), callback_data="nav:welcome")
    kb.adjust(1)
    await render_menu(bot, user, user_repo, t(lang, "request_prompt"), kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "service:new")
async def service_new_request(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
):
    """Show Direct vs Tunnel submenu when user taps «سرویس تست» on welcome screen."""
    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    store = await get_store_settings(session)

    if not store.trial_enabled:
        await _start_direct_trial_flow(call, bot, user, user_repo, store, state)
        return

    kb = InlineKeyboardBuilder()
    # RTL row: left item first (Tunnel), right item second (Direct)
    kb.button(text=t(lang, "btn_trial_tunnel"), callback_data="service:trial:tunnel")
    kb.button(text=t(lang, "btn_trial_direct"), callback_data="service:trial:direct")
    kb.button(text=t(lang, "btn_back"), callback_data="nav:welcome")
    kb.adjust(2, 1)
    await render_menu(bot, user, user_repo, t(lang, "trial_choose_type"), kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "service:trial:direct")
async def service_trial_direct(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
):
    """User selected Direct trial -> proceed with the exact existing trial flow."""
    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    store = await get_store_settings(session)
    await _start_direct_trial_flow(call, bot, user, user_repo, store, state)


@router.callback_query(F.data == "service:trial:tunnel")
async def service_trial_tunnel(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
):
    """User selected Tunnel trial -> direct them to contact support."""
    from bot.web.user_common import format_support_link

    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    store = await get_store_settings(session)

    kb = InlineKeyboardBuilder()
    support_url = format_support_link(getattr(store, "support_contact", "") or "")
    if support_url:
        kb.button(text=t(lang, "btn_contact_support"), url=support_url)
    kb.button(text=t(lang, "btn_back"), callback_data="service:new")
    kb.adjust(1)
    await render_menu(
        bot, user, user_repo, t(lang, "trial_tunnel_support_notice"), kb.as_markup()
    )
    await call.answer()


@router.callback_query(F.data == "service:check_join")
async def service_check_join(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
):
    """Verify channel membership manually when user taps the check button on trial join gate."""
    from bot.common.helpers import check_channel_membership, pop_pending_join_gate
    from bot.web.cache import invalidate_user_cache

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    store = await get_store_settings(session)
    gate_ch = (getattr(store, "join_gate_channel", "") or "").strip()

    if getattr(store, "join_gate_enabled", False) and gate_ch:
        is_member = await check_channel_membership(bot, gate_ch, user.telegram_id)
        if not is_member:
            err_msg = (
                "❌ You haven't joined the channel yet! Please join first, then tap Verify."
                if lang.lower().startswith("en")
                else "❌ هنوز عضو کانال نشده‌اید! لطفاً ابتدا در کانال عضو شوید و سپس بررسی عضویت را بزنید."
            )
            await call.answer(err_msg, show_alert=True)
            return

    await pop_pending_join_gate(getattr(bot, "cache", None), user.telegram_id)
    try:
        await invalidate_user_cache(getattr(bot, "cache", None), user.telegram_id)
    except Exception:
        pass
    await call.answer("✅ Membership verified!" if lang.lower().startswith("en") else "✅ عضویت شما تأیید شد!")
    if store.trial_enabled:
        await advance_after_trial_join(bot, user, user_repo, store, state)
    else:
        await state.set_state(ServiceRequestStates.waiting_text)
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_cancel"), callback_data="nav:welcome")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "request_prompt"), kb.as_markup())


@router.message(ServiceRequestStates.waiting_trial_username)
async def service_trial_username(
    message: Message, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, remnawave: RemnawaveClient, state: FSMContext,
):

    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language or "fa"
    raw_name = (message.text or "").strip()

    await delete_message_silently(bot, message.chat.id, message.message_id)

    if not re.match(r"^[a-zA-Z0-9_]{3,32}$", raw_name):
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_cancel"), callback_data="nav:welcome")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "trial_username_invalid"), kb.as_markup())
        return

    store = await get_store_settings(session)
    if not store.trial_enabled:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="nav:welcome")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "trial_already_claimed"), kb.as_markup())
        return

    # Atomic claim reservation: blocks concurrent requests from obtaining multiple trials
    claimed_now = await user_repo.claim_trial_atomic(user.telegram_id)
    if not claimed_now:
        await state.clear()
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="nav:welcome")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "trial_already_claimed"), kb.as_markup())
        return

    created = None
    try:
        existing = await remnawave.get_user_by_username(raw_name)
        if existing is not None:
            await user_repo.set_claimed_trial(user.telegram_id, False)
            kb = InlineKeyboardBuilder()
            kb.button(text=t(lang, "btn_cancel"), callback_data="nav:welcome")
            kb.adjust(1)
            await render_menu(bot, user, user_repo, t(lang, "trial_username_taken"), kb.as_markup())
            return

        now = datetime.now(timezone.utc)
        dur_days = store.trial_duration_days if store.trial_duration_days > 0 else 1
        expire_at_iso = (now + timedelta(days=dur_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        traffic_bytes = max(1, store.trial_traffic_gb) * (1024 ** 3)
        squad_uuid = store.default_squad_uuid or None

        created = await remnawave.create_user(
            username=raw_name,
            expire_at_iso=expire_at_iso,
            traffic_limit_bytes=traffic_bytes,
            telegram_id=user.telegram_id,
            traffic_limit_strategy="NO_RESET",
            internal_squads=[squad_uuid] if squad_uuid else None,
        )
    except Exception:
        logger.exception("Unexpected error during trial provisioning for %s", user.telegram_id)
        await user_repo.set_claimed_trial(user.telegram_id, False)
        raise

    if created is None:
        await user_repo.set_claimed_trial(user.telegram_id, False)
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_cancel"), callback_data="nav:welcome")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "acc_error"), kb.as_markup())
        return

    await user_repo.set_verified(user)
    await state.clear()

    sub_url = created.get("subscriptionUrl")
    panel_user_id = created.get("id")

    kb = InlineKeyboardBuilder()
    if sub_url:
        kb.button(text=t(lang, "btn_copy_sub_link"), copy_text=CopyTextButton(text=sub_url))

    cfg_cb = f"cfg:acc:{panel_user_id}" if panel_user_id else "cfg:root"
    if lang == "fa":
        kb.button(text=t(lang, "btn_connection_guide"), callback_data="menu:guide")
        kb.button(text=t(lang, "btn_get_configs"), callback_data=cfg_cb)
    else:
        kb.button(text=t(lang, "btn_get_configs"), callback_data=cfg_cb)
        kb.button(text=t(lang, "btn_connection_guide"), callback_data="menu:guide")

    if lang == "fa":
        kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
        kb.button(text=t(lang, "btn_account_mgmt"), callback_data="menu:account")
    else:
        kb.button(text=t(lang, "btn_account_mgmt"), callback_data="menu:account")
        kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")

    if sub_url:
        kb.adjust(1, 2, 2)
    else:
        kb.adjust(2, 2)

    tz = get_settings().TIMEZONE
    dt_str = format_datetime(now_tz(tz), lang)

    receipt_lines = [
        f"🎁 <b>{t(lang, 'trial_receipt_title')}</b>",
        SEPARATOR,
        f"📅 {t(lang, 'receipt_date')} : <code>{dt_str}</code>",
        f"💳 {t(lang, 'receipt_status')} : <b>{t(lang, 'receipt_status_paid')}</b>",
        f"{t(lang, 'stats_account')} : <code>{escape(raw_name)}</code>",
        f"🗓 {t(lang, 'receipt_duration')} : <b>{t(lang, 'svc_days', days=dur_days)}</b>",
        f"🌐 {t(lang, 'receipt_traffic')} : <b>{t(lang, 'svc_gb', gb=store.trial_traffic_gb)}</b>",
    ]
    if sub_url:
        receipt_lines.append(SEPARATOR)
        receipt_lines.append(t(lang, "buy_success_link", url=escape(sub_url)))
    receipt_lines.append(f"\n💡 {t(lang, 'trial_welcome_hint')}")

    await render_menu(bot, user, user_repo, "\n".join(receipt_lines), kb.as_markup())

    tg_username = f"@{user.username}" if user.username else "—"
    admin_text = (
        f"🎁 <b>سرویس تست ایجاد شد</b>\n\n"
        f"👤 کاربر: {escape(user.username or '')} (<code>{user.telegram_id}</code>)\n"
        f"🔑 اکانت پنل: <code>{escape(raw_name)}</code>\n"
        f"🌐 حجم: {ltr_frag(f'{store.trial_traffic_gb} GB')} | 🗓 مدت: {dur_days} روز\n"
        f"🔗 شناسه تلگرام: {escape(tg_username)}"
    )
    thread_kwargs = admin_thread_kwargs(store, get_settings(), kind="orders")
    try:
        await bot.send_message(get_settings().ADMIN_CHAT_ID, admin_text, **thread_kwargs)
    except Exception:
        logger.exception("failed to notify admin about trial user")


@router.message(ServiceRequestStates.waiting_text)
async def service_new_forward(
    message: Message, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
):

    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    settings = get_settings()

    store = await get_store_settings(session)
    topic_id = (
        store.topic_support
        or store.topic_orders
        or settings.ADMIN_TOPIC_SUPPORT
        or settings.ADMIN_TOPIC_ORDERS
    )
    thread_kwargs = admin_thread_kwargs(topic_id=topic_id)
    sent = False
    tg_username = f"@{message.from_user.username}" if message.from_user.username else "—"
    admin_header_text = t(
        "fa", "request_admin_header",
        name=escape(message.from_user.full_name),
        tid=user.telegram_id,
        username=escape(tg_username),
    )
    repo = SupportMessageRepository(session)

    try:
        content = await bot.copy_message(
            chat_id=settings.ADMIN_CHAT_ID,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
            **thread_kwargs,
        )
        header = await bot.send_message(
            settings.ADMIN_CHAT_ID,
            admin_header_text,
            reply_parameters={"message_id": content.message_id},
            reply_markup=_request_done_kb(user.telegram_id),
            **thread_kwargs,
        )
        await repo.map_message(content.message_id, user.telegram_id)
        await repo.map_message(header.message_id, user.telegram_id)
        sent = True
    except Exception as exc:
        logger.warning(
            "Failed to deliver new-service request to admin chat %s (%s). Attempting fallback...",
            settings.ADMIN_CHAT_ID, exc,
        )

    if not sent and not settings.ADMIN_CHAT_ID and settings.ADMIN_IDS:
        for admin_id in settings.ADMIN_IDS:
            try:
                content = await bot.copy_message(
                    chat_id=admin_id,
                    from_chat_id=message.chat.id,
                    message_id=message.message_id,
                )
                header = await bot.send_message(
                    admin_id,
                    admin_header_text,
                    reply_parameters={"message_id": content.message_id},
                    reply_markup=_request_done_kb(user.telegram_id),
                )
                await repo.map_message(content.message_id, user.telegram_id)
                await repo.map_message(header.message_id, user.telegram_id)
                sent = True
            except Exception as admin_exc:
                logger.warning(
                    "Fallback delivery of service request to admin %s failed: %s",
                    admin_id, admin_exc,
                )

    await delete_message_silently(bot, message.chat.id, message.message_id)
    await state.clear()

    lang = user.language or "fa"
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
    kb.adjust(1)
    await render_menu(
        bot, user, user_repo,
        t(lang, "request_sent" if sent else "support_failed"),
        kb.as_markup(),
    )
