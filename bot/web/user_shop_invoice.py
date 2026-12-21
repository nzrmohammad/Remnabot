"""TMA Digital Invoice and VIP Easter Egg endpoints."""
from __future__ import annotations

import base64

from aiogram import Bot
from aiohttp import web
from sqlalchemy import func, select, update

from bot.db.models import AdminLog, User
from bot.db.repositories.user_repo import UserRepository
from bot.services.app_settings import get_store_settings
from bot.services.invoice_service import get_order_invoice_data, send_invoice_to_telegram
from bot.web.cache import FastCache
from bot.web.user_common import resolve_tma_lang


def _shop():
    from bot.web import user_shop
    return user_shop


async def get_user_invoice(request: web.Request) -> web.Response:
    """Fetch digital invoice for a specific order owned by user."""
    shop = _shop()
    user_auth, err = shop.require_user(request)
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
    cache_key = f"inv:{inv_type}:{telegram_id}:{order_id}" if inv_type else f"inv:ord:{telegram_id}:{order_id}"
    lang_cache_key = cache_key if req_lang == "fa" else f"{cache_key}:{req_lang}"
    if cache and hasattr(cache, "get"):
        cached_inv = await cache.get(lang_cache_key)
        if cached_inv:
            return web.json_response({"ok": True, "data": cached_inv})

    async with shop.db_session(request) as session:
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
            target_key = cache_key if req_lang == "fa" else lang_cache_key
            await cache.set(target_key, inv_data, ttl_seconds=600)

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
    shop = _shop()
    user_auth, err = shop.require_user(request)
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
    async with shop.db_session(request) as session:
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

        from bot.db.repositories.report_repo import ReportRepository
        from bot.services.menu import is_clean_scope_enabled

        rep_prefs = await ReportRepository(session).get_settings(telegram_id)
        clean_invoice = is_clean_scope_enabled(rep_prefs, "invoices")
        sent = await send_invoice_to_telegram(
            bot=bot,
            telegram_id=telegram_id,
            invoice=inv_data,
            image_bytes=image_bytes,
            lang=req_lang,
            cache=request.app.get("cache"),
            clean_enabled=clean_invoice,
        )
        if not sent:
            from bot.services.error_reporter import attach_request_error

            attach_request_error(
                request,
                f"send_invoice_to_telegram returned False for order_id={order_id} user={telegram_id}",
            )
            return web.json_response({"ok": False, "message": "Failed to send message to your Telegram." if is_en else "خطا در ارسال پیام به تلگرام شما."}, status=500)

        return web.json_response({
            "ok": True,
            "message": (
                ("Official invoice image sent to your Telegram!" if image_bytes else "Official invoice sent to your Telegram!")
                if is_en
                else ("تصویر فاکتور رسمی با موفقیت به چت تلگرام شما ارسال شد!" if image_bytes else "فاکتور رسمی با موفقیت به پیوی تلگرام شما ارسال شد!")
            ),
        })


async def _claim_one_time_spin_ticket(
    request: web.Request,
    *,
    action_key: str,
    lock_name: str,
    audit_detail: str,
    preview_msg_fa: str,
    preview_msg_en: str,
    already_msg_fa: str,
    already_msg_en: str,
    success_msg_fa: str,
    success_msg_en: str,
    eligibility_check=None,
) -> web.Response:
    """Atomically and idempotently grant a one-time +1 Lucky Wheel ticket reward."""
    shop = _shop()
    user_auth, err = shop.require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    if user_auth.get("is_preview"):
        return web.json_response({
            "ok": True,
            "already_claimed": True,
            "spin_tickets": 0,
            "message": preview_msg_en if is_en else preview_msg_fa,
        })

    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")

    async with shop._user_action_lock(cache, telegram_id, lock_name, ttl_seconds=15) as acquired:
        if not acquired:
            return web.json_response(
                {"ok": False, "error": "Request in progress. Please try again shortly." if is_en else "درخواست در حال پردازش است. لطفاً چند لحظه بعد تلاش کنید."},
                status=429,
            )

        async with shop.db_session(request) as session:
            if session is None:
                return web.json_response({"ok": False, "error": "Database unavailable"}, status=503)

            async with session.begin():
                user_repo = UserRepository(session)
                db_user = await user_repo.get_or_create(
                    telegram_id=telegram_id,
                    username=user_auth.get("username"),
                    full_name=user_auth.get("full_name"),
                )
                db_user = (
                    await session.execute(select(User).where(User.id == db_user.id).with_for_update())
                ).scalar_one()

                claimed_res = await session.execute(
                    select(AdminLog.id)
                    .where(
                        AdminLog.action == action_key,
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
                        "message": already_msg_en if is_en else already_msg_fa,
                    })

                if eligibility_check is not None:
                    ineligible_msg = await eligibility_check(session, db_user, telegram_id, is_en)
                    if ineligible_msg:
                        return web.json_response({"ok": False, "error": ineligible_msg}, status=400)

                new_tickets = cur_tickets + 1
                await session.execute(
                    update(User)
                    .where(User.id == db_user.id)
                    .values(spin_tickets=func.coalesce(User.spin_tickets, 0) + 1)
                )
                session.add(
                    AdminLog(
                        admin_id=telegram_id,
                        action=action_key,
                        target_user_id=telegram_id,
                        detail=audit_detail,
                    )
                )

        await shop._invalidate_user_caches(cache, telegram_id)
        return web.json_response({
            "ok": True,
            "already_claimed": False,
            "reward_type": "spin_ticket",
            "reward_amount": 1,
            "spin_tickets": new_tickets,
            "message": success_msg_en if is_en else success_msg_fa,
        })


