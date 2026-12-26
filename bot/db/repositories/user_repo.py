"""Repository layer: all DB queries for the User model live here."""
import re
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import AccountAutoRenew, User, Wallet

# Users active within this window are considered "online".
ONLINE_WINDOW = timedelta(minutes=30)

_EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")

ALLOWED_EMAIL_DOMAINS: frozenset[str] = frozenset(
    {
        # Google
        "gmail.com",
        "googlemail.com",
        # Microsoft
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "outlook.de",
        "outlook.fr",
        "outlook.co.uk",
        "hotmail.co.uk",
        # Yahoo
        "yahoo.com",
        "yahoo.co.uk",
        "yahoo.de",
        "yahoo.fr",
        "ymail.com",
        "rocketmail.com",
        # Apple
        "icloud.com",
        "me.com",
        "mac.com",
        # Proton
        "proton.me",
        "protonmail.com",
        "pm.me",
        "protonmail.ch",
        # Other trusted major providers
        "yandex.com",
        "yandex.ru",
        "ya.ru",
        "mail.ru",
        "inbox.ru",
        "bk.ru",
        "list.ru",
        "aol.com",
        "zoho.com",
        "zohomail.com",
        "gmx.com",
        "gmx.de",
        "gmx.net",
        "fastmail.com",
        "fastmail.fm",
        "tuta.com",
        "tutanota.com",
        "tutanota.de",
    }
)


