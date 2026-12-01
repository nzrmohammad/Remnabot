"""Background worker: Hourly cluster traffic snapshot recorder."""
import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

from bot.common.helpers import get_used_bytes
from bot.db.repositories.traffic_snapshot_repo import TrafficSnapshotRepository
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)
_LAST_COUNTRY_TRAFFIC: dict[str, int] = {}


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


async def record_hourly_traffic_snapshot_once(
    session_factory: Any,
    remnawave: RemnawaveClient,
    now_utc: datetime | None = None,
) -> None:
    """Record a single hourly snapshot of cluster-wide traffic consumption."""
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

    async with session_factory() as session:
        repo = TrafficSnapshotRepository(session)
        latest = await repo.get_latest_snapshot()

        def _to_utc(dt: datetime) -> datetime:
            return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt

        if latest and _to_utc(latest.timestamp) >= current_hour_dt:
            # Current hour already has a snapshot
            return

        if latest and latest.total_bytes > 0:
            delta_bytes = max(0, current_total_bytes - latest.total_bytes)
        else:
            delta_bytes = 0

        await repo.record_snapshot(
            timestamp=current_hour_dt,
            total_bytes=current_total_bytes,
            delta_bytes=delta_bytes,
            top_country_code=top_country_code,
        )
        await session.commit()
        logger.info(
            "📊 Recorded hourly traffic snapshot for %s: Total=%d B, Delta=%d B",
            current_hour_dt.strftime("%Y-%m-%d %H:00"),
            current_total_bytes,
            delta_bytes,
        )

        # Periodically cleanup snapshots older than 30 days
        try:
            await repo.cleanup_older_than(days=30)
        except Exception as exc:
            logger.warning("Failed to cleanup older traffic snapshots: %s", exc)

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
