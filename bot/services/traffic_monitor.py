"""Background worker: Hourly cluster and per-user traffic snapshot recorder."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from bot.common.helpers import get_used_bytes
from bot.db.repositories.traffic_snapshot_repo import (
    TrafficSnapshotRepository,
    UserHourlyTrafficSnapshotRepository,
)
from bot.services.app_settings import get_store_settings
from bot.services.formatting import parse_iso
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)
_LAST_COUNTRY_TRAFFIC: dict[str, int] = {}
_LAST_USER_COUNTRY_TRAFFIC: dict[int, tuple[str, dict[str, int]]] = {}


def _detect_top_country_from_nodes(nodes: Any) -> str | None:
    """Resolve dominant 2-letter country code across panel nodes (preferring hourly traffic deltas)."""
    if not isinstance(nodes, list) or not nodes:
        return None
    traffic_by_cc: dict[str, int] = {}
    online_by_cc: dict[str, int] = {}
    for node in nodes:
        if not isinstance(node, dict) or node.get("isDisabled"):
            continue
        raw_cc = str(node.get("countryCode") or "").strip().upper()
        if len(raw_cc) != 2 or not raw_cc.isalpha():
            continue
        try:
            bytes_val = int(
                node.get("trafficUsedBytes")
                or node.get("traffic")
                or node.get("todayTrafficBytes")
                or 0
            )
        except (TypeError, ValueError):
            bytes_val = 0
        traffic_by_cc[raw_cc] = traffic_by_cc.get(raw_cc, 0) + max(0, bytes_val)
        try:
            online_val = int(node.get("usersOnline") or 0)
        except (TypeError, ValueError):
            online_val = 0
        online_by_cc[raw_cc] = online_by_cc.get(raw_cc, 0) + max(0, online_val)

    best_cc: str | None = None
    if _LAST_COUNTRY_TRAFFIC:
        delta_by_cc = {
            cc: val - _LAST_COUNTRY_TRAFFIC.get(cc, 0)
            for cc, val in traffic_by_cc.items()
            if val > _LAST_COUNTRY_TRAFFIC.get(cc, 0)
        }
        if delta_by_cc:
            best_cc = max(delta_by_cc, key=lambda c: delta_by_cc[c])

    if traffic_by_cc:
        _LAST_COUNTRY_TRAFFIC.clear()
        _LAST_COUNTRY_TRAFFIC.update(traffic_by_cc)
        if not best_cc and any(v > 0 for v in traffic_by_cc.values()):
            best_cc = max(traffic_by_cc, key=lambda c: traffic_by_cc[c])

    if not best_cc and online_by_cc and any(v > 0 for v in online_by_cc.values()):
        best_cc = max(online_by_cc, key=lambda c: online_by_cc[c])

    return best_cc


async def _fetch_user_top_country(
    remnawave: Any,
    uid: int,
    today_str: str,
) -> str | None:
    """Resolve one active user's dominant country over the last hour using Remnawave daily series."""
    try:
        raw_series = await remnawave.get_user_bandwidth_stats(uid, today_str, today_str)
    except Exception:
        return None
    if not isinstance(raw_series, list) or not raw_series:
        return None

    curr_cc: dict[str, int] = {}
    for row in raw_series:
        if not isinstance(row, dict):
            continue
        cc = str(row.get("countryCode") or "").strip().upper()
        if len(cc) != 2 or not cc.isalpha():
            continue
        data_arr = row.get("data")
        val_raw = (
            data_arr[-1]
            if isinstance(data_arr, list) and data_arr
            else (row.get("total") or row.get("totalBytes") or 0)
        )
        try:
            val = int(float(val_raw or 0))
        except (TypeError, ValueError):
            val = 0
        if val > 0:
            curr_cc[cc] = curr_cc.get(cc, 0) + val

    if not curr_cc:
        return None

    prev_entry = _LAST_USER_COUNTRY_TRAFFIC.get(uid)
    best_cc: str | None = None
    if prev_entry and prev_entry[0] == today_str:
        delta_by_cc = {
            cc: val - prev_entry[1].get(cc, 0)
            for cc, val in curr_cc.items()
            if val > prev_entry[1].get(cc, 0)
        }
        if delta_by_cc:
            best_cc = max(delta_by_cc, key=lambda c: delta_by_cc[c])

    _LAST_USER_COUNTRY_TRAFFIC[uid] = (today_str, curr_cc)
    if len(_LAST_USER_COUNTRY_TRAFFIC) > 20000:
        oldest_key = next(iter(_LAST_USER_COUNTRY_TRAFFIC))
        if oldest_key != uid:
            _LAST_USER_COUNTRY_TRAFFIC.pop(oldest_key, None)
    if not best_cc:
        best_cc = max(curr_cc, key=lambda c: curr_cc[c])
    return best_cc


