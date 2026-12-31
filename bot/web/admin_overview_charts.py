"""Sales, network traffic, and strategic analytics charts for admin overview."""
import asyncio
import calendar
import logging
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, or_, select

from bot.common.helpers import get_used_bytes
from bot.db.models import CardAutoInvoice, CryptoInvoice, KnownDevice, Order, Service, Topup, User
from bot.db.repositories.traffic_snapshot_repo import TrafficSnapshotRepository
from bot.services.formatting import country_name, dominant_country_from_counts, ltr_frag
from bot.web.admin_common import format_service_name_icon_first
from bot.web.cache import FastCache

try:
    import jdatetime
except ImportError:
    jdatetime = None

logger = logging.getLogger(__name__)


def get_day_label(dt: datetime) -> str:
    """Format short day label (MM/DD) honoring Jalali if present."""
    if jdatetime:
        try:
            return jdatetime.datetime.fromgregorian(datetime=dt).strftime("%m/%d")
        except Exception:
            pass
    return dt.strftime("%m/%d")


async def _calc_sales_trends(session, now_utc: datetime) -> tuple[list[str], list[int], list[str], list[int]]:
    """Calculate 7-day and 30-day daily sales totals in Tehran official time."""
    tehran_tz = ZoneInfo("Asia/Tehran")
    now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    days_list = [now_tehran - timedelta(days=i) for i in range(6, -1, -1)]
    days_30_list = [now_tehran - timedelta(days=i) for i in range(29, -1, -1)]
    thirty_days_ago_utc = (now_tehran.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=29)).astimezone(timezone.utc)

    rev_30d_res = await session.execute(
        select(Order.created_at, Order.amount)
        .where(Order.status == "paid", Order.created_at >= thirty_days_ago_utc)
    )
    daily_revenue = {d.strftime("%Y-%m-%d"): 0 for d in days_list}
    monthly_revenue = {d.strftime("%Y-%m-%d"): 0 for d in days_30_list}
    for cat_dt, amt in rev_30d_res.all():
        if cat_dt:
            cat_dt_tehran = cat_dt.astimezone(tehran_tz) if cat_dt.tzinfo else cat_dt.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
            ds = cat_dt_tehran.strftime("%Y-%m-%d")
            if ds in daily_revenue:
                daily_revenue[ds] += (amt or 0)
            if ds in monthly_revenue:
                monthly_revenue[ds] += (amt or 0)

    sales_7d_labels = [get_day_label(d) for d in days_list]
    sales_7d_data = list(daily_revenue.values())
    sales_30d_labels = [get_day_label(d) for d in days_30_list]
    sales_30d_data = list(monthly_revenue.values())
    return sales_7d_labels, sales_7d_data, sales_30d_labels, sales_30d_data


_MAX_BW_SERIES_USERS = 40
_BW_SERIES_TIMEOUT_SECONDS = 12.0


async def _fetch_user_bandwidth_series(remnawave, panel_users: list[dict], start_ds: str, end_ds: str):
    """Fetch live 7-day bandwidth stats for top active users concurrently (bounded)."""
    daily_bytes_sum = [0] * 7
    has_real_stats = False
    active_uids = [
        int(u["id"])
        for u in sorted(panel_users, key=lambda x: get_used_bytes(x), reverse=True)
        if u.get("id") and get_used_bytes(u) > 0
    ][:_MAX_BW_SERIES_USERS]
    user_today_country_bytes: dict[str, int] = {}
    user_today_total_bytes = 0

    if hasattr(remnawave, "get_user_bandwidth_stats") and active_uids:
        try:
            sem = asyncio.Semaphore(10)

            async def _fetch_bw(uid: int):
                async with sem:
                    return await remnawave.get_user_bandwidth_stats(uid, start_ds, end_ds)

            bw_results = await asyncio.wait_for(
                asyncio.gather(*[_fetch_bw(uid) for uid in active_uids], return_exceptions=True),
                timeout=_BW_SERIES_TIMEOUT_SECONDS,
            )
            for r in bw_results:
                if isinstance(r, list):
                    for s in r:
                        cc = str(s.get("countryCode") or s.get("country_code") or "").strip().upper()
                        s_data = s.get("data") or []
                        if s_data:
                            has_real_stats = True
                            n_days = min(len(s_data), 7)
                            for offset in range(1, n_days + 1):
                                chart_idx = 7 - offset
                                try:
                                    daily_bytes_sum[chart_idx] += int(float(s_data[-offset] or 0))
                                except (ValueError, TypeError):
                                    pass
                        val_today = int(float(s_data[-1])) if s_data else int(float(s.get("total") or 0))
                        if val_today > 0:
                            if cc:
                                user_today_country_bytes[cc] = user_today_country_bytes.get(cc, 0) + val_today
                            user_today_total_bytes += val_today
        except Exception as exc:
            logger.debug("Failed fetching user bandwidth stats: %s", exc)

    return daily_bytes_sum, has_real_stats, user_today_country_bytes, user_today_total_bytes


