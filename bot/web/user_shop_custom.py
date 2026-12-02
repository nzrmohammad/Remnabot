"""TMA Custom Plan pricing engine and purchase endpoints."""
from __future__ import annotations

import json
import logging
from contextlib import AsyncExitStack
from types import SimpleNamespace

from aiohttp import web

from bot.services.app_settings import (
    StoreSettings,
    extract_account_squad_uuid,
    get_store_settings,
    is_account_authorized_for_custom_plan,
    parse_allowed_squad_uuids,
    resolve_custom_plan_squad,
)
from bot.services.loyalty import get_user_loyalty
from bot.services.purchases import filter_active_panel_users
from bot.web.user_common import resolve_tma_lang

logger = logging.getLogger(__name__)


def _shop():
    from bot.web import user_shop
    return user_shop


def get_extra_device_rate(store_settings: object) -> int:
    """Return configured extra-device percentage while preserving an explicit 0%."""
    raw = getattr(store_settings, "custom_plan_extra_device_percent", None)
    if raw is None:
        return 15
    try:
        return max(0, int(raw))
    except (TypeError, ValueError):
        return 15


def compute_custom_plan_price(
    traffic_gb: int,
    duration_days: int,
    store_settings: StoreSettings,
    hwid_limit: int = 1,
) -> tuple[int, int, int]:
    """Calculate (raw_base_price, volume_discount_percent, discounted_base_price) with tiered pricing."""
    raw_traffic_price = traffic_gb * store_settings.custom_plan_price_per_gb
    time_price = duration_days * store_settings.custom_plan_price_per_day
    base_fee = store_settings.custom_plan_base_price

    volume_pct = 0
    tiers_json = getattr(store_settings, "custom_plan_volume_tiers_json", "")
    if tiers_json:
        try:
            tiers = json.loads(tiers_json)
            if isinstance(tiers, list):
                for tier in tiers:
                    min_g = int(tier.get("min_gb", 0))
                    max_g = int(tier.get("max_gb", 999999))
                    pct = int(tier.get("discount_percent", 0))
                    if min_g <= traffic_gb <= max_g:
                        volume_pct = max(0, min(100, pct))
                        break
        except Exception:
            pass

    if volume_pct == 0 and not tiers_json:
        if 51 <= traffic_gb <= 100:
            volume_pct = 10
        elif 101 <= traffic_gb <= 200:
            volume_pct = 20
        elif traffic_gb > 200:
            volume_pct = 30

    discounted_traffic_price = int(raw_traffic_price * (100 - volume_pct) / 100)
    extra_device_rate = get_extra_device_rate(store_settings)
    extra_user_pct = max(0, hwid_limit - 1) * extra_device_rate
    raw_subtotal = raw_traffic_price + time_price + base_fee
    discounted_subtotal = discounted_traffic_price + time_price + base_fee
    hwid_cost = int(discounted_subtotal * extra_user_pct / 100)
    raw_base = raw_subtotal + int(raw_subtotal * extra_user_pct / 100)
    discounted_base = discounted_subtotal + hwid_cost
    return (raw_base, volume_pct, discounted_base)


async def post_user_custom_plan_calculate(request: web.Request) -> web.Response:
    """Calculate price, volume tier discount, and loyalty discount for custom plan on slider change."""
    shop = _shop()
    user_auth, err = shop.require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    try:
        data = await request.json()
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}

    def _safe_pos_int(val: object, default: int) -> int:
        try:
            res = int(val)
            return res if res > 0 else default
        except (ValueError, TypeError):
            return default

    traffic_gb = _safe_pos_int(data.get("traffic_gb"), 10)
    duration_days = _safe_pos_int(data.get("duration_days"), 30)
    hwid_limit = max(1, min(10, _safe_pos_int(data.get("hwid_limit"), 2)))
    cache = request.app.get("cache")

    async with shop.db_session(request) as session:
        store_settings = await get_store_settings(session)
        is_configured = not (
            store_settings.custom_plan_price_per_gb <= 0
            and store_settings.custom_plan_price_per_day <= 0
            and store_settings.custom_plan_base_price <= 0
        )
        raw_base, volume_pct, base_price = compute_custom_plan_price(
            traffic_gb, duration_days, store_settings, hwid_limit=hwid_limit
        )
        extra_device_rate = get_extra_device_rate(store_settings)
        extra_user_pct = max(0, hwid_limit - 1) * extra_device_rate
        raw_traffic_price = traffic_gb * store_settings.custom_plan_price_per_gb
        time_price = duration_days * store_settings.custom_plan_price_per_day
        base_fee = store_settings.custom_plan_base_price
        discounted_traffic_price = int(raw_traffic_price * (100 - volume_pct) / 100)
        discounted_subtotal = discounted_traffic_price + time_price + base_fee
        hwid_cost = int(discounted_subtotal * extra_user_pct / 100)
        volume_discount_amount = max(0, raw_base - base_price)

        from bot.services.promotions import compute_effective_plan_pricing, get_active_flash_sale

        flash_sale = get_active_flash_sale(store_settings)
        loyalty = await get_user_loyalty(session, telegram_id, cache=cache)
        loyalty_pct = loyalty.get("discount_percent", 0)
        pricing = compute_effective_plan_pricing(base_price, traffic_gb, loyalty_pct, flash_sale)
        disc_amt = pricing["loyalty_discount_amount"]
        flash_amt = pricing["flash_discount_amount"]
        final_price = pricing["final_payable"]

        return web.json_response({
            "ok": True,
            "traffic_gb": traffic_gb,
            "duration_days": duration_days,
            "hwid_limit": hwid_limit,
            "extra_device_percent": extra_device_rate,
            "hwid_cost": hwid_cost,
            "raw_base_price": raw_base,
            "base_subtotal": discounted_subtotal,
            "base_price": base_price,
            "volume_discount_percent": volume_pct,
            "volume_discount_amount": volume_discount_amount,
            "loyalty_discount_percent": loyalty_pct,
            "loyalty_discount_amount": disc_amt,
            "flash_discount_percent": pricing["flash_discount_percent"],
            "flash_discount_amount": flash_amt,
            "flash_sale": flash_sale,
            "final_price": final_price,
            "is_configured": is_configured,
            "enabled": store_settings.custom_plan_enabled,
        })


