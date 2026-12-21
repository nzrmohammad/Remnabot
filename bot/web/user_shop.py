"""TMA User Shop, Purchase, Subscriptions, Devices, and Lucky Wheel endpoints."""
import logging
import re
from contextlib import AsyncExitStack

from aiohttp import web

from bot.db.models import Service
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import normalize_lang, t
from bot.services.loyalty import get_user_loyalty
from bot.services.purchases import execute_purchase, filter_active_panel_users
from bot.web.cache import FastCache, invalidate_user_cache, user_action_lock
from bot.web.user_common import db_session, enforce_invite_only, require_user, resolve_tma_lang
from bot.web.user_shop_custom import (
    compute_custom_plan_price,
    get_extra_device_rate,
    post_user_custom_plan_calculate,
    post_user_custom_plan_purchase,
)
from bot.web.user_shop_gifts import (
    get_user_gifts_history,
    post_user_claim_gift,
    post_user_create_gift,
)
from bot.web.user_shop_invoice import (
    _decode_optional_invoice_image,
    get_user_invoice,
    post_user_easter_egg,
    post_user_profile_completion_reward,
    post_user_send_invoice_telegram,
)

logger = logging.getLogger(__name__)


async def _invalidate_user_caches(cache, telegram_id: int) -> None:
    await invalidate_user_cache(cache, telegram_id)


_user_action_lock = user_action_lock


async def post_user_spin(request: web.Request) -> web.Response:
    """Handle Lucky Wheel spin with anti-cheat, streak bonuses, referral tickets and prize allocation."""
    user_auth, err = require_user(request)
    if err:
        return err

    req_lang = normalize_lang(request.query.get("lang") or user_auth.get("language_code"))
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "error": t(req_lang, "spin_preview_blocked")},
            status=400,
        )

    telegram_id = int(user_auth["id"])
    cache: FastCache = request.app["cache"]

    async with _user_action_lock(cache, telegram_id, "spin", ttl_seconds=30) as acquired:
        if not acquired:
            return web.json_response(
                {"ok": False, "error": t(req_lang, "spin_rate_limited")},
                status=429,
            )
        return await _do_user_spin(request, telegram_id, cache, user_auth=user_auth, req_lang=req_lang)


async def _do_user_spin(
    request: web.Request,
    telegram_id: int,
    cache: FastCache,
    user_auth: dict | None = None,
    req_lang: str | None = None,
) -> web.Response:
    from bot.services.wheel_service import execute_lucky_wheel_spin

    resolved_lang = req_lang or resolve_tma_lang(request)
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    if not isinstance(body, dict):
        body = {}
    use_ticket_req = bool(body.get("use_ticket") or request.query.get("use_ticket") in ("1", "true", "True"))

    settings = request.app.get("settings")
    tz_name = getattr(settings, "TIMEZONE", "Asia/Tehran")
    remnawave = request.app["remnawave"]
    bot = request.app.get("bot")

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth or {}, remnawave=remnawave)
        if inv_err:
            return inv_err

        result = await execute_lucky_wheel_spin(
            session=session,
            remnawave=remnawave,
            cache=cache,
            bot=bot,
            telegram_id=telegram_id,
            use_ticket=use_ticket_req,
            tz_name=tz_name,
            lang=resolved_lang,
        )

    if not result.get("ok"):
        status_code = 403 if result.get("code") == "channel_required" else 400
        return web.json_response(result, status=status_code)

    chosen = result["prize"]
    applied = result["applied"]

    if bot:
        try:
            from bot.db.repositories.report_repo import ReportRepository
            async with db_session(request) as s_notify:
                rep_repo = ReportRepository(s_notify)
                rep_prefs = await rep_repo.get_settings(telegram_id)
                from bot.services.menu import is_clean_scope_enabled

                clean_reports_on = is_clean_scope_enabled(rep_prefs, "wheel")
                old_wheel_msg_id = rep_prefs.last_wheel_message_id

                if clean_reports_on and old_wheel_msg_id:
                    try:
                        await bot.delete_message(chat_id=telegram_id, message_id=old_wheel_msg_id)
                    except Exception:
                        pass
                    rep_prefs.last_wheel_message_id = None

                if applied and chosen.get("type") not in ("blank", "again"):
                    spin_user = await UserRepository(s_notify).get_by_telegram_id(telegram_id)
                    u_lang = normalize_lang(getattr(spin_user, "language", None) or (user_auth or {}).get("language_code"))
                    if chosen.get("type") == "coupon":
                        msg_text = t(u_lang, "wheel_prize_coupon_msg", code=chosen.get("code"))
                    else:
                        msg_text = t(u_lang, "wheel_prize_direct_msg", name=chosen.get("name", ""))
                    sent_msg = await bot.send_message(
                        telegram_id,
                        msg_text,
                        parse_mode="HTML",
                    )
                    if clean_reports_on and sent_msg:
                        rep_prefs.last_wheel_message_id = sent_msg.message_id

                await s_notify.commit()
        except Exception:
            pass

    return web.json_response({
        "ok": True,
        "prize": chosen,
        "applied": applied,
        "streak": result["streak"],
        "streak_multiplier": result["streak_multiplier"],
        "spin_tickets": result["spin_tickets"],
        "used_ticket": result["used_ticket"],
    })


