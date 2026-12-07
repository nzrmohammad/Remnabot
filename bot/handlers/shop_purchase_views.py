"""UI rendering, receipts, and admin notification helpers for shop purchase flows."""
from __future__ import annotations

import logging
from html import escape
from typing import Any

from aiogram import Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import CopyTextButton
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, fmt
from bot.config import get_settings
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.formatting import format_datetime, now_tz
from bot.services.purchases import (
    calc_price,
    receipt_price_lines,
    record_coupon_usage_if_any,
    resolve_squad_name,
)
from bot.services.purchases import maybe_reward_referrer as _maybe_reward_referrer
from bot.services.purchases import notify_admin as _notify_admin
from bot.services.remnawave import RemnawaveClient
from bot.services.service_display import service_block

logger = logging.getLogger(__name__)


from bot.services.menu import render_menu


async def _ensure_can_buy(
    bot: Bot, user, user_repo: UserRepository, remnawave: RemnawaveClient
) -> bool:
    """Guests may buy their FIRST service (it creates the panel account).

    Users who already own panel account(s) but are not verified must log
    in first — otherwise anyone could renew someone else's flow. Returns
    True when the purchase may proceed (renders the gate message itself).
    """
    if user.is_verified:
        return True
    accounts = await remnawave.get_users_by_telegram_id(user.telegram_id)
    if accounts is None:
        await render_menu(
            bot, user, user_repo, t(user.language, "stats_error"),
            InlineKeyboardBuilder()
            .button(text=t(user.language, "btn_back_to_menu"),
                    callback_data="nav:main_menu").as_markup(),
        )
        return False
    if not accounts:
        return True  # first purchase — allowed, creates the account
    from bot.keyboards.inline import welcome_keyboard
    await render_menu(
        bot, user, user_repo, t(user.language, "not_verified"),
        welcome_keyboard(user.language),
    )
    return False


async def _extract_coupon_from_state(state: FSMContext, current_service_id: int | None = None) -> tuple[str | None, int]:
    data = await state.get_data()
    code = data.get("coupon_code")
    if not code:
        return None, 0
    saved_svc_id = data.get("coupon_service_id")
    if current_service_id is not None and saved_svc_id is not None and int(saved_svc_id) != int(current_service_id):
        return None, 0
    amt = int(data.get("discount_amount", 0) or 0)
    return code, amt


async def resolve_validated_coupon_from_state(
    session: AsyncSession,
    state: FSMContext | None,
    telegram_id: int,
    service: Any,
) -> tuple[str | None, int, str | None]:
    """Re-validate any FSM-cached coupon against DB; clear stale coupon if invalid.

    Returns (coupon_code, discount_amount, error_key). error_key is set only when
    a previously saved coupon for this service is no longer valid.
    """
    if state is None:
        return None, 0, None
    service_id = getattr(service, "id", None)
    code, amt = await _extract_coupon_from_state(state, service_id)
    if not code:
        return None, 0, None
    if not isinstance(session, AsyncSession):
        return code, amt, None

    from bot.db.repositories.coupon_repo import CouponRepository
    coupon_repo = CouponRepository(session)
    is_valid, err_key, validated_disc = await coupon_repo.validate_coupon(
        code, telegram_id, price=int(getattr(service, "price", 0) or 0)
    )
    if not is_valid:
        await state.update_data(coupon_code=None, discount_amount=0, coupon_service_id=None)
        return None, 0, err_key or "coupon_not_found"
    if validated_disc != amt:
        await state.update_data(discount_amount=validated_disc)
    return code, validated_disc, None


async def compute_bot_loyalty_discount(
    session: AsyncSession,
    telegram_id: int,
    base_price: int,
    cache: Any = None,
    traffic_gb: int = 0,
) -> int:
    """Resolve user's VIP loyalty + active Flash Sale discount amount in Toman (SSOT for bot checkout/renew)."""
    if not isinstance(session, AsyncSession):
        return 0
    from bot.services.app_settings import get_store_settings
    from bot.services.loyalty import get_user_loyalty
    from bot.services.promotions import compute_effective_plan_pricing, get_active_flash_sale

    store_settings = await get_store_settings(session)
    flash_sale = get_active_flash_sale(store_settings)
    loyalty = await get_user_loyalty(session, telegram_id, cache=cache)
    pct = int(loyalty.get("discount_percent", 0) or 0)
    pricing = compute_effective_plan_pricing(base_price, traffic_gb, pct, flash_sale)
    return int(pricing["auto_discount_amount"])


