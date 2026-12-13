"""TMA User Engagement API endpoints (Quests, Loyalty Themes, Red Packets, P2P Wallet Transfers)."""
from __future__ import annotations

import logging

from aiohttp import web

from bot.common.links import resolve_bot_username
from bot.locales.texts import t
from bot.services.engagement_service import (
    PUBLIC_QUEST_EVENTS,
    claim_red_packet,
    claim_weekly_quest_reward,
    create_red_packet,
    get_user_red_packets,
    get_weekly_quests_state,
    record_weekly_quest_event,
    refund_red_packet,
    set_user_card_theme,
    transfer_wallet_balance,
)
from bot.web.cache import FastCache, invalidate_user_cache, user_action_lock
from bot.web.user_common import db_session, enforce_invite_only, require_user, resolve_tma_lang

logger = logging.getLogger(__name__)


async def _parse_json_dict(request: web.Request) -> dict:
    try:
        body = await request.json()
        return body if isinstance(body, dict) else {}
    except Exception:
        return {}


async def post_user_quest_event(request: web.Request) -> web.Response:
    """Record explicitly allowlisted client-side quest events (e.g. UI personalization)."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    body = await _parse_json_dict(request)
    event_name = str(body.get("event") or "").strip().lower()
    if event_name not in PUBLIC_QUEST_EVENTS:
        return web.json_response(
            {
                "ok": False,
                "message": "Client-reported quest events are disabled." if req_lang == "en" else "ثبت سمت کلاینت برای مأموریت‌ها غیرفعال شده است.",
            },
            status=400,
        )
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": t(req_lang, "spin_preview_blocked")}, status=400)

    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")
    tz_name = getattr(request.app.get("settings"), "TIMEZONE", "Asia/Tehran")
    async with user_action_lock(cache, telegram_id, f"quest_evt:{event_name}", ttl_seconds=5) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)
        async with db_session(request) as session:
            inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
            if inv_err:
                return inv_err
            updated = await record_weekly_quest_event(
                session,
                telegram_id,
                event_name,
                tz_name=tz_name,
                increment=1,
                commit=True,
            )
            quests = await get_weekly_quests_state(
                session,
                telegram_id,
                tz_name=tz_name,
                lang=req_lang,
            )
    if cache is not None:
        await invalidate_user_cache(cache, telegram_id)
    return web.json_response({"ok": True, "event": event_name, "updated_quests": updated, "quests": quests})


async def post_user_quest_claim(request: web.Request) -> web.Response:
    """Claim a completed weekly quest rewarding spin_tickets ONLY."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": t(req_lang, "spin_preview_blocked")}, status=400)

    body = await _parse_json_dict(request)
    quest_id = str(body.get("quest_id") or "").strip()
    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")
    tz_name = getattr(request.app.get("settings"), "TIMEZONE", "Asia/Tehran")

    async with user_action_lock(cache, telegram_id, "quest_claim", ttl_seconds=15) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)

        async with db_session(request) as session:
            inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
            if inv_err:
                return inv_err
            res = await claim_weekly_quest_reward(
                session,
                telegram_id,
                quest_id,
                tz_name=tz_name,
                cache=cache,
                lang=req_lang,
            )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def post_user_set_theme(request: web.Request) -> web.Response:
    """Persist selected loyalty-unlocked Story & Subscription Card theme."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    body = await _parse_json_dict(request)
    theme_id = str(body.get("theme_id") or "").strip()
    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")

    if user_auth.get("is_preview"):
        return web.json_response({"ok": True, "card_theme": theme_id or "ocean"})

    async with db_session(request) as session:
        res = await set_user_card_theme(session, telegram_id, theme_id, cache=cache, lang=req_lang)

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def post_user_wallet_transfer(request: web.Request) -> web.Response:
    """Atomic Direct Peer-to-Peer wallet balance transfer."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "message": "Unavailable in preview mode." if req_lang == "en" else "در حالت پیش‌نمایش مجاز نیست."},
            status=400,
        )

    body = await _parse_json_dict(request)
    recipient = str(body.get("recipient") or "")
    amount = body.get("amount")
    note = body.get("note")
    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")
    bot = request.app.get("bot")

    async with user_action_lock(cache, telegram_id, "p2p_transfer", ttl_seconds=20) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)

        async with db_session(request) as session:
            inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
            if inv_err:
                return inv_err
            res = await transfer_wallet_balance(
                session,
                sender_telegram_id=telegram_id,
                recipient_target=recipient,
                amount=amount,
                note=str(note) if note is not None else None,
                bot=bot,
                cache=cache,
                lang=req_lang,
            )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def post_user_red_packet_create(request: web.Request) -> web.Response:
    """Create a multi-claimer group Red Packet funded atomically by user's wallet."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "message": "Unavailable in preview mode." if req_lang == "en" else "در حالت پیش‌نمایش مجاز نیست."},
            status=400,
        )

    body = await _parse_json_dict(request)
    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")
    bot = request.app.get("bot")
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))
    sender_name = str(user_auth.get("first_name") or user_auth.get("username") or "").strip() or None

    async with user_action_lock(cache, telegram_id, "red_packet_create", ttl_seconds=20) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)

        async with db_session(request) as session:
            inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
            if inv_err:
                return inv_err
            res = await create_red_packet(
                session,
                sender_telegram_id=telegram_id,
                sender_name=sender_name,
                total_amount=body.get("total_amount"),
                max_claims=body.get("max_claims"),
                split_mode=str(body.get("split_mode") or "RANDOM"),
                message=str(body.get("message") or "") or None,
                bot_username=bot_username,
                cache=cache,
                lang=req_lang,
            )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def post_user_red_packet_claim(request: web.Request) -> web.Response:
    """Claim one share from a Red Packet by code."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "message": "Unavailable in preview mode." if req_lang == "en" else "در حالت پیش‌نمایش مجاز نیست."},
            status=400,
        )

    body = await _parse_json_dict(request)
    code = str(body.get("code") or "")
    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")
    bot = request.app.get("bot")
    claimer_name = str(user_auth.get("first_name") or user_auth.get("username") or "").strip() or None

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err
        res = await claim_red_packet(
            session,
            code=code,
            claimer_telegram_id=telegram_id,
            claimer_name=claimer_name,
            bot=bot,
            cache=cache,
            lang=req_lang,
        )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def post_user_red_packet_refund(request: web.Request) -> web.Response:
    """Refund leftover balance from an expired Red Packet back to creator wallet."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    body = await _parse_json_dict(request)
    packet_id = body.get("packet_id")
    if isinstance(packet_id, bool) or not str(packet_id or "").isdigit():
        return web.json_response({"ok": False, "message": "Invalid packet ID."}, status=400)

    telegram_id = int(user_auth["id"])
    packet_id_int = int(packet_id)
    cache: FastCache | None = request.app.get("cache")

    async with user_action_lock(cache, telegram_id, f"red_packet_refund:{packet_id_int}", ttl_seconds=15) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)

        async with db_session(request) as session:
            res = await refund_red_packet(
                session,
                packet_id=packet_id_int,
                sender_telegram_id=telegram_id,
                cache=cache,
                lang=req_lang,
            )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def get_user_red_packets_history(request: web.Request) -> web.Response:
    """List Red Packets created and claimed by authenticated user."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    telegram_id = int(user_auth["id"])
    bot = request.app.get("bot")
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))

    async with db_session(request) as session:
        data = await get_user_red_packets(session, telegram_id, bot_username=bot_username)

    return web.json_response({"ok": True, "red_packets": data})


