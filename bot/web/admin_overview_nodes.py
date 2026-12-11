"""Node metrics, telemetry extraction, and cluster KPIs for admin overview."""
import inspect
import math
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from bot.common.helpers import get_used_bytes
from bot.db.models import Order, Topup, User
from bot.db.repositories.node_cost_repo import NodeCostRepository
from bot.services.formatting import COUNTRY_FLAGS_MAP, country_flag, country_name

try:
    import jdatetime
except ImportError:
    jdatetime = None


def extract_cpu(src: dict) -> float | None:
    """Extract CPU percentage from arbitrary metrics dictionary."""
    if not isinstance(src, dict):
        return None
    for k in ("cpu", "cpuUsage", "cpuPercent", "load", "cpu_percent", "cpu_usage"):
        v = src.get(k)
        if v is not None:
            if isinstance(v, dict):
                for sub_k in ("usage", "percent", "load", "value"):
                    sub_v = v.get(sub_k)
                    if sub_v is not None:
                        try:
                            return float(sub_v)
                        except (ValueError, TypeError):
                            pass
            elif isinstance(v, (int, float, str)):
                try:
                    return float(v)
                except (ValueError, TypeError):
                    pass
    return None


def extract_ram(src: dict) -> float | None:
    """Extract RAM usage percentage from arbitrary metrics dictionary."""
    if not isinstance(src, dict):
        return None
    for k in ("ram", "memory", "memoryUsage", "memoryPercent", "ramPercent", "ram_percent", "ram_usage"):
        v = src.get(k)
        if v is None:
            continue
        if isinstance(v, dict):
            used = v.get("used") or v.get("usedBytes")
            total = v.get("total") or v.get("totalBytes")
            free = v.get("free") or v.get("freeBytes")
            if total and used:
                try:
                    return (float(used) / float(total)) * 100.0
                except (ValueError, TypeError, ZeroDivisionError):
                    pass
            if total and free:
                try:
                    return ((float(total) - float(free)) / float(total)) * 100.0
                except (ValueError, TypeError, ZeroDivisionError):
                    pass
            for sub_k in ("usage", "percent", "value"):
                sub_v = v.get(sub_k)
                if sub_v is not None:
                    try:
                        return float(sub_v)
                    except (ValueError, TypeError):
                        pass
        elif isinstance(v, (int, float, str)):
            try:
                return float(v)
            except (ValueError, TypeError):
                pass
    return None


def extract_speeds(src: dict) -> tuple[float, float]:
    """Extract download and upload network speeds in bytes/sec."""
    if not isinstance(src, dict):
        return 0.0, 0.0
    net = src.get("network") if isinstance(src.get("network"), dict) else {}
    rx = (
        net.get("rxBytesPerSec") or net.get("rx") or net.get("download")
        or src.get("networkRxBytesPerSec") or src.get("rxBytesPerSec")
        or src.get("downloadSpeed") or src.get("speedIn") or 0.0
    )
    tx = (
        net.get("txBytesPerSec") or net.get("tx") or net.get("upload")
        or src.get("networkTxBytesPerSec") or src.get("txBytesPerSec")
        or src.get("uploadSpeed") or src.get("speedOut") or 0.0
    )
    try:
        rx_f = float(rx)
    except (ValueError, TypeError):
        rx_f = 0.0
    try:
        tx_f = float(tx)
    except (ValueError, TypeError):
        tx_f = 0.0
    return rx_f, tx_f


def _extract_node_flag(raw_name: str, country_code: str, country_name: str) -> str:
    """Resolve country flag emoji from code or node name."""
    flag = None
    if len(country_code) == 2 and country_code.isalpha() and country_code != "XX":
        flag = country_flag(country_code)
    if not flag or flag == "🌐":
        for kw, (f_emoji, _) in sorted(COUNTRY_FLAGS_MAP.items(), key=lambda x: len(x[0]), reverse=True):
            if kw in raw_name.lower() or kw in country_name:
                flag = f_emoji
                break
    return flag or (country_flag(country_code) if country_code else "🌐")