async def calc_sales_and_traffic_charts(
    session,
    remnawave,
    cache: FastCache,
    now_utc: datetime,
    is_refresh: bool,
    nodes: list[dict],
    panel_users: list[dict],
    total_traffic_gb: float,
) -> dict[str, Any]:
    """Calculate 7-day sales, 30-day sales, and 7-day traffic telemetry series."""
    tehran_tz = ZoneInfo("Asia/Tehran")
    now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    days_list = [now_tehran - timedelta(days=i) for i in range(6, -1, -1)]
    sales_7d_labels, sales_7d_data, sales_30d_labels, sales_30d_data = await _calc_sales_trends(session, now_utc)

    # Traffic telemetry calculation
    country_node_bytes: dict[str, int] = {}
    total_node_today_bytes = 0
    for n in nodes:
        if isinstance(n, dict):
            cc = str(n.get("countryCode") or n.get("country_code") or "").strip().upper()
            from bot.common.helpers import get_node_daily_bytes
            val = get_node_daily_bytes(n)
            if cc and val > 0:
                country_node_bytes[cc] = country_node_bytes.get(cc, 0) + val
            total_node_today_bytes += val

    cached_traffic = None if is_refresh else await cache.get("analytics:traffic:7day_series")
    if cached_traffic and isinstance(cached_traffic, dict) and "data" in cached_traffic:
        chart_traffic_data = list(cached_traffic["data"])
        today_cluster_gb = float(cached_traffic.get("today_traffic_gb") or chart_traffic_data[-1] or 0.0)
        traffic_total_gb = round(sum(chart_traffic_data), 2)
        is_traffic_real = bool(cached_traffic.get("is_real", True))
    else:
        snapshot_daily_gb = [0.0] * 7
        has_snapshot_7d = False
        if not is_refresh:
            try:
                snap_rows = await TrafficSnapshotRepository(session).get_last_hours(24 * 7, now_utc)
                date_to_idx = {d.strftime("%Y-%m-%d"): idx for idx, d in enumerate(days_list)}
                daily_bytes_snap = [0] * 7
                for row in snap_rows:
                    r_ts = row.timestamp
                    r_local = r_ts.astimezone(tehran_tz) if r_ts.tzinfo else r_ts.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
                    ds_key = r_local.strftime("%Y-%m-%d")
                    if ds_key in date_to_idx:
                        daily_bytes_snap[date_to_idx[ds_key]] += max(0, int(row.delta_bytes or 0))
                if sum(daily_bytes_snap) > 0:
                    snapshot_daily_gb = [round(b / (1024 ** 3), 2) for b in daily_bytes_snap]
                    has_snapshot_7d = True
            except Exception as snap_err:
                logger.debug("Snapshot 7d fallback read failed: %s", snap_err)

        if has_snapshot_7d:
            today_cluster_bytes = sum(country_node_bytes.values()) if country_node_bytes else total_node_today_bytes
            today_cluster_gb = round(today_cluster_bytes / (1024 ** 3), 2) if today_cluster_bytes > 0 else snapshot_daily_gb[6]
            chart_traffic_data = snapshot_daily_gb
            if today_cluster_gb > 0:
                chart_traffic_data[6] = today_cluster_gb
            traffic_total_gb = round(sum(chart_traffic_data), 2)
            is_traffic_real = True
        else:
            start_ds = (now_tehran - timedelta(days=6)).strftime("%Y-%m-%d")
            end_ds = now_tehran.strftime("%Y-%m-%d")
            daily_bytes_sum, has_real_stats, user_today_country_bytes, user_today_total_bytes = (
                await _fetch_user_bandwidth_series(remnawave, panel_users, start_ds, end_ds)
            )
            for cc, val in user_today_country_bytes.items():
                if cc:
                    country_node_bytes[cc] = max(country_node_bytes.get(cc, 0), val)

            today_cluster_bytes = sum(country_node_bytes.values()) if country_node_bytes else max(total_node_today_bytes, user_today_total_bytes)
            today_cluster_gb = round(today_cluster_bytes / (1024 ** 3), 2)

            if has_real_stats and sum(daily_bytes_sum) > 0:
                chart_traffic_data = [round(b / (1024 ** 3), 2) for b in daily_bytes_sum]
                chart_traffic_data[6] = today_cluster_gb
                traffic_total_gb = round(sum(chart_traffic_data), 2)
                is_traffic_real = True
            else:
                today_ds = now_tehran.strftime("%Y-%m-%d")
                await cache.set(f"analytics:traffic:snapshot:{today_ds}", total_traffic_gb, ttl_seconds=86400 * 30)
                snapshot_deltas: list[float] = []
                for i in range(6, -1, -1):
                    target_ds = (now_tehran - timedelta(days=i)).strftime("%Y-%m-%d")
                    prev_ds = (now_tehran - timedelta(days=i + 1)).strftime("%Y-%m-%d")
                    s_curr = await cache.get(f"analytics:traffic:snapshot:{target_ds}")
                    s_prev = await cache.get(f"analytics:traffic:snapshot:{prev_ds}")
                    if s_curr is not None and s_prev is not None:
                        snapshot_deltas.append(round(max(0.0, float(s_curr) - float(s_prev)), 2))
                    else:
                        break

                chart_traffic_data = [0.0] * 7
                for idx, val in enumerate(snapshot_deltas):
                    if idx < 7:
                        chart_traffic_data[idx] = val
                if today_cluster_gb > 0:
                    chart_traffic_data[6] = today_cluster_gb
                traffic_total_gb = round(sum(chart_traffic_data), 2)
                is_traffic_real = len(snapshot_deltas) >= 7

        await cache.set(
            "analytics:traffic:7day_series",
            {
                "data": chart_traffic_data,
                "total_gb": traffic_total_gb,
                "today_traffic_gb": today_cluster_gb,
                "is_real": is_traffic_real,
            },
            ttl_seconds=300,
        )

    return {
        "sales_labels": sales_7d_labels,
        "sales_data": sales_7d_data,
        "sales_30d_labels": sales_30d_labels,
        "sales_30d_data": sales_30d_data,
        "sales_30d_total": sum(sales_30d_data),
        "traffic_labels": [get_day_label(d) for d in days_list],
        "traffic_data": chart_traffic_data,
        "traffic_total_gb": traffic_total_gb,
        "today_traffic_gb": today_cluster_gb,
        "is_traffic_real": is_traffic_real,
    }


def _calc_location_share(nodes_overview: list[dict]) -> dict[str, Any]:
    """Aggregate traffic usage and server count by node location/flag."""
    country_agg: dict[str, dict[str, Any]] = {}
    for n in nodes_overview:
        flag = n.get("flag") or "🌐"
        c_name = n.get("country_name") or country_name(n.get("country_code")) or ""
        lbl = f"{flag} {c_name}".strip() if c_name else flag
        if lbl not in country_agg:
            country_agg[lbl] = {"traffic_gb": 0.0, "nodes_count": 0}
        country_agg[lbl]["traffic_gb"] += float(n.get("traffic_used_gb") or 0.0)
        country_agg[lbl]["nodes_count"] += 1

    total_loc_gb = sum(v["traffic_gb"] for v in country_agg.values())
    loc_labels, loc_data = [], []
    for k, v in sorted(country_agg.items(), key=lambda x: x[1]["traffic_gb"], reverse=True):
        loc_labels.append(k)
        loc_data.append(round(v["traffic_gb"], 2) if total_loc_gb > 0 else v["nodes_count"])

    return {
        "labels": loc_labels or [],
        "data": loc_data or [],
        "unit": ltr_frag("GB") if total_loc_gb > 0 else "سرور",
        "has_data": bool(loc_labels and loc_data and any(v > 0 for v in loc_data)),
    }


