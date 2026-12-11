"""Repository for alert settings (per user) and alert state (per account)."""
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AlertSettings, AlertState


class AlertRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _atomic_insert_ignore(
        self, model: type[Any], index_elements: list[str], values: dict[str, Any]
    ) -> None:
        """Atomically insert a default row without failing on concurrent duplicate inserts."""
        bind = getattr(self.session, "bind", None)
        dialect_name = getattr(getattr(bind, "dialect", None), "name", "") if bind else ""
        if dialect_name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            await self.session.execute(
                pg_insert(model).values(**values).on_conflict_do_nothing(index_elements=index_elements)
            )
            return
        if dialect_name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert
            await self.session.execute(
                sqlite_insert(model).values(**values).on_conflict_do_nothing(index_elements=index_elements)
            )
            return
        try:
            async with self.session.begin_nested():
                self.session.add(model(**values))
                await self.session.flush()
        except IntegrityError:
            pass

    # ------------------------------------------------------------------ #
    # Settings
    # ------------------------------------------------------------------ #
    async def get_settings(self, telegram_id: int) -> AlertSettings:
        tid = int(telegram_id)
        stmt = select(AlertSettings).where(AlertSettings.telegram_id == tid)
        settings = (await self.session.execute(stmt)).scalar_one_or_none()
        if settings is None:
            await self._atomic_insert_ignore(AlertSettings, ["telegram_id"], {"telegram_id": tid})
            settings = (await self.session.execute(stmt)).scalar_one_or_none()
            if settings is None:
                settings = AlertSettings(telegram_id=tid)
        return settings

    async def set_traffic_percent(self, telegram_id: int, percent: int) -> None:
        settings = await self.get_settings(telegram_id)
        settings.traffic_percent = percent

    async def set_expire_days(self, telegram_id: int, days: int) -> None:
        settings = await self.get_settings(telegram_id)
        settings.expire_days = days

    # ------------------------------------------------------------------ #
    # State
    # ------------------------------------------------------------------ #
    async def get_state(self, account_id: str, telegram_id: int) -> AlertState:
        tid = int(telegram_id)
        stmt = select(AlertState).where(AlertState.account_id == account_id)
        state = (await self.session.execute(stmt)).scalar_one_or_none()
        if state is None:
            await self._atomic_insert_ignore(
                AlertState,
                ["account_id"],
                {"account_id": account_id, "telegram_id": tid},
            )
            state = (await self.session.execute(stmt)).scalar_one_or_none()
            if state is None:
                state = AlertState(account_id=account_id, telegram_id=tid)
        elif state.telegram_id != tid:
            state.telegram_id = tid
            await self.session.flush()
        return state