def _extract_node_metrics(raw_sys: dict, n: dict, is_connected: bool) -> tuple[float, float, float, float]:
    """Calculate CPU, RAM, and speeds for a node."""
    sys_stats = raw_sys.get("stats") if isinstance(raw_sys, dict) else {}
    sys_info_meta = raw_sys.get("info") if isinstance(raw_sys, dict) else {}

    cpu_val = None
    if isinstance(sys_stats, dict) and "loadAvg" in sys_stats:
        load_avg = sys_stats.get("loadAvg")
        cpus = (sys_info_meta.get("cpus") if isinstance(sys_info_meta, dict) else None) or 1
        if isinstance(load_avg, list) and len(load_avg) > 0:
            try:
                cpu_val = (float(load_avg[0]) / max(1, int(cpus))) * 100.0
            except (ValueError, TypeError, ZeroDivisionError):
                pass

    if cpu_val is None:
        cpu_val = extract_cpu(raw_sys) or extract_cpu(n)

    ram_val = None
    if isinstance(sys_stats, dict) and "memoryUsed" in sys_stats:
        mem_used = sys_stats.get("memoryUsed")
        mem_free = sys_stats.get("memoryFree")
        mem_total = (sys_info_meta.get("memoryTotal") if isinstance(sys_info_meta, dict) else None)
        if not mem_total and mem_used is not None and mem_free is not None:
            mem_total = mem_used + mem_free
        if mem_used is not None and mem_total:
            try:
                ram_val = (float(mem_used) / float(mem_total)) * 100.0
            except (ValueError, TypeError, ZeroDivisionError):
                pass

    if ram_val is None:
        ram_val = extract_ram(raw_sys) or extract_ram(n)

    dl_speed, ul_speed = 0.0, 0.0
    if isinstance(sys_stats, dict) and isinstance(sys_stats.get("interface"), dict):
        iface = sys_stats["interface"]
        try:
            dl_speed = float(iface.get("rxBytesPerSec") or 0.0)
            ul_speed = float(iface.get("txBytesPerSec") or 0.0)
        except (ValueError, TypeError):
            pass

    if dl_speed <= 0.0 and ul_speed <= 0.0:
        dl_speed, ul_speed = extract_speeds(raw_sys)
    if dl_speed <= 0.0 and ul_speed <= 0.0:
        dl_speed, ul_speed = extract_speeds(n)

    cpu_val = max(0.0, min(100.0, (cpu_val * 100.0 if 0.0 < (cpu_val or 0.0) <= 1.0 else (cpu_val or 0.0))))
    ram_val = max(0.0, min(100.0, (ram_val * 100.0 if 0.0 < (ram_val or 0.0) <= 1.0 else (ram_val or 0.0))))
    if not is_connected:
        return 0.0, 0.0, 0.0, 0.0
    return cpu_val, ram_val, dl_speed, ul_speed