async def _calc_hourly_distribution(session, now_utc: datetime) -> dict[str, Any]:
    """Calculate 24-hour hourly traffic curves (today with dotted future hours and yesterday full comparison)."""
    from datetime import timezone
    from zoneinfo import ZoneInfo

    from bot.config import get_settings

    settings = get_settings()
    tz_str = getattr(settings, "TIMEZONE", "Asia/Tehran")
    try:
        tz = ZoneInfo(tz_str)
    except Exception:
        tz = ZoneInfo("Asia/Tehran")

    local_now = now_utc.astimezone(tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tz)
    curr_h = local_now.hour
    today_date = local_now.date()
    yesterday_date = today_date - timedelta(days=1)

    # 24 fixed clock hours 00:00 to 23:00
    labels = [f"{h:02d}:00" for h in range(24)]

    snapshot_repo = TrafficSnapshotRepository(session)
    snapshots = await snapshot_repo.get_last_hours(54, now_utc)

    today_bytes = [0] * 24
    yesterday_bytes = [0] * 24
    today_cc_counts: list[dict[str, int]] = [{} for _ in range(24)]
    yesterday_cc_counts: list[dict[str, int]] = [{} for _ in range(24)]

    for s in snapshots:
        s_ts = s.timestamp
        s_local = s_ts.replace(tzinfo=timezone.utc).astimezone(tz) if s_ts.tzinfo is None else s_ts.astimezone(tz)
        # Round half-hour offsets (e.g. Tehran UTC+03:30) so intervals align with standard clock hour buckets
        if s_local.minute >= 30:
            s_rounded = s_local + timedelta(minutes=(60 - s_local.minute))
        else:
            s_rounded = s_local - timedelta(minutes=s_local.minute)
        s_d = s_rounded.date()
        s_h = s_rounded.hour
        if s_d > today_date and s_local <= local_now:
            s_d = today_date
            s_h = curr_h
        elif s_d == today_date and s_h > curr_h and s_local <= local_now:
            s_h = curr_h
        s_cc = str(getattr(s, "top_country_code", None) or "").strip().upper()
        valid_cc = len(s_cc) == 2 and s_cc.isalpha()
        cc_weight = max(1, int(s.delta_bytes or 0))
        if 0 <= s_h < 24:
            if s_d == today_date:
                today_bytes[s_h] = max(today_bytes[s_h], s.delta_bytes)
                if valid_cc:
                    today_cc_counts[s_h][s_cc] = today_cc_counts[s_h].get(s_cc, 0) + cc_weight
            elif s_d == yesterday_date:
                yesterday_bytes[s_h] = max(yesterday_bytes[s_h], s.delta_bytes)
                if valid_cc:
                    yesterday_cc_counts[s_h][s_cc] = yesterday_cc_counts[s_h].get(s_cc, 0) + cc_weight

    # Smooth short transient blips between active hours and fill bridged country hints
    for idx in range(1, curr_h):
        if today_bytes[idx] == 0 and today_bytes[idx - 1] > 0 and today_bytes[idx + 1] > 0:
            today_bytes[idx] = (today_bytes[idx - 1] + today_bytes[idx + 1]) // 2
            if not today_cc_counts[idx]:
                src_idx = idx - 1 if today_bytes[idx - 1] >= today_bytes[idx + 1] else idx + 1
                today_cc_counts[idx] = dict(today_cc_counts[src_idx] or today_cc_counts[idx - 1] or today_cc_counts[idx + 1])

    # Smooth yesterday's hours
    for idx in range(1, 23):
        if yesterday_bytes[idx] == 0 and yesterday_bytes[idx - 1] > 0 and yesterday_bytes[idx + 1] > 0:
            yesterday_bytes[idx] = (yesterday_bytes[idx - 1] + yesterday_bytes[idx + 1]) // 2
            if not yesterday_cc_counts[idx]:
                src_idx = idx - 1 if yesterday_bytes[idx - 1] >= yesterday_bytes[idx + 1] else idx + 1
                yesterday_cc_counts[idx] = dict(yesterday_cc_counts[src_idx] or yesterday_cc_counts[idx - 1] or yesterday_cc_counts[idx + 1])

    # For today: hours up to curr_h have real/measured values, future hours (h > curr_h) remain 0.0
    today_data = [round(v / (1024 ** 3), 2) if i <= curr_h else 0.0 for i, v in enumerate(today_bytes)]
    yesterday_data = [round(v / (1024 ** 3), 2) for v in yesterday_bytes]
    today_countries = [
        dominant_country_from_counts(today_cc_counts[i]) if (i <= curr_h and today_data[i] > 0) else None
        for i in range(24)
    ]
    yesterday_countries = [
        dominant_country_from_counts(yesterday_cc_counts[i]) if yesterday_data[i] > 0 else None
        for i in range(24)
    ]

    # Peak hour for today (calculated only from elapsed hours up to curr_h)
    has_today_traffic = any(v > 0 for v in today_data[:curr_h + 1])
    if has_today_traffic:
        peak_idx = max(range(curr_h + 1), key=lambda i: today_data[i])
        peak_hour_str = f"{peak_idx:02d}:00"
    else:
        peak_hour_str = None

    # Peak hour for yesterday
    has_yesterday_traffic = any(v > 0 for v in yesterday_data)
    if has_yesterday_traffic:
        y_peak_idx = max(range(24), key=lambda i: yesterday_data[i])
        y_peak_hour_str = f"{y_peak_idx:02d}:00"
    else:
        y_peak_hour_str = None

    has_real = has_today_traffic or has_yesterday_traffic

    return {
        "labels": labels,
        "data": today_data,
        "yesterday_data": yesterday_data,
        "today_countries": today_countries,
        "yesterday_countries": yesterday_countries,
        "current_hour": curr_h,
        "peak_hour": peak_hour_str,
        "yesterday_peak_hour": y_peak_hour_str,
        "unit": "GB",
        "is_real_telemetry": has_real,
        "has_real_telemetry": has_real,
        "telemetry_count": sum(1 for v in today_bytes if v > 0) + sum(1 for v in yesterday_bytes if v > 0),
    }