async def prepare_bot_discounts(
    session: AsyncSession,
    telegram_id: int,
    base_price: int,
    coupon_discount: int = 0,
    cache: Any = None,
    traffic_gb: int = 0,
) -> tuple[int, int]:
    """Return (auto_discount_amount, capped_total_discount) for purchase execution."""
    auto_disc = await compute_bot_loyalty_discount(
        session, telegram_id, base_price, cache=cache, traffic_gb=traffic_gb
    )
    total_disc = min(int(base_price), int(coupon_discount or 0) + auto_disc)
    return auto_disc, total_disc


async def _render_buy_confirm(
    bot: Bot, user, user_repo: UserRepository, session: AsyncSession,
    service, balance: int, confirm_callback: str, lang: str,
    target_name: str | None = None,
    back_callback: str = "menu:services",
    flow_type: str = "d",
    target_id: str = "0",
    coupon_code: str | None = None,
    discount_amount: int = 0,
    account: dict | None = None,
    remnawave: RemnawaveClient | None = None,
    cache: Any = None,
    loyalty_discount_amount: int | None = None,
) -> None:
    is_extra_traffic = (service.duration_days == 0 and service.traffic_gb > 0) or (getattr(service, "badge", None) == "traffic")
    is_extra_time = (service.traffic_gb == 0 and service.duration_days > 0) or (getattr(service, "badge", None) == "time")

    acc_squad_uuids = set()
    if account:
        raw_sqs = (
            account.get("activeInternalSquads")
            or account.get("internalSquads")
            or account.get("squads")
            or []
        )
        for sq in raw_sqs:
            if isinstance(sq, dict):
                u = sq.get("uuid") or sq.get("id")
                if u:
                    acc_squad_uuids.add(str(u).strip().lower())
            elif isinstance(sq, str):
                acc_squad_uuids.add(sq.strip().lower())

    is_squad_switch = bool(
        account
        and not is_extra_traffic
        and not is_extra_time
        and service.squad_uuid
        and (not acc_squad_uuids or str(service.squad_uuid).strip().lower() not in acc_squad_uuids)
    )

    if loyalty_discount_amount is None:
        loyalty_discount_amount = await compute_bot_loyalty_discount(
            session, user.telegram_id, service.price, cache=cache,
            traffic_gb=int(getattr(service, "traffic_gb", 0) or 0),
        )
    coupon_discount = max(0, min(int(service.price), int(discount_amount or 0)))
    total_discount = min(int(service.price), coupon_discount + int(loyalty_discount_amount or 0))
    effective_price, _ = calc_price(service.price, total_discount)
    kb = InlineKeyboardBuilder()

    if balance >= effective_price:
        confirm_btn_text = (
            ("✅ موافقم، پرداخت و ارتقا" if lang == "fa" else "✅ Confirm & Upgrade Squad")
            if is_squad_switch
            else t(lang, "btn_confirm_pay")
        )
        kb.button(text=confirm_btn_text, callback_data=confirm_callback)
    else:
        kb.button(text=t(lang, "btn_topup"), callback_data="wallet:topup")

    if coupon_code:
        kb.button(
            text=f"❌ {coupon_code}",
            callback_data=f"svc:rmcpn:{service.id}:{flow_type}:{target_id}",
        )
    else:
        kb.button(
            text=t(lang, "btn_apply_coupon"),
            callback_data=f"svc:cpn:{service.id}:{flow_type}:{target_id}",
        )

    kb.button(text=t(lang, "btn_back"), callback_data=back_callback)
    kb.adjust(1)

    target_line = (
        f"👤 {t(lang, 'buy_target_account')} : <b>{escape(target_name)}</b>\n"
        if target_name
        else ""
    )

    switch_warning_block = ""
    if is_squad_switch:
        squad_name = await resolve_squad_name(remnawave, service.squad_uuid) if remnawave else "جدید"
        if lang == "fa":
            switch_warning_block = (
                f"🔄 عملیات : <b>ارتقای اشتراک به «{escape(squad_name)}»</b>\n\n"
            )
        else:
            switch_warning_block = (
                f"🔄 Operation: <b>Upgrade to «{escape(squad_name)}»</b>\n\n"
            )

    price_lines = receipt_price_lines(
        lang,
        service.price,
        effective_price,
        coupon_discount,
        coupon_code,
        t(lang, "svc_currency"),
        is_confirm_card=True,
        loyalty_discount_amount=loyalty_discount_amount,
    )

    if balance < effective_price:
        shortage = effective_price - balance
        balance_note = (
            f"\n\n⚠️ موجودی شما کافی نیست (کسری: <b>{fmt(shortage)}</b> {t(lang, 'svc_currency')}).\n"
            f"می‌توانید کیف پول خود را شارژ کنید یا در صورت داشتن کد تخفیف، آن را ثبت نمایید."
        ) if lang == "fa" else (
            f"\n\n⚠️ Insufficient balance (need <b>{fmt(shortage)}</b> {t(lang, 'svc_currency')}).\n"
            f"You can top up your wallet or apply a discount coupon."
        )
    else:
        balance_note = ""

    title = "🧾 <b>پیش‌فاکتور ارتقا و تغییر دسته سرور</b>" if (is_squad_switch and lang == "fa") else t(lang, 'buy_confirm_title')

    await render_menu(
        bot, user, user_repo,
        f"{title}\n{SEPARATOR}\n"
        f"{service_block(service, lang)}\n\n"
        f"{target_line}"
        f"{switch_warning_block}"
        f"{chr(10).join(price_lines)}\n"
        f"👛 {t(lang, 'buy_current_balance')} : <b>{fmt(balance)}</b> {t(lang, 'svc_currency')}"
        f"{balance_note}",
        kb.as_markup(),
    )


