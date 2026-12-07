"""Repository for wallet balances and card-to-card top-up requests."""
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Topup, Wallet
from bot.db.repositories.user_repo import UserRepository


class WalletRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    # ------------------------------------------------------------------ #
    # Wallet
    # ------------------------------------------------------------------ #
    async def get_wallet(self, telegram_id: int) -> Wallet:
        result = await self.session.execute(
            select(Wallet).where(Wallet.telegram_id == telegram_id)
        )
        wallet = result.scalar_one_or_none()
        if wallet is None:
            await UserRepository(self.session).ensure_exists(telegram_id)
            wallet = Wallet(telegram_id=telegram_id, balance=0)
            self.session.add(wallet)
            try:
                async with self.session.begin_nested():
                    await self.session.flush()
            except IntegrityError:
                result = await self.session.execute(
                    select(Wallet).where(Wallet.telegram_id == telegram_id)
                )
                wallet = result.scalar_one_or_none()
        return wallet

    async def get_balance(self, telegram_id: int) -> int:
        wallet = await self.get_wallet(telegram_id)
        return wallet.balance if wallet else 0

    async def add_balance_atomic(self, telegram_id: int, amount: int) -> int:
        """Atomic credit that never loses concurrent updates.

        Returns the new balance.
        """
        await UserRepository(self.session).ensure_exists(telegram_id)
        row = await self.session.execute(
            text(
                "INSERT INTO wallets (telegram_id, balance) VALUES (:t, :a) "
                "ON CONFLICT (telegram_id) DO UPDATE SET balance = wallets.balance + :a "
                "RETURNING balance"
            ),
            {"t": telegram_id, "a": amount},
        )
        await self.session.flush()
        return int(row.scalar_one())

    async def debit_atomic(self, telegram_id: int, amount: int) -> int | None:
        """Atomically deduct amount if balance >= amount; returns new balance or None."""
        amt = max(0, int(amount or 0))
        if amt <= 0:
            return await self.get_balance(telegram_id)
        await self.get_wallet(telegram_id)
        row = await self.session.execute(
            text(
                "UPDATE wallets SET balance = balance - :a "
                "WHERE telegram_id = :t AND balance >= :a "
                "RETURNING balance"
            ),
            {"t": telegram_id, "a": amt},
        )
        new_bal = row.scalar_one_or_none()
        await self.session.flush()
        return int(new_bal) if new_bal is not None else None

    async def adjust_balance_atomic(self, telegram_id: int, amount: int) -> int:
        """Atomic +/- (floor at 0). Returns the new balance."""
        await UserRepository(self.session).ensure_exists(telegram_id)
        row = await self.session.execute(
            text(
                "INSERT INTO wallets (telegram_id, balance) VALUES (:t, :b) "
                "ON CONFLICT (telegram_id) DO UPDATE SET "
                "balance = CASE WHEN wallets.balance + :a < 0 THEN 0 ELSE wallets.balance + :a END "
                "RETURNING balance"
            ),
            {"t": telegram_id, "a": amount, "b": max(0, amount)},
        )
        await self.session.flush()
        return int(row.scalar_one())

    async def claim_topup(self, topup_id: int, approved: bool) -> Topup | None:
        """Atomically move a top-up from pending -> decided.

        Returns the Topup on success, None if it was already decided
        (prevents double-credit when two admins click at once).
        """
        status = "approved" if approved else "rejected"
        now = datetime.now(timezone.utc)
        row = await self.session.execute(
            text(
                "UPDATE topups SET status = :s, decided_at = :now "
                "WHERE id = :i AND status = 'pending' RETURNING id"
            ),
            {"s": status, "now": now, "i": topup_id},
        )
        claimed = row.scalar_one_or_none()
        await self.session.flush()
        if claimed is None:
            return None
        topup = await self.get_topup(topup_id)
        if topup:
            await self.session.refresh(topup)
        if topup and not approved and topup.receipt_hash and not topup.receipt_hash.startswith("rej:"):
            # Release the unique raw fingerprint on rejection so rejected screenshots can be retried.
            topup.receipt_hash = f"rej:{topup.id}:{topup.receipt_hash}"[:128]
            await self.session.flush()
        return topup

    # ------------------------------------------------------------------ #
    # Top-ups
    # ------------------------------------------------------------------ #
    async def create_topup(
        self,
        telegram_id: int,
        amount: int,
        receipt_hash: str | None = None,
        receipt_photo_id: str | None = None,
    ) -> Topup:
        topup = Topup(
            telegram_id=telegram_id,
            amount=amount,
            receipt_hash=receipt_hash,
            receipt_photo_id=receipt_photo_id,
        )
        self.session.add(topup)
        await self.session.flush()  # populates topup.id
        return topup

    async def receipt_exists(self, receipt_hash: str) -> bool:
        """True if this receipt fingerprint belongs to an active/approved top-up."""
        if not receipt_hash:
            return False
        from sqlalchemy import or_
        result = await self.session.execute(
            select(Topup).where(
                Topup.status != "rejected",
                or_(
                    Topup.receipt_hash == receipt_hash,
                    Topup.receipt_hash.like(f"{receipt_hash}|%"),
                    Topup.receipt_hash.like(f"%|{receipt_hash}"),
                ),
            ).limit(1)
        )
        return result.scalar_one_or_none() is not None

    async def get_topup(self, topup_id: int) -> Topup | None:
        result = await self.session.execute(
            select(Topup).where(Topup.id == topup_id)
        )
        return result.scalar_one_or_none()

    async def pending_count(self, telegram_id: int) -> int:
        result = await self.session.execute(
            select(func.count(Topup.id)).where(
                Topup.telegram_id == telegram_id, Topup.status == "pending"
            )
        )
        return int(result.scalar_one() or 0)

    async def count_pending_topups(self) -> int:
        result = await self.session.execute(
            select(func.count(Topup.id)).where(Topup.status == "pending")
        )
        return int(result.scalar_one() or 0)

    async def list_pending_topups(
        self, *, limit: int | None = None, offset: int = 0
    ) -> list[Topup]:
        stmt = (
            select(Topup)
            .where(Topup.status == "pending")
            .order_by(Topup.id.desc())
        )
        if offset > 0:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(max(1, limit))
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def cancel_pending(self, topup_id: int) -> None:
        """Remove an orphan pending top-up (e.g. admin delivery failed)."""
        topup = await self.get_topup(topup_id)
        if topup is not None and topup.status == "pending":
            await self.session.delete(topup)
            await self.session.flush()

    async def list_for_user(self, telegram_id: int, limit: int = 10) -> list[Topup]:
        result = await self.session.execute(
            select(Topup)
            .where(Topup.telegram_id == telegram_id)
            .order_by(Topup.id.desc())
            .limit(limit)
        )
        return list(result.scalars().all())

    async def topup_stats(self, since: datetime | None = None) -> tuple[int, int]:
        """Returns (count_approved, total_approved_amount) since given timestamp."""
        stmt = select(
            func.count(Topup.id),
            func.coalesce(func.sum(Topup.amount), 0),
        ).where(Topup.status == "approved")
        if since is not None:
            stmt = stmt.where(Topup.decided_at >= since)
        result = await self.session.execute(stmt)
        count, total = result.one()
        return int(count), int(total)