async def _calc_retention_trend(session, now_utc: datetime, days_list: list[datetime]) -> dict[str, Any]:
    """Distinguish unique new buyers from renewals over the last 7 days (unique users per day)."""
    tehran_tz = ZoneInfo("Asia/Tehran")
    now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    seven_days_ago_utc = (now_tehran.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=6)).astimezone(timezone.utc)
    orders_7d = (await session.execute(
        select(Order.telegram_id, Order.created_at)
        .where(Order.status == "paid", Order.created_at >= seven_days_ago_utc)
        .order_by(Order.created_at.asc())
    )).all()
    day_keys = [d.strftime("%Y-%m-%d") for d in days_list]
    seen_prior_user_ids = set((await session.execute(
        select(Order.telegram_id).where(Order.status == "paid", Order.created_at < seven_days_ago_utc).distinct()
    )).scalars().all())

    day_new_users: dict[str, set[int]] = {k: set() for k in day_keys}
    day_renewal_users: dict[str, set[int]] = {k: set() for k in day_keys}

    for u_id, o_dt in orders_7d:
        if o_dt and u_id:
            o_dt_tehran = o_dt.astimezone(tehran_tz) if o_dt.tzinfo else o_dt.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
            ds = o_dt_tehran.strftime("%Y-%m-%d")
            if ds in day_keys:
                if u_id in seen_prior_user_ids:
                    day_renewal_users[ds].add(u_id)
                else:
                    first_day = None
                    for k in day_keys:
                        if u_id in day_new_users[k]:
                            first_day = k
                            break
                    if first_day is None:
                        day_new_users[ds].add(u_id)
                    elif first_day == ds:
                        pass
                    else:
                        day_renewal_users[ds].add(u_id)

    return {
        "labels": [get_day_label(d) for d in days_list],
        "new_sales": [len(day_new_users[k]) for k in day_keys],
        "renewal_sales": [len(day_renewal_users[k]) for k in day_keys],
    }


async def _calc_plan_distribution(session) -> dict[str, Any]:
    """Calculate popular plans by volume and sales."""
    plan_rows = (await session.execute(
        select(Service.name, func.count(Order.id), func.coalesce(func.sum(Order.amount), 0))
        .join(Service, Order.service_id == Service.id)
        .where(Order.status == "paid")
        .group_by(Service.name)
        .order_by(func.count(Order.id).desc())
        .limit(5)
    )).all()
    if plan_rows:
        plan_labels = [format_service_name_icon_first(str(r[0])) for r in plan_rows]
        plan_sales = [int(r[1]) for r in plan_rows]
        plan_revenue = [int(r[2]) for r in plan_rows]
    else:
        srv_names = (await session.execute(select(Service.name).where(Service.is_active.is_(True)).limit(5))).scalars().all()
        plan_labels = [format_service_name_icon_first(str(n)) for n in srv_names] if srv_names else []
        plan_sales = [0] * len(plan_labels)
        plan_revenue = [0] * len(plan_labels)

    return {
        "labels": plan_labels,
        "sales_count": plan_sales,
        "revenue": plan_revenue,
        "has_data": bool(plan_labels and any(s > 0 for s in plan_sales)),
    }


async def _calc_platform_and_hwid(session, remnawave) -> tuple[dict[str, Any], dict[str, Any]]:
    """Determine OS/client platforms and HWID device sharing risk."""
    platform_counts = {"Android": 0, "iOS": 0, "Windows": 0, "macOS/Linux": 0, "Other": 0}
    try:
        devices_raw = await remnawave.get_all_hwid_devices(size=500) or []
    except Exception:
        devices_raw = []
    if not devices_raw:
        for p_val, m_val, t_val in (await session.execute(select(KnownDevice.platform, KnownDevice.device_model, KnownDevice.telegram_id))).all():
            devices_raw.append({"platform": p_val, "os": p_val, "model": m_val, "userId": t_val})

    user_hwid_counts: dict[Any, int] = defaultdict(int)
    for dev in devices_raw:
        p_str = str(dev.get("platform") or dev.get("os") or dev.get("model") or "").lower()
        if any(k in p_str for k in ("android", "v2rayng", "hiddify", "sing-box", "nekobox", "clash")):
            platform_counts["Android"] += 1
        elif any(k in p_str for k in ("ios", "iphone", "ipad", "streisand", "v2box", "shadowrocket", "loon", "surge")):
            platform_counts["iOS"] += 1
        elif any(k in p_str for k in ("windows", "win32", "win64")):
            platform_counts["Windows"] += 1
        elif any(k in p_str for k in ("darwin", "mac", "macos", "linux", "ubuntu")):
            platform_counts["macOS/Linux"] += 1
        else:
            platform_counts["Other"] += 1

        uid = dev.get("userId") or dev.get("telegram_id")
        if uid:
            user_hwid_counts[uid] += 1

    single_device = sum(1 for cnt in user_hwid_counts.values() if cnt == 1)
    two_device = sum(1 for cnt in user_hwid_counts.values() if cnt == 2)
    three_device = sum(1 for cnt in user_hwid_counts.values() if cnt == 3)
    high_risk = sum(1 for cnt in user_hwid_counts.values() if cnt >= 4)

    order_user_map: dict[str, str] = {}
    try:
        order_rows = (await session.execute(
            select(Order.panel_user_id, Order.panel_username)
            .where(Order.panel_user_id.is_not(None), Order.panel_username.is_not(None))
        )).all()
        for p_id, p_name in order_rows:
            if p_id and p_name:
                order_user_map[str(p_id)] = p_name
    except Exception:
        pass

    dev_user_names: dict[Any, str] = {}
    for dev in devices_raw:
        uid = dev.get("userId") or dev.get("telegram_id") or dev.get("user_id")
        if uid and uid not in dev_user_names:
            u_obj = dev.get("user")
            p_name = None
            if isinstance(u_obj, dict):
                p_name = u_obj.get("username")
            if not p_name:
                p_name = dev.get("username") or dev.get("account_username")
            if p_name:
                dev_user_names[str(uid)] = p_name
                dev_user_names[uid] = p_name

    missing_panel_ids = [str(u) for u in user_hwid_counts if not (dev_user_names.get(str(u)) or dev_user_names.get(u) or order_user_map.get(str(u)))]
    if missing_panel_ids and remnawave:
        try:
            p_users = await remnawave.get_all_panel_users(size=1000) or []
            for pu in p_users:
                p_uid = str(pu.get("id", ""))
                p_uuid = str(pu.get("uuid", ""))
                p_uname = pu.get("username")
                if p_uname:
                    if p_uid:
                        dev_user_names[p_uid] = p_uname
                    if p_uuid:
                        dev_user_names[p_uuid] = p_uname
        except Exception:
            pass

    high_risk_users = []
    sorted_risk = sorted([(u, c) for u, c in user_hwid_counts.items() if c >= 3], key=lambda x: x[1], reverse=True)[:50]
    tg_candidates = []
    for u, _ in sorted_risk:
        try:
            tg_candidates.append(int(u))
        except (ValueError, TypeError):
            pass

    user_info_map = {}
    if tg_candidates:
        rows = (await session.execute(
            select(User.telegram_id, User.username, User.full_name).where(User.telegram_id.in_(tg_candidates))
        )).all()
        for t_id, uname, fname in rows:
            user_info_map[t_id] = {"username": uname, "full_name": fname}

    for u, c in sorted_risk:
        if not u or str(u).lower() in ("none", "null", ""):
            continue
        t_id = int(u) if str(u).isdigit() else None
        db_u = user_info_map.get(t_id) if t_id else None
        panel_name = dev_user_names.get(str(u)) or dev_user_names.get(u) or order_user_map.get(str(u))
        if not panel_name and db_u:
            panel_name = db_u.get("username") or db_u.get("full_name")

        display_name = panel_name or f"اکانت {u}"
        high_risk_users.append({
            "user_id": str(u),
            "telegram_id": t_id,
            "name": display_name,
            "username": panel_name or (db_u.get("username") if db_u else None),
            "device_count": c,
        })

    platform_dist = {
        "labels": ["اندروید (Android)", "آیفون (iOS)", "ویندوز (Windows)", "مک و لینوکس", "سایر"],
        "data": [platform_counts["Android"], platform_counts["iOS"], platform_counts["Windows"], platform_counts["macOS/Linux"], platform_counts["Other"]],
    }
    hwid_dist = {
        "labels": ["1 دستگاه", "2 دستگاه", "3 دستگاه", "ریسک بالا (4+)"],
        "data": [single_device, two_device, three_device, high_risk],
        "high_risk_count": len(high_risk_users),
        "total_monitored_users": len(user_hwid_counts),
        "high_risk_users": high_risk_users,
    }
    return platform_dist, hwid_dist


