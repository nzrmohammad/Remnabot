"""Admin Overview API and telemetry aggregation for Telegram Mini App.

Decomposed into focused modules:
- `bot.web.admin_overview_nodes`: Node metrics, telemetry extraction, and cluster KPIs.
- `bot.web.admin_overview_charts`: Sales, network traffic, and strategic analytics charts.
- `get_admin_overview`: Lightweight async controller orchestrating admin dashboard data.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from aiohttp import web

from bot.services.app_settings import get_store_settings
from bot.services.panel_snapshot import get_cached_panel_snapshot
from bot.web.admin_common import _check_admin, db_session
from bot.web.admin_overview_charts import (
    calc_sales_and_traffic_charts,
    calc_strategic_charts,
    get_day_label,
)
from bot.web.admin_overview_nodes import (
    calc_cluster_kpis,
    calc_nodes_overview,
    extract_cpu,
    extract_node_item,
    extract_panel_billing_map,
    extract_ram,
    extract_speeds,
    fetch_panel_billing_nodes,
)
from bot.web.cache import FastCache

_OVERVIEW_BUILD_LOCK = asyncio.Lock()

# Backward-compatibility aliases
_extract_cpu = extract_cpu
_extract_ram = extract_ram
_extract_speeds = extract_speeds
_extract_node_item = extract_node_item
_calc_nodes_overview = calc_nodes_overview
_calc_cluster_kpis = calc_cluster_kpis
_get_day_label = get_day_label
_calc_sales_and_traffic_charts = calc_sales_and_traffic_charts
_calc_strategic_charts = calc_strategic_charts


async def _fetch_and_build_overview(
    session: Any,
    remnawave: Any,
    cache: FastCache,
    now_utc: datetime,
    is_refresh: bool,
) -> dict[str, Any]:
    """Fetch database metrics, telemetry and compute charts."""
    store_settings = await get_store_settings(session)
    tehran_tz = ZoneInfo("Asia/Tehran")
    now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    days_list = [now_tehran - timedelta(days=i) for i in range(6, -1, -1)]

    panel_snapshot = await get_cached_panel_snapshot(remnawave, cache, force_refresh=is_refresh)
    kpis, panel_users, nodes, costs_by_uuid, costs_by_id = await calc_cluster_kpis(
        session, remnawave, now_utc, panel_snapshot=panel_snapshot
    )

    month_traffic = kpis.get("month_traffic_gb") or 0.0
    monthly_rev = kpis.get("monthly_revenue_toman") or 0
    avg_revenue_per_gb = round(monthly_rev / month_traffic, 1) if month_traffic > 0 else 0.0

    hwid_stats = (
        panel_snapshot.get("hwid_stats")
        if isinstance(panel_snapshot, dict) and isinstance(panel_snapshot.get("hwid_stats"), dict)
        else (await remnawave.get_hwid_stats() or {})
    )
    raw_billing_nodes = (
        panel_snapshot.get("infra_billing_nodes")
        if isinstance(panel_snapshot, dict) and isinstance(panel_snapshot.get("infra_billing_nodes"), list)
        else None
    )
    if raw_billing_nodes is None:
        raw_billing_nodes = await fetch_panel_billing_nodes(remnawave)
    panel_billing_by_node = extract_panel_billing_map(raw_billing_nodes or [])

    nodes_overview, online_devices, offline_nodes = calc_nodes_overview(
        nodes,
        costs_by_uuid,
        costs_by_id,
        hwid_stats,
        now_utc,
        avg_revenue_per_gb=avg_revenue_per_gb,
        panel_billing_by_node=panel_billing_by_node,
    )
    kpis["online_devices"] = online_devices
    kpis["offline_nodes"] = offline_nodes

    sales_traffic = await calc_sales_and_traffic_charts(
        session, remnawave, cache, now_utc, is_refresh, nodes, panel_users, kpis["month_traffic_gb"]
    )
    strategic = await calc_strategic_charts(
        session,
        remnawave,
        now_utc,
        nodes_overview,
        days_list,
        sales_traffic["today_traffic_gb"],
        kpis["month_traffic_gb"],
        panel_users=panel_users,
        traffic_series=sales_traffic.get("traffic_data"),
        cache=cache,
        is_refresh=is_refresh,
    )

    return {
        "metrics": kpis,
        "nodes": nodes_overview,
        "charts": {
            **sales_traffic,
            **strategic,
        },
        "rates": {
            "usdt_rate_toman": store_settings.usdt_rate_toman,
            "eur_rate_toman": store_settings.eur_rate_toman,
        },
    }


async def get_admin_overview(request: web.Request) -> web.Response:
    """Return high-level KPIs and cluster status for admin dashboard."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    cache: FastCache = request.app["cache"]
    cache_key = "tma:admin:overview"
    is_refresh = request.query.get("refresh") in ("1", "true") or request.query.get("force") in ("1", "true")
    if is_refresh:
        await cache.delete(cache_key)
        await cache.delete("analytics:traffic:7day_series")
    else:
        cached_data = await cache.get(cache_key)
        if cached_data:
            payload = dict(cached_data)
            payload["admin_role"] = admin.get("admin_role", "superadmin")
            payload["admin_permissions"] = admin.get("admin_permissions", [])
            return web.json_response({"ok": True, "data": payload, "cached": True})

    remnawave = request.app["remnawave"]

    async with _OVERVIEW_BUILD_LOCK:
        if not is_refresh:
            cached_data = await cache.get(cache_key)
            if cached_data:
                payload = dict(cached_data)
                payload["admin_role"] = admin.get("admin_role", "superadmin")
                payload["admin_permissions"] = admin.get("admin_permissions", [])
                return web.json_response({"ok": True, "data": payload, "cached": True})

        now_utc = datetime.now(timezone.utc)
        async with db_session(request) as session:
            data = await _fetch_and_build_overview(session, remnawave, cache, now_utc, is_refresh)
            await cache.set(cache_key, data, ttl_seconds=30)
            payload = dict(data)
            payload["admin_role"] = admin.get("admin_role", "superadmin")
            payload["admin_permissions"] = admin.get("admin_permissions", [])
            return web.json_response({"ok": True, "data": payload, "cached": False})