def _select_panel_account(panel_users: list[dict], account_id: object) -> dict | None:
    """Resolve explicit account id/uuid within user's panel accounts, defaulting to primary when omitted."""
    if account_id is not None and str(account_id).strip():
        wanted = str(account_id).strip()
        for acc in panel_users:
            if str(acc.get("id") or "") == wanted or str(acc.get("uuid") or "") == wanted:
                return acc
        return None
    return panel_users[0]


async def post_user_revoke_sub(request: web.Request) -> web.Response:
    """Revoke and generate a fresh subscription URL for user."""
    user_auth, err = require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "error": "This action is only available inside Telegram." if is_en else "این عملیات فقط در محیط رسمی تلگرام امکان‌پذیر است."},
            status=400,
        )

    telegram_id = int(user_auth["id"])
    data = {}
    try:
        data = await request.json()
    except Exception:
        pass
    if not isinstance(data, dict):
        data = {}

    remnawave = request.app["remnawave"]
    panel_users = await remnawave.get_users_by_telegram_id(telegram_id)
    if not panel_users:
        return web.json_response(
            {"ok": False, "error": "No active subscription found." if is_en else "سرویس فعالی یافت نشد."},
            status=404,
        )

    account_id = data.get("account_id") or data.get("panel_user_id")
    target_user = _select_panel_account(panel_users, account_id) or panel_users[0]
    primary_id = target_user.get("id") or target_user.get("uuid")
    user_uuid = target_user.get("uuid")
    if user_uuid:
        revoked = await remnawave.revoke_user_subscription(primary_id, user_uuid=user_uuid)
    else:
        revoked = await remnawave.revoke_user_subscription(primary_id)
    if not revoked:
        from bot.services.error_reporter import attach_request_error

        attach_request_error(
            request,
            f"revoke_user_subscription returned falsy for user={telegram_id} primary_id={primary_id}",
        )
        return web.json_response(
            {"ok": False, "error": "Failed to revoke subscription link." if is_en else "خطا در تغییر لینک اشتراک."},
            status=500,
        )

    cache: FastCache = request.app["cache"]
    await _invalidate_user_caches(cache, telegram_id)

    new_sub_url = revoked.get("subscriptionUrl") or revoked.get("subscription_url") or ""
    if not new_sub_url:
        fresh_users = await remnawave.get_users_by_telegram_id(telegram_id) or []
        if fresh_users:
            matched_fresh = _select_panel_account(fresh_users, account_id or primary_id) or fresh_users[0]
            new_sub_url = matched_fresh.get("subscriptionUrl") or matched_fresh.get("subscription_url") or ""
    return web.json_response({
        "ok": True,
        "subscription_url": new_sub_url,
    })


