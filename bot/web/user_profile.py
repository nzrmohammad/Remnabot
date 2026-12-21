"""User dashboard and profile endpoint for Telegram Mini App.

Decomposed into focused calculation layers:
- `_calc_bandwidth_stats`: Network usage series, today/yesterday/week bandwidth breakdowns
- `_calc_usage_curves`: Traffic split (up/down), device platforms, hourly curves, donut shares
- `_build_active_subscription`: Remnawave account stats, devices, expiration, sub link
- `_fetch_transaction_history`: Orders, topups, and admin wallet adjustment timelines
- `_fetch_user_perks_and_settings`: Wheel status, won coupons, reports & alert preferences
- `get_user_me`: Lightweight async controller orchestrating user dashboard data
"""
import asyncio
import inspect
import json
import logging
import re
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime
from aiohttp import web
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from bot.common.links import ref_link as build_ref_link
from bot.common.links import resolve_bot_username
from bot.db.models import (
    Coupon,
    CouponUsage,
    Order,
    OrderStatus,
    Service,
    User,
    Wallet,
    WalletLedger,
)
from bot.db.repositories.alert_repo import AlertRepository
from bot.db.repositories.referral_repo import ReferralRepository
from bot.db.repositories.report_repo import ReportRepository
from bot.db.repositories.service_repo import SERVICE_ORDER_BY
from bot.db.repositories.user_repo import UserRepository, normalize_email_address
from bot.locales.texts import normalize_lang
from bot.services.app_settings import (
    extract_account_squad_uuids,
    get_store_settings,
    is_account_authorized_for_custom_plan,
    is_maintenance,
    parse_allowed_squad_uuids,
    parse_telegram_proxies,
)
from bot.services.formatting import COUNTRY_FLAGS_MAP, country_flag, now_tz
from bot.services.loyalty import get_user_loyalty
from bot.services.wallet_history import fetch_user_transactions, format_jalali_dt
from bot.web.admin_overview_charts import USERS_PERIODIC_BANDWIDTH_CACHE_KEY  # noqa: F401

FLAG_EMOJI_RE = re.compile(r"[\U0001F1E6-\U0001F1FF]{2}")


def _extract_node_flag(node: dict[str, Any]) -> str | None:
    """Extract a country flag emoji from node metadata, name, or country code."""
    if not isinstance(node, dict):
        return None
    cc = str(node.get("countryCode") or node.get("country_code") or node.get("country") or "").strip().upper()
    if cc and len(cc) == 2 and cc.isalpha() and cc != "XX":
        f = country_flag(cc)
        if f and f != "🌐":
            return f
    name = str(node.get("name") or node.get("nodeName") or "")
    m = FLAG_EMOJI_RE.search(name)
    if m:
        return m.group(0)
    tags_str = " ".join(str(t) for t in (node.get("tags") or []) if t)
    search_text = f"{name} {node.get('country_name') or ''} {node.get('address') or ''} {node.get('hostname') or ''} {node.get('city') or ''} {node.get('remark') or ''} {tags_str}".lower()
    for kw, (f_emoji, _) in sorted(COUNTRY_FLAGS_MAP.items(), key=lambda x: len(x[0]), reverse=True):
        if kw in search_text:
            return f_emoji
    if "ایران" in search_text or "تهران" in search_text:
        return "🇮🇷"
    return None


def _collect_token_values(items: Any, keys: tuple[str, ...]) -> set[str]:
    """Extract lowercased string identifiers from a dict list or string list."""
    tokens: set[str] = set()
    if not isinstance(items, list):
        return tokens
    for item in items:
        if isinstance(item, dict):
            for k in keys:
                val = item.get(k)
                if val is not None and str(val).strip():
                    tokens.add(str(val).strip().lower())
        elif item:
            tokens.add(str(item).strip().lower())
    return tokens


def _extract_node_squad_and_inbound_tokens(node: dict[str, Any]) -> tuple[set[str], set[str]]:
    """Collect squad aliases and active inbound UUIDs/tags linked to a panel node."""
    squad_keys = ("uuid", "id", "name")
    inbound_keys = ("uuid", "id", "tag", "inboundTag")
    squad_tokens = _collect_token_values(
        node.get("internalSquads") or node.get("squads") or node.get("activeInternalSquads"),
        squad_keys,
    )
    inbounds = node.get("inbounds") or []
    cfg_profile = node.get("configProfile") if isinstance(node.get("configProfile"), dict) else {}
    active_inbounds = cfg_profile.get("activeInbounds") or node.get("activeInbounds") or []

    inbound_tokens = _collect_token_values(inbounds, inbound_keys) | _collect_token_values(active_inbounds, inbound_keys)
    for ib in inbounds:
        if isinstance(ib, dict):
            squad_tokens |= _collect_token_values(ib.get("internalSquads") or ib.get("squads"), squad_keys)
    return squad_tokens, inbound_tokens
from bot.web.cache import FastCache
from bot.web.user_common import db_session, require_user, resolve_tma_lang

logger = logging.getLogger(__name__)


from bot.web.admin_overview_charts import (
    get_periodic_bandwidth_cache_key,
    get_periodic_users_bandwidth,
)
from bot.web.user_subscription_detail import (
    build_active_subscription as _build_active_subscription,
)

_format_jalali_dt = format_jalali_dt
_USER_ME_INFLIGHT: dict[str, asyncio.Future] = {}


def _resolve_support_link(raw_contact: str | None) -> str:
    """Normalize admin support contact handle/URL into a clickable https link."""
    raw = str(raw_contact or "").strip()
    if not raw or raw in ("—", "-"):
        return ""
    if raw.startswith(("http://", "https://")):
        return raw
    if raw.startswith("t.me/"):
        return f"https://{raw}"
    if raw.startswith("@"):
        return f"https://t.me/{raw[1:]}"
    return f"https://t.me/{raw}"


async def _fetch_transaction_history(
    session: Any, telegram_id: int, tz_name: str, *, lang: str = "fa"
) -> list[dict[str, Any]]:
    """Fetch unified orders, topups, crypto, card-auto, and admin adjustments sorted by timestamp."""
    return await fetch_user_transactions(session, telegram_id, tz_name, include_failed_orders=True, limit=50, lang=lang)


async def _fetch_periodic_bw(remnawave: Any, cache: FastCache, now_utc: datetime) -> dict[str, Any] | None:
    """Resolve daily/nightly/weekly/monthly user traffic aggregates from cache or panel."""
    try:
        bw_cache_key = get_periodic_bandwidth_cache_key(now_utc)
        cached_bw = await cache.get(bw_cache_key)
        tehran_tz = ZoneInfo("Asia/Tehran")
        now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
        today_tehran_str = now_tehran.strftime("%Y-%m-%d")
        if (
            cached_bw
            and isinstance(cached_bw, dict)
            and cached_bw.get("tehran_date") == today_tehran_str
            and "weekly" in cached_bw
            and "daily" in cached_bw
            and "nightly" in cached_bw
        ):
            return cached_bw
        all_panel = None
        for key_cand, extract in (
            ("tma:all_panel_users", lambda v: v if isinstance(v, list) else None),
            ("snapshot:remnawave:cluster", lambda v: v.get("panel_users") if isinstance(v, dict) else None),
        ):
            raw_cached = await cache.get(key_cand)
            extracted = extract(raw_cached)
            if extracted:
                all_panel = extracted
                break
        if all_panel is None:
            all_panel = await asyncio.wait_for(remnawave.get_all_panel_users(size=1000), timeout=2.5) or []
            if all_panel:
                await cache.set("tma:all_panel_users", all_panel, ttl_seconds=120)
        return await asyncio.wait_for(
            get_periodic_users_bandwidth(remnawave, cache, all_panel, now_utc),
            timeout=2.5,
        )
    except Exception as exc:
        logger.debug("Failed resolving periodic bandwidth aggregates: %s", exc)
        return None


