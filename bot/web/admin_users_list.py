"""Admin Users List and Bulk Actions API."""
import asyncio
import logging
import math
from datetime import datetime, timezone
from typing import Any

from aiohttp import web
from sqlalchemy import and_, exists, func, or_, select

from bot.common.helpers import get_limit_bytes, get_used_bytes
from bot.db.models import AdminLog, Order, OrderStatus, ReferralReward, User
from bot.db.repositories.user_repo import UserRepository
from bot.services.app_settings import get_store_settings
from bot.services.formatting import country_flag
from bot.services.referral_tiers import resolve_partner_status
from bot.web.admin_common import _check_admin, db_session

try:
    import jdatetime
except ImportError:
    jdatetime = None

logger = logging.getLogger(__name__)

_ONLINE_CACHE: tuple[set[int], set[str], float] = (set(), set(), 0.0)
_ONLINE_COUNTRIES_CACHE: dict[str, list[dict[str, str]]] = {}
_PANEL_WARM_TASK: asyncio.Task[Any] | None = None


async def _warm_panel_users_cache(remnawave: Any, cache: Any) -> None:
    """Refresh Remnawave panel user snapshot in the background (SWR) without blocking requests."""
    import time

    try:
        raw_panel = await asyncio.wait_for(remnawave.get_all_panel_users(), timeout=8.0)
        if isinstance(raw_panel, list) and raw_panel and cache and hasattr(cache, "set"):
            await cache.set("tma:all_panel_users", raw_panel, ttl_seconds=180)
            await cache.set("tma:all_panel_users:ts", time.time(), ttl_seconds=180)
        if hasattr(remnawave, "get_nodes") and cache and hasattr(cache, "set"):
            raw_nodes = await asyncio.wait_for(remnawave.get_nodes(), timeout=5.0)
            if isinstance(raw_nodes, list):
                await cache.set("tma:cluster:nodes_overview", raw_nodes, ttl_seconds=180)
    except Exception as exc:
        logger.debug("Background panel cache warm skipped: %s", exc)


def _merge_country_entry(
    target_map: dict[str, list[dict[str, str]]],
    key: str,
    country_code: Any,
    node_name: Any = "",
) -> None:
    """Attach deduplicated country flag metadata to an account lookup key."""
    cc = str(country_code or "").strip().upper()
    if len(cc) != 2 or not cc.isalpha() or not key:
        return
    bucket = target_map.setdefault(key, [])
    if any(item.get("code") == cc for item in bucket):
        return
    bucket.append({
        "code": cc,
        "flag": country_flag(cc),
        "node": str(node_name or "").strip(),
    })


