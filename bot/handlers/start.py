""" /start command + language selection + welcome screen navigation."""
import asyncio
import contextlib
import logging
import re
from html import escape

from aiogram import Bot, F, Router
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, ChatMemberUpdated, Message, ReplyKeyboardRemove
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from bot.common.helpers import format_channel_link, matches_channel
from bot.config import get_settings
from bot.db.models import Campaign, GiftCard, RedPacket, ScheduledGiveaway, SharedPaymentLink
from bot.db.repositories.user_repo import UserRepository
from bot.handlers.auth import try_auto_verify_from_panel
from bot.keyboards.inline import (
    language_keyboard,
    main_menu_keyboard,
    welcome_keyboard,
)
from bot.locales.texts import CHOOSE_LANGUAGE, INVITE_ONLY_NOTICE, MAINTENANCE_NOTICE, t
from bot.services.app_settings import get_store_settings, is_maintenance
from bot.services.bot_block_tracker import get_blocked_user_ids, set_bot_blocked
from bot.services.menu import (
    cleanup_verify_phone_prompt,
    render_menu,
    reset_menu,
    schedule_auto_delete_message,
    send_verify_phone_prompt,
)
from bot.services.rbac import is_admin_or_subadmin
from bot.web.user_common import format_support_link

logger = logging.getLogger(__name__)
router = Router(name="start")


async def _render_verified_or_welcome(
    bot: Bot,
    user,
    user_repo: UserRepository,
    is_admin: bool,
    remnawave=None,
    *,
    use_reset: bool = False,
) -> None:
    """Auto-verify against Remnawave with a short timeout and route straight to main menu when present."""
    try:
        verified = await asyncio.wait_for(
            try_auto_verify_from_panel(user, user_repo, remnawave),
            timeout=5.0,
        )
    except TimeoutError:
        logger.warning(
            "Panel auto-verify timed out (>5s) for user %s during /start; falling back to welcome screen.",
            getattr(user, "telegram_id", None),
        )
        verified = False
    except Exception as exc:
        logger.warning(
            "Panel auto-verify failed for user %s during /start: %s",
            getattr(user, "telegram_id", None),
            exc,
        )
        verified = False
    presenter = reset_menu if use_reset else render_menu
    if verified:
        await presenter(
            bot,
            user,
            user_repo,
            t(user.language, "main_menu_title"),
            main_menu_keyboard(user.language, is_admin),
        )
    else:
        await presenter(
            bot,
            user,
            user_repo,
            t(user.language, "welcome"),
            welcome_keyboard(user.language),
        )