def _build_user_leaderboard_payload(
    periodic_bw: dict[str, Any] | None,
    panel_users: list[dict[str, Any]],
    telegram_id: int,
    req_account_id: str | None,
    active_primary: dict[str, Any] | None,
    user_lang: str,
    alias_map: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build anonymized Top-20 user leaderboard payload across periods respecting user alias preferences."""
    if not isinstance(periodic_bw, dict):
        return {}
    my_user_ids = {str(p["id"]) for p in panel_users if isinstance(p, dict) and p.get("id")}

    def _build_user_lb(lb_item: Any, gb_key_override: str | None = None) -> dict[str, Any]:
        if not lb_item or not isinstance(lb_item, dict):
            return {
                "top_20": [],
                "labels": [],
                "data": [],
                "my_rank": None,
                "my_used_gb": 0.0,
                "in_top_20": False,
                "diff_gb": 0.0,
                "month_name": None,
                "period_label": "",
            }
        all_u = lb_item.get("all_users", [])
        gb_key = gb_key_override or lb_item.get("gb_key", "used_gb")
        top_20 = []
        my_rank = None
        my_used_gb = 0.0

        for idx, u in enumerate(all_u):
            uid_str = str(u.get("id", ""))
            u_tg_id = str(u.get("telegram_id", ""))
            is_me = bool(
                (u_tg_id and u_tg_id == str(telegram_id))
                or (uid_str and uid_str in my_user_ids)
                or (req_account_id and uid_str == str(req_account_id))
                or (active_primary and uid_str == str(active_primary.get("id", "")))
            )
            used_val = u.get(gb_key, 0.0)

            if is_me and my_rank is None:
                my_used_gb = used_val
                if used_val > 0:
                    my_rank = idx + 1

            if idx < 20 and used_val > 0:
                raw_uname = u.get("username") or f"user_{u.get('id')}"
                alias_pref = (alias_map or {}).get(u_tg_id or (str(telegram_id) if is_me else "")) or {}
                alias_mode = str(alias_pref.get("leaderboard_alias_mode") or "telegram")
                alias_name = str(alias_pref.get("leaderboard_alias_name") or "").strip()
                you_suffix = f" ({'You' if user_lang == 'en' else 'شما'})"
                if alias_mode == "anonymous":
                    anon_base = "Anonymous" if user_lang == "en" else "کاربر ناشناس"
                    display_name = f"{anon_base}{you_suffix}" if is_me else anon_base
                elif alias_mode == "alias" and alias_name:
                    display_name = f"{alias_name}{you_suffix}" if is_me else alias_name
                elif is_me:
                    display_name = f"{raw_uname}{you_suffix}"
                elif len(raw_uname) > 4:
                    display_name = f"{raw_uname[:2]}***{raw_uname[-1]}"
                else:
                    display_name = f"{raw_uname[:1]}***"

                top_20.append({
                    "rank": idx + 1,
                    "username": display_name,
                    "used_gb": used_val,
                    "is_me": is_me,
                })

        cutoff_gb = top_20[-1]["used_gb"] if top_20 else 0.0
        diff_gb = round(max(0.0, cutoff_gb - my_used_gb), 2) if (my_rank and my_rank > 20 and my_used_gb > 0) else 0.0

        return {
            "top_20": top_20,
            "labels": [u["username"] for u in top_20],
            "data": [u["used_gb"] for u in top_20],
            "my_rank": my_rank if (my_used_gb > 0) else None,
            "my_used_gb": my_used_gb,
            "in_top_20": bool(my_rank and my_rank <= 20 and my_used_gb > 0),
            "diff_gb": diff_gb,
            "month_name": lb_item.get("month_name"),
            "period_label": lb_item.get("label", ""),
        }

    out: dict[str, Any] = {
        "daily": _build_user_lb(periodic_bw.get("daily", {}), "daily_gb"),
        "nightly": _build_user_lb(periodic_bw.get("nightly", {}), "yesterday_gb"),
        "weekly": _build_user_lb(periodic_bw.get("weekly", {}), "week_gb"),
        "monthly_30d": _build_user_lb(periodic_bw.get("monthly_30d", {}), "month_30d_gb"),
        "calendar_months": {},
        "gregorian_months": {},
    }
    for key in ("calendar_months", "gregorian_months"):
        src_months = periodic_bw.get(key, {})
        for m_name, m_lb in src_months.items():
            built_m = _build_user_lb(m_lb)
            if isinstance(m_lb, dict) and "weeks" in m_lb:
                built_m["weeks"] = {w_k: _build_user_lb(w_v) for w_k, w_v in m_lb["weeks"].items()}
            out[key][m_name] = built_m

    avail_months = periodic_bw.get("available_months", [])
    out["available_months"] = avail_months
    out["gregorian_available_months"] = periodic_bw.get("gregorian_available_months", [])
    if avail_months and avail_months[0] in out["calendar_months"]:
        out["monthly"] = out["calendar_months"][avail_months[0]]
    else:
        out["monthly"] = _build_user_lb(periodic_bw.get("monthly", {}))
    return out


async def _fetch_leaderboard_alias_map(
    session: Any, periodic_bw: dict[str, Any] | None, extra_tid: int | None = None
) -> dict[str, dict[str, Any]]:
    """Batch-load leaderboard alias preferences for visible Top-20 users (zero N+1)."""
    tids: set[str] = set()
    if extra_tid is not None:
        tids.add(str(int(extra_tid)))
    if isinstance(periodic_bw, dict):
        items: list[Any] = [
            periodic_bw.get(k) for k in ("daily", "nightly", "weekly", "monthly_30d", "monthly")
        ]
        for grp in ("calendar_months", "gregorian_months"):
            for m_val in (periodic_bw.get(grp) or {}).values():
                items.append(m_val)
                if isinstance(m_val, dict) and isinstance(m_val.get("weeks"), dict):
                    items.extend(m_val["weeks"].values())
        for lb_item in items:
            if not isinstance(lb_item, dict):
                continue
            for u in (lb_item.get("all_users") or [])[:20]:
                tg_id = str(u.get("telegram_id") or "").strip()
                if tg_id.isdigit():
                    tids.add(tg_id)
    if not tids:
        return {}
    try:
        from bot.db.models import AppSetting
        from bot.services.user_preferences import USER_PREFS_PREFIX, sanitize_user_prefs

        keys = [f"{USER_PREFS_PREFIX}{tid}" for tid in tids]
        res = await session.execute(select(AppSetting).where(AppSetting.key.in_(keys)))
        out: dict[str, dict[str, Any]] = {}
        for row in res.scalars().all():
            tid_key = str(row.key).removeprefix(USER_PREFS_PREFIX)
            out[tid_key] = sanitize_user_prefs(row.value)
        return out
    except Exception:
        return {}


async def _fetch_user_perks_and_settings(
    session: Any, cache: FastCache, telegram_id: int, has_active_sub: bool, db_user: Any = None
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], float, bool]:
    """Fetch user alert/report preferences, active won coupons, and lucky wheel status."""
    last_spin_dt = getattr(db_user, "wheel_last_spin_at", None) if db_user else None
    cooldown_left = 0
    if isinstance(last_spin_dt, datetime):
        if last_spin_dt.tzinfo is None:
            last_spin_dt = last_spin_dt.replace(tzinfo=timezone.utc)
        elapsed = (datetime.now(timezone.utc) - last_spin_dt).total_seconds()
        if elapsed < 86400:
            cooldown_left = max(1, int(86400 - elapsed))
    else:
        last_spin = await cache.get(f"tma:user:{telegram_id}:wheel_last_spin")
        if last_spin is not None:
            try:
                elapsed = time.time() - float(last_spin)
                if elapsed < 86400:
                    cooldown_left = max(1, int(86400 - elapsed))
            except (ValueError, TypeError):
                pass

    wheel_streak = int(getattr(db_user, "wheel_streak", 0) or 0) if db_user else 0
    spin_tickets = int(getattr(db_user, "spin_tickets", 0) or 0) if db_user else 0
    streak_multiplier = 1.5 if wheel_streak >= 3 else (1.2 if wheel_streak == 2 else 1.0)

    wheel_status = {
        "can_spin": bool(has_active_sub and (cooldown_left <= 0 or spin_tickets > 0)),
        "has_active_sub": has_active_sub,
        "next_spin_seconds": cooldown_left,
        "streak": wheel_streak,
        "streak_multiplier": streak_multiplier,
        "spin_tickets": spin_tickets,
    }

    from bot.services.menu import parse_clean_scopes

    rep_settings_data = {
        "nightly": True,
        "weekly": True,
        "monthly": True,
        "clean_reports": True,
        "clean_scopes": parse_clean_scopes(None),
        "wheel_notify": True,
    }
    try:
        rep_settings = await ReportRepository(session).get_settings(telegram_id)
        rep_settings_data = {
            "nightly": bool(rep_settings.nightly),
            "weekly": bool(rep_settings.weekly),
            "monthly": bool(rep_settings.monthly),
            "clean_reports": bool(rep_settings.clean_reports),
            "clean_scopes": parse_clean_scopes(getattr(rep_settings, "clean_scopes_json", None)),
            "wheel_notify": bool(rep_settings.wheel_notify),
        }
    except Exception as exc:
        logger.warning("Failed to fetch report settings for %s: %s", telegram_id, exc)

    alert_settings_data = {
        "low_traffic": True,
        "expire_warning": True,
        "traffic_percent": 80,
        "expire_days": 3,
        "auto_renew_shortage_notify": True,
    }
    try:
        from bot.db.repositories.app_setting_repo import AppSettingRepository

        alert_settings = await AlertRepository(session).get_settings(telegram_id)
        ar_shortage_raw = await AppSettingRepository(session).get(
            f"user_pref:{telegram_id}:auto_renew_shortage_notify"
        )
        alert_settings_data = {
            "low_traffic": bool(alert_settings.traffic_percent > 0),
            "expire_warning": bool(alert_settings.expire_days > 0),
            "traffic_percent": alert_settings.traffic_percent if alert_settings.traffic_percent > 0 else 80,
            "expire_days": alert_settings.expire_days if alert_settings.expire_days > 0 else 3,
            "auto_renew_shortage_notify": (ar_shortage_raw != "0"),
        }
    except Exception as exc:
        logger.warning("Failed to fetch alert settings for %s: %s", telegram_id, exc)

    won_coupons_raw = await cache.get(f"wheel:user_coupons:{telegram_id}") or []
    now_dt_utc = datetime.now(timezone.utc)
    # Strictly filter only coupons with a valid future expiration date
    active_won_coupons = [
        c for c in won_coupons_raw
        if c.get("expires_at") and c.get("expires_at", "") > now_dt_utc.isoformat()
    ]

    try:
        if active_won_coupons:
            used_ids_res = await session.execute(select(CouponUsage.coupon_id).where(CouponUsage.telegram_id == telegram_id))
            used_ids = set(used_ids_res.scalars().all())
            active_codes = [c.get("code") for c in active_won_coupons if c.get("code")]
            if active_codes:
                valid_db_res = await session.execute(
                    select(Coupon).where(
                        Coupon.code.in_(active_codes),
                        Coupon.is_active.is_(True),
                        Coupon.used_count < Coupon.max_uses,
                        or_(Coupon.expires_at.is_(None), Coupon.expires_at > now_dt_utc),
                    )
                )
                valid_map = {dbc.code: dbc for dbc in valid_db_res.scalars().all()}
                # Keep only coupons that exist, are active, not expired, and not yet used by user
                active_won_coupons = [
                    c for c in active_won_coupons
                    if c.get("code") in valid_map and valid_map[c.get("code")].id not in used_ids
                ]
    except Exception as exc:
        logger.debug("Failed to verify user coupons in DB for %s: %s", telegram_id, exc)

    from bot.services.user_preferences import default_user_prefs, get_user_prefs

    user_prefs_data = default_user_prefs()
    try:
        user_prefs_data = await get_user_prefs(session, telegram_id, cache=cache)
    except Exception as exc:
        logger.warning("Failed to fetch extended user prefs for %s: %s", telegram_id, exc)

    settings_combined = {**rep_settings_data, **alert_settings_data, **user_prefs_data}

    total_gift_traffic = 0.0
    try:
        raw_gt = await cache.get(f"wheel:total_won_traffic:{telegram_id}")
        if raw_gt is not None:
            total_gift_traffic = float(raw_gt)
    except Exception as exc:
        logger.debug("Failed reading total_won_traffic cache for %s: %s", telegram_id, exc)

    birthday_claimed = False
    try:
        tehran_tz = ZoneInfo("Asia/Tehran")
        now_tehran = datetime.now(tehran_tz)
        today_j = jdatetime.date.fromgregorian(date=now_tehran.date()) if jdatetime else None
        if today_j:
            birthday_claimed = bool(await cache.get(f"birthday_reward:{telegram_id}:{today_j.year}"))
    except Exception as exc:
        logger.debug("Failed reading birthday_reward cache for %s: %s", telegram_id, exc)

    return settings_combined, active_won_coupons, wheel_status, total_gift_traffic, birthday_claimed


async def get_user_me(request: web.Request) -> web.Response:
    """Return dashboard data for the authenticated user (Cached for 30 seconds)."""
    user_auth, err = require_user(request)
    if err:
        return err

    req_lang = resolve_tma_lang(request)
    default_user_label = "User" if req_lang == "en" else "کاربر"
    telegram_id = int(user_auth["id"])
    req_account_id = request.query.get("account_id")
    cache: FastCache = request.app["cache"]
    cache_base_key = f"tma:user:{telegram_id}:dashboard:{req_account_id or 'default'}"

    req_explicit_query_lang = request.query.get("lang")
    force_refresh = request.query.get("refresh") in ("1", "true")
    req_mode = str(request.query.get("mode") or "").strip().lower()
    is_fast_mode = req_mode == "fast" or request.query.get("include_heavy") in ("0", "false")
    include_tx = False if is_fast_mode else (request.query.get("include_tx") not in ("0", "false"))
    include_leaderboard = (
        False
        if is_fast_mode
        else (request.query.get("include_leaderboard") not in ("0", "false"))
    )
    cache_key = f"{cache_base_key}:fast" if is_fast_mode else cache_base_key
    if force_refresh:
        await cache.delete(cache_base_key)
        await cache.delete(f"{cache_base_key}:fast")

    cached_data = await cache.get(cache_key)
    if cached_data:
        cached_lang = ((cached_data.get("user") or {}).get("language")) if isinstance(cached_data, dict) else None
        if req_explicit_query_lang and normalize_lang(req_explicit_query_lang) != normalize_lang(cached_lang):
            cached_data = None
        else:
            if isinstance(cached_data, dict) and isinstance(cached_data.get("user"), dict):
                c_user = dict(cached_data["user"])
                a_fn = str(user_auth.get("first_name") or "").strip()
                a_ln = str(user_auth.get("last_name") or "").strip()
                a_full = f"{a_fn} {a_ln}".strip()
                a_un = user_auth.get("username")
                a_photo = str(user_auth.get("photo_url") or "")
                changed_identity = (
                    (a_full and c_user.get("full_name") != a_full)
                    or ("username" in user_auth and c_user.get("username") != a_un)
                    or (a_photo and c_user.get("photo_url") != a_photo)
                )
                if a_fn:
                    c_user["first_name"] = a_fn
                if a_ln:
                    c_user["last_name"] = a_ln
                if a_full:
                    c_user["full_name"] = a_full
                if "username" in user_auth:
                    c_user["username"] = a_un
                if a_photo:
                    c_user["photo_url"] = a_photo
                cached_data = {**cached_data, "user": c_user}
                if changed_identity:
                    try:
                        async with db_session(request) as sync_sess:
                            sync_repo = UserRepository(sync_sess)
                            sync_u = await sync_repo.get_by_telegram_id(telegram_id)
                            if sync_u is not None:
                                dirty = False
                                if a_full and getattr(sync_u, "full_name", None) != a_full:
                                    sync_u.full_name = a_full
                                    dirty = True
                                if "username" in user_auth and getattr(sync_u, "username", None) != a_un:
                                    sync_u.username = a_un
                                    dirty = True
                                if dirty:
                                    await sync_sess.commit()
                    except Exception:
                        pass
            return web.json_response({"ok": True, "data": cached_data, "cached": True})

    # Coalesce concurrent cold-cache misses for the same user/account/locale (singleflight)
    inflight_key = f"{cache_key}:{req_lang}:{int(include_tx)}:{int(include_leaderboard)}"
    loop = asyncio.get_running_loop()
    if not force_refresh and inflight_key in _USER_ME_INFLIGHT:
        try:
            shared_data = await _USER_ME_INFLIGHT[inflight_key]
            return web.json_response({"ok": True, "data": dict(shared_data), "cached": True})
        except Exception:
            pass

    leader_fut: asyncio.Future[dict[str, Any]] | None = None
    if not force_refresh and inflight_key not in _USER_ME_INFLIGHT:
        leader_fut = loop.create_future()
        _USER_ME_INFLIGHT[inflight_key] = leader_fut

    try:
        return await _get_user_me_uncached(
            request=request,
            user_auth=user_auth,
            req_lang=req_lang,
            default_user_label=default_user_label,
            telegram_id=telegram_id,
            req_account_id=req_account_id,
            cache=cache,
            cache_key=cache_key,
            include_tx=include_tx,
            include_leaderboard=include_leaderboard,
            leader_fut=leader_fut,
        )
    except Exception as exc:
        if leader_fut is not None and not leader_fut.done():
            leader_fut.set_exception(exc)
        raise
    finally:
        if leader_fut is not None and _USER_ME_INFLIGHT.get(inflight_key) is leader_fut:
            _USER_ME_INFLIGHT.pop(inflight_key, None)


async def _get_user_me_uncached(
    *,
    request: web.Request,
    user_auth: dict[str, Any],
    req_lang: str,
    default_user_label: str,
    telegram_id: int,
    req_account_id: str | None,
    cache: FastCache,
    cache_key: str,
    include_tx: bool,
    include_leaderboard: bool = True,
    leader_fut: asyncio.Future[dict[str, Any]] | None,
) -> web.Response:

    remnawave = request.app["remnawave"]
    settings = request.app["settings"]
    now_utc = datetime.now(timezone.utc)
    panel_users_task = asyncio.create_task(remnawave.get_users_by_telegram_id(telegram_id))

    async def _fetch_cluster_nodes_bg() -> list[dict[str, Any]]:
        try:
            cached_cluster_nodes = await cache.get("tma:cluster:nodes_overview")
            if cached_cluster_nodes:
                return cached_cluster_nodes
            raw_nodes = await remnawave.get_nodes() or []
            if raw_nodes:
                await cache.set("tma:cluster:nodes_overview", raw_nodes, ttl_seconds=60)
            return raw_nodes
        except Exception as node_err:
            logger.debug("Failed fetching nodes for plan flags: %s", node_err)
            return []

    async def _fetch_internal_squads_bg() -> list[dict[str, Any]]:
        try:
            cached_squads = await cache.get("tma:cluster:internal_squads")
            if isinstance(cached_squads, list) and cached_squads:
                return cached_squads
            raw_squads = await remnawave.get_internal_squads() or []
            if raw_squads:
                await cache.set("tma:cluster:internal_squads", raw_squads, ttl_seconds=120)
            return raw_squads
        except Exception as sq_err:
            logger.debug("Failed fetching internal squads for plan flags: %s", sq_err)
            return []

    cluster_nodes_task = asyncio.create_task(_fetch_cluster_nodes_bg())
    internal_squads_task = asyncio.create_task(_fetch_internal_squads_bg())
    periodic_bw_task = (
        asyncio.create_task(_fetch_periodic_bw(remnawave, cache, now_utc))
        if include_leaderboard
        else None
    )

    def _cancel_bg_tasks() -> None:
        for bg_task in (panel_users_task, cluster_nodes_task, internal_squads_task, periodic_bw_task):
            if bg_task is not None and not bg_task.done():
                bg_task.cancel()

    async with db_session(request) as session:
        import bot.web.routes_user as _user_routes
        from bot.web.user_common import is_user_invited

        user_repo_cls = getattr(_user_routes, "UserRepository", UserRepository)
        user_repo = user_repo_cls(session)
        store_settings = await get_store_settings(session)
        is_adm = bool(user_auth.get("is_admin", False))

        if (
            getattr(store_settings, "access_mode", "open") == "invite_only"
            and not is_adm
            and hasattr(user_repo, "get_by_telegram_id")
        ):
            existing_user = await user_repo.get_by_telegram_id(telegram_id)
            if not is_user_invited(existing_user):
                panel_preview = []
                try:
                    panel_preview = (await asyncio.wait_for(panel_users_task, timeout=8.0)) or []
                except Exception:
                    panel_preview = []
                if not is_user_invited(existing_user, panel_preview):
                    raw_support = (getattr(store_settings, "support_contact", "") or "").strip()
                    support_link = _resolve_support_link(raw_support)
                    _cancel_bg_tasks()
                    early_data = {
                        "is_invite_only": True,
                        "is_maintenance": await is_maintenance(session),
                        "support_contact": raw_support,
                        "support_link": support_link,
                        "user": {
                            "id": telegram_id,
                            "first_name": user_auth.get("first_name") or default_user_label,
                            "username": user_auth.get("username"),
                            "is_admin": False,
                        },
                    }
                    if leader_fut is not None and not leader_fut.done():
                        leader_fut.set_result(early_data)
                    return web.json_response({"ok": True, "cached": False, "data": early_data})

        # Mandatory Channel Membership Gate
        if (
            getattr(store_settings, "join_gate_enabled", False)
            and getattr(store_settings, "join_gate_channel", "")
            and not is_adm
        ):
            from bot.common.helpers import check_channel_membership, format_channel_link
            bot = request.app.get("bot")
            is_member = await check_channel_membership(bot, store_settings.join_gate_channel, telegram_id)
            if not is_member:
                channel_url = format_channel_link(store_settings.join_gate_channel)
                raw_support = (getattr(store_settings, "support_contact", "") or "").strip()
                support_link = _resolve_support_link(raw_support)
                _cancel_bg_tasks()
                gate_data = {
                    "is_join_gate": True,
                    "join_gate_channel": store_settings.join_gate_channel,
                    "join_gate_channel_link": channel_url,
                    "is_maintenance": await is_maintenance(session),
                    "support_contact": raw_support,
                    "support_link": support_link,
                    "user": {
                        "id": telegram_id,
                        "first_name": user_auth.get("first_name") or default_user_label,
                        "username": user_auth.get("username"),
                        "is_admin": False,
                    },
                }
                if leader_fut is not None and not leader_fut.done():
                    leader_fut.set_result(gate_data)
                return web.json_response({"ok": True, "cached": False, "data": gate_data})

        first_name = user_auth.get("first_name", "")
        last_name = user_auth.get("last_name", "")
        auth_full_name = f"{first_name} {last_name}".strip() or None
        auth_username = user_auth.get("username")
        db_user = await user_repo.get_or_create(telegram_id, auth_username)
        db_dirty = False
        if auth_full_name and hasattr(db_user, "full_name") and getattr(db_user, "full_name", None) != auth_full_name:
            db_user.full_name = auth_full_name
            db_dirty = True
        if "username" in user_auth and hasattr(db_user, "username") and getattr(db_user, "username", None) != auth_username:
            db_user.username = auth_username
            db_dirty = True
        if db_dirty and hasattr(session, "commit"):
            commit_res = session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

        explicit_query_lang = request.query.get("lang")
        db_lang = getattr(db_user, "language", None) if db_user is not None else None
        user_lang = normalize_lang(explicit_query_lang or db_lang or request.headers.get("X-App-Language"))

        wallet_res = await session.execute(select(Wallet).where(Wallet.telegram_id == telegram_id))
        wallet = wallet_res.scalar_one_or_none()
        wallet_balance = wallet.balance if wallet else 0

        maint_on = await is_maintenance(session)
        ref_repo = ReferralRepository(session)
        referrals_count = await ref_repo.get_invites_count(telegram_id)
        referral_earned_gb = await ref_repo.get_total_gb_earned(telegram_id)
        referral_earned_commission = await ref_repo.get_total_commission_earned(telegram_id)
        referral_reward_gb = store_settings.referral_reward_gb if store_settings.referral_enabled else 0
        from bot.services.referral_tiers import resolve_partner_status

        partner_only_paying = bool(getattr(store_settings, "referral_partner_only_paying", True))
        qualified_invites_cnt = (
            await ref_repo.get_qualified_invites_count(telegram_id, only_paying=partner_only_paying)
            if getattr(store_settings, "referral_partner_tiers_enabled", False) is True
            else referrals_count
        )
        partner_status = resolve_partner_status(qualified_invites_cnt, store_settings, lang=user_lang)

        tz_name = getattr(settings, "TIMEZONE", "Asia/Tehran")
        now_dt = now_tz(tz_name)
        today_commission = 0
        recent_commissions: list[dict[str, Any]] = []
        if (
            partner_status.get("enabled")
            or referral_earned_commission > 0
            or int(getattr(store_settings, "referral_commission_percent", 0) or 0) > 0
        ):
            try:
                today_start_utc = now_dt.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
                today_comm_res = await session.execute(
                    select(func.coalesce(func.sum(WalletLedger.amount), 0)).where(
                        WalletLedger.telegram_id == telegram_id,
                        WalletLedger.reason == "referral_commission",
                        WalletLedger.amount > 0,
                        WalletLedger.created_at >= today_start_utc,
                    )
                )
                today_commission = int(today_comm_res.scalar_one() or 0)
                recent_comm_res = await session.execute(
                    select(WalletLedger)
                    .where(
                        WalletLedger.telegram_id == telegram_id,
                        WalletLedger.reason == "referral_commission",
                        WalletLedger.amount > 0,
                    )
                    .order_by(WalletLedger.created_at.desc(), WalletLedger.id.desc())
                    .limit(5)
                )
                for row in recent_comm_res.scalars().all():
                    c_at = getattr(row, "created_at", None)
                    recent_commissions.append({
                        "amount": int(getattr(row, "amount", 0) or 0),
                        "reference": str(getattr(row, "reference", "") or ""),
                        "created_at_jalali": _format_jalali_dt(c_at, tz_name) if c_at else "",
                    })
            except Exception as comm_err:
                logger.debug("Partner commission ledger strip skipped: %s", comm_err)
        partner_status["today_commission"] = today_commission
        partner_status["recent_commissions"] = recent_commissions
        total_inv = int(referrals_count or 0)
        partner_status["total_invites"] = total_inv
        partner_status["conversion_pct"] = (
            min(100, round((qualified_invites_cnt / total_inv) * 100))
            if total_inv > 0
            else 0
        )
        recent_referrals: list[dict[str, Any]] = []
        if total_inv > 0:
            try:
                ref_users = (
                    await session.execute(
                        select(User)
                        .where(User.referred_by_id == telegram_id)
                        .order_by(User.created_at.desc(), User.id.desc())
                        .limit(6)
                    )
                ).scalars().all()
                r_ids = [int(r.telegram_id) for r in ref_users if getattr(r, "telegram_id", None) is not None]
                paid_ref_ids: set[int] = set()
                if r_ids:
                    p_rows = (
                        await session.execute(
                            select(Order.telegram_id)
                            .where(
                                Order.telegram_id.in_(r_ids),
                                Order.status == OrderStatus.PAID.value,
                            )
                            .distinct()
                        )
                    ).scalars().all()
                    paid_ref_ids = {int(uid) for uid in p_rows if uid is not None}
                for r in ref_users:
                    rtid = int(r.telegram_id)
                    c_at = getattr(r, "created_at", None)
                    recent_referrals.append({
                        "label": f"***{str(rtid)[-4:]}",
                        "is_qualified": rtid in paid_ref_ids,
                        "created_at_jalali": _format_jalali_dt(c_at, tz_name) if c_at else "",
                    })
            except Exception as ref_err:
                logger.debug("Recent referrals summary skipped: %s", ref_err)
        partner_status["recent_referrals"] = recent_referrals

        try:
            services_res = await session.execute(
                select(Service).where(
                    Service.is_active.is_(True),
                    or_(
                        Service.max_purchases.is_(None),
                        Service.purchases_count < Service.max_purchases,
                    ),
                ).order_by(*SERVICE_ORDER_BY)
            )
            raw_services = list(services_res.scalars().all())
        except Exception as exc:
            await session.rollback()
            logger.warning("Failed to query active services with purchase limits in profile: %s", exc)
            try:
                services_res = await session.execute(
                    select(Service).where(Service.is_active.is_(True)).order_by(*SERVICE_ORDER_BY)
                )
                raw_services = list(services_res.scalars().all())
            except Exception:
                await session.rollback()
                raw_services = []

        plans_data = []

        now_j = jdatetime.datetime.fromgregorian(datetime=now_dt)
        today_jalali_str = f"{now_j.year}/{now_j.month:02d}/{now_j.day:02d}"
        today_gregorian_str = now_dt.strftime("%Y-%m-%d")
        yesterday_dt = now_dt - timedelta(days=1)
        yesterday_j = jdatetime.datetime.fromgregorian(datetime=yesterday_dt)
        yesterday_jalali_str = f"{yesterday_j.year}/{yesterday_j.month:02d}/{yesterday_j.day:02d}"
        yesterday_gregorian_str = yesterday_dt.strftime("%Y-%m-%d")

        panel_users = []
        is_partial = False
        panel_error = None
        try:
            panel_users = (await asyncio.wait_for(panel_users_task, timeout=8.0)) or []
        except TimeoutError as exc:
            logger.error("Remnawave panel timeout (8.0s) for telegram_id=%s", telegram_id)
            panel_users = []
            is_partial = True
            panel_error = "panel_timeout"
            try:
                from bot.services.error_reporter import report_error
                bot = request.app.get("bot")
                session_factory = request.app.get("session_factory")
                if bot:
                    await report_error(
                        bot,
                        session_factory=session_factory,
                        session=session,
                        exc=exc,
                        context="Panel timeout /me",
                        user_id=telegram_id,
                    )
            except Exception as rep_err:
                logger.debug("Failed reporting panel timeout: %s", rep_err)
        except Exception as exc:
            logger.error("Failed to get panel users for telegram_id=%s: %s", telegram_id, exc)
            panel_users = []
            is_partial = True
            panel_error = "panel_error"
            try:
                from bot.services.error_reporter import report_error
                bot = request.app.get("bot")
                session_factory = request.app.get("session_factory")
                if bot:
                    await report_error(
                        bot,
                        session_factory=session_factory,
                        session=session,
                        exc=exc,
                        context="Failed to get panel users in /api/user/me",
                        user_id=telegram_id,
                    )
            except Exception as rep_err:
                logger.debug("Failed reporting panel error: %s", rep_err)
        finally:
            if not panel_users_task.done():
                panel_users_task.cancel()
            else:
                _ = panel_users_task.exception() if not panel_users_task.cancelled() else None

        active_sub, has_active_sub, accounts_list = await _build_active_subscription(
            remnawave,
            panel_users,
            req_account_id,
            telegram_id,
            user_auth,
            session,
            tz_name,
            now_dt,
            lang=user_lang,
            use_user_hourly_countries=bool(getattr(store_settings, "user_hourly_country_tracking", True)),
        )
        try:
            account_auto_map = await user_repo.get_account_auto_renew_map(telegram_id)
        except Exception:
            account_auto_map = {}

        active_all_ids = {int(s.id) for s in raw_services if getattr(s, "id", None) is not None}
        active_full_ids = {
            int(s.id)
            for s in raw_services
            if getattr(s, "id", None) is not None
            and not (
                (int(getattr(s, "traffic_gb", 0) or 0) > 0 and int(getattr(s, "duration_days", 0) or 0) == 0)
                or (int(getattr(s, "duration_days", 0) or 0) > 0 and int(getattr(s, "traffic_gb", 0) or 0) == 0)
                or str(getattr(s, "badge", "") or "").lower() in ("traffic", "time")
            )
        }
        recent_paid_orders: list[Order] = []
        if active_all_ids:
            try:
                ord_res = await session.execute(
                    select(Order)
                    .where(
                        Order.telegram_id == telegram_id,
                        Order.status == OrderStatus.PAID.value,
                        Order.service_id.is_not(None),
                    )
                    .order_by(Order.created_at.desc(), Order.id.desc())
                    .limit(25)
                )
                recent_paid_orders = list(ord_res.scalars().all())
            except Exception as ord_err:
                logger.debug("Last service lookup skipped: %s", ord_err)

        def _pick_last_service_id(target_id: Any, target_username: str) -> int | None:
            tid_str = str(target_id or "").strip()
            uname_low = str(target_username or "").strip().lower()
            # 1. Exact account match, preferring full plans over traffic/time add-ons
            for candidate_pool in (active_full_ids, active_all_ids):
                for o in recent_paid_orders:
                    sid = int(o.service_id) if getattr(o, "service_id", None) is not None else None
                    if sid not in candidate_pool:
                        continue
                    o_pid = str(getattr(o, "panel_user_id", "") or "").strip()
                    o_uname = str(getattr(o, "panel_username", "") or "").strip().lower()
                    if (tid_str and o_pid and o_pid == tid_str) or (uname_low and o_uname and o_uname == uname_low):
                        return sid
            # 2. Fallback to user's latest paid full/active order when single account or order lacks panel_user_id
            if len(accounts_list or []) <= 1:
                for candidate_pool in (active_full_ids, active_all_ids):
                    for o in recent_paid_orders:
                        sid = int(o.service_id) if getattr(o, "service_id", None) is not None else None
                        if sid in candidate_pool:
                            return sid
            return None

        default_auto_renew = bool(getattr(db_user, "auto_renew", False))
        for acc_item in accounts_list or []:
            if isinstance(acc_item, dict):
                acc_key = str(acc_item.get("id") or "")
                acc_item["auto_renew"] = account_auto_map.get(acc_key, default_auto_renew)
                acc_item["last_service_id"] = _pick_last_service_id(acc_item.get("id"), acc_item.get("username") or "")
        if isinstance(active_sub, dict):
            act_key = str(active_sub.get("id") or "")
            active_sub["auto_renew"] = account_auto_map.get(act_key, default_auto_renew)
            active_sub["last_service_id"] = _pick_last_service_id(active_sub.get("id"), active_sub.get("username") or "")

        active_primary = None
        if panel_users:
            if req_account_id:
                active_primary = next((u for u in panel_users if str(u.get("id")) == str(req_account_id)), None)
            else:
                active_primary = next((u for u in panel_users if (u.get("status") or "").upper() == "ACTIVE"), None)
            if not active_primary:
                active_primary = panel_users[0]

        active_squad_uuids = extract_account_squad_uuids(active_primary) if (active_primary and has_active_sub) else set()
        custom_plan_squad_authorized = is_account_authorized_for_custom_plan(active_primary, store_settings)

        filtered_services = []
        for s in raw_services:
            is_addon = (
                (s.traffic_gb > 0 and s.duration_days == 0)
                or (s.duration_days > 0 and s.traffic_gb == 0)
                or bool(s.badge and s.badge.lower() in ("traffic", "time"))
            )
            if is_addon:
                if not has_active_sub or not s.squad_uuid or str(s.squad_uuid).strip().lower() not in active_squad_uuids:
                    continue
            filtered_services.append(s)

        # Resolve server country flags & internal squads concurrently (both cached)
        cluster_nodes, raw_squads = await asyncio.gather(
            cluster_nodes_task,
            internal_squads_task,
        )

        # Resolve squad lookup map (aliases + inbound UUIDs/tags from Remnawave v2 internal squads)
        squad_alias_map: dict[str, set[str]] = {}
        squad_inbound_map: dict[str, set[str]] = {}
        squad_name_map: dict[str, str] = {}
        for sq in raw_squads:
            if isinstance(sq, dict):
                tokens = _collect_token_values([sq], ("uuid", "id", "name"))
                ib_tokens = _collect_token_values(sq.get("inbounds") or sq.get("activeInbounds"), ("uuid", "id", "tag", "inboundTag"))
                sq_name = str(sq.get("name") or "")
                for t in tokens:
                    squad_alias_map[t] = tokens
                    if ib_tokens:
                        squad_inbound_map[t] = squad_inbound_map.get(t, set()) | ib_tokens
                    if sq_name:
                        squad_name_map[t] = sq_name

        default_cluster_flags = []
        node_by_uuid: dict[str, dict[str, Any]] = {}
        node_tokens_cache: list[tuple[dict[str, Any], set[str], set[str]]] = []
        for n in cluster_nodes:
            if isinstance(n, dict):
                f = _extract_node_flag(n)
                if f and f != "🌐" and f not in default_cluster_flags:
                    default_cluster_flags.append(f)
                n_uid = str(n.get("uuid") or n.get("id") or "").strip().lower()
                if n_uid:
                    node_by_uuid[n_uid] = n
                sq_t, ib_t = _extract_node_squad_and_inbound_tokens(n)
                node_tokens_cache.append((n, sq_t, ib_t))

        # Fetch accessible nodes once per unresolved dedicated squad
        unresolved_squads = set()
        for s in filtered_services:
            if s.squad_uuid:
                s_key = str(s.squad_uuid).strip().lower()
                matching_tokens = squad_alias_map.get(s_key, {s_key})
                matching_inbounds = squad_inbound_map.get(s_key, set())
                matched_any = any(
                    (sq_t & matching_tokens) or (ib_t & matching_inbounds)
                    for _, sq_t, ib_t in node_tokens_cache
                )
                if not matched_any:
                    unresolved_squads.add(s_key)

        squad_accessible_flags: dict[str, list[str]] = {}
        if unresolved_squads and hasattr(remnawave, "get_internal_squad_accessible_nodes"):
            async def _fetch_squad_acc_flags(s_key: str) -> tuple[str, list[str]]:
                cache_key = f"tma:squad:{s_key}:accessible_nodes"
                acc_nodes = await cache.get(cache_key)
                if not isinstance(acc_nodes, list):
                    try:
                        raw_acc = await remnawave.get_internal_squad_accessible_nodes(s_key)
                        if isinstance(raw_acc, list):
                            acc_nodes = raw_acc
                            await cache.set(cache_key, acc_nodes, ttl_seconds=60)
                    except Exception as acc_err:
                        logger.debug("Failed fetching accessible nodes for squad %s: %s", s_key, acc_err)
                        acc_nodes = None
                flags_out: list[str] = []
                if isinstance(acc_nodes, list):
                    for an in acc_nodes:
                        if not isinstance(an, dict):
                            continue
                        f = _extract_node_flag(an)
                        if (not f or f == "🌐"):
                            ref_uid = str(an.get("uuid") or an.get("nodeUuid") or an.get("id") or "").strip().lower()
                            if ref_uid and ref_uid in node_by_uuid:
                                f = _extract_node_flag(node_by_uuid[ref_uid])
                        if f and f != "🌐" and f not in flags_out:
                            flags_out.append(f)
                return s_key, flags_out

            acc_results = await asyncio.gather(*(_fetch_squad_acc_flags(sk) for sk in unresolved_squads))
            squad_accessible_flags = dict(acc_results)

        from bot.services.promotions import (
            compute_contextual_upsell,
            compute_effective_plan_pricing,
            get_active_flash_sale,
        )

        flash_sale = get_active_flash_sale(store_settings)
        loyalty_data = await get_user_loyalty(session, telegram_id, cache=cache, lang=user_lang)
        loyalty_pct = loyalty_data.get("discount_percent", 0)

        plans_data = []
        for s in filtered_services:
            plan_flags = []
            if s.squad_uuid:
                s_key = str(s.squad_uuid).strip().lower()
                matching_tokens = squad_alias_map.get(s_key, {s_key})
                matching_inbounds = squad_inbound_map.get(s_key, set())
                for n, node_sq_tokens, node_ib_tokens in node_tokens_cache:
                    if (node_sq_tokens & matching_tokens) or (node_ib_tokens & matching_inbounds):
                        f = _extract_node_flag(n)
                        if f and f != "🌐" and f not in plan_flags:
                            plan_flags.append(f)
                if not plan_flags and squad_accessible_flags.get(s_key):
                    plan_flags = list(squad_accessible_flags[s_key])
                if not plan_flags:
                    sq_hint = f"{squad_name_map.get(s_key, '')} {s.badge or ''}".lower()
                    if "iran" in sq_hint or "ایران" in sq_hint:
                        plan_flags = ["🇮🇷"]
            else:
                plan_flags = list(default_cluster_flags)

            pricing = compute_effective_plan_pricing(s.price, s.traffic_gb, loyalty_pct, flash_sale)
            disc_amt = pricing["loyalty_discount_amount"]
            flash_disc_pct = pricing["flash_discount_percent"]
            flash_disc_amt = pricing["flash_discount_amount"]
            final_price = pricing["sale_price"]

            plans_data.append({
                "id": s.id,
                "name": s.name,
                "price": final_price,
                "original_price": s.price,
                "final_price": final_price,
                "loyalty_discount_percent": loyalty_pct,
                "loyalty_discount_amount": disc_amt,
                "flash_discount_percent": flash_disc_pct,
                "flash_discount_amount": flash_disc_amt,
                "duration_days": s.duration_days,
                "traffic_gb": s.traffic_gb,
                "description": s.description,
                "hwid_limit": s.hwid_limit,
                "badge": s.badge or "",
                "squad_uuid": s.squad_uuid or "",
                "sort_order": s.sort_order or 0,
                "max_purchases": s.max_purchases,
                "purchases_count": int(s.purchases_count or 0),
                "remaining_purchases": (
                    max(0, int(s.max_purchases) - int(s.purchases_count or 0))
                    if s.max_purchases
                    else None
                ),
                "flags": plan_flags,
                "flags_label": (
                    ("Dedicated Squad" if s.squad_uuid else "Standard Cluster")
                    if user_lang == "en"
                    else ("اسکواد اختصاصی" if s.squad_uuid else "بدون اسکواد")
                ),
            })
        plans_by_id = {int(p["id"]): p for p in plans_data if p.get("id") is not None}
        raw_hwid_map = {int(s.id): s.hwid_limit for s in raw_services if getattr(s, "id", None) is not None}
        bal_int = int(wallet_balance or 0)
        for acc_item in accounts_list or []:
            if isinstance(acc_item, dict):
                l_sid = acc_item.get("last_service_id")
                matched_p = plans_by_id.get(int(l_sid)) if l_sid is not None else None
                ar_price = int(matched_p["price"]) if matched_p else None
                acc_item["auto_renew_price"] = ar_price
                acc_item["auto_renew_shortage"] = max(0, ar_price - bal_int) if ar_price is not None else 0
        if isinstance(active_sub, dict):
            l_sid = active_sub.get("last_service_id")
            matched_p = plans_by_id.get(int(l_sid)) if l_sid is not None else None
            ar_price = int(matched_p["price"]) if matched_p else None
            active_sub["auto_renew_price"] = ar_price
            active_sub["auto_renew_shortage"] = max(0, ar_price - bal_int) if ar_price is not None else 0
            p_hwid = (
                active_primary.get("hwidDeviceLimit") or active_primary.get("hwid_device_limit")
                if isinstance(active_primary, dict)
                else None
            )
            srv_hwid = raw_hwid_map.get(int(l_sid)) if l_sid is not None else None
            active_sub["hwid_limit"] = int(p_hwid or srv_hwid or 0) or None

        is_invite_only = False
        is_adm = bool(user_auth.get("is_admin", False))
        if not is_adm:
            if getattr(store_settings, "access_mode", "open") == "invite_only":
                is_invited = bool(is_user_invited(db_user, panel_users) or has_active_sub)
                if not is_invited:
                    is_invite_only = True
        transactions = (
            await _fetch_transaction_history(session, telegram_id, tz_name, lang=user_lang)
            if include_tx
            else []
        )
        user_settings, active_won_coupons, wheel_status, total_gift_traffic, birthday_claimed = await _fetch_user_perks_and_settings(
            session, cache, telegram_id, has_active_sub, db_user
        )

        user_reg_jalali = ""
        if db_user.created_at:
            try:
                u_j = jdatetime.datetime.fromgregorian(
                    datetime=db_user.created_at.astimezone(ZoneInfo(tz_name)) if db_user.created_at.tzinfo else db_user.created_at
                )
                user_reg_jalali = f"{u_j.year}/{u_j.month:02d}/{u_j.day:02d}"
            except Exception as exc:
                logger.debug("Failed formatting registration Jalali date for %s: %s", telegram_id, exc)

        days_until_birthday = None
        is_birthday_today = False
        birth_date_val = getattr(db_user, "birth_date", None)
        if isinstance(birth_date_val, str) and birth_date_val.strip():
            try:
                clean_bdate = birth_date_val.strip().replace("-", "/")
                b_parts = [int(p) for p in clean_bdate.split("/") if p.isdigit()]
                if len(b_parts) == 3:
                    _by, b_month, b_day = b_parts
                    tehran_tz = ZoneInfo("Asia/Tehran")
                    now_tehran = datetime.now(tehran_tz)
                    today_j = jdatetime.date.fromgregorian(date=now_tehran.date())
                    def _safe_jdate(y, m, d):
                        try:
                            return jdatetime.date(y, m, d)
                        except ValueError:
                            if m == 12 and d > 29:
                                return jdatetime.date(y, m, 29)
                            raise

                    this_year_bday = _safe_jdate(today_j.year, b_month, b_day)
                    if this_year_bday == today_j:
                        days_until_birthday = 0
                        is_birthday_today = True
                    elif this_year_bday > today_j:
                        days_until_birthday = (this_year_bday - today_j).days
                    else:
                        next_year_bday = _safe_jdate(today_j.year + 1, b_month, b_day)
                        days_until_birthday = (next_year_bday - today_j).days
            except Exception as bday_err:
                logger.debug("Failed to calculate days_until_birthday: %s", bday_err)

        bot = request.app.get("bot")
        bot_username = await resolve_bot_username(bot, request.app.get("settings"))
        ref_link = build_ref_link(bot_username, telegram_id)

        raw_support_contact = (store_settings.support_contact or "").strip()
        support_link = _resolve_support_link(raw_support_contact)

        easter_egg_claimed = False
        profile_completion_reward_claimed = False
        try:
            from bot.db.models import AdminLog
            claim_res = await session.execute(
                select(AdminLog.action)
                .where(
                    AdminLog.action.in_(("easter_egg_vip", "profile_completion_reward")),
                    AdminLog.target_user_id == telegram_id,
                )
            )
            claimed_actions = set(claim_res.scalars().all())
            easter_egg_claimed = "easter_egg_vip" in claimed_actions
            profile_completion_reward_claimed = "profile_completion_reward" in claimed_actions
        except Exception as exc:
            logger.debug("Failed checking claimed reward flags for %s: %s", telegram_id, exc)

        membership_days = 0
        if db_user.created_at:
            created_utc = db_user.created_at if db_user.created_at.tzinfo else db_user.created_at.replace(tzinfo=timezone.utc)
            membership_days = max(0, (datetime.now(timezone.utc) - created_utc).days)

        achievements_data = {
            "total_gift_traffic_gb": round(total_gift_traffic, 2),
            "active_coupons_count": len(active_won_coupons),
            "wheel_streak": wheel_status.get("streak", 0),
            "spin_tickets": wheel_status.get("spin_tickets", 0),
            "has_birthday_set": bool(birth_date_val and str(birth_date_val).strip()),
            "days_until_birthday": days_until_birthday,
            "is_birthday_today": is_birthday_today,
            "birthday_claimed": birthday_claimed,
            "easter_egg_claimed": easter_egg_claimed,
            "profile_completion_reward_claimed": profile_completion_reward_claimed,
            "membership_days": membership_days,
        }

        user_leaderboard = {}
        cached_lb_badge = None
        if include_leaderboard and periodic_bw_task is not None:
            try:
                periodic_bw = await periodic_bw_task or {}
                alias_map = await _fetch_leaderboard_alias_map(session, periodic_bw, extra_tid=telegram_id)
                user_leaderboard = _build_user_leaderboard_payload(
                    periodic_bw, panel_users, telegram_id, req_account_id, active_primary, user_lang, alias_map=alias_map
                )
            except Exception as lb_err:
                logger.debug("Failed calculating user leaderboard: %s", lb_err)
        else:
            cached_lb_payload = await cache.get(
                f"tma:user:{telegram_id}:leaderboard:{req_account_id or 'default'}:{user_lang}"
            )
            if isinstance(cached_lb_payload, dict):
                if isinstance(cached_lb_payload.get("leaderboard"), dict):
                    user_leaderboard = cached_lb_payload["leaderboard"]
                cached_lb_badge = cached_lb_payload.get("leaderboard_badge")

        from bot.services.engagement_service import (
            compute_leaderboard_champion_badge,
            compute_renewal_advisor,
            get_weekly_quests_state,
            resolve_card_themes,
        )
        from bot.services.giveaway_service import list_giveaways
        from bot.web.auth import build_signed_qr_url

        if isinstance(active_sub, dict) and isinstance(active_sub.get("burn_rate"), dict):
            active_sub["burn_rate"]["advisor"] = compute_renewal_advisor(
                active_sub["burn_rate"],
                active_sub,
                custom_settings=store_settings,
                lang=user_lang,
                custom_squad_authorized=custom_plan_squad_authorized,
            )

        leaderboard_badge = (
            compute_leaderboard_champion_badge(user_leaderboard, lang=user_lang)
            if user_leaderboard
            else cached_lb_badge
        )
        quests_data = await get_weekly_quests_state(session, telegram_id, tz_name=tz_name, lang=user_lang)
        try:
            active_giveaways_data = await list_giveaways(
                session,
                active_only=True,
                telegram_id=telegram_id,
                bot_username=bot_username,
                lang=user_lang,
            )
        except Exception as gw_err:
            logger.debug("Active giveaways lookup skipped: %s", gw_err)
            active_giveaways_data = []
        card_themes_data = resolve_card_themes(
            ((loyalty_data or {}).get("tier_id") or (loyalty_data or {}).get("id") or "bronze")
            if isinstance(locals().get("loyalty_data"), dict)
            else "bronze",
            getattr(db_user, "card_theme", None),
            lang=user_lang,
        )

        from bot.services.loyalty import ensure_monthly_vip_wheel_tickets
        from bot.services.wheel_service import get_localized_prizes

        if store_settings.loyalty_enabled and isinstance(locals().get("loyalty_data"), dict):
            try:
                granted_vip = await ensure_monthly_vip_wheel_tickets(
                    session, telegram_id, loyalty_data.get("perks") or {}, cache=cache
                )
                if granted_vip > 0 and isinstance(wheel_status, dict):
                    wheel_status["spin_tickets"] = int(wheel_status.get("spin_tickets") or 0) + granted_vip
                    wheel_status["can_spin"] = True
            except Exception as vip_wt_err:
                logger.debug("Monthly VIP wheel grant skipped: %s", vip_wt_err)

        if isinstance(wheel_status, dict):
            wheel_status["prizes"] = get_localized_prizes(user_lang)

        bot_token = str(request.app.get("bot_token", "") or "")
        referral_qr_url = build_signed_qr_url(ref_link, bot_token) if (ref_link and bot_token) else ""

        store_logo_url = str(getattr(store_settings, "store_logo_url", "") or "").strip()
        store_brand_name = str(
            getattr(store_settings, "invoice_company_name", "")
            or getattr(store_settings, "bot_name", "")
            or ""
        ).strip()

        try:
            raw_vt = str(getattr(store_settings, "visual_tutorials_json", "") or "").strip()
            parsed_vt = json.loads(raw_vt) if raw_vt else []
            visual_tutorials = parsed_vt if isinstance(parsed_vt, list) else []
        except Exception:
            visual_tutorials = []

        raw_auto_renew = getattr(db_user, "auto_renew", False)
        raw_is_reseller = getattr(db_user, "is_reseller", False)
        is_reseller_flag = raw_is_reseller if isinstance(raw_is_reseller, bool) else False
        raw_reseller_disc = getattr(db_user, "reseller_discount_pct", 0)
        reseller_disc_val = (
            int(raw_reseller_disc)
            if isinstance(raw_reseller_disc, (int, float)) and not isinstance(raw_reseller_disc, bool)
            else 0
        )
        raw_reseller_brand = getattr(db_user, "reseller_brand_name", None)
        reseller_stats = None
        if is_reseller_flag:
            ref_total_cnt = int(referrals_count or 0)
            try:
                res_agg = (
                    await session.execute(
                        select(func.count(Order.id), func.coalesce(func.sum(Order.amount), 0)).where(
                            Order.telegram_id == telegram_id,
                            Order.status == OrderStatus.PAID.value,
                        )
                    )
                ).one()
                ord_cnt = int(res_agg[0] or 0)
                total_spent_val = int(res_agg[1] or 0)
                est_savings = (
                    int(total_spent_val * reseller_disc_val / (100 - reseller_disc_val))
                    if 0 < reseller_disc_val < 100 and total_spent_val > 0
                    else 0
                )
                reg_rows = (
                    await session.execute(
                        select(User)
                        .where(User.referred_by_id == telegram_id)
                        .order_by(User.created_at.desc(), User.id.desc())
                        .limit(20)
                    )
                ).scalars().all()
                reg_tids = [int(r.telegram_id) for r in reg_rows if getattr(r, "telegram_id", None) is not None]
                reg_orders_map: dict[int, tuple[int, int]] = {}
                paying_users_cnt = 0
                if reg_tids:
                    o_rows = (
                        await session.execute(
                            select(
                                Order.telegram_id,
                                func.count(Order.id),
                                func.coalesce(func.sum(Order.amount), 0),
                            )
                            .where(
                                Order.telegram_id.in_(reg_tids),
                                Order.status == OrderStatus.PAID.value,
                            )
                            .group_by(Order.telegram_id)
                        )
                    ).all()
                    for o_tid, o_cnt, o_sum in o_rows:
                        if o_tid is not None:
                            reg_orders_map[int(o_tid)] = (int(o_cnt or 0), int(o_sum or 0))
                    paying_users_cnt = int(
                        (
                            await session.execute(
                                select(func.count(func.distinct(Order.telegram_id)))
                                .select_from(Order)
                                .join(User, User.telegram_id == Order.telegram_id)
                                .where(
                                    User.referred_by_id == telegram_id,
                                    Order.status == OrderStatus.PAID.value,
                                )
                            )
                        ).scalar_one()
                        or 0
                    )
                registered_users_list = []
                for r in reg_rows:
                    rtid = int(r.telegram_id)
                    ro_cnt, ro_sum = reg_orders_map.get(rtid, (0, 0))
                    r_uname = str(getattr(r, "username", "") or "").strip().lstrip("@")
                    r_name = str(getattr(r, "full_name", "") or "").strip()
                    c_at = getattr(r, "created_at", None)
                    registered_users_list.append({
                        "label": r_name or (f"@{r_uname}" if r_uname else f"***{str(rtid)[-4:]}"),
                        "username": r_uname,
                        "is_paying": ro_cnt > 0,
                        "orders_count": ro_cnt,
                        "total_spent": ro_sum,
                        "created_at_jalali": _format_jalali_dt(c_at, tz_name) if c_at else "",
                    })
                reseller_stats = {
                    "orders_count": ord_cnt,
                    "total_spent": total_spent_val,
                    "estimated_savings": est_savings,
                    "accounts_count": len(accounts_list),
                    "registered_users_count": ref_total_cnt,
                    "paying_users_count": paying_users_cnt,
                    "registered_users": registered_users_list,
                }
            except Exception as rs_err:
                logger.debug("Reseller stats aggregation skipped: %s", rs_err)
                reseller_stats = {
                    "orders_count": 0,
                    "total_spent": 0,
                    "estimated_savings": 0,
                    "accounts_count": len(accounts_list),
                    "registered_users_count": ref_total_cnt,
                    "paying_users_count": 0,
                    "registered_users": [],
                }

        data = {
            "partial": is_partial,
            "panel_error": panel_error,
            "bot_username": bot_username,
            "store_logo_url": store_logo_url,
            "store_name": store_brand_name,
            "visual_tutorials": visual_tutorials,
            "referral_reward_gb": referral_reward_gb,
            "referral_commission_percent": int(getattr(store_settings, "referral_commission_percent", 0) or 0),
            "referral_effective_commission_percent": int(partner_status.get("effective_commission_percent") or 0),
            "referral_partner": partner_status,
            "referral_renew_commission_enabled": bool(getattr(store_settings, "referral_renew_commission_enabled", False)),
            "referral_enabled": store_settings.referral_enabled,
            "trial_enabled": bool(store_settings.trial_enabled),
            "referral_link": ref_link,
            "referral_qr_url": referral_qr_url,
            "support_contact": raw_support_contact,
            "support_link": support_link,
            "support_direct_enabled": store_settings.support_direct_enabled,
            "tutorial_channel_url": store_settings.tutorial_channel_url,
            "routing_tutorial_url": store_settings.routing_tutorial_url,
            "client_apps_override": store_settings.client_apps_json,
            "telegram_proxies": parse_telegram_proxies(
                getattr(store_settings, "telegram_proxies_json", ""), active_only=True
            ),
            "user": {
                "id": telegram_id,
                "first_name": user_auth.get("first_name") or ("User" if user_lang == "en" else "کاربر"),
                "last_name": user_auth.get("last_name") or "",
                "full_name": auth_full_name or getattr(db_user, "full_name", None) or user_auth.get("first_name") or ("User" if user_lang == "en" else "کاربر"),
                "username": user_auth.get("username"),
                "wallet_balance": wallet_balance,
                "referrals_count": referrals_count,
                "referral_earned_gb": referral_earned_gb,
                "referral_earned_commission": referral_earned_commission,
                "phone_number": db_user.phone_number if isinstance(getattr(db_user, "phone_number", None), str) else "",
                "is_phone_verified": bool(isinstance(getattr(db_user, "phone_number", None), str) and db_user.phone_number.strip()),
                "email": db_user.email if isinstance(getattr(db_user, "email", None), str) else "",
                "birth_date": db_user.birth_date if isinstance(getattr(db_user, "birth_date", None), str) else "",
                "days_until_birthday": days_until_birthday,
                "is_birthday_today": is_birthday_today,
                "created_at": db_user.created_at.isoformat() if db_user.created_at else None,
                "created_at_jalali": user_reg_jalali,
                "language": user_lang,
                "photo_url": user_auth.get("photo_url", ""),
                "is_admin": user_auth.get("is_admin", False),
                "admin_role": user_auth.get("admin_role") or ("superadmin" if user_auth.get("is_admin") else None),
                "admin_permissions": user_auth.get("admin_permissions") or [],
                "auto_renew": raw_auto_renew if isinstance(raw_auto_renew, bool) else False,
                "is_reseller": is_reseller_flag,
                "reseller_discount_pct": reseller_disc_val,
                "reseller_brand_name": raw_reseller_brand.strip() if isinstance(raw_reseller_brand, str) else "",
                "reseller_stats": reseller_stats,
                "card_theme": card_themes_data["selected"],
                "card_invoice_name": user_settings.get("card_invoice_name", ""),
                "leaderboard_badge": leaderboard_badge,
            },
            "settings": user_settings,
            "accounts": accounts_list,
            "is_maintenance": maint_on,
            "is_invite_only": is_invite_only,
            "active_sub": active_sub,
            "has_active_sub": has_active_sub,
            "today_jalali": today_jalali_str,
            "today_gregorian": today_gregorian_str,
            "yesterday_jalali": yesterday_jalali_str,
            "yesterday_gregorian": yesterday_gregorian_str,
            "plans": plans_data,
            "cluster_flags": default_cluster_flags,
            "transactions": transactions[:50],
            "transactions_loaded": include_tx,
            "won_coupons": active_won_coupons,
            "wheel_status": wheel_status,
            "achievements": achievements_data,
            "leaderboard": user_leaderboard,
            "leaderboard_loaded": bool(include_leaderboard or user_leaderboard),
            "leaderboard_badge": leaderboard_badge,
            "quests": quests_data,
            "active_giveaways": active_giveaways_data,
            "card_themes": card_themes_data,
            "loyalty": loyalty_data,
            "flash_sale": flash_sale,
            "wallet_bonus": (lambda: __import__("bot.services.promotions", fromlist=["get_active_wallet_bonus"]).get_active_wallet_bonus(store_settings))(),
            "squad_maintenance_notice": __import__("bot.services.promotions", fromlist=["resolve_squad_maintenance_notice"]).resolve_squad_maintenance_notice(
                panel_users,
                store_settings,
                squads_map=squad_name_map,
            ),
            "upsell": compute_contextual_upsell(active_sub, plans_data, lang=user_lang),
            "custom_plan_settings": {
                "enabled": store_settings.custom_plan_enabled,
                "price_per_gb": store_settings.custom_plan_price_per_gb,
                "price_per_day": store_settings.custom_plan_price_per_day,
                "base_price": store_settings.custom_plan_base_price,
                "min_gb": store_settings.custom_plan_min_gb,
                "max_gb": store_settings.custom_plan_max_gb,
                "min_days": store_settings.custom_plan_min_days,
                "max_days": store_settings.custom_plan_max_days,
                "extra_device_percent": store_settings.custom_plan_extra_device_percent,
                "volume_tiers_json": store_settings.custom_plan_volume_tiers_json,
                "allowed_squads": parse_allowed_squad_uuids(store_settings.custom_plan_allowed_squads),
                "squad_authorized": custom_plan_squad_authorized,
            },
        }

        if not is_partial and include_tx:
            await cache.set(cache_key, data, ttl_seconds=30)
        elif not is_partial:
            await cache.set(cache_key, data, ttl_seconds=5)
        else:
            await cache.set(cache_key, data, ttl_seconds=5)
        if leader_fut is not None and not leader_fut.done():
            leader_fut.set_result(data)
        return web.json_response({"ok": True, "data": data, "cached": False})


async def post_user_set_birthday(request: web.Request) -> web.Response:
    """Set or update user's Jalali birth date (format: YYYY/MM/DD)."""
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

    birth_date = str(body.get("birth_date") or "").strip()
    clean_bdate = birth_date.replace("-", "/")
    parts = clean_bdate.split("/")
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return web.json_response(
            {"ok": False, "error": "Invalid date format (e.g. 1375/07/22)." if is_en else "فرمت تاریخ نامعتبر است (مثال: 1375/07/22)."},
            status=400,
        )

    year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
    if year < 1300 or year > 1410 or month < 1 or month > 12 or day < 1 or day > 31:
        return web.json_response(
            {"ok": False, "error": "Entered date is out of valid range." if is_en else "تاریخ وارد شده خارج از بازه مجاز است."},
            status=400,
        )

    try:
        if jdatetime:
            jdatetime.date(year, month, day)
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "This day does not exist in the selected Solar month." if is_en else "روز وارد شده برای این ماه در تقویم خورشیدی وجود ندارد."},
            status=400,
        )

    formatted_date = f"{year:04d}/{month:02d}/{day:02d}"
    telegram_id = int(user_auth["id"])

    async with db_session(request) as session:
        from bot.web.user_common import enforce_invite_only

        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(telegram_id)
        if not user:
            return web.json_response({"ok": False, "error": "User not found." if is_en else "کاربر یافت نشد."}, status=404)

        is_en_user = resolve_tma_lang(request, user) == "en"
        if getattr(user, "birth_date", None):
            return web.json_response(
                {
                    "ok": False,
                    "error": (
                        "Your birthday is already registered and cannot be modified."
                        if is_en_user
                        else "تاریخ تولد شما قبلاً ثبت شده و برای جلوگیری از سوءاستفاده قابل تغییر مجدد نیست."
                    ),
                },
                status=400,
            )

        user.birth_date = formatted_date
        if hasattr(session, "commit"):
            commit_res = session.commit()
            if inspect.isawaitable(commit_res):
                await commit_res

        from bot.web.cache import invalidate_user_cache

        cache: FastCache = request.app.get("cache")
        await invalidate_user_cache(cache, telegram_id)

        return web.json_response({"ok": True, "birth_date": formatted_date})