async def _render_purchase_result(
    bot: Bot, user, user_repo: UserRepository, session: AsyncSession,
    result, service, lang: str,
    coupon_code: str | None = None,
    discount_amount: int = 0,
    loyalty_discount_amount: int = 0,
) -> None:
    if result.kind == "success":
        await user_repo.set_verified(user)
        kb = InlineKeyboardBuilder()

        # Row 1: Copy subscription link button (if available)
        if result.subscription_url:
            kb.button(
                text=t(lang, "btn_copy_sub_link"),
                copy_text=CopyTextButton(text=result.subscription_url),
            )

        # Row 2: Get single configs + Connection guide
        cfg_cb = f"cfg:acc:{result.panel_user_id}" if result.panel_user_id else "cfg:root"
        if lang == "fa":
            kb.button(text=t(lang, "btn_connection_guide"), callback_data="menu:guide")
            kb.button(text=t(lang, "btn_get_configs"), callback_data=cfg_cb)
        else:
            kb.button(text=t(lang, "btn_get_configs"), callback_data=cfg_cb)
            kb.button(text=t(lang, "btn_connection_guide"), callback_data="menu:guide")

        # Row 3: Account management + Main menu
        if lang == "fa":
            kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
            kb.button(text=t(lang, "btn_account_mgmt"), callback_data="menu:account")
        else:
            kb.button(text=t(lang, "btn_account_mgmt"), callback_data="menu:account")
            kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")

        # Row 4 (optional): Smart OS 1-click installer when HTTPS Mini App bridge URL is configured
        has_smart_btn = False
        if result.subscription_url and result.subscription_url.startswith(("http://", "https://")):
            web_url = (get_settings().WEB_APP_URL or "").strip().rstrip("/")
            if web_url.startswith("https://"):
                from urllib.parse import quote
                kb.button(
                    text=t(lang, "btn_smart_install"),
                    url=f"{web_url}/open-client?url={quote(result.subscription_url, safe='')}",
                )
                has_smart_btn = True

        if result.subscription_url:
            kb.adjust(1, 2, 2, 1) if has_smart_btn else kb.adjust(1, 2, 2)
        else:
            kb.adjust(2, 2)

        tz = get_settings().TIMEZONE
        dt_str = format_datetime(now_tz(tz), lang)

        dur_text = (
            ("هم‌گام با انقضای فعلی (بدون تغییر)" if lang == "fa" else "Preserved current expiry")
            if service.duration_days == 0 and service.traffic_gb > 0
            else (
                t(lang, "svc_days", days=service.duration_days)
                if service.duration_days and service.duration_days > 0
                else t(lang, "unlimited")
            )
        )
        traf_text = (
            ("بدون تغییر حجم فعلی" if lang == "fa" else "Preserved current traffic")
            if service.traffic_gb == 0 and service.duration_days > 0
            else (
                t(lang, "svc_gb", gb=service.traffic_gb)
                if service.traffic_gb and service.traffic_gb > 0
                else t(lang, "unlimited")
            )
        )

        receipt_lines = [
            f"🧾 <b>{t(lang, 'receipt_title')}</b>",
            SEPARATOR,
            f"📅 {t(lang, 'receipt_date')} : <code>{dt_str}</code>",
            f"💳 {t(lang, 'receipt_status')} : <b>{t(lang, 'receipt_status_paid')}</b>",
            f"📦 {t(lang, 'receipt_service')} : <b>\u200e{escape(service.name)}\u200e</b>",
        ]
        if result.panel_username:
            receipt_lines.append(
                f"{t(lang, 'stats_account')} : <code>{escape(result.panel_username)}</code>"
            )
        receipt_lines.extend([
            f"🗓 {t(lang, 'receipt_duration')} : <b>{dur_text}</b>",
            f"🌐 {t(lang, 'receipt_traffic')} : <b>{traf_text}</b>",
        ])

        total_discount = min(int(service.price), int(discount_amount or 0) + int(loyalty_discount_amount or 0))
        effective_price, _ = calc_price(service.price, total_discount)
        receipt_lines.extend(
            receipt_price_lines(
                lang,
                service.price,
                effective_price,
                discount_amount,
                coupon_code,
                t(lang, "svc_currency"),
                loyalty_discount_amount=loyalty_discount_amount,
            )
        )
        receipt_lines.append(
            f"👛 {t(lang, 'receipt_balance')} : <b>{fmt(result.new_balance)} {t(lang, 'svc_currency')}</b>"
        )
        if getattr(result, "squad_changed", False):
            receipt_lines.append(SEPARATOR)
            receipt_lines.append(
                "⚡️ <b>نکته مهم به‌روزرسانی اتصال:</b>\n"
                "سرورهای اشتراک شما با موفقیت به دسته جدید تغییر یافت.\n"
                "لطفاً در نرم‌افزار فیلترشکن خود گزینه <b>Update Subscription (به‌روزرسانی اشتراک)</b> را بزنید تا سرورهای جدید بارگذاری شوند."
                if lang == "fa"
                else "⚡️ <b>Important - Update Subscription:</b>\n"
                "Your servers were successfully upgraded to the new squad.\n"
                "Please tap <b>Update Subscription</b> in your VPN app to load new servers."
            )
        if result.subscription_url:
            receipt_lines.append(SEPARATOR)
            receipt_lines.append(
                t(lang, "buy_success_link", url=escape(result.subscription_url))
            )
        receipt_lines.append(f"\n💡 {t(lang, 'receipt_footer_hint')}")

        await render_menu(
            bot, user, user_repo,
            "\n".join(receipt_lines),
            kb.as_markup(),
        )
    elif result.kind == "insufficient":
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_topup"), callback_data="wallet:topup")
        kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
        kb.adjust(1)
        await render_menu(
            bot, user, user_repo,
            t(
                lang, "buy_insufficient",
                balance=fmt(result.new_balance),
                price=fmt(service.price),
                currency=t(lang, "svc_currency"),
            ),
            kb.as_markup(),
        )
    elif result.kind == "maintenance":
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "maintenance_user"), kb.as_markup())
    elif result.kind == "needs_active_sub":
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
        kb.adjust(1)
        msg = (
            "⚠️ <b>اشتراک فعالی یافت نشد!</b>\n\n"
            "بسته‌های افزایش حجم و افزایش زمان صرفاً به سرویس‌های فعال اضافه می‌شوند.\n"
            "جهت استفاده، لطفاً ابتدا یک سرویس کامل خریداری فرمایید."
            if lang == "fa"
            else "⚠️ <b>No active subscription found!</b>\n\nAdd-on packages can only be applied to active services."
        )
        await render_menu(bot, user, user_repo, msg, kb.as_markup())
    elif result.kind == "squad_mismatch":
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
        kb.adjust(1)
        msg = (
            "⚠️ <b>عدم تطابق نوع سرویس!</b>\n\n"
            "این بسته افزایشی (حجم یا زمان) با سرورها و اسکواد سرویس فعال شما سازگار نیست.\n"
            "لطفاً بسته متناسب با اشتراک خود را انتخاب فرمایید."
            if lang == "fa"
            else "⚠️ <b>Squad Mismatch!</b>\n\nThis add-on package is not compatible with your active subscription squad."
        )
        await render_menu(bot, user, user_repo, msg, kb.as_markup())
    elif result.kind == "coupon_exhausted":
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
        kb.adjust(1)
        msg = (
            "⚠️ <b>کد تخفیف منقضی یا تکمیل شد!</b>\n\n"
            "کد تخفیف مورد نظر به حداکثر سقف مجاز استفاده رسیده است یا قبلاً توسط شما استفاده شده است."
            if lang == "fa"
            else "⚠️ <b>Coupon exhausted!</b>\n\nThis coupon has reached its maximum usage limit or was already used."
        )
        await render_menu(bot, user, user_repo, msg, kb.as_markup())
    elif result.kind == "conflict":
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
        kb.adjust(1)
        msg = (
            "⚠️ <b>درخواست همزمان!</b>\n\n"
            "یک عملیات خرید برای این حساب در حال انجام است. لطفاً چند لحظه صبر کنید."
            if lang == "fa"
            else "⚠️ <b>Concurrent request!</b>\n\nA purchase request is already being processed for this account."
        )
        await render_menu(bot, user, user_repo, msg, kb.as_markup())
    else:  # failed
        kb = InlineKeyboardBuilder()
        kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
        kb.adjust(1)
        await render_menu(bot, user, user_repo, t(lang, "buy_failed"), kb.as_markup())