async def post_user_custom_plan_purchase(request: web.Request) -> web.Response:
    """Purchase and activate a custom built plan with wallet balance."""
    shop = _shop()
    user_auth, err = shop.require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    try:
        data = await request.json()
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    is_en = resolve_tma_lang(request) == "en"
    try:
        traffic_gb = int(data.get("traffic_gb", 0) or 0)
        duration_days = int(data.get("duration_days", 0) or 0)
        hwid_limit = max(1, min(10, int(data.get("hwid_limit", 2) or 2)))
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "Invalid traffic or duration values." if is_en else "مقادیر حجم و روز نامعتبر است."}, status=400)
    account_id = data.get("account_id")
    create_new = bool(data.get("create_new"))
    custom_username = (data.get("custom_username") or "").strip() or None
    remnawave = request.app["remnawave"]
    cache = request.app.get("cache")

    _lock_stack = AsyncExitStack()
    acquired = await _lock_stack.enter_async_context(
        shop._user_action_lock(cache, telegram_id, "purchase", ttl_seconds=45)
    )
    if not acquired:
        await _lock_stack.aclose()
        return web.json_response({
            "ok": False,
            "error": "conflict",
            "message": (
                "A purchase is already in progress for this account. Please wait."
                if is_en
                else "یک عملیات خرید برای این حساب در حال انجام است. لطفاً چند لحظه صبر کنید."
            ),
        }, status=409)

    try:
        return await _post_user_custom_plan_purchase_body(
            request=request,
            user_auth=user_auth,
            telegram_id=telegram_id,
            remnawave=remnawave,
            cache=cache,
            data=data,
            traffic_gb=traffic_gb,
            duration_days=duration_days,
            hwid_limit=hwid_limit,
            account_id=account_id,
            create_new=create_new,
            custom_username=custom_username,
        )
    finally:
        await _lock_stack.aclose()