async def post_user_set_email(request: web.Request) -> web.Response:
    """Set, update, or clear the user's optional email address."""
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

    clean_email, is_valid = normalize_email_address(body.get("email"))
    if not is_valid:
        return web.json_response(
            {
                "ok": False,
                "error": (
                    "Only trusted email providers (Gmail, Outlook, Yahoo, iCloud, Proton, etc.) are allowed."
                    if is_en
                    else "تنها ایمیل سرویس‌دهنده‌های معتبر (مانند Gmail، Outlook، Yahoo، iCloud و Proton) مجاز است."
                ),
            },
            status=400,
        )

    telegram_id = int(user_auth["id"])
    async with db_session(request) as session:
        from bot.web.user_common import enforce_invite_only

        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(telegram_id)
        if not user:
            return web.json_response({"ok": False, "error": "User not found." if is_en else "کاربر یافت نشد."}, status=404)

        is_en_user = resolve_tma_lang(request, user) == "en"
        if clean_email:
            dup_id = (
                await session.execute(
                    select(User.telegram_id).where(
                        func.lower(User.email) == clean_email,
                        User.telegram_id != telegram_id,
                    )
                )
            ).scalar_one_or_none()
            if dup_id is not None:
                return web.json_response(
                    {
                        "ok": False,
                        "error": (
                            "This email is already registered to another account."
                            if is_en_user
                            else "این ایمیل قبلاً برای حساب دیگری ثبت شده است."
                        ),
                    },
                    status=409,
                )

        user.email = clean_email
        try:
            if hasattr(session, "commit"):
                commit_res = session.commit()
                if inspect.isawaitable(commit_res):
                    await commit_res
        except IntegrityError:
            if hasattr(session, "rollback"):
                rb_res = session.rollback()
                if inspect.isawaitable(rb_res):
                    await rb_res
            return web.json_response(
                {
                    "ok": False,
                    "error": (
                        "This email is already registered to another account."
                        if is_en_user
                        else "این ایمیل قبلاً برای حساب دیگری ثبت شده است."
                    ),
                },
                status=409,
            )

        from bot.web.cache import invalidate_user_cache

        cache: FastCache = request.app.get("cache")
        await invalidate_user_cache(cache, telegram_id)

        return web.json_response({"ok": True, "email": clean_email or ""})