async def post_user_kill_device(request: web.Request) -> web.Response:
    """Disconnect a specific HWID session for the user."""
    user_auth, err = require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "error": "This action is only available inside Telegram." if is_en else "این عملیات فقط در محیط رسمی تلگرام امکان‌پذیر است."},
            status=400,
        )

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    hwid = body.get("hwid")
    if not hwid:
        return web.json_response(
            {"ok": False, "error": "Device ID (HWID) is required." if is_en else "شناسه دستگاه (HWID) الزامی است."},
            status=400,
        )

    telegram_id = int(user_auth["id"])
    remnawave = request.app["remnawave"]
    panel_users = await remnawave.get_users_by_telegram_id(telegram_id)
    if not panel_users:
        return web.json_response(
            {"ok": False, "error": "No active subscription found." if is_en else "سرویس فعالی یافت نشد."},
            status=404,
        )

    account_id = body.get("account_id") or body.get("panel_user_id")
    target_user = _select_panel_account(panel_users, account_id)
    if target_user is None:
        return web.json_response(
            {"ok": False, "error": "Selected account not found." if is_en else "اکانت انتخاب‌شده یافت نشد."},
            status=404,
        )

    primary_id = target_user.get("id") or target_user.get("uuid")
    success = await remnawave.delete_hwid_device(primary_id, hwid)

    cache: FastCache = request.app["cache"]
    await _invalidate_user_caches(cache, telegram_id)

    return web.json_response({"ok": bool(success)})


async def post_user_validate_coupon(request: web.Request) -> web.Response:
    """Validate a discount coupon code for authenticated user."""
    user_auth, err = require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    code = (body.get("code") or "").strip()
    if not code:
        return web.json_response({"ok": False, "message": "Promo code is required." if is_en else "کد تخفیف الزامی است."}, status=400)
    if not re.match(r"^[A-Za-z0-9_-]{3,32}$", code):
        return web.json_response({"ok": False, "message": "Invalid promo code format." if is_en else "فرمت کد تخفیف نامعتبر است."}, status=400)

    telegram_id = int(user_auth["id"])
    from bot.db.repositories.coupon_repo import CouponRepository

    async with db_session(request) as session:
        coupon_repo = CouponRepository(session)
        is_valid, err_key, _discount_amount = await coupon_repo.validate_coupon(
            code=code,
            telegram_id=telegram_id,
            price=0,
        )
        if not is_valid:
            err_map = (
                {
                    "coupon_not_found": "Promo code not found.",
                    "coupon_inactive": "This promo code is currently inactive.",
                    "coupon_expired": "This promo code has expired.",
                    "coupon_limit_reached": "Promo code usage limit reached.",
                    "coupon_already_used": "You have already used this promo code.",
                    "coupon_is_voucher": "This is a wallet voucher code; redeem it in Wallet.",
                    "coupon_not_yours": "This promo code was issued for another user.",
                }
                if is_en
                else {
                    "coupon_not_found": "کد تخفیف وارد شده یافت نشد.",
                    "coupon_inactive": "این کد تخفیف در حال حاضر غیرفعال است.",
                    "coupon_expired": "مهلت استفاده از این کد تخفیف به پایان رسیده است.",
                    "coupon_limit_reached": "ظرفیت استفاده از این کد تخفیف تکمیل شده است.",
                    "coupon_already_used": "شما قبلاً از این کد تخفیف استفاده کرده‌اید.",
                    "coupon_is_voucher": "این کد یک کارت شارژ است و باید در بخش شارژ کیف‌پول استفاده شود.",
                    "coupon_not_yours": "این کد تخفیف اختصاصاً برای کاربر دیگری صادر شده است.",
                }
            )
            msg = err_map.get(err_key, "Invalid promo code." if is_en else "کد تخفیف نامعتبر است.")
            return web.json_response({"ok": False, "message": msg}, status=400)

        coupon = await coupon_repo.get_by_code(code)
        return web.json_response({
            "ok": True,
            "data": {
                "code": coupon.code,
                "discount_percent": coupon.discount_percent or 0,
                "discount_amount": coupon.discount_amount or 0,
            },
        })


