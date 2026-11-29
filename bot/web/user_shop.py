from bot.web.user_common import db_session, enforce_invite_only, require_user, resolve_tma_lang

"""TMA User Shop, Purchase, Subscriptions, Devices, and Lucky Wheel endpoints."""
import base64
import json
import logging
import re
from contextlib import AsyncExitStack

from aiogram import Bot
from aiohttp import web
from sqlalchemy import func, select, update

from bot.db.models import AdminLog, Service, User
from bot.db.repositories.coupon_repo import CouponRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import normalize_lang, t
from bot.services.app_settings import (
    StoreSettings,
    extract_account_squad_uuid,
    get_store_settings,
    is_account_authorized_for_custom_plan,
    parse_allowed_squad_uuids,
    resolve_custom_plan_squad,
)
from bot.services.gift_service import claim_gift, create_gift, get_user_gifts
from bot.services.invoice_service import get_order_invoice_data, send_invoice_to_telegram
from bot.services.loyalty import apply_loyalty_discount, get_user_loyalty
from bot.services.purchases import execute_purchase, filter_active_panel_users
from bot.web.cache import FastCache, invalidate_user_cache, user_action_lock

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
        return await _do_user_spin(request, telegram_id, cache, user_auth=user_auth)


async def _do_user_spin(
    request: web.Request,
    telegram_id: int,
    cache: FastCache,
    user_auth: dict | None = None,
) -> web.Response:
    from bot.services.wheel_service import execute_lucky_wheel_spin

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
        )

    if not result.get("ok"):
        status_code = 403 if result.get("code") == "channel_required" else 400
        return web.json_response(result, status=status_code)

    chosen = result["prize"]
    applied = result["applied"]

    # Notify via Telegram bot if winning and clean previous wheel messages if clean_reports is active
    if bot:
        try:
            from bot.db.repositories.report_repo import ReportRepository
            async with db_session(request) as s_notify:
                rep_repo = ReportRepository(s_notify)
                rep_prefs = await rep_repo.get_settings(telegram_id)
                clean_reports_on = getattr(rep_prefs, "clean_reports", True)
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
        return web.json_response(
            {"ok": False, "error": "Failed to revoke subscription link." if is_en else "خطا در تغییر لینک اشتراک."},
            status=500,
        )

    # Invalidate cache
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

    # Invalidate cache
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
        is_valid, err_key, discount_amount = await coupon_repo.validate_coupon(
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
            }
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

        coupon_repo = CouponRepository(session)
        discount_amount = 0
        coupon_obj = None
        if coupon_code:
            is_valid, _, disc = await coupon_repo.validate_coupon(coupon_code, telegram_id, price=service.price)
            if not is_valid:
                return web.json_response({
                    "ok": False,
                    "message": "Promo code is invalid or expired." if is_en else "کد تخفیف وارد شده معتبر نیست یا منقضی شده است."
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
            else:
                if len(panel_users) == 1:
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
                            {
                                "id": u.get("id"),
                                "username": u.get("username"),
                                "status": u.get("status"),
                                "expireAt": u.get("expireAt"),
                            }
                            for u in panel_users
                        ],
                    }, status=400)

        bot = request.app.get("bot")
        session_factory = request.app.get("session_factory")

        loyalty_info = await get_user_loyalty(session, telegram_id, cache=cache)
        loyalty_disc_pct = loyalty_info.get("discount_percent", 0)
        loyalty_disc_amount, _ = apply_loyalty_discount(service.price, loyalty_disc_pct)
        total_discount = min(service.price, discount_amount + loyalty_disc_amount)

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
            elif result.kind == "coupon_exhausted":
                return web.json_response({
                    "ok": False,
                    "error": "coupon_exhausted",
                    "message": "Promo code usage limit reached or already used." if is_en else "کد تخفیف به حداکثر سقف مجاز استفاده رسیده است یا قبلاً استفاده شده است.",
                }, status=400)
            elif result.kind == "conflict":
                return web.json_response({
                    "ok": False,
                    "error": "conflict",
                    "message": "A purchase is already in progress for this account. Please wait." if is_en else "یک عملیات خرید برای این حساب در حال انجام است. لطفاً چند لحظه صبر کنید.",
                }, status=409)
            elif result.kind == "maintenance":
                return web.json_response({
                    "ok": False,
                    "message": "Shop is currently under maintenance." if is_en else "فروشگاه در حال حاضر در دست تعمیر و به‌روزرسانی است.",
                }, status=503)
            elif result.kind == "needs_account":
                return web.json_response({
                    "ok": False,
                    "error": "needs_account",
                    "message": "Please select an account to renew." if is_en else "لطفاً حساب کاربری مورد نظر جهت تمدید را انتخاب نمایید.",
                }, status=400)
            elif result.kind == "needs_active_sub":
                return web.json_response({
                    "ok": False,
                    "error": "needs_active_sub",
                    "message": "An active subscription is required to purchase data/time add-ons." if is_en else "برای خرید بسته افزایش حجم یا افزایش زمان، داشتن یک اشتراک فعال الزامی است.",
                }, status=400)
            elif result.kind in ("username_invalid", "username_taken"):
                return web.json_response({
                    "ok": False,
                    "error": result.kind,
                    "message": result.message or ("Selected username is invalid or unavailable." if is_en else "نام کاربری انتخابی معتبر یا در دسترس نیست."),
                }, status=400)
            elif result.kind == "squad_mismatch":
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
                from bot.db.repositories.user_repo import UserRepository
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