async def post_user_reseller_brand(request: web.Request) -> web.Response:
    """Allow active resellers to customize their branded invoice display name."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    req_lang = resolve_tma_lang(request)
    is_en_req = req_lang == "en"
    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "error": "Preview mode."}, status=400)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    raw_brand = str(body.get("brand_name") or "").strip()[:64] if isinstance(body, dict) else ""

    async with db_session(request) as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(telegram_id)
        if not user or not getattr(user, "is_reseller", False):
            return web.json_response(
                {
                    "ok": False,
                    "error": "Reseller role required." if is_en_req else "این بخش فقط برای همکاران فروش فعال است.",
                },
                status=403,
            )
        user.reseller_brand_name = raw_brand or None
        await session.commit()

    from bot.web.cache import invalidate_user_cache

    await invalidate_user_cache(request.app.get("cache"), telegram_id)
    return web.json_response({"ok": True, "reseller_brand_name": raw_brand})


async def get_user_transactions(request: web.Request) -> web.Response:
    """Lazy endpoint returning the authenticated user's unified financial transaction ledger."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    req_lang = resolve_tma_lang(request)
    force_refresh = request.query.get("refresh") in ("1", "true")
    cache: FastCache = request.app["cache"]
    cache_key = f"tma:user:{telegram_id}:transactions:{req_lang}"

    if not force_refresh:
        cached = await cache.get(cache_key)
        if isinstance(cached, list):
            return web.json_response({"ok": True, "transactions": cached, "cached": True})

    async with db_session(request) as session:
        from bot.web.user_common import enforce_invite_only

        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store_settings = await get_store_settings(session)
        tz_name = store_settings.timezone or "Asia/Tehran"
        db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
        user_lang = resolve_tma_lang(request, db_user)
        txs = await _fetch_transaction_history(session, telegram_id, tz_name, lang=user_lang)
        sliced = txs[:50]
        await cache.set(f"tma:user:{telegram_id}:transactions:{user_lang}", sliced, ttl_seconds=15)
        return web.json_response({"ok": True, "transactions": sliced, "cached": False})


