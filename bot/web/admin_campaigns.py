"""Admin Broadcasts, Marketing Campaigns, and Announcements API endpoints."""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from aiohttp import web

from bot.common.links import ad_link
from bot.services.broadcast import resolve_broadcast_recipients as _resolve_broadcast_recipients
from bot.services.task_queue import execute_broadcast_job, save_broadcast_job
from bot.web.admin_common import _check_admin, db_session

logger = logging.getLogger(__name__)

_BROADCAST_STATUSES: dict[str, dict[str, Any]] = {}
_BACKGROUND_TASKS: set[asyncio.Task] = set()


async def post_admin_broadcast(request: web.Request) -> web.Response:
    """Queue a broadcast message to bot users with audience filtering and live progress tracking."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    text = (body.get("message") or "").strip()
    photo_raw = (body.get("photo") or body.get("photo_url") or "").strip()
    if not text and not photo_raw:
        return web.json_response({"ok": False, "error": "متن یا تصویر پیام خالی است."}, status=400)

    target = str(body.get("target") or "all").strip().lower()
    bot = request.app["bot"]
    remnawave = request.app["remnawave"]

    target_labels = {
        "all": "همه کاربران",
        "active": "کاربران با سرویس فعال",
        "expired": "کاربران منقضی شده",
        "buyers": "خریداران قبلی",
        "balance": "کاربران دارای موجودی",
    }
    label = target_labels.get(target, "کاربران انتخاب شده")

    async with db_session(request) as session:
        recipients = await _resolve_broadcast_recipients(session, remnawave, target)

    # Prevent unbounded memory growth by retaining at most 50 recent broadcast records
    if len(_BROADCAST_STATUSES) > 50:
        oldest_keys = list(_BROADCAST_STATUSES.keys())[:-40]
        for ok in oldest_keys:
            _BROADCAST_STATUSES.pop(ok, None)

    broadcast_id = f"bcast_{int(datetime.now(timezone.utc).timestamp())}_{len(recipients)}"
    _BROADCAST_STATUSES[broadcast_id] = {
        "id": broadcast_id,
        "target": target,
        "target_label": label,
        "total": len(recipients),
        "sent": 0,
        "failed": 0,
        "is_completed": False,
        "start_time": datetime.now(timezone.utc).isoformat(),
    }

    cache = request.app.get("cache")
    if cache and hasattr(cache, "set"):
        try:
            await cache.set(f"bcast:{broadcast_id}", _BROADCAST_STATUSES[broadcast_id], ttl_seconds=86400)
        except Exception:
            pass

    job_payload = {
        "job_id": broadcast_id,
        "kind": "web",
        "admin_id": int(admin.get("id") or 0),
        "target": target,
        "target_label": label,
        "lang": "fa",
        "draft": "",
        "text": text,
        "photo_id": None,
        "photo_raw": photo_raw,
        "recipient_ids": [int(x) for x in recipients],
        "cursor_idx": 0,
        "ok": 0,
        "fail": 0,
        "sent": [],
        "status": "running",
        "start_time": _BROADCAST_STATUSES[broadcast_id]["start_time"],
    }
    await save_broadcast_job(cache, job_payload)

    async def _sync_web_status(_job: dict, is_done: bool) -> None:
        if cache and hasattr(cache, "set") and broadcast_id in _BROADCAST_STATUSES:
            try:
                await cache.set(f"bcast:{broadcast_id}", _BROADCAST_STATUSES[broadcast_id], ttl_seconds=86400)
            except Exception:
                pass
        if is_done:
            st = _BROADCAST_STATUSES.get(broadcast_id, {})
            logger.info(
                "Admin broadcast completed: id=%s target=%s sent=%d failed=%d",
                broadcast_id, target, int(st.get("sent") or 0), int(st.get("failed") or 0),
            )

    task = asyncio.create_task(
        execute_broadcast_job(
            bot,
            job_payload,
            cache=cache,
            in_memory_ref=_BROADCAST_STATUSES[broadcast_id],
            sync_status_fn=_sync_web_status,
        ),
        name=f"web-broadcast-{broadcast_id}",
    )
    _BACKGROUND_TASKS.add(task)
    task.add_done_callback(_BACKGROUND_TASKS.discard)
    return web.json_response({
        "ok": True,
        "broadcast_id": broadcast_id,
        "message": f"ارسال پیام همگانی به {label} در حال انجام است.",
        "stats": _BROADCAST_STATUSES[broadcast_id],
    })


async def get_admin_broadcast_status(request: web.Request) -> web.Response:
    """Return status and report of an ongoing or completed broadcast."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    b_id = request.query.get("id")
    if not b_id:
        return web.json_response({"ok": False, "error": "عملیات یافت نشد"}, status=404)

    stats = _BROADCAST_STATUSES.get(b_id)
    if not stats:
        cache = request.app.get("cache")
        if cache and hasattr(cache, "get"):
            try:
                stats = await cache.get(f"bcast:{b_id}")
            except Exception:
                stats = None

    if not stats:
        return web.json_response({"ok": False, "error": "عملیات یافت نشد"}, status=404)

    return web.json_response({"ok": True, "stats": stats})


