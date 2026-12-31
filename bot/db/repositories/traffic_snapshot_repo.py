"""Repository for hourly cluster and per-user traffic snapshots."""
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import HourlyTrafficSnapshot, UserHourlyTrafficSnapshot


def _normalize_cc(country_code: str | None) -> str | None:
    if not country_code:
        return None
    clean = str(country_code).strip().upper()[:8]
    return clean or None


class TrafficSnapshotRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_latest_snapshot(self) -> HourlyTrafficSnapshot | None:
        """Return the most recently recorded hourly snapshot."""
        stmt = (
            select(HourlyTrafficSnapshot)
            .order_by(desc(HourlyTrafficSnapshot.timestamp))
            .limit(1)
        )
        res = await self.session.execute(stmt)
        return res.scalar_one_or_none()

    async def record_snapshot(
        self,
        timestamp: datetime,
        total_bytes: int,
        delta_bytes: int,
        top_country_code: str | None = None,
    ) -> HourlyTrafficSnapshot:
        """Create a new snapshot record for the given timestamp."""
        snapshot = HourlyTrafficSnapshot(
            timestamp=timestamp,
            total_bytes=total_bytes,
            delta_bytes=delta_bytes,
            top_country_code=_normalize_cc(top_country_code),
        )
        self.session.add(snapshot)
        await self.session.flush()
        await self.session.refresh(snapshot)
        return snapshot

    async def get_last_hours(self, hours: int = 48, now: datetime | None = None) -> list[HourlyTrafficSnapshot]:
        """Fetch all recorded snapshots within the last N hours."""
        if now is None:
            now = datetime.now(timezone.utc)
        since = now - timedelta(hours=hours)
        stmt = (
            select(HourlyTrafficSnapshot)
            .where(HourlyTrafficSnapshot.timestamp >= since)
            .order_by(HourlyTrafficSnapshot.timestamp.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_last_24_hours(self, now: datetime | None = None) -> list[HourlyTrafficSnapshot]:
        """Fetch all recorded snapshots within the last 24 hours."""
        return await self.get_last_hours(24, now)

    async def cleanup_older_than(self, days: int = 30, now: datetime | None = None) -> int:
        """Delete snapshots older than specified days to keep the database lightweight."""
        ref = now if now is not None else datetime.now(timezone.utc)
        cutoff = ref - timedelta(days=days)
        stmt = delete(HourlyTrafficSnapshot).where(HourlyTrafficSnapshot.timestamp < cutoff)
        res = await self.session.execute(stmt)
        await self.session.flush()
        return res.rowcount or 0


class UserHourlyTrafficSnapshotRepository:
    """Repository for per-user hourly traffic snapshots."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_latest_timestamp(self) -> datetime | None:
        """Return latest timestamp across any per-user hourly snapshot."""
        res = await self.session.execute(
            select(func.max(UserHourlyTrafficSnapshot.timestamp))
        )
        return res.scalar_one_or_none()

    async def get_latest_totals_map(self) -> dict[int, int]:
        """Return latest recorded total_bytes keyed by panel_user_id."""
        latest_ids_subq = (
            select(func.max(UserHourlyTrafficSnapshot.id).label("max_id"))
            .group_by(UserHourlyTrafficSnapshot.panel_user_id)
            .subquery()
        )
        stmt = select(
            UserHourlyTrafficSnapshot.panel_user_id,
            UserHourlyTrafficSnapshot.total_bytes,
        ).join(latest_ids_subq, UserHourlyTrafficSnapshot.id == latest_ids_subq.c.max_id)
        res = await self.session.execute(stmt)
        return {int(uid): int(tot or 0) for uid, tot in res.all() if uid is not None}

    async def record_snapshots_batch(self, rows: list[dict[str, Any]]) -> int:
        """Insert a batch of per-user hourly snapshots for a single hour tick."""
        if not rows:
            return 0
        items = [
            UserHourlyTrafficSnapshot(
                panel_user_id=int(r["panel_user_id"]),
                timestamp=r["timestamp"],
                total_bytes=int(r.get("total_bytes") or 0),
                delta_bytes=int(r.get("delta_bytes") or 0),
                top_country_code=_normalize_cc(r.get("top_country_code")),
            )
            for r in rows
        ]
        self.session.add_all(items)
        await self.session.flush()
        return len(items)

    async def get_last_hours(
        self,
        panel_user_id: int | str,
        hours: int = 54,
        now: datetime | None = None,
    ) -> list[UserHourlyTrafficSnapshot]:
        """Fetch recorded hourly snapshots for one Remnawave user within the last N hours."""
        try:
            uid_int = int(panel_user_id)
        except (TypeError, ValueError):
            return []
        if now is None:
            now = datetime.now(timezone.utc)
        since = now - timedelta(hours=hours)
        stmt = (
            select(UserHourlyTrafficSnapshot)
            .where(
                UserHourlyTrafficSnapshot.panel_user_id == uid_int,
                UserHourlyTrafficSnapshot.timestamp >= since,
            )
            .order_by(UserHourlyTrafficSnapshot.timestamp.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def cleanup_older_than(self, days: int = 30, now: datetime | None = None) -> int:
        """Delete old snapshots while keeping each user's latest baseline row for delta continuity."""
        ref = now if now is not None else datetime.now(timezone.utc)
        cutoff = ref - timedelta(days=days)
        latest_ids_subq = select(func.max(UserHourlyTrafficSnapshot.id)).group_by(
            UserHourlyTrafficSnapshot.panel_user_id
        )
        stmt = delete(UserHourlyTrafficSnapshot).where(
            UserHourlyTrafficSnapshot.timestamp < cutoff,
            ~UserHourlyTrafficSnapshot.id.in_(latest_ids_subq),
        )
        res = await self.session.execute(stmt)
        await self.session.flush()
        return res.rowcount or 0