async def post_user_easter_egg(request: web.Request) -> web.Response:
    """Grant a one-time secret VIP reward (+1 Lucky Wheel ticket) upon discovering the Easter egg."""
    return await _claim_one_time_spin_ticket(
        request,
        action_key="easter_egg_vip",
        lock_name="easter_egg",
        audit_detail="کشف ایستراگ مخفی VIP و دریافت 1 تیکت رایگان گردونه شانس",
        preview_msg_fa="🎉 حالت پیش‌نمایش فعال است! در تلگرام 1 تیکت رایگان گردونه شانس هدیه می‌گیرید.",
        preview_msg_en="🎉 Preview mode active! In Telegram you'll receive 1 free Lucky Wheel ticket.",
        already_msg_fa="✨ باشگاه VIP رمنا! هدیه مخفی (1 تیکت رایگان گردونه شانس) قبلاً برای شما فعال شده است.",
        already_msg_en="✨ VIP Club! The secret reward (1 free Lucky Wheel ticket) has already been claimed.",
        success_msg_fa="🎉 تبریک! ایستراگ مخفی رمنا را کشف کردید!\n🎟 1 تیکت رایگان گردونه شانس به اکانت شما اضافه شد ✨",
        success_msg_en="🎉 Congrats! You found the secret VIP Easter Egg!\n🎟 +1 free Lucky Wheel ticket added ✨",
    )


async def _check_profile_completion_eligible(session, db_user: User, telegram_id: int, is_en: bool) -> str | None:
    """Verify all 4 profile completion requirements server-side before awarding the ticket."""
    from bot.db.repositories.referral_repo import ReferralRepository

    has_phone = bool((getattr(db_user, "phone_number", "") or "").strip())
    has_email = bool((getattr(db_user, "email", "") or "").strip())
    has_birthday = bool((getattr(db_user, "birth_date", "") or "").strip())
    has_invite = (await ReferralRepository(session).get_invites_count(telegram_id)) > 0

    if has_phone and has_email and has_birthday and has_invite:
        return None
    return (
        "Please complete all 4 steps (phone, email, birthday, and at least 1 invite) first."
        if is_en
        else "لطفاً ابتدا هر ۴ بخش (شماره تماس، ایمیل، تاریخ تولد و حداقل ۱ دعوت موفق) را تکمیل کنید."
    )


async def post_user_profile_completion_reward(request: web.Request) -> web.Response:
    """Grant a one-time +1 Lucky Wheel ticket when all 4 profile completion steps are verified."""
    return await _claim_one_time_spin_ticket(
        request,
        action_key="profile_completion_reward",
        lock_name="profile_completion_reward",
        audit_detail="تکمیل ۱۰۰٪ پروفایل و دریافت 1 تیکت رایگان گردونه شانس",
        preview_msg_fa="🎉 حالت پیش‌نمایش فعال است! در تلگرام 1 تیکت رایگان گردونه شانس هدیه می‌گیرید.",
        preview_msg_en="🎉 Preview mode active! In Telegram you'll receive 1 free Lucky Wheel ticket.",
        already_msg_fa="✅ جایزه تکمیل پروفایل قبلاً برای شما ثبت شده است.",
        already_msg_en="✅ The profile completion reward has already been claimed.",
        success_msg_fa="🎉 آفرین! پروفایل شما کامل شد!\n🎟 1 تیکت رایگان گردونه شانس به حساب شما اضافه شد.",
        success_msg_en="🎉 Awesome! Your profile is 100% complete!\n🎟 +1 free Lucky Wheel ticket added.",
        eligibility_check=_check_profile_completion_eligible,
    )