@router.message(CommandStart())
async def cmd_start(
    message: Message, bot: Bot, user_repo: UserRepository,
    session, state: FSMContext, remnawave=None, cache=None,
):
    await state.clear()

    # Maintenance mode & Access mode checks:
    existing = await user_repo.get_by_telegram_id(message.from_user.id)
    try:
        blocked_ids = await get_blocked_user_ids(session, cache=cache or getattr(bot, "cache", None))
        if message.from_user.id in blocked_ids:
            await set_bot_blocked(
                session, message.from_user.id, blocked=False, cache=cache or getattr(bot, "cache", None)
            )
    except Exception as exc:
        logger.warning("Failed updating bot_blocked state on /start for %s: %s", message.from_user.id, exc)
        with contextlib.suppress(Exception):
            await session.rollback()
    is_admin = await is_admin_or_subadmin(
        message.from_user.id,
        session=session,
        cache=cache or getattr(bot, "cache", None),
    )

    if not is_admin:
        if await is_maintenance(session):
            await message.answer(MAINTENANCE_NOTICE)
            return

        store_settings = await get_store_settings(session)
        if getattr(store_settings, "access_mode", "open") == "invite_only" and existing is None:
            text_check = message.text or ""
            parts_check = text_check.split()
            has_invite = False
            if len(parts_check) > 1:
                param = parts_check[1]
                if param.startswith("ref_"):
                    ref_raw = param.removeprefix("ref_")
                    if ref_raw.isdigit() and int(ref_raw) != message.from_user.id:
                        inviter = await user_repo.get_by_telegram_id(int(ref_raw))
                        if inviter is not None and not getattr(inviter, "is_banned", False):
                            has_invite = True
                elif param.startswith("ad_"):
                    ad_code = param.removeprefix("ad_").strip().lower()
                    if ad_code:
                        camp_row = (
                            await session.execute(select(Campaign.id).where(Campaign.code == ad_code))
                        ).scalar_one_or_none()
                        if camp_row is not None:
                            has_invite = True
                elif param.startswith("gift_"):
                    gift_code = param.removeprefix("gift_").strip().upper()
                    if gift_code:
                        gift_row = (
                            await session.execute(
                                select(GiftCard).where(GiftCard.code == gift_code, GiftCard.is_claimed.is_(False))
                            )
                        ).scalar_one_or_none()
                        if gift_row is not None and gift_row.sender_telegram_id != message.from_user.id:
                            if gift_row.delivery_type != "DIRECT":
                                has_invite = True
                            elif gift_row.receiver_telegram_id and gift_row.receiver_telegram_id == message.from_user.id:
                                has_invite = True
                            elif (
                                not gift_row.receiver_telegram_id
                                and gift_row.receiver_username
                                and message.from_user.username
                                and gift_row.receiver_username.lstrip("@").strip().lower()
                                == message.from_user.username.lstrip("@").strip().lower()
                            ):
                                has_invite = True
                elif param.startswith("drop_"):
                    drop_code = param.removeprefix("drop_").strip().upper()
                    if drop_code:
                        rp_row = (
                            await session.execute(
                                select(RedPacket).where(
                                    RedPacket.code == drop_code,
                                    RedPacket.is_refunded.is_(False),
                                    RedPacket.claimed_count < RedPacket.max_claims,
                                )
                            )
                        ).scalar_one_or_none()
                        if rp_row is not None and rp_row.sender_telegram_id != message.from_user.id:
                            has_invite = True
                elif param.startswith("gw_"):
                    gw_code = param.removeprefix("gw_").strip().upper()
                    if gw_code:
                        gw_row = (
                            await session.execute(
                                select(ScheduledGiveaway.id).where(
                                    ScheduledGiveaway.code == gw_code,
                                    ScheduledGiveaway.status == "active",
                                )
                            )
                        ).scalar_one_or_none()
                        if gw_row is not None:
                            has_invite = True
                elif param.startswith("pay_"):
                    pay_code = param.removeprefix("pay_").strip().upper()
                    if pay_code:
                        pl_row = (
                            await session.execute(
                                select(SharedPaymentLink.id).where(
                                    SharedPaymentLink.code == pay_code,
                                    SharedPaymentLink.status == "pending",
                                )
                            )
                        ).scalar_one_or_none()
                        if pl_row is not None:
                            has_invite = True
            if not has_invite:
                from aiogram.utils.keyboard import InlineKeyboardBuilder
                kb = InlineKeyboardBuilder()
                raw_contact = (getattr(store_settings, "support_contact", "") or "").strip()
                support_url = format_support_link(raw_contact)
                if support_url:
                    kb.button(text="🎧 ارتباط با پشتیبانی", url=support_url)
                await message.answer(INVITE_ONLY_NOTICE, reply_markup=kb.as_markup() if support_url else None)
                return

    user = await user_repo.get_or_create(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
    )

    # Referral & Campaign deep link extraction: /start ref_123456 or /start ad_mychannel
    text = message.text or ""
    parts = text.split()
    if len(parts) > 1:
        param = parts[1]
        if param.startswith("ref_"):
            ref_raw = param.removeprefix("ref_")
            if ref_raw.isdigit():
                inviter_id = int(ref_raw)
                if inviter_id != message.from_user.id and getattr(user, "referred_by_id", None) is None:
                    inviter_obj = await user_repo.get_by_telegram_id(inviter_id)
                    if inviter_obj is not None and not getattr(inviter_obj, "is_banned", False):
                        await user_repo.set_referrer(user, inviter_id)
        elif param.startswith("ad_"):
            ad_code = param.removeprefix("ad_").strip().lower()
            if ad_code and getattr(user, "campaign_code", None) is None:
                camp_exists = (
                    await session.execute(select(Campaign.id).where(Campaign.code == ad_code))
                ).scalar_one_or_none()
                if camp_exists is not None:
                    await user_repo.set_campaign(user, ad_code)
        elif param.startswith("gift_"):
            gift_code = param.removeprefix("gift_").strip().upper()
            from bot.services.gift_service import claim_gift
            session_factory = getattr(bot, "session_factory", None)
            cache_obj = cache or getattr(bot, "cache", None)
            res = await claim_gift(
                session=session,
                code=gift_code,
                claimer_telegram_id=message.from_user.id,
                claimer_username=message.from_user.username,
                remnawave=remnawave,
                bot=bot,
                session_factory=session_factory,
                cache=cache_obj,
            )
            if res.get("ok"):
                sub_url = res.get("subscription_url")
                kb = None
                if sub_url:
                    from aiogram.utils.keyboard import InlineKeyboardBuilder
                    builder = InlineKeyboardBuilder()
                    builder.button(text="🚀 اتصال به اشتراک / دریافت کانفیگ", url=sub_url)
                    kb = builder.as_markup()
                await message.answer(
                    f"🎁 <b>هدیه با موفقیت فعال شد!</b>\n\n"
                    f"👤 از طرف: <b>{escape(str(res.get('sender_name') or 'دوست شما'))}</b>\n"
                    f"✨ {res.get('message')}\n\n"
                    "از همراهی شما بسیار خوشحالیم! ❤️",
                    reply_markup=kb,
                    parse_mode="HTML",
                )
            else:
                await message.answer(
                    f"⚠️ <b>خطا در دریافت هدیه:</b>\n{escape(str(res.get('message', 'کارت هدیه نامعتبر است.')))}",
                    parse_mode="HTML"
                )
        elif param.startswith("drop_"):
            drop_code = param.removeprefix("drop_").strip().upper()
            from bot.services.engagement_service import claim_red_packet
            cache_obj = cache or getattr(bot, "cache", None)
            res = await claim_red_packet(
                session=session,
                code=drop_code,
                claimer_telegram_id=message.from_user.id,
                claimer_name=message.from_user.full_name or message.from_user.username,
                bot=bot,
                cache=cache_obj,
                lang=getattr(user, "language", None) or "fa",
            )
            if res.get("ok"):
                await message.answer(
                    f"🧧 <b>پاکت شانس گروهی دریافت شد!</b>\n\n"
                    f"👤 از طرف: <b>{escape(str(res.get('sender_name') or 'دوست شما'))}</b>\n"
                    f"✨ {escape(str(res.get('message') or ''))}\n"
                    f"👛 موجودی فعلی: <b>{int(res.get('new_balance') or 0):,} تومان</b>",
                    parse_mode="HTML",
                )
            else:
                await message.answer(
                    f"⚠️ <b>خطا در دریافت پاکت شانس:</b>\n{escape(str(res.get('message', 'پاکت شانس نامعتبر است.')))}",
                    parse_mode="HTML",
                )
        elif param.startswith("gw_"):
            gw_code = param.removeprefix("gw_").strip().upper()
            from bot.services.giveaway_service import join_giveaway

            res = await join_giveaway(
                session=session,
                telegram_id=message.from_user.id,
                display_name=message.from_user.full_name or message.from_user.username,
                code=gw_code,
                lang=getattr(user, "language", None) or "fa",
            )
            if res.get("ok"):
                gw_info = res.get("giveaway") or {}
                prize_lbl = (
                    f"{int(gw_info.get('prize_value') or 0):,} تومان شارژ کیف پول"
                    if gw_info.get("prize_type") == "wallet_credit"
                    else f"{int(gw_info.get('prize_value') or 1)} بلیت گردونه شانس"
                )
                header_txt = (
                    "✅ <b>شما قبلاً در این قرعه‌کشی عضو بودید!</b>"
                    if res.get("already_joined")
                    else "🎉 <b>در قرعه‌کشی زمان‌دار ثبت‌نام شدید!</b>"
                )
                await message.answer(
                    f"{header_txt}\n\n"
                    f"🏆 عنوان: <b>{escape(str(gw_info.get('title') or ''))}</b>\n"
                    f"🎁 جایزه: <b>{prize_lbl}</b> (برای {int(gw_info.get('max_winners') or 1)} برنده)\n"
                    f"👥 شرکت‌کنندگان تا الان: <b>{int(gw_info.get('entries_count') or 0)} نفر</b>\n"
                    f"⏳ زمان قرعه‌کشی: <code>{escape(str(gw_info.get('ends_at_display') or ''))}</code>",
                    parse_mode="HTML",
                )
            else:
                await message.answer(
                    f"⚠️ <b>امکان شرکت در قرعه‌کشی وجود ندارد:</b>\n{escape(str(res.get('message') or 'قرعه‌کشی نامعتبر است.'))}",
                    parse_mode="HTML",
                )
        elif param.startswith("pay_"):
            pay_code = param.removeprefix("pay_").strip().upper()
            from bot.db.repositories.wallet_repo import WalletRepository
            from bot.services.formatting import ltr_frag
            from bot.services.traffic_and_paylinks import get_shared_payment_link_info

            info = await get_shared_payment_link_info(session, code=pay_code)
            if not info or info.get("status") != "pending":
                await message.answer("⚠️ این لینک پرداخت یافت نشد، قبلاً پرداخت شده یا منقضی شده است.")
            else:
                payer_wallet = await WalletRepository(session).get_wallet(message.from_user.id)
                from aiogram.utils.keyboard import InlineKeyboardBuilder

                kb_pay = InlineKeyboardBuilder()
                kb_pay.button(
                    text=f"💳 پرداخت {int(info['amount']):,} تومان از کیف پول",
                    callback_data=f"paylink:confirm:{pay_code}",
                )
                kb_pay.button(text="🏠 منوی اصلی", callback_data="nav:main_menu")
                kb_pay.adjust(1)
                target_desc = (
                    f"تمدید اکانت <code>{escape(str(info['target_username']))}</code>"
                    if info.get("target_username")
                    else "خرید اشتراک جدید"
                )
                amount_fmt = f"{int(info['amount']):,}"
                bal_fmt = f"{int(payer_wallet.balance):,}"
                await message.answer(
                    f"🤝 <b>درخواست پرداخت اشتراکی (Pay for Me)</b>\n\n"
                    f"👤 درخواست‌کننده: <b>{escape(str(info.get('creator_name') or ''))}</b>\n"
                    f"📦 سرویس: <b>{escape(str(info['service_name']))}</b> ({target_desc})\n"
                    f"💰 مبلغ قابل پرداخت: <b>{ltr_frag(amount_fmt)} تومان</b>\n"
                    f"👛 موجودی کیف پول شما: <b>{ltr_frag(bal_fmt)} تومان</b>\n\n"
                    "با زدن دکمه زیر، هزینه از کیف پول شما کسر و اشتراک برای دوستتان فعال می‌شود:",
                    reply_markup=kb_pay.as_markup(),
                    parse_mode="HTML",
                )
                return
        elif param == "verify_phone":
            await send_verify_phone_prompt(bot, message.from_user.id, cache=cache or getattr(bot, "cache", None))
            return

    # Auto-dismiss any residual reply keyboard (e.g. phone share button)
    cleaner = await message.answer("🔄", reply_markup=ReplyKeyboardRemove())
    with contextlib.suppress(Exception):
        await cleaner.delete()

    # fresh menu message at the bottom of the chat
    is_admin = await is_admin_or_subadmin(
        message.from_user.id,
        session=session,
        cache=cache or getattr(bot, "cache", None),
    )
    if not user.language:
        await reset_menu(bot, user, user_repo, CHOOSE_LANGUAGE, language_keyboard())
    else:
        await _render_verified_or_welcome(
            bot, user, user_repo, is_admin, remnawave=remnawave, use_reset=True,
        )


