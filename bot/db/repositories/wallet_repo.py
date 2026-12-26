"""Repository for wallet balances and card-to-card top-up requests."""
import inspect
from datetime import datetime, timezone

from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Topup, Wallet, WalletLedger
from bot.db.repositories.user_repo import UserRepository


class WalletRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def _record_ledger(
        self,
        telegram_id: int,
        amount: int,
        balance_after: int,
        *,
        reason: str,
        reference: str | None = None,
        idempotency_key: str | None = None,
        note: str | None = None,
    ) -> WalletLedger | None:
        """Append an immutable entry to wallet_ledger inside the current transaction."""
        delta = int(amount or 0)
        if delta == 0:
            return None
        entry = WalletLedger(
            telegram_id=int(telegram_id),
            amount=delta,
            balance_after=int(balance_after),
            reason=str(reason or "wallet_tx")[:48],
            reference=str(reference)[:128] if reference else None,
            idempotency_key=str(idempotency_key)[:128] if idempotency_key else None,
            note=str(note)[:256] if note else None,
        )
        add_res = self.session.add(entry)
        if inspect.isawaitable(add_res):
            await add_res
        await self.session.flush()
        return entry

    async def reconcile_user_wallet(self, telegram_id: int) -> dict[str, int]:
        """Compare stored Wallet.balance against SUM(wallet_ledger.amount) for a user."""
        cur_bal = await self.get_balance(telegram_id)
        sum_row = await self.session.execute(
            select(func.coalesce(func.sum(WalletLedger.amount), 0)).where(
                WalletLedger.telegram_id == int(telegram_id)
            )
        )
        ledger_sum = int(sum_row.scalar_one() or 0)
        return {
            "wallet_balance": int(cur_bal),
            "ledger_sum": ledger_sum,
            "delta": int(cur_bal) - ledger_sum,
        }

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
            dialect_name = (
                self.session.bind.dialect.name
                if type(self.session).__name__ not in ("MagicMock", "AsyncMock") and self.session.bind
                else ""
            )
            if dialect_name == "postgresql":
                from sqlalchemy.dialects.postgresql import insert as pg_insert
                await self.session.execute(
                    pg_insert(Wallet)
                    .values(telegram_id=telegram_id, balance=0)
                    .on_conflict_do_nothing(index_elements=["telegram_id"])
                )
            elif dialect_name == "sqlite":
                from sqlalchemy.dialects.sqlite import insert as sqlite_insert
                await self.session.execute(
                    sqlite_insert(Wallet)
                    .values(telegram_id=telegram_id, balance=0)
                    .on_conflict_do_nothing(index_elements=["telegram_id"])
                )
            else:
                wallet = Wallet(telegram_id=telegram_id, balance=0)
                try:
                    async with self.session.begin_nested():
                        self.session.add(wallet)
                        await self.session.flush()
                    return wallet
                except IntegrityError:
                    if wallet in self.session:
                        self.session.expunge(wallet)
            result = await self.session.execute(
                select(Wallet).where(Wallet.telegram_id == telegram_id)
            )
            wallet = result.scalar_one_or_none()
        return wallet

    async def get_balance(self, telegram_id: int) -> int:
        wallet = await self.get_wallet(telegram_id)
        return wallet.balance if wallet else 0

    async def add_balance_atomic(
        self,
        telegram_id: int,
        amount: int,
        *,
        reason: str = "wallet_credit",
        reference: str | None = None,
        idempotency_key: str | None = None,
        note: str | None = None,
    ) -> int:
        """Atomic credit that never loses concurrent updates and appends wallet_ledger.

        Returns the new balance.
        """
        amt = int(amount or 0)
        if amt < 0:
            raise ValueError("add_balance_atomic requires non-negative amount; use debit_atomic for deductions.")
        if idempotency_key:
            dup = (
                await self.session.execute(
                    select(WalletLedger.id).where(WalletLedger.idempotency_key == str(idempotency_key)[:128]).limit(1)
                )
            ).scalar_one_or_none()
            if dup is not None:
                return await self.get_balance(telegram_id)
        await UserRepository(self.session).ensure_exists(telegram_id)
        row = await self.session.execute(
            text(
                "INSERT INTO wallets (telegram_id, balance) VALUES (:t, :a) "
                "ON CONFLICT (telegram_id) DO UPDATE SET balance = wallets.balance + :a "
                "RETURNING balance"
            ),
            {"t": telegram_id, "a": amt},
        )
        new_bal = int(row.scalar_one())
        await self._record_ledger(
            telegram_id,
            amt,
            new_bal,
            reason=reason,
            reference=reference,
            idempotency_key=idempotency_key,
            note=note,
        )
        await self.session.flush()
        return new_bal

    async def debit_atomic(
        self,
        telegram_id: int,
        amount: int,
        *,
        reason: str = "wallet_debit",
        reference: str | None = None,
        idempotency_key: str | None = None,
        note: str | None = None,
    ) -> int | None:
        """Atomically deduct amount if balance >= amount and append wallet_ledger; returns new balance or None."""
        amt = max(0, int(amount or 0))
        if amt <= 0:
            return await self.get_balance(telegram_id)
        if idempotency_key:
            dup = (
                await self.session.execute(
                    select(WalletLedger.id).where(WalletLedger.idempotency_key == str(idempotency_key)[:128]).limit(1)
                )
            ).scalar_one_or_none()
            if dup is not None:
                return await self.get_balance(telegram_id)
        row = await self.session.execute(
            text(
                "UPDATE wallets SET balance = balance - :a "
                "WHERE telegram_id = :t AND balance >= :a "
                "RETURNING balance"
            ),
            {"t": telegram_id, "a": amt},
        )
        new_bal = row.scalar_one_or_none()
        if new_bal is None:
            await self.session.flush()
            return None
        new_bal_int = int(new_bal)
        await self._record_ledger(
            telegram_id,
            -amt,
            new_bal_int,
            reason=reason,
            reference=reference,
            idempotency_key=idempotency_key,
            note=note,
        )
        await self.session.flush()
        return new_bal_int

    async def adjust_balance_atomic(
        self,
        telegram_id: int,
        amount: int,
        *,
        reason: str = "admin_adjust",
        reference: str | None = None,
        idempotency_key: str | None = None,
        note: str | None = None,
    ) -> int:
        """Atomic positive credit or non-overdraft deduction. Returns the new balance.

        Raises ValueError when deducting more than the current wallet balance.
        """
        amt = int(amount or 0)
        if amt < 0:
            new_bal = await self.debit_atomic(
                telegram_id,
                abs(amt),
                reason=reason,
                reference=reference,
                idempotency_key=idempotency_key,
                note=note,
            )
            if new_bal is None:
                raise ValueError("Insufficient wallet balance for deduction.")
            return new_bal
        return await self.add_balance_atomic(
            telegram_id,
            amt,
            reason=reason,
            reference=reference,
            idempotency_key=idempotency_key,
            note=note,
        )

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