async def _extract_online_data(
    remnawave: Any,
    panel_users: list[dict[str, Any]] | None = None,
) -> tuple[set[int], set[str]]:
    """Collect telegram IDs and panel user IDs/UUIDs of active/connected users with 10s cache."""
    global _ONLINE_CACHE
    import time
    now = time.time()
    cached_tids, cached_uids, cache_time = _ONLINE_CACHE
    if (cached_tids or cached_uids) and (now - cache_time < 10.0):
        return cached_tids, cached_uids

    online_ids: set[int] = set()
    active_uids: set[str] = set()
    live_countries_map: dict[str, list[dict[str, str]]] = {}
    session_countries_map: dict[str, list[dict[str, str]]] = {}
    countries_map: dict[str, list[dict[str, str]]] = {}
    try:
        async def _safe_live_exp():
            if not hasattr(remnawave, "get_live_sessions_explorer"):
                return None
            try:
                return await asyncio.wait_for(remnawave.get_live_sessions_explorer(), timeout=4.0)
            except Exception as e:
                logger.debug("Live sessions explorer check error: %s", e)
                return None

        async def _safe_sessions():
            try:
                return await asyncio.wait_for(remnawave.get_active_sessions(), timeout=4.0) or []
            except Exception:
                return []

        async def _safe_hwids():
            if not hasattr(remnawave, "get_all_hwid_devices"):
                return []
            try:
                return await asyncio.wait_for(remnawave.get_all_hwid_devices(size=300), timeout=4.0) or []
            except Exception:
                return []

        live_exp, sessions, hwid_devs = await asyncio.gather(
            _safe_live_exp(), _safe_sessions(), _safe_hwids()
        )

        # 1. Live sessions explorer (real-time active connections across all nodes)
        if isinstance(live_exp, dict):
            user_list = (live_exp.get("all_online_users") or []) + (live_exp.get("top_active_users") or []) + (live_exp.get("multi_ip_users") or [])
            for tu in user_list:
                if isinstance(tu, dict):
                    uid = tu.get("userId") or tu.get("userUuid") or tu.get("id")
                    uname = tu.get("username")
                    if uid:
                        active_uids.add(str(uid).lower())
                    if uname:
                        active_uids.add(str(uname).lower())
                    for nc in (tu.get("nodeConnections") or []):
                        if not isinstance(nc, dict):
                            continue
                        cc = nc.get("countryCode") or nc.get("country_code")
                        nname = nc.get("nodeName") or nc.get("name") or ""
                        if uid:
                            _merge_country_entry(live_countries_map, str(uid).lower(), cc, nname)
                        if uname:
                            _merge_country_entry(live_countries_map, str(uname).lower(), cc, nname)

        # 2. Check active sessions endpoints if any
        for s in sessions:
            user_obj = s.get("user") if isinstance(s.get("user"), dict) else {}
            tid = (
                s.get("telegramId")
                or s.get("telegram_id")
                or user_obj.get("telegramId")
                or user_obj.get("telegram_id")
            )
            if not tid and str(user_obj.get("username", "")).startswith("tg_"):
                try:
                    tid = int(user_obj["username"].replace("tg_", ""))
                except ValueError:
                    pass
            if tid:
                try:
                    online_ids.add(int(tid))
                except (ValueError, TypeError):
                    pass

            uid = (
                s.get("userId")
                or s.get("user_id")
                or user_obj.get("id")
                or user_obj.get("uuid")
                or s.get("userUuid")
            )
            if uid:
                active_uids.add(str(uid).lower())
            node_obj = s.get("node") if isinstance(s.get("node"), dict) else {}
            sess_cc = s.get("countryCode") or s.get("country_code") or node_obj.get("countryCode")
            sess_node = s.get("nodeName") or node_obj.get("name") or ""
            if sess_cc:
                if tid:
                    _merge_country_entry(session_countries_map, f"tg:{tid}", sess_cc, sess_node)
                if uid:
                    _merge_country_entry(session_countries_map, str(uid).lower(), sess_cc, sess_node)

        # 3. Check HWID devices
        if isinstance(hwid_devs, list):
            for d in hwid_devs:
                if isinstance(d, dict) and (d.get("isOnline") or d.get("online") or d.get("connected")):
                    uid = d.get("userId") or d.get("userUuid")
                    if uid:
                        active_uids.add(str(uid).lower())

        # 4. Map active_uids to telegram IDs from panel users (reusing bulk list when provided)
        p_users = panel_users if panel_users is not None else []
        for pu in p_users:
            p_uid = str(pu.get("id") or "").lower()
            p_uuid = str(pu.get("uuid") or "").lower()
            p_short = str(pu.get("shortId") or "").lower()
            p_uname = str(pu.get("username") or "").lower()
            is_p_online = bool(
                pu.get("isOnline")
                or pu.get("online")
                or pu.get("connected")
                or int(pu.get("activeSessionsCount") or 0) > 0
                or int(pu.get("connectedCount") or 0) > 0
            )
            if p_uid in active_uids or p_uuid in active_uids or p_short in active_uids or p_uname in active_uids or is_p_online:
                if p_uid:
                    active_uids.add(p_uid)
                if p_uuid:
                    active_uids.add(p_uuid)
                raw_tid = pu.get("telegramId") or pu.get("telegram_id")
                if not raw_tid and p_uname.startswith("tg_"):
                    try:
                        raw_tid = int(p_uname.replace("tg_", ""))
                    except ValueError:
                        pass
                if raw_tid:
                    try:
                        online_ids.add(int(raw_tid))
                    except (ValueError, TypeError):
                        pass
    except Exception as exc:
        logger.warning("Failed fetching online sessions for admin: %s", exc)

    # Prefer authoritative real-time node scan (`live_countries_map`) over potentially stale `sessions`
    if session_countries_map:
        for sk, s_items in session_countries_map.items():
            if sk not in live_countries_map:
                countries_map[sk] = s_items
    for lk, l_items in live_countries_map.items():
        countries_map[lk] = l_items

    _ONLINE_CACHE = (online_ids, active_uids, now)
    _ONLINE_COUNTRIES_CACHE.clear()
    _ONLINE_COUNTRIES_CACHE.update(countries_map)
    return online_ids, active_uids


async def _extract_online_telegram_ids(remnawave: Any) -> set[int]:
    """Collect telegram IDs of active/connected users."""
    tids, _ = await _extract_online_data(remnawave)
    return tids