async def post_user_create_gift(request: web.Request) -> web.Response:
    """Create a gift card / voucher (Balance or Service) with atomic balance deduction."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "message": "فرمت داده نامعتبر است."}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"ok": False, "message": "فرمت داده نامعتبر است."}, status=400)
    delivery_type = data.get("delivery_type", "LINK")
    gift_type = data.get("gift_type", "BALANCE")
    try:
        amount = int(data.get("amount", 0) or 0)
        service_id = int(data.get("service_id")) if data.get("service_id") else None
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "مقادیر عددی نامعتبر هستند."}, status=400)
    receiver_target = data.get("receiver_target") or data.get("receiver")
    message = data.get("message")
    bot = request.app.get("bot")
    bot_username = getattr(getattr(bot, "_me", None), "username", "") if bot else ""
    cache = request.app.get("cache")

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        sender_full_name = user_auth.get("first_name", "")
        if user_auth.get("last_name"):
            sender_full_name += f" {user_auth.get('last_name')}"
        sender_full_name = sender_full_name.strip() or user_auth.get("username") or "کاربر"

        res = await create_gift(
            session=session,
            sender_telegram_id=telegram_id,
            sender_name=sender_full_name,
            delivery_type=delivery_type,
            gift_type=gift_type,
            amount=amount,
            service_id=service_id,
            receiver_target=receiver_target,
            message=message,
            bot=bot,
            bot_username=bot_username,
            cache=cache,
        )
        if not res.get("ok"):
            return web.json_response(res, status=400)
        if cache:
            await _invalidate_user_caches(cache, telegram_id)
        return web.json_response(res)


async def post_user_claim_gift(request: web.Request) -> web.Response:
    """Claim a gift card by code in TMA."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    try:
        data = await request.json()
    except Exception:
        return web.json_response({"ok": False, "message": "فرمت داده نامعتبر است."}, status=400)
    if not isinstance(data, dict):
        return web.json_response({"ok": False, "message": "فرمت داده نامعتبر است."}, status=400)
    code = (data.get("code") or "").strip()
    if not code:
        return web.json_response({"ok": False, "message": "کد هدیه الزامی است."}, status=400)

    bot = request.app.get("bot")
    remnawave = request.app.get("remnawave")
    session_factory = request.app.get("session_factory")
    cache = request.app.get("cache")

    async with db_session(request) as session:
        res = await claim_gift(
            session=session,
            code=code,
            claimer_telegram_id=telegram_id,
            claimer_username=user_auth.get("username"),
            remnawave=remnawave,
            bot=bot,
            session_factory=session_factory,
            cache=cache,
        )
        if not res.get("ok"):
            return web.json_response(res, status=400)
        if cache:
            await _invalidate_user_caches(cache, telegram_id)
        return web.json_response(res)


