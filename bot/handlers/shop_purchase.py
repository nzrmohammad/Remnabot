"""Core purchase flow, service view, new account checkout, and purchase helpers."""
import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, parse_int
from bot.db.repositories.service_repo import ServiceRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.handlers.shop_purchase_views import (
    ensure_can_buy as _ensure_can_buy,
)
from bot.handlers.shop_purchase_views import (
    extract_coupon_from_state as _extract_coupon_from_state,
)
from bot.handlers.shop_purchase_views import (
    finalize_purchase,
    prepare_bot_discounts,
    resolve_validated_coupon_from_state,
)
from bot.handlers.shop_purchase_views import (
    maybe_reward_referrer as _maybe_reward_referrer,
)
from bot.handlers.shop_purchase_views import (
    notify_admin as _notify_admin,
)
from bot.handlers.shop_purchase_views import (
    render_buy_confirm as _render_buy_confirm,
)
from bot.handlers.shop_purchase_views import (
    render_purchase_result as _render_purchase_result,
)
from bot.locales.texts import t
from bot.services.app_settings import is_maintenance
from bot.services.menu import render_menu
from bot.services.purchases import execute_purchase, filter_active_panel_users
from bot.services.remnawave import RemnawaveClient
from bot.services.render import classify_service_kind
from bot.services.service_display import service_block
from bot.web.cache import user_action_lock

logger = logging.getLogger(__name__)
router = Router(name="shop_purchase")

# In-memory per-user purchase lock: prevents double-tap double-charge.
_PURCHASE_LOCKS: set[int] = set()

_safe_int = parse_int


def _addon_requires_sub_msg(lang: str) -> str:
    return (
        "بسته‌های افزایش حجم و زمان فقط روی اشتراک فعال قابل خریداری هستند."
        if lang == "fa"
        else "Extra traffic and time add-ons can only be applied to an active subscription."
    )


@router.callback_query(F.data.startswith("svc:buynew:"))
async def buy_new_account(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, remnawave: RemnawaveClient, state: FSMContext,
    service_id: int | None = None,
    cache=None,
):
    if service_id is None:
        service_id = _safe_int(call.data.rsplit(":", 1)[1])
    if service_id is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    if await is_maintenance(session):
        await call.answer(t(lang, "maintenance_user"), show_alert=True)
        return

    if not await _ensure_can_buy(bot, user, user_repo, remnawave):
        await call.answer()
        return

    service = await ServiceRepository(session).get(service_id)
    if service is None or not service.is_active:
        await call.answer(t(lang, "acc_error"), show_alert=True)
        return

    if classify_service_kind(service) in ("traffic", "time"):
        await call.answer(_addon_requires_sub_msg(lang), show_alert=True)
        return

    coupon_code, discount_amount, _ = await resolve_validated_coupon_from_state(
        session, state, user.telegram_id, service
    )

    wallet = await WalletRepository(session).get_wallet(user.telegram_id)
    await _render_buy_confirm(
        bot, user, user_repo, session, service, wallet.balance,
        confirm_callback=f"svc:confirmn:{service.id}",
        lang=lang,
        target_name=t(lang, "buy_target_new"),
        back_callback=f"svc:buy:{service.id}",
        flow_type="n",
        target_id="0",
        coupon_code=coupon_code,
        discount_amount=discount_amount,
        cache=cache,
    )
    await call.answer()