def _classify_panel_account(panel_users: list[dict[str, Any]], now_utc: datetime) -> dict[str, Any]:
    """Compute traffic, expiration, and status flags for a user's primary panel account."""
    p = panel_users[0] if panel_users else {}
    panel_exists = bool(panel_users)

    used_bytes = get_used_bytes(p) if panel_exists else 0
    limit_bytes = get_limit_bytes(p) if panel_exists else 0
    used_gb = round(used_bytes / (1024**3), 2)
    limit_gb = round(limit_bytes / (1024**3), 2)

    if limit_bytes > 0:
        remaining_gb = max(0.0, round((limit_bytes - used_bytes) / (1024**3), 2))
    else:
        remaining_gb = -1.0 if panel_exists else 0.0

    days_left = None
    expire_jalali_str = ""
    expire_at_str = p.get("expireAt")
    if expire_at_str:
        try:
            exp_dt = datetime.fromisoformat(str(expire_at_str).replace("Z", "+00:00"))
            delta = exp_dt - now_utc
            days_left = max(0, int(math.ceil(delta.total_seconds() / 86400.0))) if delta.total_seconds() > 0 else 0
            if jdatetime:
                exp_j = jdatetime.datetime.fromgregorian(datetime=exp_dt)
                expire_jalali_str = f"{exp_j.year}/{exp_j.month:02d}/{exp_j.day:02d}"
        except Exception as exc:
            logger.debug("Failed parsing expireAt %r: %s", expire_at_str, exc)

    is_expiring = False
    is_expired = False
    is_limited = False
    is_disabled = False
    if panel_exists:
        status_up = str(p.get("status") or "").upper()
        is_disabled = status_up == "DISABLED"
        if (remaining_gb == 0.0 and limit_bytes > 0) or status_up == "LIMITED":
            is_limited = True
        elif (days_left is not None and days_left <= 0) or status_up == "EXPIRED":
            is_expired = True

        if not is_disabled and not is_expired and not is_limited:
            if (days_left is not None and 0 < days_left <= 3) or (0 <= remaining_gb <= 2.0 and limit_bytes > 0):
                is_expiring = True

    return {
        "p": p,
        "panel_exists": panel_exists,
        "used_gb": used_gb,
        "limit_gb": limit_gb,
        "remaining_gb": remaining_gb,
        "days_left": days_left,
        "expire_jalali_str": expire_jalali_str,
        "expire_at_str": expire_at_str,
        "is_expiring": is_expiring,
        "is_expired": is_expired,
        "is_limited": is_limited,
        "is_disabled": is_disabled,
    }


