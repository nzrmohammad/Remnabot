"""Repository for the admin action audit log."""
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AdminLog


class AdminLogRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def log(self, admin_id: int, action: str, detail: str | None = None, target_user_id: int | None = None) -> None:
        if target_user_id is None and detail:
            import re
            m = re.search(r"(?:target_id=|user_id=|کاربر\s+)(\d+)", detail)
            if m:
                try:
                    target_user_id = int(m.group(1))
                except (ValueError, TypeError):
                    pass
        self.session.add(AdminLog(admin_id=admin_id, action=action, detail=detail, target_user_id=target_user_id))
        await self.session.flush()

    async def recent(self, limit: int = 15) -> list[AdminLog]:
        result = await self.session.execute(
            select(AdminLog).order_by(AdminLog.id.desc()).limit(limit)
        )
        return list(result.scalars().all())

    async def search_logs(
        self,
        *,
        action: str | None = None,
        admin_id: int | None = None,
        target_user_id: int | None = None,
        query: str | None = None,
        limit: int = 40,
        offset: int = 0,
    ) -> tuple[list[AdminLog], int, list[str]]:
        """Return filtered paginated AdminLog rows, total count, and distinct action list."""
        conds = []
        if action:
            conds.append(AdminLog.action == action.strip())
        if admin_id is not None:
            conds.append(AdminLog.admin_id == int(admin_id))
        if target_user_id is not None:
            conds.append(AdminLog.target_user_id == int(target_user_id))
        if query:
            q_clean = query.strip()
            like_pat = f"%{q_clean}%"
            q_parts = [AdminLog.action.ilike(like_pat), AdminLog.detail.ilike(like_pat)]
            if q_clean.lstrip("-").isdigit():
                q_num = int(q_clean)
                q_parts.append(AdminLog.admin_id == q_num)
                q_parts.append(AdminLog.target_user_id == q_num)
            conds.append(or_(*q_parts))

        base_stmt = select(AdminLog)
        count_stmt = select(func.count()).select_from(AdminLog)
        if conds:
            base_stmt = base_stmt.where(*conds)
            count_stmt = count_stmt.where(*conds)

        total = int((await self.session.execute(count_stmt)).scalar() or 0)
        rows = list(
            (
                await self.session.execute(
                    base_stmt.order_by(AdminLog.created_at.desc(), AdminLog.id.desc())
                    .offset(max(0, int(offset)))
                    .limit(max(1, min(100, int(limit))))
                )
            ).scalars().all()
        )
        actions_res = await self.session.execute(
            select(AdminLog.action).distinct().order_by(AdminLog.action.asc())
        )
        actions = [str(a) for a in actions_res.scalars().all() if a]
        return rows, total, actions