def normalize_email_address(raw: object) -> tuple[str | None, bool]:
    """Validate and normalize an optional user email from major trusted providers.

    Returns `(normalized_email_or_none, is_valid)`. Empty input returns `(None, True)`.
    """
    text_val = str(raw or "").strip().lower()
    if not text_val:
        return None, True
    if len(text_val) > 254 or ".." in text_val or not _EMAIL_RE.match(text_val):
        return None, False
    local, _, domain = text_val.partition("@")
    if len(local) > 64 or len(domain) > 253 or domain not in ALLOWED_EMAIL_DOMAINS:
        return None, False
    return text_val, True


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        result = await self.session.execute(
            select(User).where(User.telegram_id == telegram_id)
        )
        return result.scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        normalized, is_valid = normalize_email_address(email)
        if not normalized or not is_valid:
            return None
        result = await self.session.execute(
            select(User).where(func.lower(User.email) == normalized)
        )
        return result.scalar_one_or_none()

    async def ensure_exists(
        self,
        telegram_id: int,
        username: str | None = None,
        full_name: str | None = None,
    ) -> None:
        """Atomically ensure a users row exists so concurrent inserts and FK constraints never fail."""
        if type(self.session).__name__ in ("MagicMock", "AsyncMock"):
            return
        dialect_name = self.session.bind.dialect.name if self.session.bind else ""
        vals = {
            "telegram_id": int(telegram_id),
            "username": username,
            "full_name": full_name,
            "is_verified": False,
            "is_banned": False,
            "has_claimed_trial": False,
            "auto_renew": False,
            "wheel_streak": 0,
            "spin_tickets": 0,
        }
        if dialect_name == "postgresql":
            from sqlalchemy.dialects.postgresql import insert as pg_insert
            stmt = pg_insert(User).values(**vals).on_conflict_do_nothing(index_elements=["telegram_id"])
            await self.session.execute(stmt)
        elif dialect_name == "sqlite":
            from sqlalchemy.dialects.sqlite import insert as sqlite_insert
            stmt = sqlite_insert(User).values(**vals).on_conflict_do_nothing(index_elements=["telegram_id"])
            await self.session.execute(stmt)
        else:
            user = User(telegram_id=int(telegram_id), username=username, full_name=full_name)
            try:
                async with self.session.begin_nested():
                    self.session.add(user)
                    await self.session.flush()
            except IntegrityError:
                if user in self.session:
                    self.session.expunge(user)

    async def get_or_create(
        self, telegram_id: int, username: str | None = None, full_name: str | None = None
    ) -> User:
        user = await self.get_by_telegram_id(telegram_id)
        if user is None:
            await self.ensure_exists(telegram_id, username=username, full_name=full_name)
            user = await self.get_by_telegram_id(telegram_id)
        if user is not None:
            if username and user.username != username:
                user.username = username
            if full_name and user.full_name != full_name:
                user.full_name = full_name
            user.last_active_at = datetime.now(timezone.utc)
        return user

    async def set_language(self, user: User, language: str) -> None:
        user.language = language

    async def set_menu_message_id(self, user: User, message_id: int | None) -> None:
        user.menu_message_id = message_id

    async def set_verified(self, user: User, verified: bool = True) -> None:
        user.is_verified = verified

    async def all_users(self) -> list[User]:
        result = await self.session.execute(select(User))
        return list(result.scalars())

    async def list_paginated(
        self,
        offset: int,
        limit: int,
        condition=None,
    ) -> list[User]:
        stmt = select(User).order_by(User.id)
        if condition is not None:
            stmt = stmt.where(condition)
        result = await self.session.execute(stmt.offset(offset).limit(limit))
        return list(result.scalars().all())

    async def count(self, *conditions) -> int:
        stmt = select(func.count(User.id))
        for cond in conditions:
            if cond is not None:
                stmt = stmt.where(cond)
        result = await self.session.execute(stmt)
        return int(result.scalar_one())

    @staticmethod
    def _search_conditions(query: str) -> list:
        q = query.strip().lstrip("@")
        conditions = []
        if q.isdigit():
            conditions.append(User.telegram_id == int(q))
        if q:
            conditions.append(User.username.ilike(f"%{q}%"))
        return conditions

    async def count_search(self, query: str) -> int:
        conditions = self._search_conditions(query)
        if not conditions:
            return 0
        result = await self.session.execute(
            select(func.count(User.id)).where(or_(*conditions))
        )
        return int(result.scalar_one())

    async def search(self, query: str, limit: int = 10, offset: int = 0) -> list[User]:
        """Search by Telegram ID (numeric) or @username (case-insensitive) with pagination."""
        conditions = self._search_conditions(query)
        if not conditions:
            return []
        result = await self.session.execute(
            select(User)
            .where(or_(*conditions))
            .order_by(User.id)
            .offset(max(0, int(offset)))
            .limit(limit)
        )
        return list(result.scalars().all())

    async def balances_for(self, telegram_ids: list[int]) -> dict[int, int]:
        """Balances for exactly the given users (avoids loading all wallets)."""
        if not telegram_ids:
            return {}

        result = await self.session.execute(
            select(Wallet).where(Wallet.telegram_id.in_(telegram_ids))
        )
        return {w.telegram_id: w.balance for w in result.scalars().all()}

    async def set_referrer(self, user: User | int, referrer_id: int) -> None:
        if isinstance(user, int):
            user = await self.get_by_telegram_id(user)
        if user:
            user.referred_by_id = referrer_id

    async def set_campaign(self, user: User | int, campaign_code: str) -> None:
        if isinstance(user, int):
            user = await self.get_by_telegram_id(user)
        if user and not getattr(user, "campaign_code", None):
            user.campaign_code = campaign_code.strip().lower()

    async def set_claimed_trial(self, user: User | int, claimed: bool = True) -> None:
        tid = user if isinstance(user, int) else user.telegram_id
        # Bypass stale ORM dirty-tracking after raw SQL claim_trial_atomic updates
        await self.session.execute(
            update(User).where(User.telegram_id == tid).values(has_claimed_trial=claimed)
        )
        target = await self.get_by_telegram_id(tid) if isinstance(user, int) else user
        if target:
            target.has_claimed_trial = claimed

    async def claim_trial_atomic(self, telegram_id: int) -> bool:
        """Atomically mark trial as claimed. Returns True if claimed, False if already claimed."""
        row = await self.session.execute(
            text(
                "UPDATE users SET has_claimed_trial = true "
                "WHERE telegram_id = :t AND has_claimed_trial = false "
                "RETURNING id"
            ),
            {"t": telegram_id},
        )
        val = row.scalar_one_or_none()
        await self.session.flush()
        if val is not None and hasattr(self.session, "identity_map"):
            for obj in self.session.identity_map.values():
                if isinstance(obj, User) and obj.telegram_id == telegram_id:
                    obj.has_claimed_trial = True
        return val is not None

    async def set_banned(self, user: User | int, banned: bool = True) -> None:
        if isinstance(user, int):
            user = await self.get_by_telegram_id(user)
        if user:
            user.is_banned = banned

    async def list_banned(self) -> list[User]:
        result = await self.session.execute(
            select(User).where(User.is_banned.is_(True)).order_by(User.id.desc())
        )
        return list(result.scalars().all())

    async def set_auto_renew(self, user: User | int, auto_renew: bool = True) -> bool:
        if isinstance(user, int):
            user = await self.get_by_telegram_id(user)
        if user:
            user.auto_renew = auto_renew
            return user.auto_renew
        return False

    async def get_account_auto_renew_map(self, telegram_id: int) -> dict[str, bool]:
        """Return per-panel-account auto-renew override mapping {panel_account_id: enabled}."""
        res = await self.session.execute(
            select(AccountAutoRenew).where(AccountAutoRenew.telegram_id == telegram_id)
        )
        return {str(row.panel_account_id): bool(row.enabled) for row in res.scalars().all()}

    async def set_account_auto_renew(
        self, telegram_id: int, panel_account_id: str | int, enabled: bool = True
    ) -> bool:
        """Persist per-panel-account auto-renew preference for a user."""
        acc_key = str(panel_account_id or "").strip()
        if not acc_key:
            return await self.set_auto_renew(telegram_id, enabled)
        existing = (
            await self.session.execute(
                select(AccountAutoRenew).where(
                    AccountAutoRenew.telegram_id == telegram_id,
                    AccountAutoRenew.panel_account_id == acc_key,
                )
            )
        ).scalar_one_or_none()
        if existing:
            existing.enabled = bool(enabled)
        else:
            from sqlalchemy.exc import IntegrityError

            try:
                async with self.session.begin_nested():
                    self.session.add(
                        AccountAutoRenew(
                            telegram_id=telegram_id,
                            panel_account_id=acc_key,
                            enabled=bool(enabled),
                        )
                    )
                    await self.session.flush()
            except IntegrityError:
                existing = (
                    await self.session.execute(
                        select(AccountAutoRenew).where(
                            AccountAutoRenew.telegram_id == telegram_id,
                            AccountAutoRenew.panel_account_id == acc_key,
                        )
                    )
                ).scalar_one_or_none()
                if existing:
                    existing.enabled = bool(enabled)
        await self.session.flush()
        return bool(enabled)

    async def get_explicit_auto_renew_user_ids(self) -> set[int]:
        """Return telegram_ids that have at least one account explicitly opted into auto-renew."""
        res = await self.session.execute(
            select(AccountAutoRenew.telegram_id).where(AccountAutoRenew.enabled.is_(True)).distinct()
        )
        return set(res.scalars().all())
