"""Repository for runtime-editable store settings (key/value)."""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AppSetting


class AppSettingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, key: str) -> str | None:
        result = await self.session.execute(
            select(AppSetting).where(AppSetting.key == key)
        )
        setting = result.scalar_one_or_none()
        return setting.value if setting else None

    async def set(self, key: str, value: str) -> None:
        dialect_name = self.session.bind.dialect.name if self.session.bind else ""
        if dialect_name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            stmt = pg_insert(AppSetting).values(key=key, value=value).on_conflict_do_update(
                index_elements=["key"],
                set_={"value": value},
            )
            await self.session.execute(stmt)
        elif dialect_name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert
            stmt = sqlite_insert(AppSetting).values(key=key, value=value).on_conflict_do_update(
                index_elements=["key"],
                set_={"value": value},
            )
            await self.session.execute(stmt)
        else:
            result = await self.session.execute(
                select(AppSetting).where(AppSetting.key == key)
            )
            setting = result.scalar_one_or_none()
            if setting is None:
                self.session.add(AppSetting(key=key, value=value))
            else:
                setting.value = value
        await self.session.flush()

    async def set_many(self, values: dict[str, str]) -> None:
        """Persist multiple runtime setting key/value pairs in order."""
        for key, value in values.items():
            await self.set(str(key), str(value))

    async def all(self) -> dict[str, str]:
        result = await self.session.execute(select(AppSetting))
        return {s.key: s.value for s in result.scalars().all()}