async def get_user_gifts_history(request: web.Request) -> web.Response:
    """Return sent and received gift cards history for user."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    bot = request.app.get("bot")
    bot_username = getattr(getattr(bot, "_me", None), "username", "") if bot else ""
    async with db_session(request) as session:
        gifts = await get_user_gifts(session, telegram_id, bot_username=bot_username)
        return web.json_response({"ok": True, "gifts": gifts})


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
    """Calculate (raw_base_price, volume_discount_percent, discounted_base_price).

    Implements tiered volume pricing (مدل پلکانی):
    - Higher traffic = lower rate per GB.
    - Default tiers: 1-50 GB: 0%, 51-100 GB: 10%, 101-200 GB: 20%, >200 GB: 30%.
    - Can be customized via store_settings.custom_plan_volume_tiers_json.
    - Concurrent users (hwid_limit) scales base price dynamically (+15% per extra user beyond 1).
    """
    raw_traffic_price = traffic_gb * store_settings.custom_plan_price_per_gb
    time_price = duration_days * store_settings.custom_plan_price_per_day
    base_fee = store_settings.custom_plan_base_price

    volume_pct = 0
    tiers_json = getattr(store_settings, "custom_plan_volume_tiers_json", "")
    if tiers_json:
        try:
            tiers = json.loads(tiers_json)
            if isinstance(tiers, list):
                for t in tiers:
                    min_g = int(t.get("min_gb", 0))
                    max_g = int(t.get("max_gb", 999999))
                    pct = int(t.get("discount_percent", 0))
                    if min_g <= traffic_gb <= max_g:
                        volume_pct = max(0, min(100, pct))
                        break
        except Exception:
            pass

    # Default slabs if not customized in settings:
    # 1-50 GB: 0%, 51-100 GB: 10%, 101-200 GB: 20%, > 200 GB: 30%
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
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    try:
        data = await request.json()
    except Exception:
        data = {}
    if not isinstance(data, dict):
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

    async with db_session(request) as session:
        store_settings = await get_store_settings(session)
        is_configured = not (
            store_settings.custom_plan_price_per_gb <= 0
            and store_settings.custom_plan_price_per_day <= 0
            and store_settings.custom_plan_base_price <= 0
        )
        raw_base, volume_pct, base_price = compute_custom_plan_price(traffic_gb, duration_days, store_settings, hwid_limit=hwid_limit)
        extra_device_rate = get_extra_device_rate(store_settings)
        extra_user_pct = max(0, hwid_limit - 1) * extra_device_rate
        raw_traffic_price = traffic_gb * store_settings.custom_plan_price_per_gb
        time_price = duration_days * store_settings.custom_plan_price_per_day
        base_fee = store_settings.custom_plan_base_price
        discounted_traffic_price = int(raw_traffic_price * (100 - volume_pct) / 100)
        discounted_subtotal = discounted_traffic_price + time_price + base_fee
        hwid_cost = int(discounted_subtotal * extra_user_pct / 100)
        volume_discount_amount = max(0, raw_base - base_price)

        loyalty = await get_user_loyalty(session, telegram_id, cache=cache)
        loyalty_pct = loyalty.get("discount_percent", 0)
        disc_amt, final_price = apply_loyalty_discount(base_price, loyalty_pct)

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
            "final_price": final_price,
            "is_configured": is_configured,
            "enabled": store_settings.custom_plan_enabled,
        })


async def post_user_custom_plan_purchase(request: web.Request) -> web.Response:
    """Purchase and activate a custom built plan with wallet balance."""
    user_auth, err = require_user(request)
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
        _user_action_lock(cache, telegram_id, "purchase", ttl_seconds=45)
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
    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=remnawave)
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
                "message": "Custom plan pricing has not been configured yet." if is_en else "تعرفه بسته دلخواه هنوز توسط مدیریت تنظیم نشده است."
            }, status=400)

        raw_base, volume_pct, base_price = compute_custom_plan_price(traffic_gb, duration_days, store_settings, hwid_limit=hwid_limit)
        if base_price <= 0:
            return web.json_response({
                "ok": False,
                "message": "Calculated custom price is invalid." if is_en else "تعرفه محاسبه شده نامعتبر است."
            }, status=400)

        loyalty = await get_user_loyalty(session, telegram_id, cache=cache)
        loyalty_pct = loyalty.get("discount_percent", 0)
        disc_amt, final_price = apply_loyalty_discount(base_price, loyalty_pct)

        chosen_acc = None
        panel_users = filter_active_panel_users(await remnawave.get_users_by_telegram_id(telegram_id))
        if not create_new:
            if account_id:
                chosen_acc = next((u for u in panel_users if str(u.get("id")) == str(account_id)), None)
                if not chosen_acc:
                    return web.json_response({"ok": False, "message": "Selected subscription for renewal not found." if is_en else "اشتراک انتخابی جهت تمدید یافت نشد."}, status=400)
            else:
                if len(panel_users) == 1:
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
                            {
                                "id": u.get("id"),
                                "username": u.get("username"),
                                "status": u.get("status"),
                                "expireAt": u.get("expireAt"),
                            }
                            for u in panel_users
                        ],
                    }, status=400)

        from types import SimpleNamespace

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
            except Exception as e:
                logger.warning("Could not validate squad_uuid against Remnawave: %s", e)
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

        result = await execute_purchase(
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
                        {
                            "id": u.get("id"),
                            "username": u.get("username"),
                            "status": u.get("status"),
                            "expireAt": u.get("expireAt"),
                        }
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
            await _invalidate_user_caches(cache, telegram_id)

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


async def get_user_invoice(request: web.Request) -> web.Response:
    """Fetch digital invoice for a specific order owned by user."""
    user_auth, err = require_user(request)
    if err:
        return err

    req_lang = resolve_tma_lang(request)
    is_en = req_lang == "en"
    order_id_str = request.match_info.get("order_id", "")
    if not order_id_str.isdigit():
        return web.json_response({"ok": False, "message": "Invalid order ID." if is_en else "شناسه سفارش نامعتبر است."}, status=400)

    order_id = int(order_id_str)
    telegram_id = int(user_auth["id"])

    inv_type = request.query.get("type", "").lower() or None
    cache = request.app.get("cache")
    if inv_type:
        cache_key = f"inv:{inv_type}:{telegram_id}:{order_id}"
    else:
        cache_key = f"inv:ord:{telegram_id}:{order_id}"
    lang_cache_key = cache_key if req_lang == "fa" else f"{cache_key}:{req_lang}"
    if cache and hasattr(cache, "get"):
        cached_inv = await cache.get(lang_cache_key)
        if cached_inv:
            return web.json_response({"ok": True, "data": cached_inv})

    async with db_session(request) as session:
        store_settings = await get_store_settings(session)
        default_brand = "Remna Cloud Service" if is_en else "سرویس ابری رمنا"
        store_name = getattr(store_settings, "invoice_company_name", "") or getattr(store_settings, "bot_name", default_brand) or default_brand
        support_contact = getattr(store_settings, "support_contact", "") or ""
        store_logo_url = getattr(store_settings, "store_logo_url", "") or ""

        inv_data = await get_order_invoice_data(
            session=session,
            order_id=order_id,
            telegram_id=telegram_id,
            store_name=store_name,
            support_contact=support_contact,
            store_logo_url=store_logo_url,
            invoice_type=inv_type,
            lang=req_lang,
        )
        if not inv_data:
            return web.json_response({"ok": False, "message": "Invoice not found." if is_en else "فاکتور مورد نظر یافت نشد."}, status=404)

        if cache and hasattr(cache, "set"):
            if req_lang == "fa":
                await cache.set(cache_key, inv_data, ttl_seconds=600)
            else:
                await cache.set(lang_cache_key, inv_data, ttl_seconds=600)

        return web.json_response({"ok": True, "data": inv_data})


def _decode_optional_invoice_image(raw_value: object) -> bytes | None:
    """Decode and validate an optional base64 PNG/JPEG invoice card image (max 2 MB)."""
    if not isinstance(raw_value, str):
        return None
    raw_str = raw_value.strip()
    if not raw_str or len(raw_str) > 3_000_000:
        return None
    if "," in raw_str and raw_str.lower().startswith("data:image/"):
        raw_str = raw_str.split(",", 1)[1].strip()
    try:
        decoded = base64.b64decode(raw_str, validate=True)
    except Exception:
        return None
    if not (0 < len(decoded) <= 2 * 1024 * 1024):
        return None
    if not (decoded.startswith(b"\x89PNG\r\n\x1a\n") or decoded.startswith(b"\xff\xd8\xff")):
        return None
    return decoded


async def post_user_send_invoice_telegram(request: web.Request) -> web.Response:
    """Send official receipt and digital invoice (with optional PNG image) directly to user's Telegram chat."""
    user_auth, err = require_user(request)
    if err:
        return err

    req_lang = resolve_tma_lang(request)
    is_en = req_lang == "en"
    order_id_str = request.match_info.get("order_id", "")
    if not order_id_str.isdigit():
        return web.json_response({"ok": False, "message": "Invalid order ID." if is_en else "شناسه سفارش نامعتبر است."}, status=400)

    order_id = int(order_id_str)
    telegram_id = int(user_auth["id"])

    bot: Bot | None = request.app.get("bot")
    if not bot:
        return web.json_response({"ok": False, "message": "Bot is unavailable." if is_en else "ربات در دسترس نیست."}, status=503)

    image_bytes: bytes | None = None
    try:
        body = await request.json()
        if isinstance(body, dict):
            image_bytes = _decode_optional_invoice_image(body.get("image_base64"))
    except Exception:
        image_bytes = None

    inv_type = request.query.get("type", "").lower() or None
    async with db_session(request) as session:
        store_settings = await get_store_settings(session)
        default_brand = "Remna Cloud Service" if is_en else "سرویس ابری رمنا"
        store_name = getattr(store_settings, "invoice_company_name", "") or getattr(store_settings, "bot_name", default_brand) or default_brand
        support_contact = getattr(store_settings, "support_contact", "") or ""
        store_logo_url = getattr(store_settings, "store_logo_url", "") or ""

        inv_data = await get_order_invoice_data(
            session=session,
            order_id=order_id,
            telegram_id=telegram_id,
            store_name=store_name,
            support_contact=support_contact,
            store_logo_url=store_logo_url,
            invoice_type=inv_type,
            lang=req_lang,
        )
        if not inv_data:
            return web.json_response({"ok": False, "message": "Invoice not found." if is_en else "فاکتور یافت نشد."}, status=404)

        sent = await send_invoice_to_telegram(
            bot=bot,
            telegram_id=telegram_id,
            invoice=inv_data,
            image_bytes=image_bytes,
            lang=req_lang,
        )
        if not sent:
            return web.json_response({"ok": False, "message": "Failed to send message to your Telegram." if is_en else "خطا در ارسال پیام به تلگرام شما."}, status=500)

        return web.json_response({
            "ok": True,
            "message": (
                ("Official invoice image sent to your Telegram!" if image_bytes else "Official invoice sent to your Telegram!")
                if is_en
                else ("تصویر فاکتور رسمی با موفقیت به چت تلگرام شما ارسال شد!" if image_bytes else "فاکتور رسمی با موفقیت به پیوی تلگرام شما ارسال شد!")
            ),
        })


