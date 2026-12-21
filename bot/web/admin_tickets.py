"""Admin Support Tickets & Live Chat API endpoints."""
import logging
import time
from datetime import datetime
from html import escape
from typing import Any

# Bot instance resolved dynamically from request.app["bot"]
from aiohttp import web
from sqlalchemy import func, select

from bot.db.models import (
    Order,
    OrderStatus,
    Topup,
    User,
)
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.loyalty import DEFAULT_LOYALTY_TIERS, get_vip_perks_for_tier
from bot.services.support_chat import (
    append_support_message,
    get_active_thread_ids,
    get_support_messages,
)
from bot.web.admin_common import _check_admin, db_session
from bot.web.cache import FastCache

logger = logging.getLogger(__name__)


async def get_admin_ticket_threads(request: web.Request) -> web.Response:
    """Return active user conversation threads (pending receipts + recent support messages)."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    cache: FastCache = request.app["cache"]

    threads: list[dict[str, Any]] = []
    seen_ids: set[int] = set()

    async with db_session(request) as session:
        # 1. Prioritize users with pending topups
        pending_res = await session.execute(
            select(Topup)
            .where(Topup.status == "pending")
            .order_by(Topup.created_at.desc())
        )
        pending_topups = pending_res.scalars().all()
        user_repo = UserRepository(session)

        # Batch load users to eliminate N+1 queries
        parsed_active_ids = await get_active_thread_ids(cache=cache, session=session)

        all_target_tids = list({t.telegram_id for t in pending_topups} | set(parsed_active_ids))
        user_map = {}
        spent_map: dict[int, int] = {}
        if all_target_tids:
            u_stmt = select(User).where(User.telegram_id.in_(all_target_tids))
            u_res = await session.execute(u_stmt)
            user_map = {u.telegram_id: u for u in u_res.scalars().all()}

            spent_res = await session.execute(
                select(Order.telegram_id, func.coalesce(func.sum(Order.amount), 0))
                .where(Order.telegram_id.in_(all_target_tids), Order.status == OrderStatus.PAID.value)
                .group_by(Order.telegram_id)
            )
            spent_map = {int(tid): int(amt or 0) for tid, amt in spent_res.all()}

        def _vip_meta(tid_val: int, u_obj: User | None) -> dict[str, Any]:
            spent = spent_map.get(int(tid_val), 0)
            tier = DEFAULT_LOYALTY_TIERS[0]
            for tr in DEFAULT_LOYALTY_TIERS:
                if spent >= int(tr["min_spent"]):
                    tier = tr
                else:
                    break
            perks = get_vip_perks_for_tier(tier["id"])
            is_res = bool(getattr(u_obj, "is_reseller", False)) if u_obj else False
            return {
                "vip_tier": tier["name"],
                "vip_icon": tier["icon"],
                "is_vip_priority": bool(perks.get("vip_support")) or is_res,
                "is_reseller": is_res,
            }

        for t in pending_topups:
            if t.telegram_id in seen_ids:
                continue
            seen_ids.add(t.telegram_id)
            user = user_map.get(t.telegram_id) or await user_repo.get_by_telegram_id(t.telegram_id)
            u_name = (getattr(user, "full_name", None) or (f"@{user.username}" if user and user.username else f"کاربر {t.telegram_id}")).strip()

            chat_msgs = await get_support_messages(t.telegram_id, cache=cache, session=session)
            last_msg = chat_msgs[-1]["text"] if chat_msgs else f"فیش واریزی {t.id} ({t.amount:,} تومان)"
            last_time = chat_msgs[-1].get("created_at") if chat_msgs else (t.created_at.strftime("%H:%M") if t.created_at else "—")

            threads.append({
                "telegram_id": t.telegram_id,
                "full_name": u_name,
                "username": user.username if user else None,
                "has_pending_topup": True,
                "topup_id": t.id,
                "topup_amount": t.amount,
                "last_message": last_msg,
                "last_time": last_time,
                "timestamp": int(t.created_at.timestamp()) if t.created_at else 0,
                **_vip_meta(t.telegram_id, user),
            })

        # 2. Add other active threads from cache / PostgreSQL
        for tid_int in parsed_active_ids:
            if tid_int in seen_ids:
                continue
            seen_ids.add(tid_int)
            user = user_map.get(tid_int) or await user_repo.get_by_telegram_id(tid_int)
            u_name = (getattr(user, "full_name", None) or (f"@{user.username}" if user and user.username else f"کاربر {tid_int}")).strip()
            chat_msgs = await get_support_messages(tid_int, cache=cache, session=session)
            if not chat_msgs:
                continue
            last_msg = chat_msgs[-1]["text"]
            last_time = chat_msgs[-1].get("created_at", "—")
            threads.append({
                "telegram_id": tid_int,
                "full_name": u_name,
                "username": user.username if user else None,
                "has_pending_topup": False,
                "topup_id": None,
                "topup_amount": 0,
                "last_message": last_msg,
                "last_time": last_time,
                "timestamp": chat_msgs[-1].get("timestamp", 0),
                **_vip_meta(tid_int, user),
            })

    threads.sort(key=lambda x: (x["has_pending_topup"], x.get("is_vip_priority", False), x.get("timestamp", 0)), reverse=True)
    return web.json_response({"ok": True, "threads": threads})


async def get_admin_ticket_messages(request: web.Request) -> web.Response:
    """Return chat conversation history for a specific user."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    target_id_raw = request.query.get("telegram_id")
    if not target_id_raw:
        return web.json_response({"ok": False, "error": "شناسه کاربر الزامی است."}, status=400)

    try:
        target_id = int(target_id_raw)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "شناسه کاربر نامعتبر است."}, status=400)

    cache: FastCache = request.app["cache"]

    try:
        async with db_session(request) as session:
            user_repo = UserRepository(session)
            wallet_repo = WalletRepository(session)
            user = await user_repo.get_by_telegram_id(target_id)
            u_name = (getattr(user, "full_name", None) or (f"@{user.username}" if user and user.username else f"کاربر {target_id}")).strip()
            wallet = await wallet_repo.get_wallet(target_id)
            balance = wallet.balance if wallet else 0

            topup_res = await session.execute(
                select(Topup)
                .where(Topup.telegram_id == target_id, Topup.status == "pending")
                .order_by(Topup.created_at.desc())
                .limit(1)
            )
            pending_topup = topup_res.scalar_one_or_none()

            spent_val = int(
                (
                    await session.execute(
                        select(func.coalesce(func.sum(Order.amount), 0)).where(
                            Order.telegram_id == target_id,
                            Order.status == OrderStatus.PAID.value,
                        )
                    )
                ).scalar()
                or 0
            )
            vip_tier_obj = DEFAULT_LOYALTY_TIERS[0]
            for tr in DEFAULT_LOYALTY_TIERS:
                if spent_val >= int(tr["min_spent"]):
                    vip_tier_obj = tr
                else:
                    break
            vip_perks = get_vip_perks_for_tier(vip_tier_obj["id"])
            is_res = bool(getattr(user, "is_reseller", False)) if user else False

            chat_msgs = await get_support_messages(target_id, cache=cache, session=session)
    except Exception as exc:
        logger.error("Error in get_admin_ticket_messages for user %s: %s", target_id, exc, exc_info=True)
        return web.json_response({
            "ok": False,
            "error": "خطا در دریافت پیام‌های تیکت پشتیبانی.",
        }, status=500)

    if not chat_msgs and pending_topup:
        time_str = pending_topup.created_at.strftime("%H:%M") if pending_topup.created_at else "—"
        receipt_text = f"فیش واریزی {pending_topup.id} به مبلغ {pending_topup.amount:,} تومان ثبت شد."
        if pending_topup.receipt_hash:
            receipt_text += f"\nکد پیگیری: {pending_topup.receipt_hash}"
        chat_msgs = [{
            "id": f"topup_{pending_topup.id}",
            "sender": "system",
            "text": receipt_text,
            "created_at": time_str,
            "timestamp": int(pending_topup.created_at.timestamp()) if pending_topup.created_at else 0,
        }]

    return web.json_response({
        "ok": True,
        "user": {
            "telegram_id": target_id,
            "full_name": u_name,
            "username": user.username if user else None,
            "wallet_balance": balance,
            "pending_topup_id": pending_topup.id if pending_topup else None,
            "pending_amount": pending_topup.amount if pending_topup else None,
            "vip_tier": vip_tier_obj["name"],
            "vip_icon": vip_tier_obj["icon"],
            "is_vip_priority": bool(vip_perks.get("vip_support")) or is_res,
            "is_reseller": is_res,
        },
        "messages": chat_msgs,
    })