ensure_can_buy = _ensure_can_buy
extract_coupon_from_state = _extract_coupon_from_state
render_buy_confirm = _render_buy_confirm
maybe_reward_referrer = _maybe_reward_referrer
render_purchase_result = _render_purchase_result
notify_admin = _notify_admin


async def finalize_purchase(
    bot: Bot,
    session: AsyncSession,
    remnawave: RemnawaveClient,
    user: Any,
    user_repo: UserRepository,
    service: Any,
    result: Any,
    state: FSMContext,
    coupon_code: str | None = None,
    discount_amount: int = 0,
    loyalty_discount_amount: int = 0,
    full_name: str | None = None,
    lang: str = "fa",
    cache: Any = None,
) -> None:
    """Unified pipeline executed after successful purchase/renewal (SSOT)."""
    if result.kind == "success":
        await record_coupon_usage_if_any(
            session, coupon_code, user.telegram_id, result.order_id, discount_amount
        )
        await session.commit()
        if cache and hasattr(cache, "delete"):
            try:
                if hasattr(cache, "invalidate_user"):
                    await cache.invalidate_user(user.telegram_id)
                else:
                    await cache.delete(f"tma:user:{user.telegram_id}")
                await cache.delete(f"loyalty:user:v2:{user.telegram_id}")
            except Exception as cache_err:
                logger.warning("Post-commit cache invalidation failed for user=%s: %s", user.telegram_id, cache_err)
        paid_amount = max(
            0,
            int(service.price) - min(int(service.price), int(discount_amount or 0) + int(loyalty_discount_amount or 0)),
        )
        try:
            await _maybe_reward_referrer(bot, session, remnawave, user, paid_amount=paid_amount, cache=cache)
        except Exception as ref_err:
            logger.warning("Post-commit referral reward failed for user=%s order=%s: %s", user.telegram_id, result.order_id, ref_err)
        try:
            await state.clear()
        except Exception:
            pass
        try:
            await _notify_admin(
                bot,
                user,
                service,
                result,
                session,
                coupon_code=coupon_code,
                discount_amount=discount_amount,
                loyalty_discount_amount=loyalty_discount_amount,
                full_name=full_name,
            )
        except Exception as notify_err:
            logger.warning("Post-commit admin notify failed for user=%s order=%s: %s", user.telegram_id, result.order_id, notify_err)
    await _render_purchase_result(
        bot,
        user,
        user_repo,
        session,
        result,
        service,
        lang,
        coupon_code=coupon_code,
        discount_amount=discount_amount,
        loyalty_discount_amount=loyalty_discount_amount,
    )