@router.callback_query(F.data.startswith("lang:"))
async def choose_language(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, remnawave=None, session=None,
):
    lang = call.data.split(":", 1)[1]
    if lang not in ("fa", "en"):
        await call.answer()
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    had_lang = bool(user.language)
    await user_repo.set_language(user, lang)

    is_admin = await is_admin_or_subadmin(
        call.from_user.id,
        session=session,
        cache=getattr(bot, "cache", None),
    )
    await _render_verified_or_welcome(
        bot, user, user_repo, is_admin, remnawave=remnawave, use_reset=False,
    )
    await call.answer(t(lang, "settings_saved") if had_lang else None)


@router.callback_query(F.data == "nav:welcome")
async def back_to_welcome(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    state: FSMContext,
    remnawave=None,
    session=None,
):
    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    is_admin = await is_admin_or_subadmin(
        call.from_user.id,
        session=session,
        cache=getattr(bot, "cache", None),
    )
    await _render_verified_or_welcome(
        bot, user, user_repo, is_admin, remnawave=remnawave, use_reset=False,
    )
    await call.answer()


@router.chat_member()
async def on_channel_member_updated(
    event: ChatMemberUpdated,
    bot: Bot,
    user_repo: UserRepository,
    session,
    state: FSMContext | None = None,
):
    """Handle users leaving or joining the mandatory join-gate channel."""
    from bot.common.helpers import pop_pending_join_gate, set_pending_join_gate
    from bot.web.cache import invalidate_user_cache

    old_status = getattr(event.old_chat_member, "status", None)
    new_status = getattr(event.new_chat_member, "status", None)
    target_user = getattr(event.new_chat_member, "user", None)
    if target_user is None or getattr(target_user, "is_bot", False):
        return

    member_statuses = ("member", "administrator", "creator", "restricted")
    non_member_statuses = ("left", "kicked")
    is_leave = old_status in member_statuses and new_status in non_member_statuses
    is_join = old_status in non_member_statuses and new_status in member_statuses
    if not (is_leave or is_join):
        return

    tg_id = target_user.id
    if tg_id in get_settings().ADMIN_IDS:
        return

    store_settings = await get_store_settings(session)
    if not getattr(store_settings, "join_gate_enabled", False):
        return
    gate_channel = (getattr(store_settings, "join_gate_channel", "") or "").strip()
    if not gate_channel or not matches_channel(event.chat, gate_channel):
        return

    db_user = await user_repo.get_by_telegram_id(tg_id)
    if db_user is None or getattr(db_user, "is_banned", False):
        return

    bot_cache = getattr(bot, "cache", None)
    with contextlib.suppress(Exception):
        await invalidate_user_cache(bot_cache, tg_id)

    lang = db_user.language or "fa"
    if is_join:
        pending = await pop_pending_join_gate(bot_cache, tg_id)
        if pending == "trial" and getattr(store_settings, "trial_enabled", False):
            from aiogram.fsm.storage.base import StorageKey

            from bot.handlers.shop_trial import advance_after_trial_join

            user_fsm = None
            if state is not None and getattr(state, "storage", None) is not None:
                user_fsm = FSMContext(
                    storage=state.storage,
                    key=StorageKey(bot_id=bot.id, chat_id=tg_id, user_id=tg_id),
                )
            try:
                await advance_after_trial_join(bot, db_user, user_repo, store_settings, user_fsm)
                await session.commit()
            except Exception as exc:
                logger.warning("Failed advancing trial join gate for user %s: %s", tg_id, exc)
                with contextlib.suppress(Exception):
                    await session.rollback()
        elif pending == "wheel":
            from aiogram.utils.keyboard import InlineKeyboardBuilder

            kb = InlineKeyboardBuilder()
            kb.button(
                text="🎡 ورود به گردونه شانس" if lang == "fa" else "🎡 Open Lucky Wheel",
                callback_data="menu:wheel",
            )
            with contextlib.suppress(Exception):
                await bot.send_message(
                    tg_id,
                    "✅ <b>عضویت شما در کانال تأیید شد!</b>\nاکنون می‌توانید گردونه شانس را بچرخانید:"
                    if lang == "fa"
                    else "✅ <b>Membership verified!</b>\nYou can now spin the Lucky Wheel:",
                    reply_markup=kb.as_markup(),
                    parse_mode="HTML",
                )
        elif pending == "left":
            with contextlib.suppress(Exception):
                await bot.send_message(
                    tg_id,
                    "✅ <b>عضویت مجدد شما در کانال تأیید شد!</b>\nدسترسی شما به امکانات ربات و مینی‌اپ دوباره فعال شد."
                    if lang == "fa"
                    else "✅ <b>Welcome back!</b>\nYour access to bot and Mini App features has been restored.",
                    parse_mode="HTML",
                )
        return

    await set_pending_join_gate(bot_cache, tg_id, "left", ttl_seconds=86400 * 7)
    channel_url = format_channel_link(gate_channel)
    from aiogram.utils.keyboard import InlineKeyboardBuilder
    kb = InlineKeyboardBuilder()
    if channel_url:
        kb.button(text="📢 عضویت مجدد در کانال", url=channel_url)
    text = (
        "⚠️ <b>خروج از کانال رسمی</b>\n\n"
        "شما از کانال اجباری ربات خارج شدید؛ بنابراین دسترسی به امکانات ربات و مینی‌اپ موقتاً متوقف شده است.\n"
        "برای فعال‌سازی مجدد دسترسی، لطفاً دوباره در کانال عضو شوید:"
        if lang == "fa"
        else "⚠️ <b>You left the required channel</b>\n\n"
        "Your access to bot and Mini App features has been paused until you rejoin our official channel:"
    )
    with contextlib.suppress(Exception):
        await bot.send_message(
            tg_id,
            text,
            reply_markup=kb.as_markup() if channel_url else None,
            parse_mode="HTML",
        )