def _parse_iso_dt(raw: Any) -> datetime | None:
    """Parse an ISO-8601 date or timestamp into a UTC-aware datetime cleanly."""
    if not raw:
        return None
    if isinstance(raw, datetime):
        return raw if raw.tzinfo else raw.replace(tzinfo=timezone.utc)
    s = str(raw).strip()
    if not s:
        return None
    try:
        normalized = s[:-1] + "+00:00" if s.endswith("Z") else s
        dt = datetime.fromisoformat(normalized)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        try:
            return datetime.strptime(s[:10], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except ValueError:
            return None


def extract_panel_billing_map(billing_nodes: Any) -> dict[str, dict[str, Any]]:
    """Map Remnawave `/api/infra-billing/nodes` entries by `nodeUuid` (SSOT)."""
    if not isinstance(billing_nodes, list):
        return {}
    mapped: dict[str, dict[str, Any]] = {}
    for entry in billing_nodes:
        if not isinstance(entry, dict):
            continue
        node_obj = entry.get("node") if isinstance(entry.get("node"), dict) else {}
        node_uuid = str(entry.get("nodeUuid") or node_obj.get("uuid") or "").strip()
        if not node_uuid:
            continue
        prov_obj = entry.get("provider") if isinstance(entry.get("provider"), dict) else {}
        next_dt = _parse_iso_dt(entry.get("nextBillingAt"))
        last_dt = _parse_iso_dt(entry.get("lastBillingAt"))
        mapped[node_uuid] = {
            "panel_billing_node_uuid": str(entry.get("uuid") or "").strip() or None,
            "provider_uuid": str(entry.get("providerUuid") or prov_obj.get("uuid") or "").strip() or None,
            "provider_name": str(prov_obj.get("name") or "").strip() or None,
            "next_billing_dt": next_dt,
            "last_billing_dt": last_dt,
        }
    return mapped


async def fetch_panel_billing_nodes(remnawave: Any) -> list[dict[str, Any]]:
    """Safely fetch `/api/infra-billing/nodes` from Remnawave, tolerating sync/partial test mocks."""
    fn = getattr(remnawave, "get_infra_billing_nodes", None)
    if not callable(fn):
        return []
    try:
        res = fn()
        if inspect.isawaitable(res):
            res = await res
        return res if isinstance(res, list) else []
    except Exception:
        return []


def compute_due_metadata(
    cost_entry: Any,
    now_utc: datetime,
    panel_billing: dict[str, Any] | None = None,
) -> tuple[datetime | None, str | None, str | None, int | None, str | None]:
    """Resolve effective renewal date (Panel `nextBillingAt` prioritized, fallback local DB) + Jalali & countdown."""
    panel_dt = panel_billing.get("next_billing_dt") if isinstance(panel_billing, dict) else None
    local_dt = cost_entry.due_date if (cost_entry and getattr(cost_entry, "due_date", None)) else None
    if isinstance(local_dt, datetime) and not local_dt.tzinfo:
        local_dt = local_dt.replace(tzinfo=timezone.utc)

    if panel_dt is not None:
        effective_dt, source = panel_dt, "panel"
    elif local_dt is not None:
        effective_dt, source = local_dt, "local"
    else:
        return None, None, None, None, None

    due_date_str = effective_dt.strftime("%Y-%m-%d")
    days_until_due = (effective_dt.date() - now_utc.date()).days
    if jdatetime:
        try:
            due_date_jalali = jdatetime.datetime.fromgregorian(datetime=effective_dt).strftime("%Y/%m/%d")
        except Exception:
            due_date_jalali = due_date_str
    else:
        due_date_jalali = due_date_str
    return effective_dt, due_date_str, due_date_jalali, days_until_due, source


def _extract_node_costs(
    cost_entry: Any,
    now_utc: datetime,
    traffic_used_gb: float,
    avg_revenue_per_gb: float = 0.0,
    panel_billing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Format node financial cost, estimated revenue, ROI, and due date info."""
    _eff_dt, due_date_str, due_date_jalali, days_until_due, due_date_source = compute_due_metadata(
        cost_entry, now_utc, panel_billing=panel_billing
    )

    cost_toman = cost_entry.monthly_cost_toman if cost_entry else 0
    cost_eur = cost_entry.monthly_cost_eur if cost_entry else 0.0
    currency = getattr(cost_entry, "currency", "EUR") or "EUR" if cost_entry else "EUR"
    provider = (
        (cost_entry.provider if cost_entry else None)
        or (panel_billing.get("provider_name") if isinstance(panel_billing, dict) else None)
    )
    notes = cost_entry.notes if cost_entry else None
    cost_per_gb = round(cost_toman / traffic_used_gb, 0) if (cost_toman > 0 and traffic_used_gb > 0) else 0.0

    est_revenue_toman = int(round(traffic_used_gb * avg_revenue_per_gb)) if avg_revenue_per_gb > 0 else 0
    net_profit_toman = est_revenue_toman - cost_toman
    roi_percent = round((net_profit_toman / cost_toman) * 100, 1) if cost_toman > 0 else (100.0 if est_revenue_toman > 0 else 0.0)

    return {
        "monthly_cost_toman": cost_toman,
        "monthly_cost_eur": cost_eur,
        "currency": currency,
        "due_date": due_date_str,
        "due_date_jalali": due_date_jalali,
        "days_until_due": days_until_due,
        "due_date_source": due_date_source,
        "panel_billing_node_uuid": panel_billing.get("panel_billing_node_uuid") if isinstance(panel_billing, dict) else None,
        "cost_per_gb": cost_per_gb,
        "provider": provider,
        "notes": notes,
        "est_revenue_toman": est_revenue_toman,
        "net_profit_toman": net_profit_toman,
        "roi_percent": roi_percent,
        "is_profitable": net_profit_toman >= 0,
    }


def extract_node_panel_fields(n: dict) -> dict[str, Any]:
    """Extract panel-managed node configuration fields consistently across API endpoints."""
    raw_provider = n.get("provider") if isinstance(n.get("provider"), dict) else {}
    provider_uuid = str(n.get("providerUuid") or raw_provider.get("uuid") or "").strip() or None
    panel_provider_name = str(raw_provider.get("name") or "").strip() or None

    desc_raw = n.get("description")
    description = str(desc_raw).strip() if desc_raw is not None else ""

    raw_track = n.get("isTrafficTrackingActive")
    is_traffic_tracking_active = bool(raw_track) if raw_track is not None else None

    def _parse_mult(val: Any) -> float | None:
        if val is None or val == "":
            return None
        try:
            return round(float(val), 4)
        except (TypeError, ValueError):
            return None

    def _parse_int(val: Any) -> int | None:
        if val is None or val == "":
            return None
        try:
            return int(val)
        except (TypeError, ValueError):
            return None

    limit_bytes = _parse_int(n.get("trafficLimitBytes"))
    traffic_limit_gb = round(limit_bytes / (1024 ** 3), 2) if (limit_bytes is not None and limit_bytes > 0) else (0 if limit_bytes == 0 else None)

    versions = n.get("versions") if isinstance(n.get("versions"), dict) else {}
    node_version = str(
        versions.get("nodeVersion") or versions.get("node") or n.get("nodeVersion") or ""
    ).strip() or None
    xray_version = str(
        versions.get("xrayVersion") or versions.get("xray") or n.get("xrayVersion") or ""
    ).strip() or None

    raw_profile = n.get("configProfile") if isinstance(n.get("configProfile"), dict) else {}
    active_profile_uuid = str(
        raw_profile.get("activeConfigProfileUuid") or n.get("activeConfigProfileUuid") or ""
    ).strip() or None
    active_inbounds = raw_profile.get("activeInbounds")
    if not isinstance(active_inbounds, list):
        active_inbounds = []
    else:
        active_inbounds = [
            str(item.get("uuid") if isinstance(item, dict) else item).strip()
            for item in active_inbounds
            if (item.get("uuid") if isinstance(item, dict) else item)
        ]

    is_disabled = bool(n.get("isDisabled")) if n.get("isDisabled") is not None else False

    return {
        "provider_uuid": provider_uuid,
        "panel_provider_name": panel_provider_name,
        "description": description,
        "is_traffic_tracking_active": is_traffic_tracking_active,
        "consumption_multiplier": _parse_mult(n.get("consumptionMultiplier")),
        "node_consumption_multiplier": _parse_mult(n.get("nodeConsumptionMultiplier")),
        "traffic_limit_bytes": limit_bytes,
        "traffic_limit_gb": traffic_limit_gb,
        "traffic_reset_day": _parse_int(n.get("trafficResetDay")),
        "notify_percent": _parse_int(n.get("notifyPercent")),
        "node_version": node_version,
        "xray_version": xray_version,
        "active_config_profile_uuid": active_profile_uuid,
        "active_inbounds": active_inbounds,
        "is_disabled": is_disabled,
    }


def extract_node_item(
    n: dict,
    i: int,
    costs_by_uuid: dict,
    costs_by_id: dict,
    now_utc: datetime,
    avg_revenue_per_gb: float = 0.0,
    panel_billing_by_node: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Parse telemetry, hardware metrics, country flag, and financials for one node."""
    raw_name = str(n.get("name") or f"Node {i}").strip()
    country_code = str(n.get("countryCode") or n.get("country_code") or "").strip().upper()
    c_raw = str(n.get("country") or "").strip().lower()
    flag = _extract_node_flag(raw_name, country_code, c_raw)
    c_fa_name = country_name(country_code) or country_name(raw_name) or country_name(c_raw)

    is_connected = n.get("isConnected")
    if is_connected is None:
        is_connected = str(n.get("status", "")).upper() in ("CONNECTED", "ONLINE")

    online_users = int(
        n.get("usersOnline") or n.get("connectionCount")
        or n.get("activeConnections") or n.get("connected_users") or 0
    )
    raw_sys = n.get("system") or n.get("sys") or {}
    cpu_val, ram_val, dl_speed, ul_speed = _extract_node_metrics(raw_sys, n, is_connected)

    address = str(n.get("address") or "—")
    port = n.get("port")
    addr_str = f"{address}:{port}" if port else address
    traffic_used = n.get("trafficUsedBytes") or n.get("usedTrafficBytes") or 0
    traffic_used_gb = round(traffic_used / (1024 ** 3), 2) if traffic_used else 0.0

    n_uuid = str(n.get("uuid") or n.get("id") or "")
    n_id_str = str(n.get("id") or "")
    cost_entry = costs_by_uuid.get(n_uuid) or costs_by_id.get(n_id_str)
    panel_billing = (panel_billing_by_node or {}).get(n_uuid)
    cost_data = _extract_node_costs(cost_entry, now_utc, traffic_used_gb, avg_revenue_per_gb, panel_billing=panel_billing)
    panel_meta = extract_node_panel_fields(n)
    if not cost_data.get("provider") and panel_meta.get("panel_provider_name"):
        cost_data["provider"] = panel_meta["panel_provider_name"]
    if not panel_meta.get("provider_uuid") and isinstance(panel_billing, dict) and panel_billing.get("provider_uuid"):
        panel_meta["provider_uuid"] = panel_billing["provider_uuid"]

    return {
        "id": n.get("id"),
        "uuid": n_uuid,
        "name": raw_name,
        "country_code": country_code or "XX",
        "country_name": c_fa_name or "نامشخص",
        "flag": flag or "🌐",
        "status": "ONLINE" if is_connected else "OFFLINE",
        "connected_users": online_users,
        "cpu_percent": round(cpu_val, 1),
        "ram_percent": round(ram_val, 1),
        "download_speed": round(dl_speed, 1),
        "upload_speed": round(ul_speed, 1),
        "address": addr_str,
        "traffic_used_gb": traffic_used_gb,
        **cost_data,
        **panel_meta,
    }


def calc_nodes_overview(
    nodes: list[dict],
    costs_by_uuid: dict,
    costs_by_id: dict,
    hwid_stats: dict,
    now_utc: datetime,
    avg_revenue_per_gb: float = 0.0,
    panel_billing_by_node: dict[str, dict[str, Any]] | None = None,
) -> tuple[list[dict], int, int]:
    """Return nodes overview list, total online devices, and offline nodes count."""
    nodes_overview = [
        extract_node_item(
            n,
            i,
            costs_by_uuid,
            costs_by_id,
            now_utc,
            avg_revenue_per_gb,
            panel_billing_by_node=panel_billing_by_node,
        )
        for i, n in enumerate(nodes, start=1)
    ]
    sum_node_online = sum(n["connected_users"] for n in nodes_overview)
    online_dev = (
        hwid_stats.get("onlineDevices")
        or hwid_stats.get("online_devices")
        or hwid_stats.get("activeDevices")
    )
    online_devices = int(online_dev) if (online_dev is not None and int(online_dev) > 0) else sum_node_online
    offline_nodes = sum(1 for n in nodes_overview if n["status"] == "OFFLINE")
    return nodes_overview, online_devices, offline_nodes


async def calc_cluster_kpis(
    session,
    remnawave,
    now_utc: datetime,
    panel_snapshot: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict], list[dict], dict, dict]:
    """Calculate core bot KPIs, cluster metrics, and node cost maps (reusing snapshot when supplied)."""
    user_count_res = await session.execute(select(func.count(User.id)))
    total_bot_users = int(user_count_res.scalar_one() or 0)

    tehran_tz = ZoneInfo("Asia/Tehran")
    now_tehran = now_utc.astimezone(tehran_tz) if now_utc.tzinfo else now_utc.replace(tzinfo=timezone.utc).astimezone(tehran_tz)
    start_of_day_tehran = now_tehran.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_day = start_of_day_tehran.astimezone(timezone.utc)
    from bot.services.reports.common import get_financial_metrics_today
    fin = await get_financial_metrics_today(session, start_of_day)
    today_revenue = fin["orders_revenue"]
    today_topup_amount = fin["topups_amount"]

    topup_res = await session.execute(
        select(func.count(Topup.id)).where(Topup.status == "pending")
    )
    pending_topups = int(topup_res.scalar_one() or 0)

    if isinstance(panel_snapshot, dict) and isinstance(panel_snapshot.get("panel_users"), list):
        panel_users = panel_snapshot["panel_users"]
    else:
        panel_users = await remnawave.get_all_panel_users(size=1000) or []
    active_panel_users = sum(1 for u in panel_users if str(u.get("status", "")).upper() == "ACTIVE")
    active_traffic_bytes = sum(get_used_bytes(u) for u in panel_users if str(u.get("status", "")).upper() == "ACTIVE")
    total_traffic_bytes = active_traffic_bytes if active_traffic_bytes > 0 else sum(get_used_bytes(u) for u in panel_users)
    total_traffic_gb = round(total_traffic_bytes / (1024 ** 3), 2)

    now_tehran = now_utc.astimezone(ZoneInfo("Asia/Tehran"))
    thirty_days_ago_utc = (now_tehran.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=29)).astimezone(timezone.utc)
    rev_30d_res = await session.execute(
        select(func.coalesce(func.sum(Order.amount), 0)).where(
            Order.created_at >= thirty_days_ago_utc,
            Order.status == "paid",
        )
    )
    monthly_revenue = int(rev_30d_res.scalar_one() or 0)

    split_30d_rows = (
        await session.execute(
            select(
                Order.is_renewal,
                func.count(Order.id),
                func.coalesce(func.sum(Order.amount), 0),
            )
            .where(
                Order.created_at >= thirty_days_ago_utc,
                Order.status == "paid",
            )
            .group_by(Order.is_renewal)
        )
    ).all()
    new_sales_30d_toman = 0
    renewals_30d_toman = 0
    new_orders_30d_count = 0
    renew_orders_30d_count = 0
    for is_ren, ord_cnt, ord_sum in split_30d_rows:
        if bool(is_ren):
            renew_orders_30d_count += int(ord_cnt or 0)
            renewals_30d_toman += int(ord_sum or 0)
        else:
            new_orders_30d_count += int(ord_cnt or 0)
            new_sales_30d_toman += int(ord_sum or 0)

    top_partners: list[dict[str, Any]] = []
    try:
        from bot.db.models import ReferralReward

        tp_rows = (
            await session.execute(
                select(
                    ReferralReward.inviter_id,
                    func.count(ReferralReward.id),
                    func.coalesce(func.sum(ReferralReward.commission_toman), 0),
                )
                .where(ReferralReward.created_at >= thirty_days_ago_utc)
                .group_by(ReferralReward.inviter_id)
                .order_by(func.coalesce(func.sum(ReferralReward.commission_toman), 0).desc())
                .limit(3)
            )
        ).all()
        tp_ids = [int(r[0]) for r in tp_rows if r[0] is not None]
        tp_users_map: dict[int, User] = {}
        if tp_ids:
            u_res = await session.execute(select(User).where(User.telegram_id.in_(tp_ids)))
            tp_users_map = {int(u.telegram_id): u for u in u_res.scalars().all()}
        for inv_id, rw_cnt, comm_sum in tp_rows:
            if inv_id is None:
                continue
            tid = int(inv_id)
            u_obj = tp_users_map.get(tid)
            top_partners.append({
                "telegram_id": tid,
                "username": getattr(u_obj, "username", None) or "",
                "full_name": getattr(u_obj, "full_name", None) or (f"@{u_obj.username}" if (u_obj and u_obj.username) else f"کاربر {tid}"),
                "rewards_count": int(rw_cnt or 0),
                "commission_toman": int(comm_sum or 0),
            })
    except Exception:
        top_partners = []

    node_cost_repo = NodeCostRepository(session)
    all_node_costs = await node_cost_repo.list_all()
    costs_by_uuid = {str(c.node_uuid): c for c in all_node_costs}
    costs_by_id = {str(c.node_id): c for c in all_node_costs if c.node_id is not None}
    total_infra_cost_toman = sum(c.monthly_cost_toman for c in all_node_costs)
    total_infra_cost_eur = round(math.fsum(float(c.monthly_cost_eur or 0.0) for c in all_node_costs), 2)
    net_profit_toman = monthly_revenue - total_infra_cost_toman
    profit_margin_percent = round((net_profit_toman / monthly_revenue * 100), 1) if monthly_revenue > 0 else None
    avg_cost_per_gb = round(total_infra_cost_toman / total_traffic_gb, 0) if total_traffic_gb > 0 else 0.0

    kpis = {
        "total_users": total_bot_users,
        "total_panel_users": len(panel_users),
        "active_panel_users": active_panel_users,
        "today_revenue_toman": today_revenue,
        "today_topup_toman": today_topup_amount,
        "today_orders_count": fin["orders_count"],
        "today_topups_count": fin["topups_count"],
        "month_traffic_gb": total_traffic_gb,
        "pending_topups": pending_topups,
        "open_tickets": 0,
        "monthly_revenue_toman": monthly_revenue,
        "new_sales_30d_toman": new_sales_30d_toman,
        "renewals_30d_toman": renewals_30d_toman,
        "new_orders_30d_count": new_orders_30d_count,
        "renew_orders_30d_count": renew_orders_30d_count,
        "top_partners": top_partners,
        "total_infra_cost_toman": total_infra_cost_toman,
        "total_infra_cost_eur": total_infra_cost_eur,
        "net_profit_toman": net_profit_toman,
        "profit_margin_percent": profit_margin_percent,
        "avg_cost_per_gb": avg_cost_per_gb,
    }
    if isinstance(panel_snapshot, dict) and isinstance(panel_snapshot.get("nodes"), list):
        nodes = panel_snapshot["nodes"]
    else:
        nodes = await remnawave.get_nodes() or []
    return kpis, panel_users, nodes, costs_by_uuid, costs_by_id


# Aliases for backward compatibility
_extract_cpu = extract_cpu
_extract_ram = extract_ram
_extract_speeds = extract_speeds
_extract_node_item = extract_node_item
_calc_nodes_overview = calc_nodes_overview
_calc_cluster_kpis = calc_cluster_kpis