async def _collect_active_user_countries(
    remnawave: Any,
    active_uids: list[int],
    today_str: str,
) -> dict[int, str | None]:
    """Fetch per-user dominant country concurrently only for users with traffic growth."""
    if not active_uids or not hasattr(remnawave, "get_user_bandwidth_stats"):
        return {}
    sem = asyncio.Semaphore(8)

    async def _probe(uid: int) -> tuple[int, str | None]:
        async with sem:
            return uid, await _fetch_user_top_country(remnawave, uid, today_str)

    try:
        pairs = await asyncio.wait_for(
            asyncio.gather(*(_probe(uid) for uid in active_uids), return_exceptions=True),
            timeout=15.0,
        )
    except Exception:
        return {}

    out: dict[int, str | None] = {}
    for item in pairs:
        if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], int):
            out[item[0]] = item[1]
    return out


async def record_hourly_traffic_snapshot_once(
    session_factory: Any,
    remnawave: RemnawaveClient,
    now_utc: datetime | None = None,
) -> None:
    """Record a single hourly snapshot for cluster-wide and per-user traffic consumption."""
    panel_users = []
    nodes: list[dict[str, Any]] | None = None
    try:
        panel_users = await remnawave.get_all_panel_users(size=1000) or []
    except Exception as exc:
        logger.warning("Failed to fetch panel users for traffic snapshot: %s", exc)

    try:
        raw_nodes = await remnawave.get_nodes()
        if isinstance(raw_nodes, list):
            nodes = raw_nodes
    except Exception:
        nodes = None

    if panel_users:
        current_total_bytes = sum(get_used_bytes(u) for u in panel_users)
    elif nodes:
        current_total_bytes = sum(
            int(n.get("traffic") or n.get("todayTrafficBytes") or 0)
            for n in nodes
            if isinstance(n, dict)
        )
    else:
        return

    if current_total_bytes <= 0:
        return
    top_country_code = _detect_top_country_from_nodes(nodes)
    if now_utc is None:
        now_utc = datetime.now(timezone.utc)
    current_hour_dt = datetime(
        now_utc.year, now_utc.month, now_utc.day, now_utc.hour, tzinfo=timezone.utc
    )

    def _to_utc(dt: datetime) -> datetime:
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt

    track_user_countries = True
    tz_name = "Asia/Tehran"
    cluster_due = False
    users_due = False
    cluster_delta = 0
    prev_user_totals: dict[int, int] = {}

    async with session_factory() as session:
        repo = TrafficSnapshotRepository(session)
        user_repo = UserHourlyTrafficSnapshotRepository(session)
        latest = await repo.get_latest_snapshot()
        latest_user_ts = await user_repo.get_latest_timestamp()

        try:
            store = await get_store_settings(session)
            track_user_countries = bool(getattr(store, "user_hourly_country_tracking", True))
            tz_name = str(getattr(store, "timezone", "Asia/Tehran") or "Asia/Tehran").strip()
        except Exception:
            pass

        cluster_due = not (latest and _to_utc(latest.timestamp) >= current_hour_dt)
        users_due = bool(panel_users) and not (
            latest_user_ts and _to_utc(latest_user_ts) >= current_hour_dt
        )
        if not cluster_due and not users_due:
            return

        if cluster_due:
            if latest and latest.total_bytes > 0:
                cluster_delta = max(0, current_total_bytes - latest.total_bytes)
            await repo.record_snapshot(
                timestamp=current_hour_dt,
                total_bytes=current_total_bytes,
                delta_bytes=cluster_delta,
                top_country_code=top_country_code,
            )
            try:
                await repo.cleanup_older_than(days=30, now=now_utc)
            except Exception as exc:
                logger.warning("Failed to cleanup older traffic snapshots: %s", exc)
            await session.commit()
            logger.info(
                "📊 Recorded hourly traffic snapshot for %s: Total=%d B, Delta=%d B",
                current_hour_dt.strftime("%Y-%m-%d %H:00"),
                current_total_bytes,
                cluster_delta,
            )

        if users_due:
            prev_user_totals = await user_repo.get_latest_totals_map()

    if not users_due:
        return

    pending_users: list[tuple[int, int, int]] = []
    active_panel_ids: set[int] = set()
    for u in panel_users:
        try:
            uid = int(u.get("id"))
        except (TypeError, ValueError):
            continue
        active_panel_ids.add(uid)
        tot = get_used_bytes(u)
        if uid in prev_user_totals:
            prev_tot = prev_user_totals[uid]
            delta = (tot - prev_tot) if tot >= prev_tot else tot
        else:
            # Brand-new account created after prior snapshot tick (or within the current hour):
            # count its initial traffic in this hour rather than dropping it as delta=0.
            created_dt = parse_iso(u.get("createdAt"))
            cutoff_dt = _to_utc(latest_user_ts) if latest_user_ts else (current_hour_dt - timedelta(hours=1))
            delta = tot if (tot > 0 and created_dt and _to_utc(created_dt) >= cutoff_dt) else 0
        if delta > 0 or uid not in prev_user_totals or tot != prev_user_totals[uid]:
            pending_users.append((uid, tot, delta))

    if active_panel_ids and _LAST_USER_COUNTRY_TRAFFIC:
        for stale_uid in list(_LAST_USER_COUNTRY_TRAFFIC.keys()):
            if stale_uid not in active_panel_ids:
                _LAST_USER_COUNTRY_TRAFFIC.pop(stale_uid, None)

    user_cc_map: dict[int, str | None] = {}
    if track_user_countries:
        active_uids = [uid for uid, _tot, delta in pending_users if delta > 0]
        if active_uids:
            try:
                local_today = now_utc.astimezone(ZoneInfo(tz_name)).strftime("%Y-%m-%d")
            except Exception:
                local_today = now_utc.strftime("%Y-%m-%d")
            user_cc_map = await _collect_active_user_countries(remnawave, active_uids, local_today)

    if pending_users:
        async with session_factory() as session:
            user_repo = UserHourlyTrafficSnapshotRepository(session)
            await user_repo.record_snapshots_batch([
                {
                    "panel_user_id": uid,
                    "timestamp": current_hour_dt,
                    "total_bytes": tot,
                    "delta_bytes": delta,
                    "top_country_code": user_cc_map.get(uid),
                }
                for uid, tot, delta in pending_users
            ])
            try:
                await user_repo.cleanup_older_than(days=30, now=now_utc)
            except Exception as exc:
                logger.warning("Failed to cleanup older user traffic snapshots: %s", exc)
            await session.commit()


async def traffic_monitor_loop(
    remnawave: RemnawaveClient,
    session_factory: Any,
    interval_seconds: int = 600,
) -> None:
    """Background loop that records hourly traffic snapshots at every hour boundary."""
    logger.info("⏱️ Traffic monitor loop started (check interval: %ds)", interval_seconds)
    # Give the app a few seconds to finish boot
    await asyncio.sleep(10)

    # Initial check on startup
    try:
        await record_hourly_traffic_snapshot_once(session_factory, remnawave)
    except Exception as exc:
        logger.warning("Initial traffic snapshot check failed: %s", exc)

    while True:
        try:
            await record_hourly_traffic_snapshot_once(session_factory, remnawave)
        except asyncio.CancelledError:
            logger.info("Traffic monitor loop canceled.")
            break
        except Exception as exc:
            logger.error("Error in traffic monitor loop: %s", exc)

        await asyncio.sleep(interval_seconds)