@router.message(F.contact)
async def handle_user_contact(
    message: Message, bot: Bot, user_repo: UserRepository, session
):
    from aiogram.types import ReplyKeyboardRemove
    if not message.contact:
        return

    # Anti-fraud verification: ensure contact belongs to this telegram user
    if message.contact.user_id != message.from_user.id:
        await message.answer(
            "⚠️ <b>خطای احراز هویت:</b> شماره تماس ارسالی باید متعلق به همین حساب تلگرام باشد و امکان ارسال شماره شخص دیگر وجود ندارد.",
            reply_markup=ReplyKeyboardRemove(),
            parse_mode="HTML",
        )
        return

    from bot.common.helpers import is_iran_phone, normalize_phone_number, phone_lookup_variants

    phone = normalize_phone_number(message.contact.phone_number)
    if not phone or not re.match(r"^\+\d{6,20}$", phone):
        await message.answer(
            "⚠️ <b>خطای احراز هویت:</b> شماره تماس دریافتی معتبر نیست.",
            reply_markup=ReplyKeyboardRemove(),
            parse_mode="HTML",
        )
        return

    from bot.services.app_settings import get_store_settings
    store_settings = await get_store_settings(session)
    if store_settings.card_phone_iran_only and not is_iran_phone(phone):
        await message.answer(
            "⚠️ <b>خطای احراز هویت:</b>\n"
            "بر اساس قوانین بانکی و امنیتی، احراز هویت شماره تماس و پرداخت کارت‌به‌کارت تنها برای شماره‌های رسمی کشور ایران (<code>+98</code>) مجاز می‌باشد.",
            reply_markup=ReplyKeyboardRemove(),
            parse_mode="HTML",
        )
        return

    from bot.db.models import User as DbUser
    existing_phone_owner = (
        await session.execute(
            select(DbUser.telegram_id).where(
                DbUser.phone_number.in_(phone_lookup_variants(phone)),
                DbUser.telegram_id != message.from_user.id,
            )
        )
    ).scalar_one_or_none()
    if existing_phone_owner is not None:
        await message.answer(
            "⚠️ <b>خطای احراز هویت:</b> این شماره تماس قبلاً در سیستم ثبت شده است و امکان استفاده مجدد از آن روی حساب دیگر وجود ندارد.",
            reply_markup=ReplyKeyboardRemove(),
            parse_mode="HTML",
        )
        return

    user = await user_repo.get_or_create(
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        full_name=message.from_user.full_name,
    )
    user.phone_number = phone
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        await message.answer(
            "⚠️ <b>خطای احراز هویت:</b> این شماره تماس قبلاً در سیستم ثبت شده است و امکان استفاده مجدد از آن روی حساب دیگر وجود ندارد.",
            reply_markup=ReplyKeyboardRemove(),
            parse_mode="HTML",
        )
        return

    from bot.web.cache import invalidate_user_cache

    with contextlib.suppress(Exception):
        await invalidate_user_cache(getattr(bot, "cache", None), message.from_user.id)

    await cleanup_verify_phone_prompt(bot, message.from_user.id, incoming_msg=message)
    sent_confirm = await message.answer(
        f"✅ <b>شماره تماس شما با موفقیت تأیید و ثبت شد:</b>\n<code>{phone}</code>\n\n"
        "اکنون درگاه پرداخت کارت‌به‌کارت برای حساب شما فعال گردید. می‌توانید فرآیند پرداخت را در مینی‌اپ ادامه دهید.",
        reply_markup=ReplyKeyboardRemove(),
        parse_mode="HTML",
    )
    schedule_auto_delete_message(bot, message.from_user.id, sent_confirm, delay=3.5)