async def post_admin_reply_ticket(request: web.Request) -> web.Response:
    """Send an instant reply message from admin to user via Telegram Bot and record into thread history."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    target_id_raw = body.get("telegram_id")
    reply_text = str(body.get("reply_text") or "").strip()

    if not target_id_raw or not reply_text:
        return web.json_response({"ok": False, "error": "شناسه کاربر و متن پاسخ الزامی است."}, status=400)

    try:
        target_id = int(target_id_raw)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "شناسه کاربر نامعتبر است."}, status=400)

    bot = request.app["bot"]
    msg_formatted = f"💬 <b>پاسخ پشتیبانی به پیام شما:</b>\n\n{escape(reply_text)}"
    from bot.services.menu import build_tma_open_markup

    tma_kb = build_tma_open_markup("fa", path="/app")
    try:
        await bot.send_message(
            chat_id=target_id,
            text=msg_formatted,
            parse_mode="HTML",
            **({"reply_markup": tma_kb} if tma_kb is not None else {}),
        )
    except Exception as exc:
        from bot.services.error_reporter import attach_request_error

        logger.exception("Failed to send reply to user %s: %s", target_id, exc)
        attach_request_error(request, exc, note=f"reply_target={target_id}")
        return web.json_response({"ok": False, "error": "خطا در ارسال پیام به تلگرام کاربر."}, status=500)

    cache: FastCache = request.app["cache"]
    now_ts = int(time.time())
    now_dt = datetime.fromtimestamp(now_ts)
    new_msg = await append_support_message(
        target_id,
        sender="admin",
        text=reply_text,
        msg_id=f"admin_{int(now_ts * 1000)}",
        created_dt=now_dt,
        cache=cache,
        session_factory=request.app.get("session_factory"),
    )

    return web.json_response({
        "ok": True,
        "message": "پاسخ با موفقیت ارسال شد.",
        "chat_message": new_msg,
    })