def _resolve_user_connected_countries(
    telegram_id: int,
    panel_users: list[dict[str, Any]],
    *,
    is_online: bool = False,
    nodes_by_uuid: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Collect deduplicated live or last-connected country flags for a user."""
    connected_countries: list[dict[str, Any]] = []
    seen_cc: set[str] = set()
    # First pass: prioritize per-account live scan entries over tg-wide session fallbacks
    for acc in panel_users:
        acc_keys = [
            str(acc.get("id") or "").lower(),
            str(acc.get("uuid") or "").lower(),
            str(acc.get("shortId") or "").lower(),
            str(acc.get("username") or "").lower(),
        ]
        for k in acc_keys:
            if not k:
                continue
            for c_item in _ONLINE_COUNTRIES_CACHE.get(k, []):
                cc_val = c_item.get("code") or ""
                if cc_val and cc_val not in seen_cc:
                    seen_cc.add(cc_val)
                    connected_countries.append({**c_item, "is_live": True})
    if not connected_countries:
        for c_item in _ONLINE_COUNTRIES_CACHE.get(f"tg:{telegram_id}", []):
            cc_val = c_item.get("code") or ""
            if cc_val and cc_val not in seen_cc:
                seen_cc.add(cc_val)
                connected_countries.append({**c_item, "is_live": True})
    if not connected_countries:
        for acc in panel_users:
            last_node = acc.get("lastConnectedNode") if isinstance(acc.get("lastConnectedNode"), dict) else {}
            last_uuid = str(
                last_node.get("uuid")
                or last_node.get("nodeUuid")
                or (acc.get("userTraffic") or {}).get("lastConnectedNodeUuid")
                or acc.get("lastConnectedNodeUuid")
                or ""
            ).strip().lower()
            node_meta = (nodes_by_uuid or {}).get(last_uuid, {}) if last_uuid else {}
            fallback_cc = str(last_node.get("countryCode") or node_meta.get("countryCode") or "").strip().upper()
            fallback_name = str(last_node.get("nodeName") or last_node.get("name") or node_meta.get("name") or "").strip()
            if len(fallback_cc) == 2 and fallback_cc.isalpha() and fallback_cc not in seen_cc:
                seen_cc.add(fallback_cc)
                connected_countries.append({
                    "code": fallback_cc,
                    "flag": country_flag(fallback_cc),
                    "node": fallback_name,
                    "is_live": bool(is_online),
                })
    return connected_countries


async def _fetch_partner_summaries(
    session: Any,
    users: list[User],
    store_settings: Any,
) -> dict[int, dict[str, Any]]:
    """Batch-load referral counts, commissions, and partner tier status for a page of users."""
    tids = [int(u.telegram_id) for u in users if getattr(u, "telegram_id", None) is not None]
    if not tids:
        return {}
    try:
        invites_res = await session.execute(
            select(User.referred_by_id, func.count(User.id))
            .where(User.referred_by_id.in_(tids))
            .group_by(User.referred_by_id)
        )
        invites_map = {int(tid): int(cnt or 0) for tid, cnt in invites_res.all() if tid is not None}

        rewards_res = await session.execute(
            select(
                ReferralReward.inviter_id,
                func.coalesce(func.sum(ReferralReward.commission_toman), 0),
                func.coalesce(func.sum(ReferralReward.reward_gb), 0),
            )
            .where(ReferralReward.inviter_id.in_(tids))
            .group_by(ReferralReward.inviter_id)
        )
        comm_map: dict[int, int] = {}
        gb_map: dict[int, int] = {}
        for inv_id, comm_sum, gb_sum in rewards_res.all():
            if inv_id is not None:
                comm_map[int(inv_id)] = int(comm_sum or 0)
                gb_map[int(inv_id)] = int(gb_sum or 0)

        tiers_enabled = bool(getattr(store_settings, "referral_partner_tiers_enabled", False))
        only_paying = bool(getattr(store_settings, "referral_partner_only_paying", True))
        qualified_map = dict(invites_map)
        if tiers_enabled and only_paying and invites_map:
            has_paid_order = exists(
                select(Order.id).where(
                    Order.telegram_id == User.telegram_id,
                    Order.status == OrderStatus.PAID.value,
                )
            )
            has_reward = exists(
                select(ReferralReward.id).where(
                    ReferralReward.inviter_id == User.referred_by_id,
                    ReferralReward.referee_id == User.telegram_id,
                    ReferralReward.applied.is_(True),
                )
            )
            q_res = await session.execute(
                select(User.referred_by_id, func.count(User.id))
                .where(
                    User.referred_by_id.in_(tids),
                    or_(has_paid_order, has_reward),
                )
                .group_by(User.referred_by_id)
            )
            qualified_map = {int(tid): int(cnt or 0) for tid, cnt in q_res.all() if tid is not None}

        out: dict[int, dict[str, Any]] = {}
        for u in users:
            tid = int(u.telegram_id)
            inv_cnt = invites_map.get(tid, 0)
            earned_comm = comm_map.get(tid, 0)
            if inv_cnt <= 0 and earned_comm <= 0 and not bool(getattr(u, "is_reseller", False)):
                continue
            q_cnt = qualified_map.get(tid, 0) if (tiers_enabled and only_paying) else inv_cnt
            p_status = resolve_partner_status(q_cnt, store_settings, lang="fa")
            cur_tier = p_status.get("current_tier") or {}
            out[tid] = {
                "invites_count": inv_cnt,
                "qualified_invites": q_cnt,
                "earned_commission": earned_comm,
                "earned_gb": gb_map.get(tid, 0),
                "effective_commission_percent": int(p_status.get("effective_commission_percent") or 0),
                "reseller_discount_pct": int(getattr(u, "reseller_discount_pct", 0) or 0) if getattr(u, "is_reseller", False) else 0,
                "tier_name": cur_tier.get("name_fa") or "",
                "tier_icon": cur_tier.get("icon") or "",
            }
        return out
    except Exception as exc:
        logger.debug("Partner summary aggregation skipped: %s", exc)
        return {}


def _serialize_user_item(
    u: User,
    panel_users: list[dict[str, Any]],
    balances: dict[int, int],
    online_ids: set[int],
    now_utc: datetime,
    status_filter: str,
    active_uids: set[str] | None = None,
    nodes_by_uuid: dict[str, dict[str, Any]] | None = None,
    partner_map: dict[int, dict[str, Any]] | None = None,
    blocked_ids: set[int] | None = None,
) -> dict[str, Any] | None:
    """Format single user record and apply status filtering."""
    info = _classify_panel_account(panel_users, now_utc)
    p = info["p"]
    panel_exists = info["panel_exists"]
    used_gb = info["used_gb"]
    limit_gb = info["limit_gb"]
    remaining_gb = info["remaining_gb"]
    days_left = info["days_left"]
    expire_jalali_str = info["expire_jalali_str"]
    expire_at_str = info["expire_at_str"]
    is_expiring = info["is_expiring"]
    is_expired = info["is_expired"]
    is_limited = info["is_limited"]
    is_disabled = info["is_disabled"]

    is_online = (u.telegram_id in online_ids) if online_ids else False
    if not is_online and panel_users:
        target_uids = active_uids or set()
        for acc in panel_users:
            acc_keys = {
                str(acc.get("id") or "").lower(),
                str(acc.get("uuid") or "").lower(),
                str(acc.get("shortId") or "").lower(),
                str(acc.get("username") or "").lower(),
            }
            acc_keys.discard("")
            if acc_keys & target_uids:
                is_online = True
                break
            if (
                acc.get("isOnline")
                or acc.get("online")
                or acc.get("connected")
                or int(acc.get("activeSessionsCount") or 0) > 0
                or int(acc.get("connectedCount") or 0) > 0
            ):
                is_online = True
                break

    if status_filter == "expiring" and not is_expiring:
        return None
    if status_filter == "expired" and not (is_expired or is_limited):
        return None
    if status_filter == "disabled" and not is_disabled:
        return None

    profile_name = getattr(u, "full_name", None)
    if not profile_name:
        p_desc = p.get("description") if (p and p.get("description") and p.get("description") != u.username and not str(p.get("description")).startswith("@")) else None
        p_name = p.get("name") if (p and p.get("name") and p.get("name") != u.username and not str(p.get("name")).startswith("@")) else None
        profile_name = p_desc or p_name

    user_reg_jalali = ""
    if getattr(u, "created_at", None) and jdatetime:
        try:
            reg_dt = u.created_at
            j_reg = jdatetime.datetime.fromgregorian(
                datetime=reg_dt if reg_dt.tzinfo else reg_dt.replace(tzinfo=timezone.utc)
            )
            user_reg_jalali = f"{j_reg.year}/{j_reg.month:02d}/{j_reg.day:02d}"
        except Exception as exc:
            logger.debug("Failed formatting created_at Jalali for user %s: %s", u.telegram_id, exc)

    connected_countries = _resolve_user_connected_countries(
        u.telegram_id,
        panel_users,
        is_online=is_online,
        nodes_by_uuid=nodes_by_uuid,
    )

    return {
        "telegram_id": u.telegram_id,
        "username": u.username,
        "full_name": profile_name or f"کاربر {u.telegram_id}",
        "wallet_balance": balances.get(u.telegram_id, 0),
        "is_banned": u.is_banned,
        "bot_blocked": bool(blocked_ids and int(u.telegram_id) in blocked_ids),
        "is_online": is_online,
        "connected_countries": connected_countries,
        "connected_flag": connected_countries[0]["flag"] if connected_countries else "",
        "is_expiring": is_expiring,
        "is_expired": is_expired,
        "is_limited": is_limited,
        "is_disabled": is_disabled,
        "avatar_url": f"/api/user/avatar?user_id={u.telegram_id}",
        "phone_number": u.phone_number if getattr(u, "phone_number", None) else "",
        "email": u.email if isinstance(getattr(u, "email", None), str) else "",
        "birth_date": u.birth_date if getattr(u, "birth_date", None) else "",
        "is_reseller": bool(getattr(u, "is_reseller", False)),
        "reseller_discount_pct": int(getattr(u, "reseller_discount_pct", 0) or 0),
        "reseller_brand_name": getattr(u, "reseller_brand_name", None) or "",
        "partner_summary": (partner_map or {}).get(int(u.telegram_id)) if getattr(u, "telegram_id", None) is not None else None,
        "created_at": u.created_at.isoformat() if getattr(u, "created_at", None) else None,
        "created_at_jalali": user_reg_jalali,
        "panel_account": {
            "exists": panel_exists,
            "username": p.get("username") or "",
            "status": p.get("status", "NONE"),
            "used_traffic_gb": used_gb,
            "limit_traffic_gb": limit_gb,
            "remaining_traffic_gb": remaining_gb,
            "days_left": days_left,
            "expire_jalali": expire_jalali_str,
            "expire_at": expire_at_str,
            "subscription_url": p.get("subscriptionUrl") or p.get("subscription_url") or "",
        } if panel_exists else None,
    }


def _map_panel_users_by_tid(
    all_panel: list[dict[str, Any]],
) -> tuple[dict[int, list[dict[str, Any]]], bool]:
    """Index bulk panel users by telegram_id and report whether all accounts mapped."""
    panel_by_tid: dict[int, list[dict[str, Any]]] = {}
    all_mapped = True
    for pu in all_panel:
        if not isinstance(pu, dict):
            continue
        raw_tid = pu.get("telegramId") or pu.get("telegram_id")
        if not raw_tid:
            uname = str(pu.get("username") or "").lower()
            if uname.startswith("tg_") and uname[3:].isdigit():
                raw_tid = uname[3:]
        if raw_tid and str(raw_tid).isdigit():
            panel_by_tid.setdefault(int(raw_tid), []).append(pu)
        else:
            all_mapped = False
    return panel_by_tid, all_mapped


async def get_admin_users(request: web.Request) -> web.Response:
    """Search and paginate users for admin management without N+1 panel lookups."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    query = request.query.get("q", "").strip()
    status_filter = request.query.get("filter", "all")
    raw_country = request.query.get("country", "").strip().upper()
    country_filter = raw_country if (len(raw_country) == 2 and raw_country.isalpha()) else ""
    sort_by = request.query.get("sort", "default").strip().lower()
    if sort_by not in ("default", "balance", "usage", "expiry"):
        sort_by = "default"
    try:
        page = max(1, int(request.query.get("page", 1)))
        limit = min(50, max(5, int(request.query.get("limit", 20))))
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "مقادیر صفحه‌بندی نامعتبر هستند."}, status=400)
    offset = (page - 1) * limit
    remnawave = request.app["remnawave"]
    cache = request.app.get("cache")
    force_refresh = request.query.get("refresh") in ("1", "true")
    now_utc = datetime.now(timezone.utc)

    global _PANEL_WARM_TASK
    import time

    all_panel: list[dict[str, Any]] | None = None
    if cache and hasattr(cache, "get") and not force_refresh:
        for ck, extract in (
            ("tma:all_panel_users", lambda v: v if isinstance(v, list) else None),
            ("snapshot:remnawave:cluster", lambda v: v.get("panel_users") if isinstance(v, dict) else None),
        ):
            try:
                raw_c = await cache.get(ck)
                ext = extract(raw_c)
                if isinstance(ext, list) and ext:
                    all_panel = ext
                    if ck == "tma:all_panel_users":
                        try:
                            cached_ts = await cache.get("tma:all_panel_users:ts")
                            if cached_ts is not None and (time.time() - float(cached_ts)) > 35.0:
                                if _PANEL_WARM_TASK is None or _PANEL_WARM_TASK.done():
                                    _PANEL_WARM_TASK = asyncio.create_task(_warm_panel_users_cache(remnawave, cache))
                        except Exception:
                            pass
                    break
            except Exception:
                pass

    # For text search, avoid pulling the full panel list when cache is cold; only enrich current page rows
    if all_panel is None and not query:
        try:
            raw_panel = await remnawave.get_all_panel_users()
            if isinstance(raw_panel, list):
                all_panel = raw_panel
                if cache and hasattr(cache, "set") and all_panel:
                    try:
                        await cache.set("tma:all_panel_users", all_panel, ttl_seconds=180)
                        await cache.set("tma:all_panel_users:ts", time.time(), ttl_seconds=180)
                    except Exception:
                        pass
        except Exception:
            all_panel = None

    panel_by_tid: dict[int, list[dict[str, Any]]] | None = None
    all_mapped = False
    if all_panel:
        panel_by_tid, all_mapped = _map_panel_users_by_tid(all_panel)

    nodes_by_uuid: dict[str, dict[str, Any]] = {}
    raw_nodes = None
    if cache and hasattr(cache, "get"):
        try:
            raw_nodes = await cache.get("tma:cluster:nodes_overview")
        except Exception:
            raw_nodes = None
    if raw_nodes is None and hasattr(remnawave, "get_nodes"):
        try:
            raw_nodes = await asyncio.wait_for(remnawave.get_nodes(), timeout=4.0)
            if isinstance(raw_nodes, list) and cache and hasattr(cache, "set"):
                await cache.set("tma:cluster:nodes_overview", raw_nodes, ttl_seconds=60)
        except Exception:
            raw_nodes = None
    if isinstance(raw_nodes, list):
        for rn in raw_nodes:
            if isinstance(rn, dict) and rn.get("uuid"):
                nodes_by_uuid[str(rn["uuid"]).strip().lower()] = rn

    condition = None
    use_fallback_status_scan = False
    if not query and status_filter in ("expiring", "expired", "disabled"):
        if panel_by_tid and all_mapped:
            matching_tids = []
            for tid_k, accs in panel_by_tid.items():
                c_info = _classify_panel_account(accs, now_utc)
                if status_filter == "expiring" and c_info["is_expiring"]:
                    matching_tids.append(tid_k)
                elif status_filter == "expired" and (c_info["is_expired"] or c_info["is_limited"]):
                    matching_tids.append(tid_k)
                elif status_filter == "disabled" and c_info["is_disabled"]:
                    matching_tids.append(tid_k)
            condition = User.telegram_id.in_(matching_tids or [-1])
        else:
            use_fallback_status_scan = True

    async with db_session(request) as session:
        user_repo = UserRepository(session)
        online_ids, active_uids = await _extract_online_data(remnawave, panel_users=all_panel or [])
        store_settings = await get_store_settings(session)
        from bot.services.bot_block_tracker import get_blocked_user_ids

        blocked_ids = await get_blocked_user_ids(session, cache=cache)

        if status_filter == "banned":
            condition = User.is_banned.is_(True)
        elif status_filter == "bot_blocked":
            condition = User.telegram_id.in_(list(blocked_ids) or [-1])
        elif status_filter == "online":
            condition = User.telegram_id.in_(list(online_ids)) if online_ids else User.telegram_id.in_([-1])
        elif status_filter == "partners":
            condition = or_(
                User.is_reseller.is_(True),
                User.telegram_id.in_(
                    select(User.referred_by_id).where(User.referred_by_id.is_not(None))
                ),
            )

        if country_filter and not query and not use_fallback_status_scan:
            country_tids: set[int] = set()
            for cache_key, c_list in _ONLINE_COUNTRIES_CACHE.items():
                if cache_key.startswith("tg:") and any(c.get("code") == country_filter for c in c_list):
                    tid_raw = cache_key[3:]
                    if tid_raw.isdigit():
                        country_tids.add(int(tid_raw))
            if panel_by_tid is not None:
                for tid_k, p_accs in panel_by_tid.items():
                    resolved_cc = _resolve_user_connected_countries(
                        tid_k, p_accs, is_online=(tid_k in online_ids), nodes_by_uuid=nodes_by_uuid
                    )
                    if any(c.get("code") == country_filter for c in resolved_cc):
                        country_tids.add(tid_k)
            if panel_by_tid is not None or country_tids:
                c_cond = User.telegram_id.in_(list(country_tids) or [-1])
                condition = and_(condition, c_cond) if condition is not None else c_cond
            else:
                use_fallback_status_scan = True

        if query:
            total = await user_repo.count_search(query)
            users = await user_repo.search(query, limit=limit, offset=offset)
            balances = await user_repo.balances_for([u.telegram_id for u in users])
        elif use_fallback_status_scan:
            # Bound fallback scan to avoid loading 10k+ unmapped rows into memory
            fallback_cap = min(500, offset + limit * 5)
            users = await user_repo.list_paginated(0, fallback_cap, condition)
            total = 0
            balances = await user_repo.balances_for([u.telegram_id for u in users])
        elif sort_by != "default":
            total = await user_repo.count(condition)
            all_matching = await user_repo.list_paginated(0, 2000, condition)
            balances = await user_repo.balances_for([u.telegram_id for u in all_matching])
            panel_map = panel_by_tid or {}

            def _sort_key(usr: User):
                tid = usr.telegram_id
                if sort_by == "balance":
                    return (-int(balances.get(tid, 0)), usr.id)
                info = _classify_panel_account(panel_map.get(tid, []), now_utc)
                if sort_by == "usage":
                    return (-float(info["used_gb"] or 0.0), usr.id)
                # expiry: expiring/active finite days first, expired next, unlimited/missing last
                d_left = info["days_left"]
                has_finite = 0 if (info["panel_exists"] and d_left is not None) else 1
                return (has_finite, int(d_left) if d_left is not None else 999999, usr.id)

            all_matching.sort(key=_sort_key)
            users = all_matching[offset : offset + limit]
            balances = {u.telegram_id: balances.get(u.telegram_id, 0) for u in users}
        else:
            total = await user_repo.count(condition)
            users = await user_repo.list_paginated(offset, limit, condition)
            balances = await user_repo.balances_for([u.telegram_id for u in users])

        partner_map = await _fetch_partner_summaries(session, users, store_settings)

    if panel_by_tid is not None and all_mapped:
        panel_fetch_results = [panel_by_tid.get(u.telegram_id, []) for u in users]
    else:
        sem = asyncio.Semaphore(5)

        async def _fetch_single_panel(uid: int):
            if panel_by_tid is not None and uid in panel_by_tid:
                return panel_by_tid[uid]
            async with sem:
                try:
                    return await asyncio.wait_for(remnawave.get_users_by_telegram_id(uid), timeout=4.0) or []
                except Exception as exc:
                    logger.warning("Failed fetching panel user for %s: %s", uid, exc)
                    return []

        panel_fetch_results = await asyncio.gather(*[_fetch_single_panel(u.telegram_id) for u in users])

    user_items = []
    for u, p_users in zip(users, panel_fetch_results, strict=True):
        item = _serialize_user_item(
            u,
            p_users if isinstance(p_users, list) else [],
            balances,
            online_ids,
            now_utc,
            status_filter,
            active_uids,
            nodes_by_uuid=nodes_by_uuid,
            partner_map=partner_map,
            blocked_ids=blocked_ids,
        )
        if item is not None:
            if country_filter and (query or use_fallback_status_scan):
                if not any(c.get("code") == country_filter for c in item.get("connected_countries") or []):
                    continue
            user_items.append(item)

    if use_fallback_status_scan or (country_filter and query):
        total = len(user_items)
        user_items = user_items[offset : offset + limit]

    country_sets: dict[str, set[str]] = {}
    for c_key, c_list in _ONLINE_COUNTRIES_CACHE.items():
        if not c_key.startswith("tg:"):
            continue
        for c_item in c_list:
            cc_val = str(c_item.get("code") or "").strip().upper()
            if len(cc_val) == 2 and cc_val.isalpha():
                country_sets.setdefault(cc_val, set()).add(c_key)
    if panel_by_tid:
        for tid_k, p_accs in panel_by_tid.items():
            for c_item in _resolve_user_connected_countries(
                tid_k, p_accs, is_online=(tid_k in online_ids), nodes_by_uuid=nodes_by_uuid
            ):
                cc_val = str(c_item.get("code") or "").strip().upper()
                if len(cc_val) == 2 and cc_val.isalpha():
                    country_sets.setdefault(cc_val, set()).add(f"tg:{tid_k}")
    for item in user_items:
        for c_item in item.get("connected_countries") or []:
            cc_val = str(c_item.get("code") or "").strip().upper()
            if len(cc_val) == 2 and cc_val.isalpha():
                country_sets.setdefault(cc_val, set()).add(f"tg:{item['telegram_id']}")

    available_countries = [
        {"code": cc_val, "count": len(keys)}
        for cc_val, keys in sorted(country_sets.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    ][:10]

    return web.json_response({
        "ok": True,
        "users": user_items,
        "total": total,
        "page": page,
        "limit": limit,
        "available_countries": available_countries,
    })


async def post_admin_users_bulk_action(request: web.Request) -> web.Response:
    """Execute bulk traffic/days extension or deletion across users."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "فرمت داده نامعتبر است."}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "فرمت داده نامعتبر است."}, status=400)

    action_type = body.get("action_type")
    try:
        amount = int(body.get("amount") or body.get("value") or 0)
    except (ValueError, TypeError):
        amount = 0

    if action_type not in ("add_traffic", "add_days", "delete_users"):
        return web.json_response({"ok": False, "error": "نوع عملیات نامعتبر است."}, status=400)

    # For dangerous delete operations, target MUST be explicitly specified and server-side confirmed
    raw_target = body.get("target") or body.get("audience")
    if action_type == "delete_users":
        if not raw_target:
            return web.json_response({"ok": False, "error": "مشخص کردن جامعه هدف برای عملیات حذف الزامی است."}, status=400)
        target = str(raw_target).strip()
        if target.lower() in ("all", "all_panel"):
            return web.json_response({"ok": False, "error": "حذف همگانی تمام کاربران پنل از این بخش مجاز نیست."}, status=400)
        confirm_token = str(body.get("confirm") or "").strip().upper()
        if confirm_token != "DELETE":
            return web.json_response({"ok": False, "error": "جهت تایید حذف گروهی، ارسال فیلد confirm: 'DELETE' الزامی است."}, status=400)
    else:
        target = raw_target or "all_active"

    if action_type in ("add_traffic", "add_days") and amount <= 0:
        return web.json_response({"ok": False, "error": "مقدار عددی معتبر نیست."}, status=400)

    remnawave = request.app["remnawave"]
    all_users = await remnawave.get_all_panel_users(size=2000) or []
    if not all_users:
        return web.json_response({"ok": False, "error": "هیچ کاربری در پنل یافت نشد."}, status=404)

    # Filter target users
    if target == "selected":
        raw_ids = body.get("user_ids", [])
        selected_ids = {str(x).strip() for x in raw_ids if str(x).strip()}
        if not selected_ids:
            return web.json_response({"ok": False, "error": "هیچ کاربری انتخاب نشده است."}, status=400)
        target_users = [
            u for u in all_users
            if str(u.get("id") or "").strip() in selected_ids
            or str(u.get("uuid") or "").strip() in selected_ids
            or str(u.get("telegramId") or "").strip() in selected_ids
        ]
    elif target == "by_status":
        target_status = str(body.get("target_status") or "").upper().strip()
        if not target_status:
            return web.json_response({"ok": False, "error": "وضعیت کاربران جهت فیلتر الزامی است."}, status=400)
        target_users = [u for u in all_users if (u.get("status") or "").upper() == target_status]
    elif target == "all_active":
        target_users = [u for u in all_users if (u.get("status") or "").upper() == "ACTIVE"]
    elif target.lower() in ("all", "all_panel"):
        if action_type == "delete_users":
            return web.json_response({"ok": False, "error": "حذف همگانی تمام کاربران پنل از این بخش مجاز نیست."}, status=400)
        target_users = all_users
    else:
        return web.json_response({"ok": False, "error": f"جامعه هدف مشخص‌شده نامعتبر است: {target}"}, status=400)

    if not target_users:
        return web.json_response({"ok": False, "error": "هیچ کاربری با فیلتر مشخص‌شده یافت نشد."}, status=404)

    # Handle deletion
    if action_type == "delete_users":
        success_count = 0
        fail_count = 0
        batch_size = 10
        for i in range(0, len(target_users), batch_size):
            batch = target_users[i : i + batch_size]
            tasks = [remnawave.delete_user(u.get("id")) for u in batch if u.get("id")]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for u, r in zip(batch, results, strict=False):
                if r is True:
                    success_count += 1
                else:
                    fail_count += 1
                    logger.warning(
                        "Bulk delete user failed for user_id=%s username=%s: %s",
                        u.get("id"), u.get("username"), r,
                    )

        admin_tg = admin.get("telegram_id", 0)
        log_level_func = logger.warning if target in ("all_panel", "all") else logger.info
        log_level_func(
            "Bulk user deletion executed: admin_id=%s target=%s total=%s success=%s fail=%s",
            admin_tg, target, len(target_users), success_count, fail_count,
        )

        detail_msg = f"حذف گروهی {success_count} کاربر از پنل (ناموفق: {fail_count})"
        try:
            async with db_session(request) as session:
                session.add(AdminLog(admin_id=admin.get("telegram_id", 0), action="BULK_USERS_DELETE", detail=detail_msg))
                await session.commit()
        except Exception as e:
            logger.warning("Failed to save AdminLog for bulk delete: %s", e)

        cache = request.app.get("cache")
        if cache:
            await cache.delete("tma:admin:overview")

        return web.json_response({
            "ok": True,
            "message": f"{success_count} کاربر با موفقیت از پنل حذف شدند.",
            "deleted_count": success_count,
            "failed_count": fail_count,
        })

    extra_gb = amount if action_type == "add_traffic" else 0
    extra_days = amount if action_type == "add_days" else 0
    res = await remnawave.bulk_update_users(target_users, extra_gb=extra_gb, extra_days=extra_days)

    action_label = f"افزایش {amount} گیگابایت حجم" if action_type == "add_traffic" else f"تمدید {amount} روزه اعتبار"
    detail_msg = f"{action_label} برای {res['success_count']} کاربر اعمال شد."
    try:
        async with db_session(request) as session:
            session.add(AdminLog(admin_id=admin.get("telegram_id", 0), action="BULK_USERS_UPDATE", detail=detail_msg))
            await session.commit()
    except Exception as e:
        logger.warning("Failed to save AdminLog for bulk action: %s", e)

    return web.json_response({
        "ok": True,
        "message": f"{action_label} به {res['success_count']} کاربر با موفقیت اعمال شد.",
        "details": res,
    })
