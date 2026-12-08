"""TMA User Gift Cards and Voucher creation/claim endpoints."""
from __future__ import annotations

from aiohttp import web

from bot.common.links import resolve_bot_username
from bot.services.gift_service import claim_gift, create_gift, get_user_gifts


def _shop():
    from bot.web import user_shop
    return user_shop


async def post_user_create_gift(request: web.Request) -> web.Response:
    """Create a gift card / voucher (Balance or Service) with atomic balance deduction."""
    shop = _shop()
    user_auth, err = shop.require_user(request)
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
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))
    cache = request.app.get("cache")

    async with shop.db_session(request) as session:
        inv_err = await shop.enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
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
            await shop._invalidate_user_caches(cache, telegram_id)
        return web.json_response(res)


async def post_user_claim_gift(request: web.Request) -> web.Response:
    """Claim a gift card by code in TMA."""
    shop = _shop()
    user_auth, err = shop.require_user(request)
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

    async with shop.db_session(request) as session:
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
            await shop._invalidate_user_caches(cache, telegram_id)
        return web.json_response(res)


async def get_user_gifts_history(request: web.Request) -> web.Response:
    """Return sent and received gift cards history for user."""
    shop = _shop()
    user_auth, err = shop.require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    bot = request.app.get("bot")
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))
    async with shop.db_session(request) as session:
        gifts = await get_user_gifts(session, telegram_id, bot_username=bot_username)
        return web.json_response({"ok": True, "gifts": gifts})