async def get_user_leaderboard(request: web.Request) -> web.Response:
    """Lazy endpoint returning anonymized Top-20 consumption leaderboard and champion badge."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    req_lang = resolve_tma_lang(request)
    req_account_id = request.query.get("account_id")
    force_refresh = request.query.get("refresh") in ("1", "true")
    cache: FastCache = request.app["cache"]
    cache_key = f"tma:user:{telegram_id}:leaderboard:{req_account_id or 'default'}:{req_lang}"

    if not force_refresh:
        cached = await cache.get(cache_key)
        if isinstance(cached, dict) and "leaderboard" in cached:
            return web.json_response({
                "ok": True,
                "leaderboard": cached.get("leaderboard") or {},
                "leaderboard_badge": cached.get("leaderboard_badge"),
                "cached": True,
            })

    remnawave = request.app["remnawave"]
    now_utc = datetime.now(timezone.utc)
    async with db_session(request) as session:
        from bot.services.engagement_service import compute_leaderboard_champion_badge
        from bot.web.user_common import enforce_invite_only

        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=remnawave)
        if inv_err:
            return inv_err

        db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
        user_lang = resolve_tma_lang(request, db_user)
        panel_users, periodic_bw = await asyncio.gather(
            remnawave.get_users_by_telegram_id(telegram_id),
            _fetch_periodic_bw(remnawave, cache, now_utc),
            return_exceptions=True,
        )
        if isinstance(panel_users, Exception) or not isinstance(panel_users, list):
            panel_users = []
        if isinstance(periodic_bw, Exception):
            periodic_bw = None

        active_primary = None
        if req_account_id:
            active_primary = next(
                (p for p in panel_users if isinstance(p, dict) and str(p.get("id")) == str(req_account_id)),
                None,
            )
        if not active_primary and panel_users:
            active_primary = next(
                (p for p in panel_users if isinstance(p, dict) and p.get("status") == "ACTIVE"),
                panel_users[0] if isinstance(panel_users[0], dict) else None,
            )

        alias_map = await _fetch_leaderboard_alias_map(session, periodic_bw, extra_tid=telegram_id)
        leaderboard_data = _build_user_leaderboard_payload(
            periodic_bw, panel_users, telegram_id, req_account_id, active_primary, user_lang, alias_map=alias_map
        )
        badge = compute_leaderboard_champion_badge(leaderboard_data, lang=user_lang)
        await cache.set(
            f"tma:user:{telegram_id}:leaderboard:{req_account_id or 'default'}:{user_lang}",
            {"leaderboard": leaderboard_data, "leaderboard_badge": badge},
            ttl_seconds=45,
        )
        return web.json_response({"ok": True, "leaderboard": leaderboard_data, "leaderboard_badge": badge, "cached": False})
