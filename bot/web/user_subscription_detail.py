"""Detailed bandwidth statistics and subscription construction for user dashboard."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime
from sqlalchemy import select

from bot.db.models import Order
from bot.db.repositories.traffic_snapshot_repo import (
    TrafficSnapshotRepository,
    UserHourlyTrafficSnapshotRepository,
)
from bot.services.formatting import (
    country_flag,
    country_name,
    dominant_country_from_counts,
    human_bytes,
    parse_iso,
    start_of_today,
)

logger = logging.getLogger(__name__)


_JALALI_MONTHS_FA = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]
_JALALI_MONTHS_EN = [
    "Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar",
    "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand",
]
_WEEKDAYS_FULL_EN = ["Saturday", "Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
_WEEKDAYS_SHORT_FA = ["ش", "ی", "د", "س", "چ", "پ", "ج"]
_WEEKDAYS_SHORT_EN = ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu", "Fri"]


_dominant_country_from_counts = dominant_country_from_counts


def _build_monthly_history(
    series: list[dict[str, Any]] | None, now_dt: datetime, *, lang: str = "fa"
) -> list[dict[str, Any]]:
    """Build multi-month traffic history and server breakdown (Gregorian in EN, Jalali in FA)."""
    import calendar

    is_en = lang == "en"
    target_months: list[tuple[int, int]] = []
    if is_en:
        cur_y, cur_m = now_dt.year, now_dt.month
        for _ in range(3):
            target_months.append((cur_y, cur_m))
            if cur_m > 1:
                cur_m -= 1
            else:
                cur_m = 12
                cur_y -= 1
    else:
        now_j = jdatetime.datetime.fromgregorian(datetime=now_dt)
        cur_y, cur_m = now_j.year, now_j.month
        for _ in range(3):
            target_months.append((cur_y, cur_m))
            if cur_m > 1:
                cur_m -= 1
            else:
                cur_m = 12
                cur_y -= 1

    monthly_history: list[dict[str, Any]] = []

    for ty, tm in target_months:
        weeks_bytes = [0, 0, 0, 0]
        weeks_cc_bytes: list[dict[str, int]] = [{} for _ in range(4)]
        node_totals: dict[str, dict[str, Any]] = {}
        m_name = calendar.month_name[tm] if is_en else _JALALI_MONTHS_FA[tm - 1]
        full_name = f"{m_name} {ty}"

        if series and isinstance(series, list) and isinstance(series[0], dict):
            for r in series:
                data = r.get("data") or []
                n_name = r.get("name") or r.get("nodeName") or "Server"
                c_code = (r.get("countryCode") or "EU").upper()
                c_loc = country_name(c_code, lang=lang) or n_name

                if n_name not in node_totals:
                    node_totals[n_name] = {
                        "name": n_name,
                        "country_code": c_code,
                        "country_name": c_loc,
                        "flag": country_flag(c_code),
                        "total_bytes": 0,
                    }

                for offset in range(len(data)):
                    d = now_dt.date() - timedelta(days=offset)
                    if is_en:
                        matches_month = d.year == ty and d.month == tm
                        day_of_m = d.day
                    else:
                        d_j = jdatetime.date.fromgregorian(date=d)
                        matches_month = d_j.year == ty and d_j.month == tm
                        day_of_m = d_j.day
                    if matches_month:
                        val = int(data[-(offset + 1)] or 0)
                        if val > 0:
                            w_idx = min(3, (day_of_m - 1) // 7)
                            weeks_bytes[w_idx] += val
                            weeks_cc_bytes[w_idx][c_code] = weeks_cc_bytes[w_idx].get(c_code, 0) + val
                            node_totals[n_name]["total_bytes"] += val

        total_bytes = sum(weeks_bytes)
        nodes_breakdown = []
        for n_info in node_totals.values():
            if n_info["total_bytes"] > 0:
                nodes_breakdown.append({
                    "name": n_info["name"],
                    "country_code": n_info["country_code"],
                    "country_name": n_info["country_name"],
                    "flag": n_info["flag"],
                    "total_bytes": n_info["total_bytes"],
                    "total_formatted": human_bytes(n_info["total_bytes"]),
                    "total_gb": round(n_info["total_bytes"] / (1024**3), 2),
                    "percent": round((n_info["total_bytes"] / total_bytes) * 100) if total_bytes > 0 else 0,
                })
        nodes_breakdown.sort(key=lambda x: x["total_bytes"], reverse=True)

        monthly_history.append({
            "year": ty,
            "month": tm,
            "month_name": m_name,
            "full_name": full_name,
            "total_bytes": total_bytes,
            "total_used_gb": round(total_bytes / (1024**3), 2),
            "month_weeks_totals_gb": [round(b / (1024**3), 2) for b in weeks_bytes],
            "month_weeks_countries": [
                _dominant_country_from_counts(weeks_cc_bytes[i]) if weeks_bytes[i] > 0 else None
                for i in range(4)
            ],
            "nodes_breakdown": nodes_breakdown,
        })

    return monthly_history


async def calc_bandwidth_stats(
    remnawave: Any,
    primary: dict[str, Any],
    panel_user_id: Any,
    now_dt: datetime,
    tz_name: str,
    *,
    lang: str = "fa",
) -> dict[str, Any]:
    """Calculate bandwidth usage across nodes and timeframes."""
    since = parse_iso(primary.get("lastTrafficResetAt")) or parse_iso(primary.get("createdAt"))
    stats_start_dt = now_dt - timedelta(days=90)
    if since is not None and since > stats_start_dt:
        stats_start_dt = since
    week_start_dt = now_dt - timedelta(days=6)
    month_start_dt = now_dt - timedelta(days=28)
    if stats_start_dt > month_start_dt:
        stats_start_dt = month_start_dt

    today_str = now_dt.strftime("%Y-%m-%d")
    start_str = stats_start_dt.strftime("%Y-%m-%d")
    uid_arg = int(panel_user_id) if str(panel_user_id).isdigit() else panel_user_id

    series = []
    try:
        series = (
            await asyncio.wait_for(
                remnawave.get_user_bandwidth_stats(uid_arg, start_str, today_str),
                timeout=5.0,
            )
        ) or []
    except (TimeoutError, Exception) as exc:
        logger.warning("Failed or timed out fetching bandwidth stats for %s: %s", panel_user_id, exc)

    today_bytes = 0
    today_breakdown = []
    yesterday_bytes = 0
    yesterday_breakdown = []
    all_nodes_breakdown = []
    week_daily_totals = [0] * 7
    week_daily_cc_bytes: list[dict[str, int]] = [{} for _ in range(7)]
    week_day_countries: list[str | None] = [None] * 7
    week_nodes_dict: dict[str, Any] = {}
    week_total_bytes = 0

    if series and isinstance(series, list) and isinstance(series[0], dict):
        for r in series:
            tot = int(r.get("total") or 0)
            if tot > 0:
                c_code = (r.get("countryCode") or "EU").upper()
                all_nodes_breakdown.append({
                    "name": r.get("name") or r.get("nodeName") or "Server",
                    "country_code": c_code,
                    "flag": country_flag(c_code),
                    "total_formatted": human_bytes(tot),
                    "total_bytes": tot,
                    "total_gb": round(tot / (1024**3), 2),
                })
        all_nodes_breakdown.sort(key=lambda x: x["total_bytes"], reverse=True)

        today_temp = []
        for r in series:
            data = r.get("data") or []
            val = int(data[-1]) if data else 0
            if val > 0:
                today_bytes += val
                if round(val / (1024**2), 2) > 0:
                    c_code = (r.get("countryCode") or "EU").upper()
                    today_temp.append({
                        "name": r.get("name") or r.get("nodeName") or "Server",
                        "country_code": c_code,
                        "flag": country_flag(c_code),
                        "total_bytes": val,
                        "total_formatted": human_bytes(val),
                        "total_gb": round(val / (1024**3), 2),
                    })
        today_temp.sort(key=lambda x: x["total_bytes"], reverse=True)
        for item in today_temp:
            item["percent"] = round((item["total_bytes"] / today_bytes) * 100) if today_bytes > 0 else 0
            today_breakdown.append(item)

        yesterday_temp = []
        for r in series:
            data = r.get("data") or []
            val = int(data[-2]) if len(data) >= 2 else 0
            if val > 0:
                yesterday_bytes += val
                if round(val / (1024**2), 2) > 0:
                    c_code = (r.get("countryCode") or "EU").upper()
                    yesterday_temp.append({
                        "name": r.get("name") or r.get("nodeName") or "Server",
                        "country_code": c_code,
                        "flag": country_flag(c_code),
                        "total_bytes": val,
                        "total_formatted": human_bytes(val),
                        "total_gb": round(val / (1024**3), 2),
                    })
        yesterday_temp.sort(key=lambda x: x["total_bytes"], reverse=True)
        for item in yesterday_temp:
            item["percent"] = round((item["total_bytes"] / yesterday_bytes) * 100) if yesterday_bytes > 0 else 0
            yesterday_breakdown.append(item)

        for r in series:
            data = r.get("data") or []
            last_7 = data[-7:] if len(data) >= 7 else ([0] * (7 - len(data)) + data)
            node_week = sum(int(v or 0) for v in last_7)
            week_total_bytes += node_week
            n_name = r.get("name") or r.get("nodeName") or "Server"
            c_code = (r.get("countryCode") or "EU").upper()
            if node_week > 0:
                c_loc = country_name(c_code, lang=lang) or n_name
                week_nodes_dict[n_name] = {
                    "name": n_name,
                    "country_code": c_code,
                    "country_name": c_loc,
                    "flag": country_flag(c_code),
                    "total_formatted": human_bytes(node_week),
                    "total_bytes": node_week,
                }
            for i, val in enumerate(last_7):
                val_int = int(val or 0)
                week_daily_totals[i] += val_int
                if val_int > 0:
                    week_daily_cc_bytes[i][c_code] = week_daily_cc_bytes[i].get(c_code, 0) + val_int

        week_day_countries = [
            _dominant_country_from_counts(week_daily_cc_bytes[i]) if week_daily_totals[i] > 0 else None
            for i in range(7)
        ]
        monthly_history = _build_monthly_history(series, now_dt, lang=lang)
        month_weeks_totals_gb = monthly_history[0]["month_weeks_totals_gb"] if monthly_history else [0.0, 0.0, 0.0, 0.0]
        month_weeks_countries = monthly_history[0].get("month_weeks_countries", [None] * 4) if monthly_history else [None] * 4
    else:
        try:
            start_today_dt = start_of_today(tz_name)
            today_tuple = await asyncio.wait_for(
                remnawave.get_user_today_usage(uid_arg, start_today_dt.isoformat(), now_dt.isoformat()),
                timeout=4.0,
            )
            if today_tuple and isinstance(today_tuple, tuple):
                today_bytes = today_tuple[0]
                for n in today_tuple[1]:
                    b_val = int(n.get("total") or 0)
                    if b_val > 0:
                        c_code = (n.get("countryCode") or "EU").upper()
                        n_name = n.get("name") or "Server"
                        c_loc = country_name(c_code, lang=lang) or n_name
                        today_breakdown.append({
                            "name": n_name,
                            "country_code": c_code,
                            "country_name": c_loc,
                            "flag": country_flag(c_code),
                            "total_formatted": human_bytes(b_val),
                            "total_gb": round(b_val / (1024**3), 2),
                            "percent": round((b_val / today_bytes) * 100) if today_bytes > 0 else 0,
                        })
        except (TimeoutError, Exception) as exc:
            logger.warning("Fallback today usage failed or timed out for %s: %s", panel_user_id, exc)

        now_j = jdatetime.datetime.fromgregorian(datetime=now_dt)
        w_idx = min(3, (now_j.day - 1) // 7)
        weeks_gb = [0.0, 0.0, 0.0, 0.0]
        today_gb = round(today_bytes / (1024**3), 2)
        if today_bytes > 0:
            weeks_gb[w_idx] = today_gb

        monthly_history = _build_monthly_history([], now_dt, lang=lang)
        month_weeks_countries = [None, None, None, None]
        if today_bytes > 0 and monthly_history:
            fallback_cc = today_breakdown[0]["country_code"] if today_breakdown else None
            if fallback_cc:
                week_day_countries[6] = fallback_cc
                month_weeks_countries[w_idx] = fallback_cc
            monthly_history[0]["total_bytes"] = today_bytes
            monthly_history[0]["total_used_gb"] = today_gb
            monthly_history[0]["month_weeks_totals_gb"] = weeks_gb
            monthly_history[0]["month_weeks_countries"] = list(month_weeks_countries)
            monthly_history[0]["nodes_breakdown"] = today_breakdown
        month_weeks_totals_gb = weeks_gb

    week_breakdown = sorted(week_nodes_dict.values(), key=lambda x: x["total_bytes"], reverse=True)
    busiest_day_name = "—"
    busiest_day_amount = "0 GB"
    if any(week_daily_totals):
        max_val = max(week_daily_totals)
        max_idx = week_daily_totals.index(max_val)
        busiest_dt = week_start_dt + timedelta(days=max_idx)
        b_jd = jdatetime.datetime.fromgregorian(datetime=busiest_dt)
        busiest_day_name = (
            _WEEKDAYS_FULL_EN[b_jd.weekday()]
            if lang == "en"
            else jdatetime.date.j_weekdays_fa[b_jd.weekday()]
        )
        busiest_day_amount = human_bytes(max_val)

    short_days = _WEEKDAYS_SHORT_EN if lang == "en" else _WEEKDAYS_SHORT_FA
    week_day_labels = []
    for i in range(7):
        d_dt = week_start_dt + timedelta(days=i)
        d_jd = jdatetime.datetime.fromgregorian(datetime=d_dt)
        week_day_labels.append(short_days[d_jd.weekday()])

    return {
        "today_bytes": today_bytes,
        "today_used_gb": round(today_bytes / (1024**3), 2),
        "today_breakdown": today_breakdown,
        "yesterday_used_gb": round(yesterday_bytes / (1024**3), 2),
        "yesterday_breakdown": yesterday_breakdown,
        "all_nodes_breakdown": all_nodes_breakdown,
        "week_used_gb": round(week_total_bytes / (1024**3), 2),
        "week_breakdown": week_breakdown,
        "week_daily_totals": week_daily_totals,
        "week_day_countries": week_day_countries,
        "busiest_day_name": busiest_day_name,
        "busiest_day_amount": busiest_day_amount,
        "week_day_labels": week_day_labels,
        "month_weeks_totals_gb": month_weeks_totals_gb,
        "month_weeks_countries": month_weeks_countries,
        "monthly_history": monthly_history,
        "uid_arg": uid_arg,
    }


def calc_usage_curves(
    primary: dict[str, Any],
    devices: list[dict[str, Any]],
    traffic: dict[str, Any],
    used_bytes: int,
    today_used_gb: float,
    week_used_gb: float,
    panel_user_id: Any,
    source_breakdown: list[dict[str, Any]],
    snapshots_24h: list[Any] | None = None,
    now_dt: datetime | None = None,
    tz_name: str = "Asia/Tehran",
    yesterday_used_gb: float = 0.0,
    lang: str = "fa",
    today_breakdown: list[dict[str, Any]] | None = None,
    yesterday_breakdown: list[dict[str, Any]] | None = None,
    user_snapshots_24h: list[Any] | None = None,
    use_user_hourly_countries: bool = True,
) -> dict[str, Any]:
    if now_dt is None:
        try:
            now_dt = datetime.now(ZoneInfo(tz_name))
        except Exception:
            now_dt = datetime.now(timezone.utc)
    """Compute download/upload split, country donut chart, 24h curve, and platform distribution."""
    raw_up = int(traffic.get("uploadTrafficBytes") or primary.get("uploadTrafficBytes") or primary.get("up") or 0)
    raw_down = int(traffic.get("downloadTrafficBytes") or primary.get("downloadTrafficBytes") or primary.get("down") or 0)
    has_split = (raw_up > 0 or raw_down > 0)
    if not has_split:
        raw_down = used_bytes
        raw_up = 0

    tot_updown = (raw_down + raw_up) or 1
    traffic_split = {
        "download_gb": round(raw_down / (1024**3), 2),
        "upload_gb": round(raw_up / (1024**3), 2),
        "download_percent": round((raw_down / tot_updown) * 100) if (raw_down + raw_up) > 0 else 0,
        "upload_percent": round((raw_up / tot_updown) * 100) if (raw_down + raw_up) > 0 else 0,
        "is_estimated": False,
        "has_split": has_split,
    }

    country_totals: dict[str, int] = {}
    for n in source_breakdown:
        flag = n.get("flag") or "🌐"
        c_name = n.get("country_name") or country_name(n.get("country_code") or n.get("name"), lang=lang) or n.get("name") or "Server"
        b_val = int(n.get("total_bytes") or 0)
        if b_val > 0:
            label = f"{flag} {c_name}"
            country_totals[label] = country_totals.get(label, 0) + b_val

    sorted_countries = sorted(country_totals.items(), key=lambda x: x[1], reverse=True)
    country_labels = [c[0] for c in sorted_countries[:5]]
    country_gb_vals = [round(c[1] / (1024**3), 2) for c in sorted_countries[:5]]
    if len(sorted_countries) > 5:
        other_b = sum(c[1] for c in sorted_countries[5:])
        country_labels.append("🌐 Other" if lang == "en" else "🌐 سایر")
        country_gb_vals.append(round(other_b / (1024**3), 2))

    base_curve_gb = float(today_used_gb or 0.0)
    has_traffic = base_curve_gb > 0

    # 12 2-hour slots (for interval bar chart) + 24 exact 1-hour slots (for smooth curve & exact peak)
    hourly_curve_labels = [f"{h*2:02d}-{h*2+2:02d}" for h in range(12)]
    hourly_labels_24 = [f"{h:02d}:00" for h in range(24)]

    tz = ZoneInfo(tz_name) if tz_name else timezone.utc
    now_local = now_dt.astimezone(tz) if now_dt.tzinfo else now_dt
    curr_h = min(23, max(0, now_local.hour))
    today_date = now_local.date()
    yesterday_date = today_date - timedelta(days=1)

    def _breakdown_cc_bytes(rows: list[dict[str, Any]] | None) -> dict[str, float]:
        cc_map: dict[str, float] = {}
        for item in rows or []:
            raw_cc = str(item.get("country_code") or "").strip().upper()
            if len(raw_cc) == 2 and raw_cc.isalpha():
                b_val = float(item.get("total_bytes") or 0)
                if b_val <= 0 and item.get("total_gb"):
                    b_val = float(item.get("total_gb") or 0) * (1024**3)
                if b_val > 0:
                    cc_map[raw_cc] = cc_map.get(raw_cc, 0.0) + b_val
        return cc_map

    def _accumulate_snapshot_buckets(
        snaps: list[Any] | None,
    ) -> tuple[
        list[int], list[int], list[int], list[int],
        list[dict[str, int]], list[dict[str, int]], list[dict[str, int]], list[dict[str, int]],
    ]:
        t_slot_b = [0] * 12
        y_slot_b = [0] * 12
        t_hour_b = [0] * 24
        y_hour_b = [0] * 24
        t_slot_cc: list[dict[str, int]] = [{} for _ in range(12)]
        y_slot_cc: list[dict[str, int]] = [{} for _ in range(12)]
        t_hour_cc: list[dict[str, int]] = [{} for _ in range(24)]
        y_hour_cc: list[dict[str, int]] = [{} for _ in range(24)]
        for s in snaps or []:
            s_ts = getattr(s, "timestamp", None)
            s_delta = getattr(s, "delta_bytes", 0) or 0
            s_cc = str(getattr(s, "top_country_code", None) or "").strip().upper()
            valid_cc = len(s_cc) == 2 and s_cc.isalpha()
            if not s_ts:
                continue
            local_s_ts = s_ts.replace(tzinfo=timezone.utc).astimezone(tz) if s_ts.tzinfo is None else s_ts.astimezone(tz)
            h2 = (local_s_ts.hour // 2) % 12
            h24 = local_s_ts.hour % 24
            if local_s_ts.date() == today_date:
                t_slot_b[h2] += s_delta
                t_hour_b[h24] += s_delta
                if valid_cc:
                    w = max(1, int(s_delta))
                    t_slot_cc[h2][s_cc] = t_slot_cc[h2].get(s_cc, 0) + w
                    t_hour_cc[h24][s_cc] = t_hour_cc[h24].get(s_cc, 0) + w
            elif local_s_ts.date() == yesterday_date:
                y_slot_b[h2] += s_delta
                y_hour_b[h24] += s_delta
                if valid_cc:
                    w = max(1, int(s_delta))
                    y_slot_cc[h2][s_cc] = y_slot_cc[h2].get(s_cc, 0) + w
                    y_hour_cc[h24][s_cc] = y_hour_cc[h24].get(s_cc, 0) + w
        return t_slot_b, y_slot_b, t_hour_b, y_hour_b, t_slot_cc, y_slot_cc, t_hour_cc, y_hour_cc

    source_cc_bytes = _breakdown_cc_bytes(source_breakdown)
    today_cc_budget = _breakdown_cc_bytes(today_breakdown)
    yesterday_cc_budget = _breakdown_cc_bytes(yesterday_breakdown)
    user_default_cc: str | None = (
        max(source_cc_bytes, key=lambda c: source_cc_bytes[c]) if source_cc_bytes else None
    )

    u_t_slot_b, u_y_slot_b, u_t_hour_b, u_y_hour_b, u_t_slot_cc, u_y_slot_cc, u_t_hour_cc, u_y_hour_cc = (
        _accumulate_snapshot_buckets(user_snapshots_24h)
    )
    c_t_slot_b, c_y_slot_b, c_t_hour_b, c_y_hour_b, c_t_slot_cc, c_y_slot_cc, c_t_hour_cc, c_y_hour_cc = (
        _accumulate_snapshot_buckets(snapshots_24h)
    )

    created_raw = parse_iso(primary.get("createdAt")) if isinstance(primary, dict) else None
    created_local = created_raw.astimezone(tz) if created_raw else None
    is_created_today = bool(created_local and created_local.date() == today_date)

    # Prefer per-user hourly byte distribution when recorded; avoid borrowing
    # cluster-wide history for brand-new accounts created today.
    has_user_today_snap = sum(u_t_slot_b) > 0
    if has_user_today_snap:
        today_slot_bytes = u_t_slot_b
        today_hour_bytes = u_t_hour_b
    elif is_created_today:
        today_slot_bytes = [0] * 12
        today_hour_bytes = [0] * 24
    else:
        today_slot_bytes = c_t_slot_b
        today_hour_bytes = c_t_hour_b
    yesterday_slot_bytes = u_y_slot_b if sum(u_y_slot_b) > 0 else c_y_slot_b
    yesterday_hour_bytes = u_y_hour_b if sum(u_y_hour_b) > 0 else c_y_hour_b
    today_slot_cc = c_t_slot_cc
    today_hour_cc = c_t_hour_cc
    yesterday_slot_cc = c_y_slot_cc
    yesterday_hour_cc = c_y_hour_cc

    # 1. Today Hourly Usage
    total_today_snap = sum(today_slot_bytes)
    has_real_data = total_today_snap > 0
    if base_curve_gb <= 0.0:
        today_hourly_vals = [0.0] * 12
        today_hourly_24 = [0.0] * 24
        peak_hour_str = None
    elif total_today_snap > 0:
        today_hourly_vals = [
            round(base_curve_gb * (b / total_today_snap), 2) for b in today_slot_bytes
        ]
        today_hourly_24 = [
            round(base_curve_gb * (b / total_today_snap), 2) if i <= curr_h else 0.0
            for i, b in enumerate(today_hour_bytes)
        ]
        peak_h24 = max(range(curr_h + 1), key=lambda i: today_hourly_24[i])
        peak_hour_str = f"{peak_h24:02d}:00"
    else:
        # Before the first hourly delta snapshot arrives, attribute today's usage to
        # the current active bucket instead of drawing a flat constant bar from 00:00.
        cur_slot = min(11, max(0, curr_h // 2))
        today_hourly_vals = [0.0] * 12
        today_hourly_vals[cur_slot] = round(base_curve_gb, 2)

        today_hourly_24 = [0.0] * 24
        today_hourly_24[curr_h] = round(base_curve_gb, 2)
        peak_hour_str = f"{curr_h:02d}:00"

    # 2. Yesterday Hourly Usage
    total_yesterday_snap = sum(yesterday_slot_bytes)
    y_base_gb = float(yesterday_used_gb or 0.0)
    if y_base_gb <= 0.0:
        yesterday_hourly_vals = [0.0] * 12
        yesterday_hourly_24 = [0.0] * 24
        y_peak_hour_str = None
    elif total_yesterday_snap > 0:
        yesterday_hourly_vals = [
            round(y_base_gb * (b / total_yesterday_snap), 2) for b in yesterday_slot_bytes
        ]
        yesterday_hourly_24 = [
            round(y_base_gb * (b / total_yesterday_snap), 2) for b in yesterday_hour_bytes
        ]
        y_peak_h24 = max(range(24), key=lambda i: yesterday_hourly_24[i])
        y_peak_hour_str = f"{y_peak_h24:02d}:00"
    else:
        diurnal_weights_12 = [
            0.03, 0.02, 0.03, 0.07, 0.11, 0.10,
            0.10, 0.10, 0.13, 0.17, 0.09, 0.05,
        ]
        w_sum = sum(diurnal_weights_12)
        norm_weights = [w / w_sum for w in diurnal_weights_12]
        yesterday_hourly_vals = [round(y_base_gb * w, 2) for w in norm_weights]
        yesterday_hourly_24 = [round(yesterday_hourly_vals[h // 2] / 2.0, 2) for h in range(24)]
        y_peak_h24 = max(range(24), key=lambda i: yesterday_hourly_24[i])
        y_peak_hour_str = f"{y_peak_h24:02d}:00"

    platform_counts: dict[str, int] = {}
    for d in devices:
        p_raw = (d.get("platform") or d.get("deviceModel") or "other").lower()
        if "android" in p_raw:
            p_key = "🤖 Android"
        elif "ios" in p_raw or "iphone" in p_raw or "apple" in p_raw:
            p_key = "🍏 iOS"
        elif "windows" in p_raw:
            p_key = "💻 Windows"
        elif "mac" in p_raw:
            p_key = "🍏 macOS"
        elif "linux" in p_raw:
            p_key = "🐧 Linux"
        else:
            p_key = "📱 Other" if lang == "en" else "📱 سایر"
        platform_counts[p_key] = platform_counts.get(p_key, 0) + 1

    def _resolve_bucket_countries(
        vals: list[float],
        cc_buckets: list[dict[str, int]],
        cc_budget: dict[str, float],
        user_cc_buckets: list[dict[str, int]] | None = None,
    ) -> list[str | None]:
        period_default_cc = _dominant_country_from_counts(cc_budget) or user_default_cc
        budget_total = sum(cc_budget.values()) if cc_budget else 0.0
        resolved: list[str | None] = []
        for idx, val in enumerate(vals):
            val_gb = float(val or 0)
            if val_gb <= 0:
                resolved.append(None)
                continue
            if use_user_hourly_countries and user_cc_buckets:
                user_cc = _dominant_country_from_counts(user_cc_buckets[idx])
                if user_cc:
                    resolved.append(user_cc)
                    continue
            counts = cc_buckets[idx]
            bucket_bytes = val_gb * (1024**3)
            if cc_budget and budget_total >= bucket_bytes * 0.5:
                # Filter out negligible-noise cluster countries when user's own period usage covers the bucket
                min_plausible = bucket_bytes * 0.35
                counts = {cc: w for cc, w in counts.items() if cc_budget.get(cc, 0.0) >= min_plausible}
            resolved.append(_dominant_country_from_counts(counts) or period_default_cc)
        return resolved

    today_slot_countries = _resolve_bucket_countries(today_hourly_vals, today_slot_cc, today_cc_budget, u_t_slot_cc)
    today_hour_countries = _resolve_bucket_countries(today_hourly_24, today_hour_cc, today_cc_budget, u_t_hour_cc)
    yesterday_slot_countries = _resolve_bucket_countries(yesterday_hourly_vals, yesterday_slot_cc, yesterday_cc_budget, u_y_slot_cc)
    yesterday_hour_countries = _resolve_bucket_countries(yesterday_hourly_24, yesterday_hour_cc, yesterday_cc_budget, u_y_hour_cc)

    return {
        "traffic_split": traffic_split,
        "country_share": {"labels": country_labels, "data": country_gb_vals},
        "hourly_usage": {
            "labels": hourly_curve_labels,
            "data": today_hourly_vals,
            "countries": today_slot_countries,
            "hourly_labels_24": hourly_labels_24,
            "hourly_data_24": today_hourly_24,
            "hourly_countries_24": today_hour_countries,
            "current_hour": curr_h,
            "peak_hour": peak_hour_str,
            "is_estimated": False,
            "has_real_data": has_real_data,
            "has_traffic": has_traffic,
        },
        "yesterday_hourly_usage": {
            "labels": hourly_curve_labels,
            "data": yesterday_hourly_vals,
            "countries": yesterday_slot_countries,
            "hourly_labels_24": hourly_labels_24,
            "hourly_data_24": yesterday_hourly_24,
            "hourly_countries_24": yesterday_hour_countries,
            "peak_hour": y_peak_hour_str,
            "has_traffic": y_base_gb > 0,
        },
        "device_share": {"labels": list(platform_counts.keys()), "data": list(platform_counts.values())},
    }


async def build_active_subscription(
    remnawave: Any,
    panel_users: list[dict[str, Any]],
    req_account_id: str | None,
    telegram_id: int,
    user_auth: dict[str, Any],
    session: Any,
    tz_name: str,
    now_dt: datetime,
    *,
    lang: str = "fa",
    use_user_hourly_countries: bool = True,
) -> tuple[dict[str, Any] | None, bool, list[dict[str, Any]]]:
    """Parse panel users and construct active subscription data & multi-account list."""
    if not panel_users:
        return None, False, []

    if req_account_id:
        primary = next((u for u in panel_users if str(u.get("id")) == str(req_account_id)), None)
    else:
        primary = next((u for u in panel_users if (u.get("status") or "").upper() == "ACTIVE"), None)
    if not primary:
        primary = panel_users[0]
    panel_user_id = primary.get("id")
    has_active_sub = primary.get("status", "").upper() == "ACTIVE"

    limit_bytes = int(primary.get("trafficLimitBytes") or 0)
    traffic = primary.get("userTraffic") or {}
    used_bytes = int(traffic.get("usedTrafficBytes") or primary.get("usedTrafficBytes") or 0)
    lifetime_used_bytes = int(
        traffic.get("lifetimeUsedTrafficBytes")
        or primary.get("lifetimeUsedTrafficBytes")
        or 0
    )

    traffic_total_gb = round(limit_bytes / (1024**3), 2)
    traffic_used_gb = round(used_bytes / (1024**3), 2)
    lifetime_used_gb = round(lifetime_used_bytes / (1024**3), 2) if lifetime_used_bytes > 0 else traffic_used_gb
    if limit_bytes > 0:
        traffic_remaining_gb = max(0.0, round(traffic_total_gb - traffic_used_gb, 2))
        percent_remaining = round(max(0.0, min(100.0, (traffic_remaining_gb / traffic_total_gb) * 100)), 1)
    else:
        traffic_remaining_gb = 9999.0
        percent_remaining = 100.0

    uid_arg = int(panel_user_id) if str(panel_user_id).isdigit() else panel_user_id

    async def _fetch_hwid_devices() -> list[dict[str, Any]]:
        try:
            return (
                await asyncio.wait_for(
                    remnawave.get_user_hwid_devices(uid_arg, user_uuid=primary.get("uuid")),
                    timeout=4.0,
                )
            ) or []
        except (TimeoutError, Exception) as exc:
            logger.warning("Failed or timed out fetching HWID devices for %s: %s", panel_user_id, exc)
            return []

    bw, devices = await asyncio.gather(
        calc_bandwidth_stats(remnawave, primary, panel_user_id, now_dt, tz_name, lang=lang),
        _fetch_hwid_devices(),
    )
    if lang == "en":
        current_month_name = now_dt.strftime("%B") or "Current Month"
    else:
        now_j = jdatetime.datetime.fromgregorian(datetime=now_dt)
        current_month_name = (
            _JALALI_MONTHS_FA[now_j.month - 1]
            if 1 <= now_j.month <= 12
            else "ماه جاری"
        )

    days_left = 0
    expire_jalali_str = ""
    expire_gregorian_str = ""
    expire_iso_str = None
    expire_at_raw = primary.get("expireAt")
    expire_timestamp = primary.get("expire")
    try:
        expire_dt = parse_iso(expire_at_raw)
        if not expire_dt and expire_timestamp:
            expire_dt = datetime.fromtimestamp(expire_timestamp, tz=timezone.utc)
        if expire_dt:
            days_left = max(0, (expire_dt - datetime.now(timezone.utc)).days)
            exp_local = expire_dt.astimezone(ZoneInfo(tz_name))
            exp_j = jdatetime.datetime.fromgregorian(datetime=exp_local)
            expire_jalali_str = f"{exp_j.year}/{exp_j.month:02d}/{exp_j.day:02d}"
            expire_gregorian_str = exp_local.strftime("%Y-%m-%d")
            expire_iso_str = expire_dt.isoformat()
            if not expire_timestamp:
                expire_timestamp = int(expire_dt.timestamp())
    except Exception as exc:
        logger.warning("Failed to calculate expiration for %s: %s", panel_user_id, exc)

    sub_url = primary.get("subscriptionUrl") or primary.get("subscription_url")
    if not sub_url:
        order_res = await session.execute(
            select(Order.subscription_url).where(Order.telegram_id == telegram_id, Order.subscription_url.isnot(None)).order_by(Order.id.desc()).limit(1)
        )
        sub_url = order_res.scalar_one_or_none() or ""

    snapshots_24h = []
    user_snapshots_24h = []
    if session:
        try:
            snapshot_repo = TrafficSnapshotRepository(session)
            snapshots_24h = await snapshot_repo.get_last_hours(54, now_dt)
        except Exception as e:
            logger.warning("Failed to fetch traffic snapshots for hourly curve: %s", e)
        try:
            user_snapshot_repo = UserHourlyTrafficSnapshotRepository(session)
            user_snapshots_24h = await user_snapshot_repo.get_last_hours(panel_user_id, 54, now_dt)
        except Exception as e:
            logger.warning("Failed to fetch per-user hourly snapshots for %s: %s", panel_user_id, e)

    curves = calc_usage_curves(
        primary,
        devices,
        traffic,
        used_bytes,
        bw["today_used_gb"],
        bw["week_used_gb"],
        panel_user_id,
        bw["all_nodes_breakdown"] or bw["week_breakdown"] or bw["today_breakdown"],
        snapshots_24h=snapshots_24h,
        now_dt=now_dt,
        tz_name=tz_name,
        yesterday_used_gb=bw.get("yesterday_used_gb", 0.0),
        lang=lang,
        today_breakdown=bw.get("today_breakdown"),
        yesterday_breakdown=bw.get("yesterday_breakdown"),
        user_snapshots_24h=user_snapshots_24h,
        use_user_hourly_countries=use_user_hourly_countries,
    )

    # Calculate Burn-rate & Projected Expiry
    recent_3days_bytes = bw["week_daily_totals"][-3:] if bw.get("week_daily_totals") else []
    recent_3days_gb = [round(b / (1024**3), 2) for b in recent_3days_bytes]
    avg_3days_gb = round(sum(recent_3days_gb) / len(recent_3days_gb), 2) if recent_3days_gb else 0.0
    if avg_3days_gb <= 0.0 and bw.get("today_used_gb", 0) > 0:
        avg_3days_gb = round(float(bw["today_used_gb"]), 2)

    projected_days = None
    burn_status = "normal"
    burn_text = ""

    if limit_bytes == 0:
        burn_status = "unlimited"
        burn_text = "Your plan traffic is unlimited." if lang == "en" else "حجم بسته شما نامحدود است."
    elif traffic_remaining_gb <= 0:
        burn_status = "exhausted"
        burn_text = "Your plan traffic has run out." if lang == "en" else "حجم بسته شما به پایان رسیده است."
    elif avg_3days_gb > 0:
        projected_days = round(traffic_remaining_gb / avg_3days_gb, 1)
        proj_disp = int(projected_days) if projected_days.is_integer() else projected_days
        if days_left > 0 and projected_days < days_left:
            burn_status = "fast"
            burn_text = (
                f"At your current pace, data will run out in about {proj_disp} days."
                if lang == "en"
                else f"با الگوی مصرف فعلی، حجم شما تا حدود {proj_disp} روز دیگر به پایان می‌رسد."
            )
        elif days_left > 0 and projected_days >= days_left:
            burn_status = "safe"
            burn_text = (
                f"At your current pace, your data easily lasts all {days_left} remaining days until expiry."
                if lang == "en"
                else f"با الگوی مصرف فعلی، حجم شما تا {days_left} روز آینده (تا انقضای اشتراک) کاملاً پاسخگو است."
            )
        else:
            burn_status = "normal"
            burn_text = (
                f"At your current pace, data will last about {proj_disp} days."
                if lang == "en"
                else f"با الگوی مصرف فعلی، حجم شما تا حدود {proj_disp} روز دیگر به پایان می‌رسد."
            )
    else:
        burn_status = "idle"
        burn_text = "No notable usage recorded over the last 3 days." if lang == "en" else "مصرف قابل توجهی در 3 روز اخیر ثبت نشده است."

    from bot.services.engagement_service import compute_renewal_advisor

    burn_rate = {
        "avg_daily_gb": avg_3days_gb,
        "projected_days": projected_days,
        "status": burn_status,
        "text": burn_text,
        "days_left_plan": days_left,
    }
    burn_rate["advisor"] = compute_renewal_advisor(
        burn_rate,
        {
            "days_left": days_left,
            "traffic_remaining_gb": traffic_remaining_gb,
            "traffic_total_gb": round(limit_bytes / (1024**3), 2) if limit_bytes > 0 else 0.0,
        },
        lang=lang,
    )

    primary_squad_uuid = None
    raw_primary_sqs = (
        primary.get("activeInternalSquads")
        or primary.get("internalSquads")
        or primary.get("squads")
        or []
    )
    for sq in raw_primary_sqs:
        if isinstance(sq, dict):
            u = sq.get("uuid") or sq.get("id")
            if u:
                primary_squad_uuid = str(u)
                break
        elif sq:
            primary_squad_uuid = str(sq)
            break

    active_sub = {
        "id": panel_user_id,
        "account_id": panel_user_id,
        "username": primary.get("username", user_auth.get("username")),
        "status": primary.get("status", "ACTIVE"),
        "squad_uuid": primary_squad_uuid,
        "traffic_total_gb": traffic_total_gb,
        "traffic_used_gb": traffic_used_gb,
        "traffic_remaining_gb": traffic_remaining_gb,
        "lifetime_used_traffic_gb": lifetime_used_gb,
        "lifetime_used_bytes": lifetime_used_bytes if lifetime_used_bytes > 0 else used_bytes,
        "percent_remaining": percent_remaining,
        "days_left": days_left,
        "expire_timestamp": expire_timestamp,
        "expire_at": expire_iso_str,
        "expire_jalali": expire_jalali_str,
        "expire_gregorian": expire_gregorian_str,
        "devices_count": len(devices),
        "devices": devices,
        "subscription_url": sub_url,
        "all_nodes_breakdown": bw["all_nodes_breakdown"],
        "today_used_gb": bw["today_used_gb"],
        "today_breakdown": bw["today_breakdown"],
        "yesterday_used_gb": bw["yesterday_used_gb"],
        "yesterday_breakdown": bw["yesterday_breakdown"],
        "week_used_gb": bw["week_used_gb"],
        "week_breakdown": bw["week_breakdown"],
        "week_daily_totals_gb": [round(b / (1024**3), 2) for b in bw["week_daily_totals"]],
        "week_day_countries": bw.get("week_day_countries") or [None] * 7,
        "busiest_day_name": bw["busiest_day_name"],
        "busiest_day_amount": bw["busiest_day_amount"],
        "current_month_name": current_month_name,
        "month_used_gb": traffic_used_gb,
        "month_weeks_totals_gb": bw["month_weeks_totals_gb"],
        "month_weeks_countries": bw.get("month_weeks_countries") or [None] * 4,
        "monthly_history": bw.get("monthly_history", []),
        "week_day_labels": bw["week_day_labels"],
        "traffic_split": curves["traffic_split"],
        "burn_rate": burn_rate,
        "country_share": curves["country_share"],
        "hourly_usage": curves["hourly_usage"],
        "yesterday_hourly_usage": curves.get("yesterday_hourly_usage"),
        "device_share": curves["device_share"],
    }

    accounts_list = []
    for pu in panel_users:
        pu_traffic = pu.get("userTraffic") or {}
        pu_used = int(pu_traffic.get("usedTrafficBytes") or pu.get("usedTrafficBytes") or 0)
        pu_limit = int(pu.get("trafficLimitBytes") or 0)
        accounts_list.append({
            "id": pu.get("id"),
            "username": pu.get("username") or f"Account #{pu.get('id')}",
            "status": (pu.get("status") or "").upper(),
            "used_gb": round(pu_used / (1024**3), 2),
            "total_gb": round(pu_limit / (1024**3), 2) if pu_limit > 0 else 0,
            "is_active": (pu.get("id") == panel_user_id),
        })

    return active_sub, has_active_sub, accounts_list


# Aliases for backward compatibility
_calc_bandwidth_stats = calc_bandwidth_stats
_calc_usage_curves = calc_usage_curves
_build_active_subscription = build_active_subscription