async def get_admin_campaigns(request: web.Request) -> web.Response:
    """Return list of ad/marketing campaigns with aggregated stats."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    from bot.db.repositories.campaign_repo import CampaignRepository
    settings = request.app["settings"]
    bot = request.app.get("bot")
    bot_username = getattr(settings, "BOT_USERNAME", "") or ""
    if not bot_username and bot:
        me_obj = getattr(bot, "_me", None)
        if me_obj and getattr(me_obj, "username", None):
            bot_username = me_obj.username
        elif hasattr(bot, "get_me"):
            try:
                bot_info = await bot.get_me()
                bot_username = bot_info.username or ""
            except Exception:
                pass

    try:
        async with db_session(request) as session:
            repo = CampaignRepository(session)
            stats = await repo.get_campaigns_with_stats(bot_username)
            return web.json_response({"ok": True, "bot_username": bot_username, "campaigns": stats})
    except Exception as e:
        logger.exception("Failed to get campaigns: %s", e)
        return web.json_response({"ok": False, "error": "Failed to fetch campaigns"}, status=500)


async def post_admin_campaign_create(request: web.Request) -> web.Response:
    """Create a new ad/marketing campaign."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    name = str(body.get("name") or "").strip()
    code = str(body.get("code") or "").strip().lower()
    try:
        cost = int(body.get("cost") or 0)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "مقدار هزینه کمپین نامعتبر است."}, status=400)
    if cost < 0:
        return web.json_response({"ok": False, "error": "هزینه کمپین نمی‌تواند منفی باشد."}, status=400)

    if not name or not code:
        return web.json_response({"ok": False, "error": "نام و شناسه کمپین الزامی است."}, status=400)

    import re
    if not re.match(r"^[a-zA-Z0-9_\-]+$", code):
        return web.json_response({"ok": False, "error": "شناسه کمپین فقط می‌تواند شامل حروف، اعداد، خط تیره و زیرخط باشد."}, status=400)

    from bot.db.repositories.campaign_repo import CampaignRepository
    settings = request.app["settings"]
    bot = request.app.get("bot")
    bot_username = getattr(settings, "BOT_USERNAME", "") or ""
    if not bot_username and bot:
        me_obj = getattr(bot, "_me", None)
        if me_obj and getattr(me_obj, "username", None):
            bot_username = me_obj.username
        elif hasattr(bot, "get_me"):
            try:
                bot_info = await bot.get_me()
                bot_username = bot_info.username or ""
            except Exception:
                pass

    async with db_session(request) as session:
        repo = CampaignRepository(session)
        existing = await repo.get_by_code(code)
        if existing:
            return web.json_response({"ok": False, "error": "این شناسه کمپین قبلاً تعریف شده است."}, status=400)

        created = await repo.create(code=code, name=name, cost=cost)
        await session.commit()
        deep_link = ad_link(bot_username, created.code)
        return web.json_response({
            "ok": True,
            "bot_username": bot_username,
            "campaign": {
                "id": created.id,
                "code": created.code,
                "name": created.name,
                "cost": created.cost,
                "deep_link": deep_link,
            }
        })


