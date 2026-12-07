"""Repository for discount / promo coupons."""
import logging
from datetime import datetime, timezone

from sqlalchemy import case, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Coupon, CouponUsage

logger = logging.getLogger(__name__)


class CouponRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        code: str,
        discount_percent: int = 0,
        discount_amount: int = 0,
        max_uses: int = 0,
        expires_at: datetime | None = None,
        kind: str = "discount",
        bound_telegram_id: int | None = None,
    ) -> Coupon:
        coupon = Coupon(
            code=code.strip().upper(),
            kind=kind,
            bound_telegram_id=bound_telegram_id,
            discount_percent=discount_percent or 0,
            discount_amount=discount_amount or 0,
            max_uses=max_uses or 0,
            expires_at=expires_at,
            is_active=True,
        )
        self.session.add(coupon)
        await self.session.flush()
        return coupon

    async def get_by_code(self, code: str) -> Coupon | None:
        clean = code.strip().upper()
        result = await self.session.execute(
            select(Coupon).where(Coupon.code == clean)
        )
        return result.scalar_one_or_none()

    async def get_by_id(self, coupon_id: int) -> Coupon | None:
        result = await self.session.execute(
            select(Coupon).where(Coupon.id == coupon_id)
        )
        return result.scalar_one_or_none()

    async def list_all(self, include_expired: bool = False) -> list[Coupon]:
        result = await self.session.execute(
            select(Coupon).order_by(Coupon.id.desc())
        )
        coupons = list(result.scalars().all())
        if not include_expired:
            now_utc = datetime.now(timezone.utc)
            valid = []
            for c in coupons:
                if c.expires_at:
                    exp = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=timezone.utc)
                    if exp <= now_utc:
                        continue
                valid.append(c)
            return valid
        return coupons

    async def toggle_active(self, coupon: int | Coupon) -> bool:
        if isinstance(coupon, int):
            c = await self.get_by_id(coupon)
        else:
            c = coupon
        if c:
            c.is_active = not c.is_active
            await self.session.flush()
            return c.is_active
        return False

    async def delete(self, coupon: int | Coupon) -> None:
        if isinstance(coupon, int):
            c = await self.get_by_id(coupon)
        else:
            c = coupon
        if c:
            await self.session.delete(c)
            await self.session.flush()

    async def has_user_used(self, coupon_id: int, telegram_id: int) -> bool:
        result = await self.session.execute(
            select(func.count(CouponUsage.id)).where(
                CouponUsage.coupon_id == coupon_id,
                CouponUsage.telegram_id == telegram_id,
            )
        )
        return int(result.scalar_one()) > 0

    async def record_usage(
        self,
        coupon: int | Coupon,
        telegram_id: int,
        order_id: int | None = None,
        discount_applied: int = 0,
    ) -> CouponUsage:
        if isinstance(coupon, Coupon):
            coupon_obj = coupon
        else:
            coupon_obj = await self.get_by_id(coupon)

        code_str = getattr(coupon_obj, "code", None) or (coupon if isinstance(coupon, (str, int)) else "unknown")
        masked_code = f"{code_str[:4]}***" if code_str else "***"
        if coupon_obj:
            if getattr(coupon_obj, "kind", "discount") == "voucher":
                return None
            if not getattr(coupon_obj, "is_active", False):
                logger.warning("Coupon %s is inactive; usage rejected", masked_code)
                return None
            now_utc = datetime.now(timezone.utc)
            if coupon_obj.expires_at:
                exp = coupon_obj.expires_at if coupon_obj.expires_at.tzinfo else coupon_obj.expires_at.replace(tzinfo=timezone.utc)
                if exp <= now_utc:
                    logger.warning("Coupon %s expired at %s; usage rejected", masked_code, exp)
                    return None
            bound_tid = getattr(coupon_obj, "bound_telegram_id", None)
            if bound_tid is not None and int(bound_tid) != int(telegram_id):
                logger.warning(
                    "Coupon %s ownership mismatch: bound=%s caller=%s",
                    masked_code, bound_tid, telegram_id,
                )
                return None
        try:
            async with self.session.begin_nested():
                if coupon_obj:
                    now_utc = datetime.now(timezone.utc)
                    # Atomic conditional increment: never exceeds max_uses, never accepts inactive/expired coupons.
                    # synchronize_session="fetch" keeps the identity-map Coupon in sync so
                    # later validate_coupon() reads within the same session see the truth.
                    res = await self.session.execute(
                        update(Coupon)
                        .where(
                            Coupon.id == coupon_obj.id,
                            Coupon.is_active.is_(True),
                            or_(
                                Coupon.expires_at.is_(None),
                                Coupon.expires_at > now_utc,
                            ),
                            or_(
                                Coupon.max_uses.is_(None),
                                Coupon.max_uses == 0,
                                Coupon.used_count < Coupon.max_uses,
                            ),
                        )
                        .values(used_count=Coupon.used_count + 1)
                        .execution_options(synchronize_session="fetch"),
                    )
                    if res.rowcount == 0:
                        logger.warning("Coupon %s reached max_uses concurrently, usage not recorded", masked_code)
                        return None

                usage = CouponUsage(
                    coupon_id=coupon_obj.id if coupon_obj else (coupon if isinstance(coupon, int) else None),
                    telegram_id=telegram_id,
                    order_id=order_id,
                    discount_applied=discount_applied,
                )
                self.session.add(usage)
                await self.session.flush()
        except IntegrityError:
            logger.warning(
                "Coupon %s duplicate usage prevented for user %s",
                masked_code,
                telegram_id,
            )
            return None
        return usage

    async def release_usage(
        self,
        coupon_id: int,
        telegram_id: int,
        usage_id: int | None = None,
    ) -> None:
        """Release a previously recorded coupon usage on purchase failure."""
        await self.session.execute(
            update(Coupon)
            .where(Coupon.id == coupon_id, Coupon.used_count > 0)
            .values(used_count=Coupon.used_count - 1)
        )
        if usage_id:
            await self.session.execute(
                delete(CouponUsage).where(CouponUsage.id == usage_id)
            )
        else:
            await self.session.execute(
                delete(CouponUsage).where(
                    CouponUsage.coupon_id == coupon_id,
                    CouponUsage.telegram_id == telegram_id,
                )
            )

    async def get_usages(self, coupon_id: int) -> list[CouponUsage]:
        """List all usages of a coupon ordered by most recent."""
        result = await self.session.execute(
            select(CouponUsage)
            .where(CouponUsage.coupon_id == coupon_id)
            .order_by(CouponUsage.id.desc())
        )
        return list(result.scalars().all())

    async def validate_coupon(
        self, code: str, telegram_id: int, price: int = 0
    ) -> tuple[bool, str | None, int]:
        """Validate coupon. Returns (is_valid, error_code, discount_amount)."""
        coupon = await self.get_by_code(code)
        if coupon is None:
            return False, "coupon_not_found", 0
        if getattr(coupon, "kind", "discount") == "voucher":
            return False, "coupon_is_voucher", 0
        bound_tid = getattr(coupon, "bound_telegram_id", None)
        if bound_tid is not None and int(bound_tid) != int(telegram_id):
            return False, "coupon_not_yours", 0
        if not coupon.is_active:
            return False, "coupon_inactive", 0
        if coupon.expires_at:
            exp = coupon.expires_at if coupon.expires_at.tzinfo else coupon.expires_at.replace(tzinfo=timezone.utc)
            if exp < datetime.now(timezone.utc):
                return False, "coupon_expired", 0
        if coupon.max_uses and coupon.max_uses > 0 and coupon.used_count >= coupon.max_uses:
            return False, "coupon_limit_reached", 0
        if await self.has_user_used(coupon.id, telegram_id):
            return False, "coupon_already_used", 0

        # Calculate discount amount
        pct = max(0, min(100, int(coupon.discount_percent or 0)))
        amt = max(0, int(coupon.discount_amount or 0))
        if pct > 0:
            discount = int(price * pct / 100) if price > 0 else 0
        else:
            discount = amt
        if price > 0:
            discount = min(discount, price)

        return True, None, discount

    async def redeem_credit_voucher(
        self, code: str, telegram_id: int
    ) -> tuple[bool, int, str]:
        """Redeem a credit/gift voucher to the user's wallet atomically."""
        clean_code = code.strip().upper()
        stmt = select(Coupon).where(Coupon.code == clean_code)
        bind = self.session.get_bind()
        if not (bind and bind.dialect.name == "sqlite"):
            stmt = stmt.with_for_update()
        res = await self.session.execute(stmt)
        coupon = res.scalar_one_or_none()
        if not coupon:
            return False, 0, "کد شارژ وارد شده نامعتبر است."
        if getattr(coupon, "kind", "discount") != "voucher":
            return False, 0, "این کد مربوط به تخفیف خرید از فروشگاه است و قابلیت شارژ مستقیم کیف‌پول ندارد."
        bound_tid = getattr(coupon, "bound_telegram_id", None)
        if bound_tid is not None and int(bound_tid) != int(telegram_id):
            return False, 0, "این کد شارژ اختصاصاً برای کاربر دیگری صادر شده است."
        if not coupon.is_active:
            return False, 0, "این کد شارژ غیرفعال شده است."
        now_utc = datetime.now(timezone.utc)
        if coupon.expires_at:
            exp = coupon.expires_at if coupon.expires_at.tzinfo else coupon.expires_at.replace(tzinfo=timezone.utc)
            if exp <= now_utc:
                return False, 0, "مهلت استفاده از این کد شارژ به پایان رسیده است."
        if coupon.max_uses > 0 and coupon.used_count >= coupon.max_uses:
            return False, 0, "سقف مجاز استفاده از این کد شارژ تکمیل شده است."
        if await self.has_user_used(coupon.id, telegram_id):
            return False, 0, "شما قبلاً از این کد شارژ استفاده کرده‌اید."

        credit_amount = coupon.discount_amount
        if credit_amount <= 0 or (coupon.discount_percent or 0) > 0:
            return False, 0, "این کد تخفیف خرید است و اعتباری نمی‌باشد."

        # Atomic usage count update + duplicate-usage insert wrapped in a savepoint so IntegrityError stays clean
        try:
            async with self.session.begin_nested():
                if coupon.max_uses and coupon.max_uses > 0:
                    upd_stmt = (
                        update(Coupon)
                        .where(
                            Coupon.id == coupon.id,
                            Coupon.used_count < coupon.max_uses,
                        )
                        .values(
                            used_count=Coupon.used_count + 1,
                            is_active=case(
                                (Coupon.used_count + 1 >= coupon.max_uses, False),
                                else_=Coupon.is_active,
                            ),
                        )
                        .execution_options(synchronize_session="fetch")
                    )
                    upd_res = await self.session.execute(upd_stmt)
                    if upd_res.rowcount == 0:
                        return False, 0, "سقف مجاز استفاده از این کد شارژ تکمیل شده است."
                else:
                    upd_stmt = (
                        update(Coupon)
                        .where(Coupon.id == coupon.id)
                        .values(used_count=Coupon.used_count + 1)
                        .execution_options(synchronize_session="fetch")
                    )
                    await self.session.execute(upd_stmt)

                usage = CouponUsage(
                    coupon_id=coupon.id,
                    telegram_id=telegram_id,
                    order_id=None,
                    discount_applied=credit_amount,
                )
                self.session.add(usage)
                await self.session.flush()
        except IntegrityError:
            return False, 0, "شما قبلاً از این کد شارژ استفاده کرده‌اید."

        from bot.db.repositories.wallet_repo import WalletRepository
        wallet_repo = WalletRepository(self.session)
        await wallet_repo.add_balance_atomic(
            telegram_id,
            credit_amount,
            reason="voucher_redeem",
            reference=f"voucher:{coupon.code}",
            idempotency_key=f"voucher:{coupon.id}:{telegram_id}",
        )
        await self.session.flush()

        return True, credit_amount, f"کیف پول شما با موفقیت به مبلغ {credit_amount:,} تومان شارژ گردید."

    async def batch_generate_vouchers(
        self,
        count: int,
        amount: int,
        prefix: str = "GIFT-",
        max_uses: int = 1,
        expires_at: datetime | None = None,
    ) -> list[str]:
        """Generate a series of unique credit/gift vouchers."""
        import secrets
        if amount <= 0:
            return []
        generated_codes = []
        clean_prefix = (prefix.strip().upper() or "GIFT-")
        for _ in range(max(1, min(count, 500))):
            code = f"{clean_prefix}{secrets.token_hex(4).upper()}"
            coupon = Coupon(
                code=code,
                kind="voucher",
                discount_percent=0,
                discount_amount=amount,
                max_uses=max(1, max_uses),
                expires_at=expires_at,
                is_active=True,
            )
            self.session.add(coupon)
            generated_codes.append(code)
        await self.session.flush()
        return generated_codes