async def post_user_purchase(request: web.Request) -> web.Response:
    """Execute purchase/renewal using user wallet balance directly from TMA."""
    user_auth, err = require_user(request)
    if err:
        return err

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    is_en = resolve_tma_lang(request) == "en"
    service_id = body.get("service_id")
    coupon_code = (body.get("coupon_code") or "").strip().upper() or None
    account_id = body.get("account_id")
    create_new = bool(body.get("create_new"))
    custom_username = (body.get("custom_username") or "").strip() or None
    if coupon_code and not re.match(r"^[A-Za-z0-9_-]{3,32}$", coupon_code):
        return web.json_response({"ok": False, "message": "Invalid promo code format." if is_en else "فرمت کد تخفیف نامعتبر است."}, status=400)

    if not service_id:
        return web.json_response({"ok": False, "message": "Plan ID is required." if is_en else "شناسه بسته الزامی است."}, status=400)

    telegram_id = int(user_auth["id"])
    remnawave = request.app["remnawave"]
    cache: FastCache = request.app["cache"]

    _lock_stack = AsyncExitStack()
    acquired = await _lock_stack.enter_async_context(
        _user_action_lock(cache, telegram_id, "purchase", ttl_seconds=45)
    )
    if not acquired:
        await _lock_stack.aclose()
        return web.json_response({
            "ok": False,
            "error": "conflict",
            "message": (
                "A purchase is already in progress for this account. Please wait a moment."
                if is_en
                else "یک عملیات خرید برای این حساب در حال انجام است. لطفاً چند لحظه صبر کنید."
            ),
        }, status=409)

    try:
        return await _post_user_purchase_body(
            request=request,
            user_auth=user_auth,
            telegram_id=telegram_id,
            remnawave=remnawave,
            cache=cache,
            service_id=service_id,
            coupon_code=coupon_code,
            account_id=account_id,
            create_new=create_new,
            custom_username=custom_username,
        )
    finally:
        await _lock_stack.aclose()