async def post_admin_campaign_delete(request: web.Request) -> web.Response:
    """Delete an ad/marketing campaign."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    cid = body.get("id")
    if not cid:
        return web.json_response({"ok": False, "error": "شناسه کمپین الزامی است."}, status=400)
    try:
        cid_int = int(cid)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "شناسه کمپین نامعتبر است."}, status=400)
    if cid_int <= 0:
        return web.json_response({"ok": False, "error": "شناسه کمپین نامعتبر است."}, status=400)

    from bot.db.repositories.campaign_repo import CampaignRepository

    async with db_session(request) as session:
        repo = CampaignRepository(session)
        ok = await repo.delete(cid_int)
        if ok:
            await session.commit()
        return web.json_response({"ok": ok})


async def get_admin_giveaways(request: web.Request) -> web.Response:
    """List scheduled giveaways with entry counts and winner summaries."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    from bot.services.giveaway_service import list_giveaways

    bot = request.app.get("bot")
    bot_username = getattr(getattr(bot, "_me", None), "username", "") if bot else ""
    if not bot_username and bot and hasattr(bot, "get_me"):
        try:
            bot_username = (await bot.get_me()).username or ""
        except Exception:
            bot_username = ""

    async with db_session(request) as session:
        giveaways = await list_giveaways(session, active_only=False, bot_username=bot_username)
    return web.json_response({"ok": True, "bot_username": bot_username, "giveaways": giveaways})


async def post_admin_giveaway_create(request: web.Request) -> web.Response:
    """Create a new Scheduled Giveaway Drop."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    from bot.services.giveaway_service import create_giveaway

    async with db_session(request) as session:
        res = await create_giveaway(
            session,
            title=body.get("title", ""),
            prize_type=body.get("prize_type", "spin_ticket"),
            prize_value=body.get("prize_value", 1),
            max_winners=body.get("max_winners", 1),
            duration_hours=body.get("duration_hours", 24),
            created_by_id=int(admin.get("id") or 0),
        )
    status_code = 200 if res.get("ok") else 400
    return web.json_response(res, status=status_code)


async def post_admin_giveaway_draw(request: web.Request) -> web.Response:
    """Immediately execute random winner draw for an active giveaway."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    raw_id = body.get("id") if isinstance(body, dict) else None
    if isinstance(raw_id, bool) or not str(raw_id or "").isdigit():
        return web.json_response({"ok": False, "error": "شناسه قرعه‌کشی نامعتبر است."}, status=400)

    from bot.services.giveaway_service import draw_giveaway_winners

    async with db_session(request) as session:
        res = await draw_giveaway_winners(
            session,
            int(raw_id),
            force=True,
            bot=request.app.get("bot"),
            cache=request.app.get("cache"),
        )
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def post_admin_giveaway_cancel(request: web.Request) -> web.Response:
    """Cancel an active giveaway cleanly."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    raw_id = body.get("id") if isinstance(body, dict) else None
    if isinstance(raw_id, bool) or not str(raw_id or "").isdigit():
        return web.json_response({"ok": False, "error": "شناسه قرعه‌کشی نامعتبر است."}, status=400)

    from bot.services.giveaway_service import cancel_giveaway

    async with db_session(request) as session:
        res = await cancel_giveaway(session, int(raw_id))
    return web.json_response(res, status=200 if res.get("ok") else 400)


async def post_admin_giveaway_delete(request: web.Request) -> web.Response:
    """Delete a giveaway permanently."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    raw_id = body.get("id") if isinstance(body, dict) else None
    if isinstance(raw_id, bool) or not str(raw_id or "").isdigit():
        return web.json_response({"ok": False, "error": "شناسه قرعه‌کشی نامعتبر است."}, status=400)

    from bot.services.giveaway_service import delete_giveaway

    async with db_session(request) as session:
        res = await delete_giveaway(session, int(raw_id))
    return web.json_response(res, status=200 if res.get("ok") else 400)