@router.callback_query(F.data.startswith("svc:confirmn:"))
async def confirm_new_account(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, remnawave: RemnawaveClient, state: FSMContext,
    cache=None,
):
    service_id = _safe_int(call.data.rsplit(":", 1)[1])
    if service_id is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    effective_cache = cache if cache is not None else getattr(bot, "cache", None)
    async with user_action_lock(
        effective_cache, call.from_user.id, "purchase", ttl_seconds=45, local_locks=_PURCHASE_LOCKS
    ) as acquired:
        if not acquired:
            await call.answer()
            return
        user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
        lang = user.language

        if not await _ensure_can_buy(bot, user, user_repo, remnawave):
            await call.answer()
            return

        service = await ServiceRepository(session).get(service_id)
        if service is None or not service.is_active:
            await call.answer(t(lang, "acc_error"), show_alert=True)
            return

        if classify_service_kind(service) in ("traffic", "time"):
            await call.answer(_addon_requires_sub_msg(lang), show_alert=True)
            return

        coupon_code, discount_amount, coupon_err = await resolve_validated_coupon_from_state(
            session, state, user.telegram_id, service
        )
        if coupon_err:
            wallet = await WalletRepository(session).get_wallet(user.telegram_id)
            await _render_buy_confirm(
                bot, user, user_repo, session, service, wallet.balance,
                confirm_callback=f"svc:confirmn:{service.id}",
                lang=lang,
                target_name=t(lang, "buy_target_new"),
                back_callback=f"svc:buy:{service.id}",
                flow_type="n",
                target_id="0",
                coupon_code=None,
                discount_amount=0,
                cache=cache,
            )
            await call.answer(t(lang, coupon_err), show_alert=True)
            return
        loyalty_disc_amt, total_discount = await prepare_bot_discounts(
            session, user.telegram_id, service.price, discount_amount, cache=cache,
            traffic_gb=int(getattr(service, "traffic_gb", 0) or 0),
        )

        result = await execute_purchase(
            remnawave, session, service, user.telegram_id,
            create_new=True, discount_amount=total_discount,
            coupon_code=coupon_code,
            bot=bot,
            cache=cache,
        )
        await finalize_purchase(
            bot=bot,
            session=session,
            remnawave=remnawave,
            user=user,
            user_repo=user_repo,
            service=service,
            result=result,
            state=state,
            coupon_code=coupon_code,
            discount_amount=discount_amount,
            loyalty_discount_amount=loyalty_disc_amt,
            full_name=call.from_user.full_name,
            lang=lang,
            cache=cache,
        )
        await call.answer()


@router.callback_query(F.data.startswith("svc:view:"))
async def service_view(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession
):
    service_id = _safe_int(call.data.rsplit(":", 1)[1])
    if service_id is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    service = await ServiceRepository(session).get(service_id)
    if service is None or not service.is_active:
        await call.answer(t(lang, "acc_error"), show_alert=True)
        return

    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_buy"), callback_data=f"svc:buy:{service.id}")
    kb.button(text=t(lang, "btn_back"), callback_data=f"svc:cat:{classify_service_kind(service)}")
    kb.adjust(1)

    await render_menu(
        bot, user, user_repo,
        f"{t(lang, 'svc_view_title', name=escape(service.name))}\n"
        f"{SEPARATOR}\n{service_block(service, lang)}\n\n"
        f"{t(lang, 'services_policy_hint')}",
        kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data.startswith("svc:buy:"))
async def service_buy(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, remnawave: RemnawaveClient, state: FSMContext,
    service_id: int | None = None,
    cache=None,
):
    if service_id is None:
        service_id = _safe_int(call.data.rsplit(":", 1)[1])
    if service_id is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    if await is_maintenance(session):
        await call.answer(t(lang, "maintenance_user"), show_alert=True)
        return

    if not await _ensure_can_buy(bot, user, user_repo, remnawave):
        await call.answer()
        return

    service = await ServiceRepository(session).get(service_id)
    if service is None or not service.is_active:
        await call.answer(t(lang, "acc_error"), show_alert=True)
        return

    svc_kind = classify_service_kind(service)
    accounts = await remnawave.get_users_by_telegram_id(user.telegram_id)
    if accounts is None:
        await call.answer(t(lang, "acc_error"), show_alert=True)
        return
    valid_accounts = filter_active_panel_users(accounts)

    if svc_kind in ("traffic", "time") and not valid_accounts:
        await call.answer(_addon_requires_sub_msg(lang), show_alert=True)
        return

    coupon_code, discount_amount, _ = await resolve_validated_coupon_from_state(
        session, state, user.telegram_id, service
    )

    wallet = await WalletRepository(session).get_wallet(user.telegram_id)

    if valid_accounts:
        kb = InlineKeyboardBuilder()
        for a in valid_accounts:
            uname = escape(str(a.get("username", "—")))
            kb.button(
                text=t(lang, "btn_renew_account_item", username=uname),
                callback_data=f"svc:buya:{service.id}:{a.get('id')}",
            )
        if svc_kind not in ("traffic", "time"):
            kb.button(
                text=t(lang, "btn_buy_new_account"),
                callback_data=f"svc:buynew:{service.id}",
            )
        kb.button(text=t(lang, "btn_back"), callback_data=f"svc:view:{service.id}")
        kb.adjust(1)

        text = (
            f"🛍 <b>{t(lang, 'buy_choose_account_title', name=escape(service.name))}</b>\n"
            f"{SEPARATOR}\n"
            f"{service_block(service, lang)}\n\n"
            f"{t(lang, 'buy_choose_account_prompt')}"
        )
        await render_menu(bot, user, user_repo, text, kb.as_markup())
        await call.answer()
        return

    # First-time purchase without any existing accounts
    await _render_buy_confirm(
        bot, user, user_repo, session, service, wallet.balance,
        confirm_callback=f"svc:confirmn:{service.id}", lang=lang,
        target_name=t(lang, "buy_target_new"),
        back_callback=f"svc:view:{service.id}",
        flow_type="d",
        target_id="0",
        coupon_code=coupon_code,
        discount_amount=discount_amount,
        cache=cache,
    )
    await call.answer()