async def _post_user_custom_plan_purchase_body(
    request: web.Request,
    user_auth: dict,
    telegram_id: int,
    remnawave,
    cache,
    data: dict,
    traffic_gb: int,
    duration_days: int,
    hwid_limit: int,
    account_id,
    create_new: bool = False,
    custom_username: str | None = None,
) -> web.Response:
    shop = _shop()
    async with shop.db_session(request) as session:
        inv_err = await shop.enforce_invite_only(session, telegram_id, user_auth, remnawave=remnawave)
        if inv_err:
            return inv_err

        is_en = resolve_tma_lang(request) == "en"
        store_settings = await get_store_settings(session)
        if not store_settings.custom_plan_enabled:
            return web.json_response({"ok": False, "message": "Custom Plan builder is currently disabled." if is_en else "طراحی بسته اختصاصی در حال حاضر غیرفعال است."}, status=400)

        min_gb = max(1, int(store_settings.custom_plan_min_gb or 1))
        max_gb = max(min_gb, int(store_settings.custom_plan_max_gb or min_gb))
        min_days = max(1, int(store_settings.custom_plan_min_days or 1))
        max_days = max(min_days, int(store_settings.custom_plan_max_days or min_days))

        if traffic_gb < min_gb or traffic_gb > max_gb:
            return web.json_response({
                "ok": False,
                "message": (
                    f"Traffic must be between {min_gb} and {max_gb} GB."
                    if is_en
                    else f"حجم انتخابی باید بین {min_gb} تا {max_gb} گیگابایت باشد."
                ),
            }, status=400)

        if duration_days < min_days or duration_days > max_days:
            return web.json_response({
                "ok": False,
                "message": (
                    f"Duration must be between {min_days} and {max_days} days."
                    if is_en
                    else f"مدت زمان انتخابی باید بین {min_days} تا {max_days} روز باشد."
                ),
            }, status=400)

        if (
            store_settings.custom_plan_price_per_gb <= 0
            and store_settings.custom_plan_price_per_day <= 0
            and store_settings.custom_plan_base_price <= 0
        ):
            return web.json_response({
                "ok": False,
                "message": "Custom plan pricing has not been configured yet." if is_en else "تعرفه بسته دلخواه هنوز توسط مدیریت تنظیم نشده است.",
            }, status=400)

        _, _, base_price = compute_custom_plan_price(traffic_gb, duration_days, store_settings, hwid_limit=hwid_limit)
        if base_price <= 0:
            return web.json_response({
                "ok": False,
                "message": "Calculated custom price is invalid." if is_en else "تعرفه محاسبه شده نامعتبر است.",
            }, status=400)

        from bot.services.promotions import compute_effective_plan_pricing, get_active_flash_sale

        flash_sale = get_active_flash_sale(store_settings)
        loyalty = await get_user_loyalty(session, telegram_id, cache=cache)
        loyalty_pct = loyalty.get("discount_percent", 0)
        pricing = compute_effective_plan_pricing(base_price, traffic_gb, loyalty_pct, flash_sale)
        disc_amt = pricing["auto_discount_amount"]
        final_price = pricing["sale_price"]

        chosen_acc = None
        panel_users = filter_active_panel_users(await remnawave.get_users_by_telegram_id(telegram_id))
        if not create_new:
            if account_id:
                chosen_acc = next((u for u in panel_users if str(u.get("id")) == str(account_id)), None)
                if not chosen_acc:
                    return web.json_response({"ok": False, "message": "Selected subscription for renewal not found." if is_en else "اشتراک انتخابی جهت تمدید یافت نشد."}, status=400)
            elif len(panel_users) == 1:
                chosen_acc = panel_users[0]
            elif len(panel_users) > 1:
                return web.json_response({
                    "ok": False,
                    "error": "needs_account",
                    "message": (
                        "You have multiple active accounts. Please select an account first."
                        if is_en
                        else "شما چند اکانت فعال دارید. لطفاً ابتدا اکانت مورد نظر خود را انتخاب فرمایید."
                    ),
                    "accounts": [
                        {"id": u.get("id"), "username": u.get("username"), "status": u.get("status"), "expireAt": u.get("expireAt")}
                        for u in panel_users
                    ],
                }, status=400)

        requested_squad = data.get("squad_uuid")
        allowed_squads_cfg = parse_allowed_squad_uuids(getattr(store_settings, "custom_plan_allowed_squads", ""))
        if allowed_squads_cfg:
            if chosen_acc is not None:
                is_sq_ok = is_account_authorized_for_custom_plan(chosen_acc, store_settings)
            elif panel_users:
                is_sq_ok = any(is_account_authorized_for_custom_plan(acc, store_settings) for acc in panel_users)
            else:
                is_sq_ok = bool(requested_squad and str(requested_squad).strip())
            if not is_sq_ok:
                return web.json_response({
                    "ok": False,
                    "error": "custom_plan_unauthorized",
                    "message": (
                        "You are not authorized to access this section."
                        if is_en
                        else "شما مجاز به مشاهده و استفاده از این بخش نیستید."
                    ),
                }, status=403)

        active_account_squad = extract_account_squad_uuid(chosen_acc)
        panel_squad_uuids: set[str] | None = None
        if requested_squad is not None and str(requested_squad).strip():
            try:
                available_squads = await remnawave.get_internal_squads() or []
                panel_squad_uuids = {
                    str(sq.get("uuid") or sq.get("id")).strip()
                    for sq in available_squads
                    if isinstance(sq, dict) and (sq.get("uuid") or sq.get("id"))
                }
            except Exception as exc:
                logger.warning("Could not validate squad_uuid against Remnawave: %s", exc)
                panel_squad_uuids = set()

        target_squad, squad_err = resolve_custom_plan_squad(
            requested_squad,
            store_settings,
            active_account_squad=active_account_squad,
            panel_squad_uuids=panel_squad_uuids,
        )
        if squad_err == "squad_not_allowed":
            return web.json_response({
                "ok": False,
                "error": "squad_not_allowed",
                "message": (
                    "The selected server group (squad) is not enabled for custom plans. Please consult the admin before purchasing."
                    if is_en
                    else "اسکواد انتخاب‌شده برای بسته اختصاصی مجاز نیست. لطفاً پیش از خرید با ادمین مشورت و هماهنگی کنید."
                ),
            }, status=403)
        if squad_err == "squad_not_found":
            return web.json_response({
                "ok": False,
                "error": "squad_not_found",
                "message": (
                    "Selected server group (squad) was not found."
                    if is_en
                    else "اسکواد انتخاب‌شده در پنل یافت نشد."
                ),
            }, status=400)

        custom_svc = SimpleNamespace(
            id=None,
            name="Custom Plan" if is_en else "بسته دلخواه",
            price=base_price,
            duration_days=duration_days,
            traffic_gb=traffic_gb,
            hwid_limit=hwid_limit,
            squad_uuid=target_squad,
            badge="custom",
            traffic_strategy="NO_RESET",
            max_purchases=None,
            purchases_count=0,
        )

        bot = request.app.get("bot")
        session_factory = request.app.get("session_factory")

        result = await shop.execute_purchase(
            remnawave=remnawave,
            session=session,
            service=custom_svc,
            telegram_id=telegram_id,
            chosen_account=chosen_acc,
            create_new=create_new,
            discount_amount=disc_amt,
            bot=bot,
            session_factory=session_factory,
            cache=cache,
            custom_username=custom_username,
        )

        if not result.ok:
            await session.rollback()
            if result.kind == "insufficient":
                return web.json_response({
                    "ok": False,
                    "error": "insufficient_balance",
                    "needed": final_price,
                    "current": result.new_balance,
                    "message": "Insufficient wallet balance." if is_en else "موجودی کیف پول شما کافی نیست.",
                }, status=400)
            if result.kind == "needs_account":
                return web.json_response({
                    "ok": False,
                    "error": "needs_account",
                    "message": "Please select an account first." if is_en else "شما چند اکانت فعال دارید. لطفاً ابتدا اکانت مورد نظر خود را انتخاب فرمایید.",
                    "accounts": [
                        {"id": u.get("id"), "username": u.get("username"), "status": u.get("status"), "expireAt": u.get("expireAt")}
                        for u in (panel_users or [])
                    ],
                }, status=400)
            if result.kind in ("username_invalid", "username_taken"):
                return web.json_response({
                    "ok": False,
                    "error": result.kind,
                    "message": result.message or ("Selected username is invalid or unavailable." if is_en else "نام کاربری انتخابی معتبر یا در دسترس نیست."),
                }, status=400)
            if result.kind in ("failed", "error") or not result.message:
                bot = request.app.get("bot")
                if bot:
                    try:
                        from bot.services.error_reporter import report_error
                        await report_error(
                            bot,
                            session_factory=session_factory,
                            session=session,
                            exc=f"custom_plan_purchase_failed: {result.kind or 'unknown'}",
                            context=f"Custom Plan Purchase (u={telegram_id}, gb={traffic_gb}, days={duration_days})",
                            user_id=telegram_id,
                        )
                    except Exception as rep_err:
                        logger.warning("Failed to report custom plan purchase error: %s", rep_err)
            err_msg = result.message or ("Failed to purchase custom plan." if is_en else "خطا در خرید بسته اختصاصی.")
            return web.json_response({"ok": False, "message": err_msg}, status=400)

        await session.commit()

        bot = request.app.get("bot")
        if bot:
            try:
                from bot.db.repositories.user_repo import UserRepository
                from bot.services.purchases import maybe_reward_referrer as _maybe_reward_referrer
                from bot.services.purchases import notify_admin as _notify_admin
                db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
                if db_user:
                    await _maybe_reward_referrer(bot, session, remnawave, db_user, paid_amount=final_price, cache=cache)
                    user_full_name = user_auth.get("first_name", "")
                    if user_auth.get("last_name"):
                        user_full_name += f" {user_auth.get('last_name')}"
                    await _notify_admin(
                        bot, db_user, custom_svc, result, session,
                        discount_amount=0,
                        loyalty_discount_amount=disc_amt,
                        full_name=user_full_name or None,
                    )
            except Exception as exc:
                logger.warning("TMA custom plan purchase post-actions failed: %s", exc)

        if cache:
            await shop._invalidate_user_caches(cache, telegram_id)

        return web.json_response({
            "ok": True,
            "message": "Your custom plan has been activated!" if is_en else "بسته دلخواه شما با موفقیت فعال شد!",
            "subscription_url": result.subscription_url,
            "new_balance": result.new_balance,
            "service_name": custom_svc.name,
            "traffic_gb": traffic_gb,
            "duration_days": duration_days,
            "final_price": final_price,
            "effective_price": final_price,
            "panel_username": getattr(result, "panel_username", None),
            "order_id": result.order_id,
            "squad_changed": getattr(result, "squad_changed", False),
        })