async def _post_user_purchase_body(
    request: web.Request,
    user_auth: dict,
    telegram_id: int,
    remnawave,
    cache: FastCache,
    service_id,
    coupon_code: str | None,
    account_id,
    create_new: bool = False,
    custom_username: str | None = None,
) -> web.Response:
    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=remnawave)
        if inv_err:
            return inv_err

        is_en = resolve_tma_lang(request) == "en"
        try:
            s_id = int(service_id)
        except (ValueError, TypeError):
            return web.json_response({"ok": False, "message": "Invalid plan ID." if is_en else "شناسه بسته نامعتبر است."}, status=400)

        service = await session.get(Service, s_id)
        if not service or not service.is_active or (service.max_purchases and (service.purchases_count or 0) >= service.max_purchases):
            return web.json_response({
                "ok": False,
                "message": "Plan not found, inactive, or sold out." if is_en else "بسته مورد نظر یافت نشد، منقضی شده یا سقف فروش آن تکمیل شده است.",
            }, status=404)

        from bot.db.repositories.coupon_repo import CouponRepository
        coupon_repo = CouponRepository(session)
        discount_amount = 0
        coupon_obj = None
        if coupon_code:
            is_valid, _, disc = await coupon_repo.validate_coupon(coupon_code, telegram_id, price=service.price)
            if not is_valid:
                return web.json_response({
                    "ok": False,
                    "message": "Promo code is invalid or expired." if is_en else "کد تخفیف وارد شده معتبر نیست یا منقضی شده است.",
                }, status=400)
            discount_amount = disc
            coupon_obj = await coupon_repo.get_by_code(coupon_code)

        chosen_acc = None
        panel_users = filter_active_panel_users(await remnawave.get_users_by_telegram_id(telegram_id))
        if not create_new:
            if account_id:
                chosen_acc = next((u for u in panel_users if str(u.get("id")) == str(account_id)), None)
                if not chosen_acc:
                    return web.json_response({
                        "ok": False,
                        "message": "Selected account is invalid or does not belong to you." if is_en else "شناسه اکانت انتخاب‌شده نامعتبر است یا متعلق به شما نیست.",
                    }, status=400)
            elif len(panel_users) == 1:
                chosen_acc = panel_users[0]
            elif len(panel_users) > 1:
                return web.json_response({
                    "ok": False,
                    "error": "needs_account",
                    "message": (
                        "You have multiple active accounts. Please select which account to buy or renew for."
                        if is_en
                        else "شما چند اکانت فعال دارید. لطفاً ابتدا اکانت مورد نظر خود را جهت خرید یا تمدید انتخاب فرمایید."
                    ),
                    "accounts": [
                        {"id": u.get("id"), "username": u.get("username"), "status": u.get("status"), "expireAt": u.get("expireAt")}
                        for u in panel_users
                    ],
                }, status=400)

        bot = request.app.get("bot")
        session_factory = request.app.get("session_factory")

        from bot.services.app_settings import get_store_settings
        from bot.services.promotions import compute_effective_plan_pricing, get_active_flash_sale

        store_settings = await get_store_settings(session)
        flash_sale = get_active_flash_sale(store_settings)
        loyalty_info = await get_user_loyalty(session, telegram_id, cache=cache)
        loyalty_disc_pct = loyalty_info.get("discount_percent", 0)
        pricing = compute_effective_plan_pricing(
            service.price,
            getattr(service, "traffic_gb", 0),
            loyalty_disc_pct,
            flash_sale,
            coupon_discount=discount_amount,
        )
        loyalty_disc_amount = pricing["auto_discount_amount"]
        total_discount = pricing["total_discount_amount"]

        result = await execute_purchase(
            remnawave=remnawave,
            session=session,
            service=service,
            telegram_id=telegram_id,
            chosen_account=chosen_acc,
            create_new=create_new,
            discount_amount=total_discount,
            coupon_code=coupon_code,
            bot=bot,
            session_factory=session_factory,
            cache=cache,
            coupon_discount_amount=discount_amount,
            custom_username=custom_username,
        )

        effective_price = max(0, service.price - total_discount)
        if not result.ok:
            await session.rollback()
            if result.kind == "insufficient":
                return web.json_response({
                    "ok": False,
                    "error": "insufficient_balance",
                    "needed": effective_price,
                    "current": result.new_balance,
                    "message": "Insufficient wallet balance." if is_en else "موجودی کیف پول شما کافی نیست.",
                }, status=400)
            if result.kind == "coupon_exhausted":
                return web.json_response({
                    "ok": False,
                    "error": "coupon_exhausted",
                    "message": "Promo code usage limit reached or already used." if is_en else "کد تخفیف به حداکثر سقف مجاز استفاده رسیده است یا قبلاً استفاده شده است.",
                }, status=400)
            if result.kind == "conflict":
                return web.json_response({
                    "ok": False,
                    "error": "conflict",
                    "message": "A purchase is already in progress for this account. Please wait." if is_en else "یک عملیات خرید برای این حساب در حال انجام است. لطفاً چند لحظه صبر کنید.",
                }, status=409)
            if result.kind == "maintenance":
                return web.json_response({
                    "ok": False,
                    "message": "Shop is currently under maintenance." if is_en else "فروشگاه در حال حاضر در دست تعمیر و به‌روزرسانی است.",
                }, status=503)
            if result.kind == "needs_account":
                return web.json_response({
                    "ok": False,
                    "error": "needs_account",
                    "message": "Please select an account to renew." if is_en else "لطفاً حساب کاربری مورد نظر جهت تمدید را انتخاب نمایید.",
                }, status=400)
            if result.kind == "needs_active_sub":
                return web.json_response({
                    "ok": False,
                    "error": "needs_active_sub",
                    "message": "An active subscription is required to purchase data/time add-ons." if is_en else "برای خرید بسته افزایش حجم یا افزایش زمان، داشتن یک اشتراک فعال الزامی است.",
                }, status=400)
            if result.kind in ("username_invalid", "username_taken"):
                return web.json_response({
                    "ok": False,
                    "error": result.kind,
                    "message": result.message or ("Selected username is invalid or unavailable." if is_en else "نام کاربری انتخابی معتبر یا در دسترس نیست."),
                }, status=400)
            if result.kind == "squad_mismatch":
                return web.json_response({
                    "ok": False,
                    "error": "squad_mismatch",
                    "message": "This add-on plan is incompatible with your active server group." if is_en else "این بسته افزایشی با نوع سرویس و سرورهای فعال شما سازگار نیست.",
                }, status=400)

            logger.error("Purchase failed for user %s, service %s, result_kind: %s", telegram_id, service_id, result.kind)
            if bot and session_factory:
                try:
                    from bot.services.error_reporter import report_error
                    await report_error(
                        bot,
                        session_factory,
                        f"purchase_failed:{result.kind}",
                        context=f"Purchase u={telegram_id} svc={service.id} price={effective_price}",
                        user_id=telegram_id,
                    )
                except Exception:
                    pass
            return web.json_response({
                "ok": False,
                "message": "Panel server error while activating service." if is_en else "خطا در ارتباط با سرور پنل جهت فعال‌سازی سرویس.",
            }, status=500)

        await session.commit()

        bot = request.app.get("bot")
        if bot:
            try:
                from bot.services.purchases import maybe_reward_referrer as _maybe_reward_referrer
                from bot.services.purchases import notify_admin as _notify_admin
                db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
                if db_user:
                    await _maybe_reward_referrer(bot, session, remnawave, db_user, paid_amount=effective_price, cache=cache)
                    user_full_name = user_auth.get("first_name", "")
                    if user_auth.get("last_name"):
                        user_full_name += f" {user_auth.get('last_name')}"
                    await _notify_admin(
                        bot, db_user, service, result, session,
                        coupon_code=coupon_code if coupon_obj else None,
                        discount_amount=discount_amount,
                        loyalty_discount_amount=loyalty_disc_amount,
                        full_name=user_full_name or None,
                    )
            except Exception as exc:
                logger.warning("TMA purchase post-actions failed: %s", exc)

        await _invalidate_user_caches(cache, telegram_id)

        return web.json_response({
            "ok": True,
            "message": (
                ("Service upgraded to new server group!" if getattr(result, "squad_changed", False) else "Service activated / renewed successfully!")
                if is_en
                else ("سرویس با موفقیت به دسته جدید ارتقا یافت!" if getattr(result, "squad_changed", False) else "سرویس با موفقیت فعال / تمدید شد!")
            ),
            "subscription_url": result.subscription_url,
            "new_balance": result.new_balance,
            "service_name": service.name,
            "traffic_gb": service.traffic_gb,
            "duration_days": service.duration_days,
            "panel_username": result.panel_username,
            "order_id": result.order_id,
            "effective_price": effective_price,
            "squad_changed": getattr(result, "squad_changed", False),
        })


__all__ = [
    "_decode_optional_invoice_image",
    "_do_user_spin",
    "_invalidate_user_caches",
    "_post_user_purchase_body",
    "_select_panel_account",
    "_user_action_lock",
    "compute_custom_plan_price",
    "get_extra_device_rate",
    "get_user_gifts_history",
    "get_user_invoice",
    "post_user_claim_gift",
    "post_user_create_gift",
    "post_user_custom_plan_calculate",
    "post_user_custom_plan_purchase",
    "post_user_easter_egg",
    "post_user_profile_completion_reward",
    "post_user_kill_device",
    "post_user_purchase",
    "post_user_revoke_sub",
    "post_user_send_invoice_telegram",
    "post_user_spin",
    "post_user_validate_coupon",
]