async def _calc_retention_and_payments(session, now_utc: datetime) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute overall retention/churn rate and payment methods split."""
    card_count, card_sum = (await session.execute(
        select(func.count(Topup.id), func.coalesce(func.sum(Topup.amount), 0))
        .where(Topup.status == "approved", or_(Topup.receipt_hash.is_(None), ~Topup.receipt_hash.startswith("stars:")))
    )).first() or (0, 0)
    card_auto_count, card_auto_sum = (await session.execute(
        select(func.count(CardAutoInvoice.id), func.coalesce(func.sum(CardAutoInvoice.base_amount), 0))
        .where(CardAutoInvoice.status == "paid")
    )).first() or (0, 0)
    stars_count, stars_sum = (await session.execute(
        select(func.count(Topup.id), func.coalesce(func.sum(Topup.amount), 0))
        .where(Topup.status == "approved", Topup.receipt_hash.startswith("stars:"))
    )).first() or (0, 0)

    crypto_rows = (await session.execute(
        select(
            CryptoInvoice.currency,
            func.count(CryptoInvoice.id),
            func.coalesce(func.sum(CryptoInvoice.amount_toman), 0),
        )
        .where(CryptoInvoice.status == "paid")
        .group_by(CryptoInvoice.currency)
    )).all()
    crypto_stats: dict[str, tuple[int, int]] = {}
    for curr_code, cnt, vol in crypto_rows:
        code = str(curr_code or "TON").upper()
        prev_cnt, prev_vol = crypto_stats.get(code, (0, 0))
        crypto_stats[code] = (prev_cnt + int(cnt or 0), prev_vol + int(vol or 0))

    user_orders = dict((await session.execute(
        select(Order.telegram_id, func.count(Order.id)).where(Order.status == "paid").group_by(Order.telegram_id)
    )).all())
    total_customers = len(user_orders)
    renewed_customers = sum(1 for cnt in user_orders.values() if cnt > 1)
    single_order_customers = total_customers - renewed_customers

    thirty_days_ago = now_utc - timedelta(days=30)
    churned_count = len((await session.execute(
        select(Order.telegram_id).where(Order.status == "paid", Order.created_at < thirty_days_ago).group_by(Order.telegram_id).having(func.count(Order.id) == 1)
    )).scalars().all())
    active_single = max(0, single_order_customers - churned_count)

    crypto_labels = {
        "TON": "تون‌کوین (TON)",
        "TRX": "ترون (TRX)",
        "POL": "پلیگان (POL)",
        "USDT": "تتر (USDT)",
    }
    p_labels = [
        "کارت به کارت (دستی)",
        "کارت به کارت (خودکار)",
        "تون‌کوین (TON)",
        "ترون (TRX)",
        "پلیگان (POL)",
    ]
    p_counts = [
        int(card_count or 0),
        int(card_auto_count or 0),
        crypto_stats.get("TON", (0, 0))[0],
        crypto_stats.get("TRX", (0, 0))[0],
        crypto_stats.get("POL", (0, 0))[0],
    ]
    p_volumes = [
        int(card_sum or 0),
        int(card_auto_sum or 0),
        crypto_stats.get("TON", (0, 0))[1],
        crypto_stats.get("TRX", (0, 0))[1],
        crypto_stats.get("POL", (0, 0))[1],
    ]
    for code, (cnt, vol) in sorted(crypto_stats.items()):
        if code not in ("TON", "TRX", "POL") and cnt > 0:
            p_labels.append(crypto_labels.get(code, f"رمزارز ({code})"))
            p_counts.append(cnt)
            p_volumes.append(vol)

    p_labels.append("تلگرام استارز (XTR)")
    p_counts.append(int(stars_count or 0))
    p_volumes.append(int(stars_sum or 0))

    payment_dist = {
        "labels": p_labels,
        "counts": p_counts,
        "volumes": p_volumes,
    }
    retention_stats = {
        "total_customers": total_customers,
        "renewed": renewed_customers,
        "active_single": active_single,
        "churned": churned_count,
        "retention_rate": round((renewed_customers / total_customers * 100), 1) if total_customers > 0 else 0,
        "churn_rate": round((churned_count / total_customers * 100), 1) if total_customers > 0 else 0,
        "labels": ["تمدید شده (مشتریان وفادار)", "دوره اول (فعال)", "ریزش (عدم تمدید)"],
        "data": [renewed_customers, active_single, churned_count],
    }
    return payment_dist, retention_stats


USERS_PERIODIC_BANDWIDTH_CACHE_KEY = "analytics:users_periodic_bandwidth_v6"


def get_periodic_bandwidth_cache_key(dt: datetime | None = None) -> str:
    """Return date-scoped cache key based on Tehran date to ensure automatic midnight rollover."""
    tehran_tz = ZoneInfo("Asia/Tehran")
    ref_dt = dt or datetime.now(timezone.utc)
    now_tehran = ref_dt.astimezone(tehran_tz) if ref_dt.tzinfo else ref_dt.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    return f"{USERS_PERIODIC_BANDWIDTH_CACHE_KEY}:{now_tehran.strftime('%Y%m%d')}"


async def get_periodic_users_bandwidth(
    remnawave: Any,
    cache: Any,
    panel_users: list[dict],
    now_utc: datetime,
    is_refresh: bool = False,
) -> dict[str, Any]:
    """Calculate daily, weekly, 30-day, and Jalali calendar monthly bandwidth for users."""
    tehran_tz = ZoneInfo("Asia/Tehran")
    now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    gregorian_specs: list[tuple[int, int, str]] = []
    gy, gm = now_tehran.year, now_tehran.month
    for _ in range(3):
        gregorian_specs.append((gy, gm, calendar.month_name[gm]))
        if gm > 1:
            gm -= 1
        else:
            gm = 12
            gy -= 1
    g_month_keys = [(gy, gm) for gy, gm, _ in gregorian_specs]
    today_tehran_str = now_tehran.strftime("%Y-%m-%d")
    cache_key = get_periodic_bandwidth_cache_key(now_utc)

    if not is_refresh and cache:
        cached = await cache.get(cache_key)
        if (
            cached
            and isinstance(cached, dict)
            and cached.get("tehran_date") == today_tehran_str
            and "weekly" in cached
            and "daily" in cached
            and "nightly" in cached
            and "gregorian_months" in cached
        ):
            return cached

    active_users = [
        u for u in sorted(panel_users or [], key=lambda x: get_used_bytes(x), reverse=True)
        if u.get("id") and get_used_bytes(u) > 0
    ][:100]

    JALALI_MONTH_NAMES = {
        1: "فروردین", 2: "اردیبهشت", 3: "خرداد",
        4: "تیر", 5: "مرداد", 6: "شهریور",
        7: "مهر", 8: "آبان", 9: "آذر",
        10: "دی", 11: "بهمن", 12: "اسفند",
    }
    tehran_tz = ZoneInfo("Asia/Tehran")
    now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    gregorian_specs: list[tuple[int, int, str]] = []
    gy, gm = now_tehran.year, now_tehran.month
    for _ in range(3):
        gregorian_specs.append((gy, gm, calendar.month_name[gm]))
        if gm > 1:
            gm -= 1
        else:
            gm = 12
            gy -= 1
    g_month_keys = [(gy, gm) for gy, gm, _ in gregorian_specs]
    current_j = jdatetime.date.fromgregorian(date=now_tehran.date()) if jdatetime else None
    curr_m_name = JALALI_MONTH_NAMES.get(current_j.month, current_j.strftime("%B")) if current_j else "جاری"
    if current_j:
        prev_j_m = current_j.month - 1 or 12
        prev_j_y = current_j.year if current_j.month > 1 else current_j.year - 1
        prev_j = jdatetime.date(prev_j_y, prev_j_m, 1)
        prev_m_name = JALALI_MONTH_NAMES.get(prev_j.month, prev_j.strftime("%B"))

        prev2_j_m = prev_j.month - 1 or 12
        prev2_j_y = prev_j.year if prev_j.month > 1 else prev_j.year - 1
        prev2_j = jdatetime.date(prev2_j_y, prev2_j_m, 1)
        prev2_m_name = JALALI_MONTH_NAMES.get(prev2_j.month, prev2_j.strftime("%B"))
    else:
        prev_m_name = "قبل"
        prev2_m_name = "قبل‌تر"
        prev_j = None
        prev2_j = None

    user_stats: list[dict[str, Any]] = []

    if hasattr(remnawave, "get_user_bandwidth_stats") and active_users:
        start_ds = (now_tehran - timedelta(days=89)).strftime("%Y-%m-%d")
        end_ds = now_tehran.strftime("%Y-%m-%d")
        sem = asyncio.Semaphore(12)

        async def _fetch(u: dict):
            uid = int(u["id"])
            async with sem:
                try:
                    res = await remnawave.get_user_bandwidth_stats(uid, start_ds, end_ds)
                    return u, res
                except Exception:
                    return u, None

        fetch_tasks = [_fetch(u) for u in active_users]
        results = await asyncio.gather(*fetch_tasks, return_exceptions=True)

        for item in results:
            if not isinstance(item, tuple) or len(item) != 2:
                continue
            u, raw_series = item
            daily_bytes = 0
            yesterday_bytes = 0
            week_bytes = 0
            month_30d_bytes = 0
            curr_j_bytes = 0
            curr_j_w1_bytes = 0
            curr_j_w2_bytes = 0
            curr_j_w3_bytes = 0
            curr_j_w4_bytes = 0
            prev_j_bytes = 0
            prev_j_w1_bytes = 0
            prev_j_w2_bytes = 0
            prev_j_w3_bytes = 0
            prev_j_w4_bytes = 0
            prev2_j_bytes = 0
            prev2_j_w1_bytes = 0
            prev2_j_w2_bytes = 0
            prev2_j_w3_bytes = 0
            prev2_j_w4_bytes = 0
            g_bytes = dict.fromkeys(g_month_keys, 0)
            g_weeks = {k: dict.fromkeys(range(1, 5), 0) for k in g_month_keys}

            if raw_series and isinstance(raw_series, list):
                for s in raw_series:
                    if not isinstance(s, dict):
                        continue
                    s_data = s.get("data") or []
                    num_days = len(s_data)
                    if num_days > 0:
                        for offset in range(num_days):
                            val_raw = s_data[-(offset + 1)]
                            try:
                                day_val = int(float(val_raw or 0))
                            except (ValueError, TypeError):
                                day_val = 0
                            if day_val <= 0:
                                continue

                            # 1. Daily: today's usage (offset 0), aligned with bot's daily report
                            if offset == 0:
                                daily_bytes += day_val
                            elif offset == 1:
                                yesterday_bytes += day_val
                            # 2. Last 7 days
                            if offset < 7:
                                week_bytes += day_val
                            # 3. Last 30 days
                            if offset < 30:
                                month_30d_bytes += day_val

                            day_dt = now_tehran.date() - timedelta(days=offset)
                            gk = (day_dt.year, day_dt.month)
                            if gk in g_bytes:
                                g_bytes[gk] += day_val
                                w_num = min(4, ((day_dt.day - 1) // 7) + 1)
                                g_weeks[gk][w_num] += day_val

                            # 4. Jalali calendar months
                            if current_j:
                                day_jd = jdatetime.date.fromgregorian(date=day_dt)
                                if day_jd.year == current_j.year and day_jd.month == current_j.month:
                                    curr_j_bytes += day_val
                                    if day_jd.day <= 7:
                                        curr_j_w1_bytes += day_val
                                    elif day_jd.day <= 14:
                                        curr_j_w2_bytes += day_val
                                    elif day_jd.day <= 21:
                                        curr_j_w3_bytes += day_val
                                    else:
                                        curr_j_w4_bytes += day_val
                                elif prev_j and day_jd.year == prev_j.year and day_jd.month == prev_j.month:
                                    prev_j_bytes += day_val
                                    if day_jd.day <= 7:
                                        prev_j_w1_bytes += day_val
                                    elif day_jd.day <= 14:
                                        prev_j_w2_bytes += day_val
                                    elif day_jd.day <= 21:
                                        prev_j_w3_bytes += day_val
                                    else:
                                        prev_j_w4_bytes += day_val
                                elif prev2_j and day_jd.year == prev2_j.year and day_jd.month == prev2_j.month:
                                    prev2_j_bytes += day_val
                                    if day_jd.day <= 7:
                                        prev2_j_w1_bytes += day_val
                                    elif day_jd.day <= 14:
                                        prev2_j_w2_bytes += day_val
                                    elif day_jd.day <= 21:
                                        prev2_j_w3_bytes += day_val
                                    else:
                                        prev2_j_w4_bytes += day_val
                    else:
                        tot = int(float(s.get("total") or 0))
                        month_30d_bytes += tot
                        curr_j_bytes += tot
                        if gregorian_specs:
                            curr_gk = (gregorian_specs[0][0], gregorian_specs[0][1])
                            g_bytes[curr_gk] += tot

            user_row: dict[str, Any] = {
                "id": u.get("id"),
                "username": u.get("username") or f"user_{u.get('id')}",
                "telegram_id": u.get("telegramId"),
                "daily_bytes": daily_bytes,
                "yesterday_bytes": yesterday_bytes,
                "week_bytes": week_bytes,
                "month_30d_bytes": month_30d_bytes,
                "curr_j_bytes": curr_j_bytes,
                "curr_j_w1_bytes": curr_j_w1_bytes,
                "curr_j_w2_bytes": curr_j_w2_bytes,
                "curr_j_w3_bytes": curr_j_w3_bytes,
                "curr_j_w4_bytes": curr_j_w4_bytes,
                "prev_j_bytes": prev_j_bytes,
                "prev_j_w1_bytes": prev_j_w1_bytes,
                "prev_j_w2_bytes": prev_j_w2_bytes,
                "prev_j_w3_bytes": prev_j_w3_bytes,
                "prev_j_w4_bytes": prev_j_w4_bytes,
                "prev2_j_bytes": prev2_j_bytes,
                "prev2_j_w1_bytes": prev2_j_w1_bytes,
                "prev2_j_w2_bytes": prev2_j_w2_bytes,
                "prev2_j_w3_bytes": prev2_j_w3_bytes,
                "prev2_j_w4_bytes": prev2_j_w4_bytes,
                "daily_gb": round(daily_bytes / (1024 ** 3), 2),
                "yesterday_gb": round(yesterday_bytes / (1024 ** 3), 2),
                "week_gb": round(week_bytes / (1024 ** 3), 2),
                "month_30d_gb": round(month_30d_bytes / (1024 ** 3), 2),
                "curr_j_gb": round(curr_j_bytes / (1024 ** 3), 2),
                "curr_j_w1_gb": round(curr_j_w1_bytes / (1024 ** 3), 2),
                "curr_j_w2_gb": round(curr_j_w2_bytes / (1024 ** 3), 2),
                "curr_j_w3_gb": round(curr_j_w3_bytes / (1024 ** 3), 2),
                "curr_j_w4_gb": round(curr_j_w4_bytes / (1024 ** 3), 2),
                "prev_j_gb": round(prev_j_bytes / (1024 ** 3), 2),
                "prev_j_w1_gb": round(prev_j_w1_bytes / (1024 ** 3), 2),
                "prev_j_w2_gb": round(prev_j_w2_bytes / (1024 ** 3), 2),
                "prev_j_w3_gb": round(prev_j_w3_bytes / (1024 ** 3), 2),
                "prev_j_w4_gb": round(prev_j_w4_bytes / (1024 ** 3), 2),
                "prev2_j_gb": round(prev2_j_bytes / (1024 ** 3), 2),
                "prev2_j_w1_gb": round(prev2_j_w1_bytes / (1024 ** 3), 2),
                "prev2_j_w2_gb": round(prev2_j_w2_bytes / (1024 ** 3), 2),
                "prev2_j_w3_gb": round(prev2_j_w3_bytes / (1024 ** 3), 2),
                "prev2_j_w4_gb": round(prev2_j_w4_bytes / (1024 ** 3), 2),
            }
            for idx, (gy, gm, _g_name) in enumerate(gregorian_specs):
                gk = (gy, gm)
                user_row[f"g_m{idx}_bytes"] = g_bytes[gk]
                user_row[f"g_m{idx}_gb"] = round(g_bytes[gk] / (1024 ** 3), 2)
                for w in range(1, 5):
                    user_row[f"g_m{idx}_w{w}_bytes"] = g_weeks[gk][w]
                    user_row[f"g_m{idx}_w{w}_gb"] = round(g_weeks[gk][w] / (1024 ** 3), 2)
            user_stats.append(user_row)

    def _make_leaderboard(users_list, bytes_key, gb_key, label, month_name=None):
        sorted_users = sorted(users_list, key=lambda x: x.get(bytes_key, 0), reverse=True)
        top_users = []
        for idx, u in enumerate(sorted_users[:20]):
            top_users.append({
                "rank": idx + 1,
                "id": u["id"],
                "username": u["username"],
                "telegram_id": u["telegram_id"],
                "used_gb": u.get(gb_key, 0.0),
                "is_champion": idx == 0 and u.get(gb_key, 0.0) > 0,
            })
        top10 = top_users[:10]
        return {
            "top_users": top_users,
            "labels": [u["username"] for u in top10],
            "data": [u["used_gb"] for u in top10],
            "all_users": sorted_users,
            "champion": top_users[0] if top_users else None,
            "label": label,
            "month_name": month_name,
            "gb_key": gb_key,
        }

    if current_j:
        yesterday_j = jdatetime.date.fromgregorian(date=(now_tehran - timedelta(days=1)).date())
        today_label = f"روزانه ({current_j.strftime('%Y/%m/%d')} - 00:00 تا 23:59)"
        nightly_label = f"شبانه ({yesterday_j.strftime('%Y/%m/%d')} - 00:00 تا 23:59)"
    else:
        today_label = "روزانه (امروز - 00:00 تا 23:59)"
        nightly_label = "شبانه (روز قبل - 00:00 تا 23:59)"

    daily_lb = _make_leaderboard(user_stats, "daily_bytes", "daily_gb", today_label)
    nightly_lb = _make_leaderboard(user_stats, "yesterday_bytes", "yesterday_gb", nightly_label)
    week_lb = _make_leaderboard(user_stats, "week_bytes", "week_gb", "7 روز اخیر")
    month_30d_lb = _make_leaderboard(user_stats, "month_30d_bytes", "month_30d_gb", "30 روز اخیر")
    curr_m_lb = _make_leaderboard(user_stats, "curr_j_bytes", "curr_j_gb", f"ماه {curr_m_name}", curr_m_name)
    curr_m_lb["weeks"] = {
        "week1": _make_leaderboard(user_stats, "curr_j_w1_bytes", "curr_j_w1_gb", "هفته 1"),
        "week2": _make_leaderboard(user_stats, "curr_j_w2_bytes", "curr_j_w2_gb", "هفته 2"),
        "week3": _make_leaderboard(user_stats, "curr_j_w3_bytes", "curr_j_w3_gb", "هفته 3"),
        "week4": _make_leaderboard(user_stats, "curr_j_w4_bytes", "curr_j_w4_gb", "هفته 4"),
    }
    prev_m_lb = _make_leaderboard(user_stats, "prev_j_bytes", "prev_j_gb", f"ماه {prev_m_name}", prev_m_name)
    prev_m_lb["weeks"] = {
        "week1": _make_leaderboard(user_stats, "prev_j_w1_bytes", "prev_j_w1_gb", "هفته 1"),
        "week2": _make_leaderboard(user_stats, "prev_j_w2_bytes", "prev_j_w2_gb", "هفته 2"),
        "week3": _make_leaderboard(user_stats, "prev_j_w3_bytes", "prev_j_w3_gb", "هفته 3"),
        "week4": _make_leaderboard(user_stats, "prev_j_w4_bytes", "prev_j_w4_gb", "هفته 4"),
    }
    prev2_m_lb = _make_leaderboard(user_stats, "prev2_j_bytes", "prev2_j_gb", f"ماه {prev2_m_name}", prev2_m_name)
    prev2_m_lb["weeks"] = {
        "week1": _make_leaderboard(user_stats, "prev2_j_w1_bytes", "prev2_j_w1_gb", "هفته 1"),
        "week2": _make_leaderboard(user_stats, "prev2_j_w2_bytes", "prev2_j_w2_gb", "هفته 2"),
        "week3": _make_leaderboard(user_stats, "prev2_j_w3_bytes", "prev2_j_w3_gb", "هفته 3"),
        "week4": _make_leaderboard(user_stats, "prev2_j_w4_bytes", "prev2_j_w4_gb", "هفته 4"),
    }

    gregorian_months: dict[str, Any] = {}
    gregorian_available_months: list[str] = []
    for idx, (_gy, _gm, g_name) in enumerate(gregorian_specs):
        g_lb = _make_leaderboard(user_stats, f"g_m{idx}_bytes", f"g_m{idx}_gb", g_name, g_name)
        g_lb["weeks"] = {
            f"week{w}": _make_leaderboard(
                user_stats, f"g_m{idx}_w{w}_bytes", f"g_m{idx}_w{w}_gb", f"Week {w}"
            )
            for w in range(1, 5)
        }
        gregorian_months[g_name] = g_lb
        gregorian_available_months.append(g_name)

    result = {
        "tehran_date": today_tehran_str,
        "daily": daily_lb,
        "nightly": nightly_lb,
        "weekly": week_lb,
        "monthly_30d": month_30d_lb,
        "calendar_months": {
            curr_m_name: curr_m_lb,
            prev_m_name: prev_m_lb,
            prev2_m_name: prev2_m_lb,
        },
        "available_months": [curr_m_name, prev_m_name, prev2_m_name],
        "gregorian_months": gregorian_months,
        "gregorian_available_months": gregorian_available_months,
        "monthly": curr_m_lb,
    }

    if cache:
        seconds_until_midnight = int(
            (
                datetime.combine(now_tehran.date() + timedelta(days=1), datetime.min.time(), tzinfo=tehran_tz)
                - now_tehran
            ).total_seconds()
        )
        ttl = min(300, max(15, seconds_until_midnight))
        await cache.set(cache_key, result, ttl_seconds=ttl)
    return result


async def calc_strategic_charts(
    session,
    remnawave,
    now_utc: datetime,
    nodes_overview: list[dict],
    days_list: list[datetime],
    today_cluster_gb: float,
    total_traffic_gb: float,
    panel_users: list[dict] | None = None,
    traffic_series: list[float] | None = None,
    cache: Any = None,
    is_refresh: bool = False,
) -> dict[str, Any]:
    """Calculate platform distribution, 24h peak usage curve, and retention analytics."""
    location_share = _calc_location_share(nodes_overview)
    hourly_distribution = await _calc_hourly_distribution(session, now_utc)
    retention_trend = await _calc_retention_trend(session, now_utc, days_list)
    plan_distribution = await _calc_plan_distribution(session)
    platform_distribution, hwid_distribution = await _calc_platform_and_hwid(session, remnawave)
    payment_distribution, retention_stats = await _calc_retention_and_payments(session, now_utc)

    periodic_bw = await get_periodic_users_bandwidth(remnawave, cache, panel_users or [], now_utc, is_refresh=is_refresh)

    top_consumers = {
        "daily": periodic_bw["daily"],
        "nightly": periodic_bw["nightly"],
        "weekly": periodic_bw["weekly"],
        "monthly_30d": periodic_bw["monthly_30d"],
        "monthly": periodic_bw["monthly"],
        "calendar_months": periodic_bw.get("calendar_months", {}),
        "available_months": periodic_bw.get("available_months", []),
    }

    return {
        "location_share": location_share,
        "hourly_distribution": hourly_distribution,
        "retention_trend": retention_trend,
        "plan_distribution": plan_distribution,
        "platform_distribution": platform_distribution,
        "payment_distribution": payment_distribution,
        "retention_stats": retention_stats,
        "hwid_distribution": hwid_distribution,
        "top_consumers": top_consumers,
    }


# Aliases for backward compatibility
_get_day_label = get_day_label
_calc_sales_and_traffic_charts = calc_sales_and_traffic_charts
_calc_strategic_charts = calc_strategic_charts
