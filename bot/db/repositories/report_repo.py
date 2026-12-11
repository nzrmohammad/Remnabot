"""Repository for the per-user nightly/weekly/monthly report switches."""
import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import ReportSettings, User


class ReportRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _insert_missing_settings(self, telegram_ids: list[int]) -> None:
        """Atomically insert default ReportSettings rows without failing on concurrent inserts."""
        if not telegram_ids:
            return
        vals = [{"telegram_id": int(tid)} for tid in telegram_ids]
        dialect_name = self.session.bind.dialect.name if self.session.bind else ""
        if dialect_name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            stmt = pg_insert(ReportSettings).values(vals).on_conflict_do_nothing(index_elements=["telegram_id"])
            await self.session.execute(stmt)
            return
        if dialect_name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert
            stmt = sqlite_insert(ReportSettings).values(vals).on_conflict_do_nothing(index_elements=["telegram_id"])
            await self.session.execute(stmt)
            return
        for row_vals in vals:
            try:
                async with self.session.begin_nested():
                    self.session.add(ReportSettings(**row_vals))
                    await self.session.flush()
            except IntegrityError:
                pass

    async def get_settings(self, telegram_id: int) -> ReportSettings:
        tid = int(telegram_id)
        result = await self.session.execute(
            select(ReportSettings).where(ReportSettings.telegram_id == tid)
        )
        settings = result.scalar_one_or_none()
        if settings is None:
            await self._insert_missing_settings([tid])
            result = await self.session.execute(
                select(ReportSettings).where(ReportSettings.telegram_id == tid)
            )
            settings = result.scalar_one_or_none()
            if settings is None:
                settings = ReportSettings(telegram_id=tid)
                self.session.add(settings)
                await self.session.flush()
        return settings

    async def get_or_create_settings_map(self, telegram_ids: list[int]) -> dict[int, ReportSettings]:
        """Batch-load ReportSettings for a set of users, seeding defaults for missing rows in one race-safe pass."""
        unique_ids = list({int(tid) for tid in telegram_ids})
        if not unique_ids:
            return {}
        existing_rows = (
            await self.session.execute(
                select(ReportSettings).where(ReportSettings.telegram_id.in_(unique_ids))
            )
        ).scalars().all()
        by_tid = {int(row.telegram_id): row for row in existing_rows}
        missing_ids = [tid for tid in unique_ids if tid not in by_tid]
        if missing_ids:
            await self._insert_missing_settings(missing_ids)
            refetched = (
                await self.session.execute(
                    select(ReportSettings).where(ReportSettings.telegram_id.in_(missing_ids))
                )
            ).scalars().all()
            for row in refetched:
                by_tid[int(row.telegram_id)] = row
        return by_tid

    async def toggle_nightly(self, telegram_id: int) -> ReportSettings:
        settings = await self.get_settings(telegram_id)
        settings.nightly = not settings.nightly
        return settings

    async def toggle_weekly(self, telegram_id: int) -> ReportSettings:
        settings = await self.get_settings(telegram_id)
        settings.weekly = not settings.weekly
        return settings

    async def toggle_monthly(self, telegram_id: int) -> ReportSettings:
        settings = await self.get_settings(telegram_id)
        settings.monthly = not settings.monthly
        return settings

    async def toggle_clean_reports(self, telegram_id: int) -> ReportSettings:
        settings = await self.get_settings(telegram_id)
        settings.clean_reports = not settings.clean_reports
        return settings

    async def set_clean_scopes(self, telegram_id: int, updates: dict[str, Any]) -> ReportSettings:
        """Persist normalized per-category clean-report preferences cleanly."""
        from bot.services.menu import CLEAN_REPORT_SCOPES, parse_clean_scopes

        settings = await self.get_settings(telegram_id)
        current = parse_clean_scopes(getattr(settings, "clean_scopes_json", None))
        for key in CLEAN_REPORT_SCOPES:
            if key in updates:
                current[key] = bool(updates[key])
        settings.clean_scopes_json = json.dumps(current, ensure_ascii=False)
        return settings

    async def toggle_clean_scope(self, telegram_id: int, scope: str) -> ReportSettings:
        """Flip a single clean-report category toggle."""
        from bot.services.menu import CLEAN_REPORT_SCOPES, parse_clean_scopes

        settings = await self.get_settings(telegram_id)
        if scope in CLEAN_REPORT_SCOPES:
            current = parse_clean_scopes(getattr(settings, "clean_scopes_json", None))
            current[scope] = not bool(current.get(scope, True))
            settings.clean_scopes_json = json.dumps(current, ensure_ascii=False)
        return settings

    async def toggle_wheel_notify(self, telegram_id: int) -> ReportSettings:
        settings = await self.get_settings(telegram_id)
        settings.wheel_notify = not settings.wheel_notify
        return settings

    async def record_wheel_spin(self, telegram_id: int, now_utc: datetime | None = None) -> ReportSettings:
        from datetime import datetime
        settings = await self.get_settings(telegram_id)
        settings.wheel_last_spin_at = now_utc or datetime.now(timezone.utc)
        settings.wheel_notified = False
        return settings

    async def get_users_due_for_wheel_reminder(self) -> list[ReportSettings]:
        from datetime import datetime, timedelta
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        stmt = (
            select(ReportSettings)
            .join(User, User.telegram_id == ReportSettings.telegram_id, isouter=True)
            .where(
                ReportSettings.wheel_notify.is_(True),
                ReportSettings.wheel_notified.is_(False),
                func.coalesce(User.wheel_last_spin_at, ReportSettings.wheel_last_spin_at).is_not(None),
                func.coalesce(User.wheel_last_spin_at, ReportSettings.wheel_last_spin_at) <= cutoff,
            )
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