async def post_user_easter_egg(request: web.Request) -> web.Response:
    """Grant a one-time secret VIP reward (+1 Lucky Wheel ticket) upon discovering the Easter egg."""
    user_auth, err = require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    if user_auth.get("is_preview"):
        return web.json_response({
            "ok": True,
            "already_claimed": True,
            "spin_tickets": 0,
            "message": (
                "🎉 Preview mode active! In Telegram you'll receive 1 free Lucky Wheel ticket."
                if is_en
                else "🎉 حالت پیش‌نمایش فعال است! در تلگرام 1 تیکت رایگان گردونه شانس هدیه می‌گیرید."
            ),
        })

    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")

    async with _user_action_lock(cache, telegram_id, "easter_egg", ttl_seconds=15) as acquired:
        if not acquired:
            return web.json_response(
                {"ok": False, "error": "Request in progress. Please try again shortly." if is_en else "درخواست در حال پردازش است. لطفاً چند لحظه بعد تلاش کنید."},
                status=429,
            )

        async with db_session(request) as session:
            if session is None:
                return web.json_response({"ok": False, "error": "Database unavailable"}, status=503)

            async with session.begin():
                user_repo = UserRepository(session)
                db_user = await user_repo.get_or_create(
                    telegram_id=telegram_id,
                    username=user_auth.get("username"),
                    full_name=user_auth.get("full_name"),
                )
                locked_res = await session.execute(
                    select(User).where(User.id == db_user.id).with_for_update()
                )
                db_user = locked_res.scalar_one()

                claimed_res = await session.execute(
                    select(AdminLog.id)
                    .where(
                        AdminLog.action == "easter_egg_vip",
                        AdminLog.target_user_id == telegram_id,
                    )
                    .limit(1)
                )
                already_claimed = claimed_res.scalar_one_or_none() is not None
                cur_tickets = int(getattr(db_user, "spin_tickets", 0) or 0)

                if already_claimed:
                    return web.json_response({
                        "ok": True,
                        "already_claimed": True,
                        "spin_tickets": cur_tickets,
                        "message": (
                            "✨ VIP Club! The secret reward (1 free Lucky Wheel ticket) has already been claimed."
                            if is_en
                            else "✨ باشگاه VIP رمنا! هدیه مخفی (1 تیکت رایگان گردونه شانس) قبلاً برای شما فعال شده است."
                        ),
                    })

                new_tickets = cur_tickets + 1
                await session.execute(
                    update(User)
                    .where(User.id == db_user.id)
                    .values(spin_tickets=func.coalesce(User.spin_tickets, 0) + 1)
                )
                session.add(
                    AdminLog(
                        admin_id=telegram_id,
                        action="easter_egg_vip",
                        target_user_id=telegram_id,
                        detail="کشف ایستراگ مخفی VIP و دریافت 1 تیکت رایگان گردونه شانس",
                    )
                )

        await _invalidate_user_caches(cache, telegram_id)
        return web.json_response({
            "ok": True,
            "already_claimed": False,
            "reward_type": "spin_ticket",
            "reward_amount": 1,
            "spin_tickets": new_tickets,
            "message": (
                "🎉 Congrats! You found the secret VIP Easter Egg!\n🎟 +1 free Lucky Wheel ticket added ✨"
                if is_en
                else "🎉 تبریک! ایستراگ مخفی رمنا را کشف کردید!\n🎟 1 تیکت رایگان گردونه شانس به اکانت شما اضافه شد ✨"
            ),
        })