@router.callback_query(F.data.startswith("svc:confirm:"))
async def service_confirm(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, remnawave: RemnawaveClient, state: FSMContext,
    cache=None,
):
    service_id = _safe_int(call.data.rsplit(":", 1)[1])
    if service_id is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    effective_cache = cache if cache is not None else getattr(bot, "cache", None)
    async with user_action_lock(
        effective_cache, call.from_user.id, "purchase", ttl_seconds=45, local_locks=_PURCHASE_LOCKS
    ) as acquired:
        if not acquired:
            await call.answer()
            return
        user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
        lang = user.language

        if not await _ensure_can_buy(bot, user, user_repo, remnawave):
            await call.answer()
            return

        service = await ServiceRepository(session).get(service_id)
        if service is None or not service.is_active:
            await call.answer(t(lang, "acc_error"), show_alert=True)
            return

        if classify_service_kind(service) in ("traffic", "time"):
            await call.answer(_addon_requires_sub_msg(lang), show_alert=True)
            return

        coupon_code, discount_amount, coupon_err = await resolve_validated_coupon_from_state(
            session, state, user.telegram_id, service
        )
        if coupon_err:
            wallet = await WalletRepository(session).get_wallet(user.telegram_id)
            await _render_buy_confirm(
                bot, user, user_repo, session, service, wallet.balance,
                confirm_callback=f"svc:confirmn:{service.id}", lang=lang,
                target_name=t(lang, "buy_target_new"),
                back_callback=f"svc:view:{service.id}",
                flow_type="d",
                target_id="0",
                coupon_code=None,
                discount_amount=0,
                cache=cache,
            )
            await call.answer(t(lang, coupon_err), show_alert=True)
            return
        loyalty_disc_amt, total_discount = await prepare_bot_discounts(
            session, user.telegram_id, service.price, discount_amount, cache=cache,
            traffic_gb=int(getattr(service, "traffic_gb", 0) or 0),
        )

        result = await execute_purchase(
            remnawave, session, service, user.telegram_id, discount_amount=total_discount,
            coupon_code=coupon_code,
            bot=bot,
            cache=cache,
        )

        if result.kind == "needs_account":
            kb = InlineKeyboardBuilder()
            for acc in (result.accounts or []):
                username = escape(str(acc.get("username", "—")))
                status = str(acc.get("status", "")).upper()
                kb.button(
                    text=f"{username} — {status}",
                    callback_data=f"svc:acc:{service.id}:{acc.get('id')}",
                )
            kb.button(text=t(lang, "btn_back"), callback_data="menu:services")
            kb.adjust(1)
            await render_menu(
                bot, user, user_repo, t(lang, "buy_choose_account"), kb.as_markup()
            )
            await call.answer()
            return

        await finalize_purchase(
            bot=bot,
            session=session,
            remnawave=remnawave,
            user=user,
            user_repo=user_repo,
            service=service,
            result=result,
            state=state,
            coupon_code=coupon_code,
            discount_amount=discount_amount,
            loyalty_discount_amount=loyalty_disc_amt,
            full_name=call.from_user.full_name,
            lang=lang,
            cache=cache,
        )
        await call.answer()

__all__ = [
    "_PURCHASE_LOCKS",
    "_ensure_can_buy",
    "_extract_coupon_from_state",
    "_maybe_reward_referrer",
    "_notify_admin",
    "_render_buy_confirm",
    "_render_purchase_result",
    "buy_new_account",
    "confirm_new_account",
    "finalize_purchase",
    "router",
    "service_buy",
    "service_confirm",
    "service_view",
]