@router.callback_query(F.data.startswith("paylink:confirm:"))
async def confirm_shared_pay_link_cb(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session,
    remnawave=None,
    cache=None,
):
    """Settle a shared Pay-for-Me link directly inside Telegram Bot."""
    code = call.data.split(":", 2)[2].strip().upper()
    from bot.services.traffic_and_paylinks import pay_shared_payment_link

    res = await pay_shared_payment_link(
        session,
        remnawave,
        code=code,
        payer_telegram_id=call.from_user.id,
        bot=bot,
        cache=cache or getattr(bot, "cache", None),
    )
    if res.get("ok"):
        await call.message.edit_text(
            f"✅ <b>پرداخت اشتراکی با موفقیت انجام شد!</b>\n\n"
            f"📦 سرویس: <b>{escape(str(res.get('service_name') or ''))}</b>\n"
            f"💳 مبلغ پرداخت‌شده: <b>{int(res.get('amount') or 0):,} تومان</b>\n"
            f"👛 موجودی جدید شما: <b>{int(res.get('new_balance') or 0):,} تومان</b>\n"
            f"🧾 شماره سفارش: <code>#{int(res.get('order_id') or 0)}</code>",
            parse_mode="HTML",
        )
        await call.answer("✅ پرداخت شد!")
    else:
        await call.answer(str(res.get("message") or "خطا در پرداخت"), show_alert=True)


@router.my_chat_member()
async def on_my_chat_member(event: ChatMemberUpdated, session, bot: Bot, cache=None):
    """Track users blocking/unblocking the bot in private chat in real time."""
    if not event.chat or event.chat.type != "private" or not event.from_user:
        return
    new_status = str(getattr(event.new_chat_member, "status", "") or "").lower()
    eff_cache = cache or getattr(bot, "cache", None)
    if new_status in ("kicked", "left"):
        await set_bot_blocked(session, event.from_user.id, blocked=True, cache=eff_cache)
    elif new_status == "member":
        await set_bot_blocked(session, event.from_user.id, blocked=False, cache=eff_cache)