async def get_user_giveaways(request: web.Request) -> web.Response:
    """List active scheduled giveaways with user's participation state."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    telegram_id = int(user_auth["id"])
    bot = request.app.get("bot")
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))

    from bot.services.giveaway_service import list_giveaways

    async with db_session(request) as session:
        items = await list_giveaways(
            session,
            active_only=True,
            telegram_id=telegram_id,
            bot_username=bot_username,
            lang=req_lang,
        )
    return web.json_response({"ok": True, "giveaways": items})


async def post_user_giveaway_join(request: web.Request) -> web.Response:
    """Register authenticated user in an active scheduled giveaway."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": t(req_lang, "spin_preview_blocked")}, status=400)

    body = await _parse_json_dict(request)
    raw_gid = body.get("giveaway_id")
    raw_code = str(body.get("code") or "").strip().upper()
    gid = int(raw_gid) if str(raw_gid or "").isdigit() and not isinstance(raw_gid, bool) else None
    if not gid and not raw_code:
        return web.json_response({"ok": False, "message": "Invalid giveaway."}, status=400)

    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")

    from bot.services.giveaway_service import join_giveaway

    async with user_action_lock(cache, telegram_id, f"gw_join:{gid or raw_code}", ttl_seconds=10) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)

        async with db_session(request) as session:
            inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
            if inv_err:
                return inv_err
            res = await join_giveaway(
                session,
                telegram_id=telegram_id,
                display_name=user_auth.get("first_name") or user_auth.get("username"),
                giveaway_id=gid,
                code=raw_code,
                lang=req_lang,
            )

    if res.get("ok"):
        await invalidate_user_cache(cache, telegram_id)
    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def post_user_traffic_transfer(request: web.Request) -> web.Response:
    """Move GB traffic quota cleanly between two active accounts owned by the same user."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": t(req_lang, "spin_preview_blocked")}, status=400)

    body = await _parse_json_dict(request)
    from_id = body.get("from_account_id")
    to_id = body.get("to_account_id")
    gb = body.get("transfer_gb")
    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")

    from bot.services.traffic_and_paylinks import transfer_user_traffic

    async with user_action_lock(cache, telegram_id, "traffic_transfer", ttl_seconds=10) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)

        async with db_session(request) as session:
            inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
            if inv_err:
                return inv_err
            res = await transfer_user_traffic(
                session,
                request.app.get("remnawave"),
                telegram_id=telegram_id,
                from_account_id=from_id,
                to_account_id=to_id,
                transfer_gb=gb,
                cache=cache,
                lang=req_lang,
            )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def post_user_pay_link_create(request: web.Request) -> web.Response:
    """Create a 24h Shareable Pay-for-Me checkout link for any active catalog service."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": t(req_lang, "spin_preview_blocked")}, status=400)

    body = await _parse_json_dict(request)
    raw_sid = body.get("service_id")
    if isinstance(raw_sid, bool) or not str(raw_sid or "").isdigit():
        return web.json_response({"ok": False, "message": "Invalid service_id."}, status=400)

    telegram_id = int(user_auth["id"])
    bot = request.app.get("bot")
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))

    from bot.services.traffic_and_paylinks import create_shared_payment_link

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err
        res = await create_shared_payment_link(
            session,
            creator_telegram_id=telegram_id,
            service_id=int(raw_sid),
            target_account_id=body.get("target_account_id"),
            target_username=body.get("target_username"),
            custom_username=body.get("custom_username"),
            bot_username=bot_username,
            lang=req_lang,
        )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def get_user_pay_link_info(request: web.Request) -> web.Response:
    """Inspect metadata for a Shareable Pay-for-Me link before paying."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    code = str(request.match_info.get("code") or "").strip().upper()
    bot = request.app.get("bot")
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))

    from bot.services.traffic_and_paylinks import get_shared_payment_link_info

    async with db_session(request) as session:
        info = await get_shared_payment_link_info(session, code=code, bot_username=bot_username)
    if not info:
        return web.json_response({"ok": False, "message": "Payment link not found."}, status=404)
    return web.json_response({"ok": True, "link": info})


async def post_user_pay_link_pay(request: web.Request) -> web.Response:
    """Settle a Shareable Pay-for-Me link from payer's wallet balance atomically."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": t(req_lang, "spin_preview_blocked")}, status=400)

    body = await _parse_json_dict(request)
    code = str(body.get("code") or "").strip().upper()
    if not code:
        return web.json_response({"ok": False, "message": "Invalid link code."}, status=400)

    telegram_id = int(user_auth["id"])
    cache: FastCache | None = request.app.get("cache")

    from bot.services.traffic_and_paylinks import pay_shared_payment_link

    async with user_action_lock(cache, telegram_id, f"pay_link:{code}", ttl_seconds=15) as acquired:
        if not acquired:
            return web.json_response({"ok": False, "message": t(req_lang, "spin_rate_limited")}, status=429)

        async with db_session(request) as session:
            inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
            if inv_err:
                return inv_err
            res = await pay_shared_payment_link(
                session,
                request.app.get("remnawave"),
                code=code,
                payer_telegram_id=telegram_id,
                bot=request.app.get("bot"),
                cache=cache,
                lang=req_lang,
            )

    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def get_user_pay_links(request: web.Request) -> web.Response:
    """List recent Shareable Pay-for-Me links created by the current user."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    telegram_id = int(user_auth["id"])
    bot = request.app.get("bot")
    bot_username = await resolve_bot_username(bot, request.app.get("settings"))

    from bot.services.traffic_and_paylinks import list_user_shared_payment_links

    async with db_session(request) as session:
        links = await list_user_shared_payment_links(
            session,
            creator_telegram_id=telegram_id,
            bot_username=bot_username,
        )
    return web.json_response({"ok": True, "links": links})


async def post_user_pay_link_cancel(request: web.Request) -> web.Response:
    """Cancel a pending Pay-for-Me link owned by the current user."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": t(req_lang, "spin_preview_blocked")}, status=400)

    body = await _parse_json_dict(request)
    code = str(body.get("code") or "").strip().upper()
    telegram_id = int(user_auth["id"])

    from bot.services.traffic_and_paylinks import cancel_shared_payment_link

    async with db_session(request) as session:
        res = await cancel_shared_payment_link(
            session,
            creator_telegram_id=telegram_id,
            code=code,
            lang=req_lang,
        )
    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)
