"""Automatic purchase flow: create/renew a panel user from wallet balance.

Decision logic (per the admin's choice):
- If the Telegram ID owns exactly ONE panel account  -> renew that account.
- If it owns MORE than one                          -> ask which one to renew.
- If it owns none (edge case)                       -> create a new account.

Crash safety: a `pending` order row is written BEFORE the panel call.
- Panel error            -> order marked `failed`, nothing charged.
- Panel ok + deduct ok   -> order marked `paid`.
- Crash in between       -> the reconcile job (`services/reconcile.py`)
  marks the stale `pending` order `failed` and notifies the admin, so a
  free service can never go unnoticed. Money is only ever deducted with
  an atomic `UPDATE ... WHERE balance >= price`.
Renewals always send `status="ACTIVE"` so accounts the expiry job
auto-disabled are reactivated on payment.
"""
import asyncio
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import case, func, select, update

from bot.db.models import Service, Wallet
from bot.db.repositories.order_repo import OrderRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import get_store_settings
from bot.services.formatting import ltr_frag
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)

GB = 1024 ** 3

TRAFFIC_STRATEGIES = ("NO_RESET", "DAY", "WEEK", "MONTH", "MONTH_ROLLING")


@dataclass
class PurchaseResult:
    ok: bool
    kind: str  # "success" | "insufficient" | "failed" | "needs_account" | "maintenance"
    subscription_url: str | None = None
    new_balance: int = 0
    panel_user_id: int | None = None
    panel_username: str | None = None
    accounts: list[dict] | None = None  # set when kind == "needs_account"
    order_id: int | None = None
    squad_changed: bool = False
    message: str | None = None


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _expire_from(days: int, base: datetime) -> datetime:
    if days <= 0:
        return datetime(2099, 12, 31, 23, 59, 59, tzinfo=timezone.utc)
    # Cap stacking: repeated renewals can't push past 3 years from now.
    computed = base + timedelta(days=days)
    cap = datetime.now(timezone.utc) + timedelta(days=1095)
    return min(computed, cap)


def _traffic_bytes(
    traffic_gb: int, current_limit: int = 0, strategy: str = "NO_RESET"
) -> int:
    """0 in the service means "unlimited" -> 0 bytes (unlimited) in the panel.

    NO_RESET accumulates (adds to the current limit); all periodic
    strategies (DAY/WEEK/MONTH/...) replace the limit with the new plan,
    otherwise the quota grows forever.
    """
    if traffic_gb <= 0:
        return 0
    if strategy == "NO_RESET":
        if current_limit <= 0:
            return traffic_gb * GB
        return current_limit + traffic_gb * GB
    return traffic_gb * GB


def _parse_expire(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _account_has_active_time(account: dict | None, now: datetime) -> bool:
    """Return True only if an existing panel account is non-deleted/active and not expired."""
    if account is None:
        return False
    status = str(account.get("status") or "").upper()
    if status in ("EXPIRED", "DELETED", "DISABLED"):
        return False
    exp = _parse_expire(account.get("expireAt"))
    return bool(exp is not None and exp > now)


async def _pick_username(remnawave: RemnawaveClient, telegram_id: int) -> str:
    """Generate a unique username for a new panel user (3-36 [a-zA-Z0-9_-])."""
    for _ in range(3):
        suffix = secrets.token_hex(2)  # 4 hex chars
        candidate = f"u{telegram_id}_{suffix}"
        existing = await remnawave.get_users_by_telegram_id(telegram_id) or []
        if not any(
            str(u.get("username", "")).lower() == candidate.lower()
            for u in existing
        ):
            return candidate
    return f"u{telegram_id}_{secrets.token_hex(2)}"


_user_purchase_locks: dict[int, asyncio.Lock] = {}


def _get_purchase_lock(telegram_id: int) -> asyncio.Lock:
    if len(_user_purchase_locks) > 2000:
        unlocked = [tid for tid, lock_obj in _user_purchase_locks.items() if not lock_obj.locked()]
        for tid in unlocked:
            _user_purchase_locks.pop(tid, None)
    if telegram_id not in _user_purchase_locks:
        _user_purchase_locks[telegram_id] = asyncio.Lock()
    return _user_purchase_locks[telegram_id]


def filter_active_panel_users(accounts: list[dict] | None) -> list[dict]:
    """Return deduplicated non-DELETED panel accounts preserving order."""
    if not accounts:
        return []
    seen: set[str] = set()
    active: list[dict] = []
    for acc in accounts:
        if str(acc.get("status", "")).upper() == "DELETED":
            continue
        aid = str(acc.get("id") or "").strip()
        if aid and aid in seen:
            continue
        if aid:
            seen.add(aid)
        active.append(acc)
    return active


_USERNAME_RE = re.compile(r"^[a-zA-Z0-9_]{3,32}$")


def validate_panel_username(raw_username: str | None) -> tuple[str | None, str | None]:
    """Validate optional user-supplied panel username; returns (cleaned, err_kind)."""
    if raw_username is None:
        return None, None
    cleaned = str(raw_username).strip()
    if not cleaned:
        return None, None
    if not _USERNAME_RE.match(cleaned):
        return None, "username_invalid"
    return cleaned, None


async def execute_purchase(
    remnawave: RemnawaveClient,
    session,
    service,
    telegram_id: int,
    chosen_account: dict | None = None,
    create_new: bool = False,
    discount_amount: int = 0,
    coupon_code: str | None = None,
    bot: Any = None,
    session_factory: Any = None,
    cache: Any = None,
    coupon_discount_amount: int | None = None,
    custom_username: str | None = None,
) -> PurchaseResult:
    """Buy a service with per-user anti-concurrency lock (distributed + in-process)."""
    dist_lock = False
    lock_token = None
    lock_key = f"lock:purchase:{telegram_id}"
    if cache and hasattr(cache, "set_nx"):
        try:
            import uuid
            lock_token = uuid.uuid4().hex
            dist_lock = await cache.set_nx(lock_key, lock_token, ttl_seconds=60)
            if not dist_lock:
                return PurchaseResult(ok=False, kind="conflict", message="عملیات خرید قبلی شما در حال پردازش است؛ لطفاً چند لحظه صبر فرمایید.")
        except Exception as exc:
            logger.warning("Distributed purchase lock set_nx error: %s", exc)
            dist_lock = False

    lock = _get_purchase_lock(telegram_id)
    if lock.locked():
        if dist_lock and cache and lock_token:
            try:
                if hasattr(cache, "release_lock"):
                    await cache.release_lock(lock_key, lock_token)
                else:
                    await cache.delete(lock_key)
            except Exception:
                pass
        return PurchaseResult(ok=False, kind="conflict", message="عملیات خرید قبلی شما در حال پردازش است؛ لطفاً چند لحظه صبر فرمایید.")

    try:
        async with lock:
            res = await _execute_purchase_impl(
                remnawave=remnawave,
                session=session,
                service=service,
                telegram_id=telegram_id,
                chosen_account=chosen_account,
                create_new=create_new,
                discount_amount=discount_amount,
                coupon_code=coupon_code,
                bot=bot,
                session_factory=session_factory,
                coupon_discount_amount=coupon_discount_amount,
                custom_username=custom_username,
            )
            if res.ok and cache and hasattr(cache, "delete"):
                try:
                    if hasattr(cache, "invalidate_user"):
                        await cache.invalidate_user(telegram_id)
                    else:
                        await cache.delete(f"tma:user:{telegram_id}")
                except Exception as c_err:
                    logger.debug("Failed to invalidate cache after purchase: %s", c_err)
            return res
    finally:
        if dist_lock and cache and lock_token:
            try:
                if hasattr(cache, "release_lock"):
                    await cache.release_lock(lock_key, lock_token)
                else:
                    await cache.delete(lock_key)
            except Exception:
                pass


async def _execute_purchase_impl(
    remnawave: RemnawaveClient,
    session,
    service,
    telegram_id: int,
    chosen_account: dict | None = None,
    create_new: bool = False,
    discount_amount: int = 0,
    coupon_code: str | None = None,
    bot: Any = None,
    session_factory: Any = None,
    coupon_discount_amount: int | None = None,
    custom_username: str | None = None,
) -> PurchaseResult:
    """Buy a service implementation."""
    from bot.services.app_settings import is_maintenance

    if await is_maintenance(session):
        return PurchaseResult(ok=False, kind="maintenance")

    from bot.db.repositories.coupon_repo import CouponRepository
    coupon_repo = CouponRepository(session)
    coupon_obj = None
    actual_coupon_discount = 0
    if coupon_code:
        is_coupon_valid, coupon_err_key, validated_coupon_disc = await coupon_repo.validate_coupon(
            coupon_code, telegram_id, price=int(service.price)
        )
        if not is_coupon_valid:
            return PurchaseResult(
                ok=False,
                kind="coupon_exhausted",
                message=coupon_err_key or "coupon_invalid",
            )
        coupon_obj = await coupon_repo.get_by_code(coupon_code)
        if not coupon_obj:
            return PurchaseResult(ok=False, kind="coupon_exhausted", message="coupon_not_found")
        actual_coupon_discount = max(0, min(int(validated_coupon_disc or 0), int(service.price)))
        if coupon_discount_amount is not None:
            non_coupon_discount = max(0, int(discount_amount or 0) - int(coupon_discount_amount or 0))
        else:
            non_coupon_discount = max(0, int(discount_amount or 0) - actual_coupon_discount)
        discount_amount = max(0, min(non_coupon_discount + actual_coupon_discount, int(service.price)))
    else:
        discount_amount = max(0, min(int(discount_amount or 0), int(service.price)))

    effective_price = max(0, service.price - discount_amount)

    async def _report_purchase_err(reason: str, detail: str = "") -> None:
        logger.error("Purchase error for user %s, service %s (%s): %s", telegram_id, service.id, reason, detail)
        if bot:
            try:
                from bot.services.error_reporter import report_error
                ctx = f"Purchase u={telegram_id} svc={service.id} price={effective_price}"
                if detail:
                    ctx += f" [{detail}]"
                await report_error(
                    bot,
                    session_factory=session_factory,
                    session=session,
                    exc=f"purchase_failed:{reason}",
                    context=ctx,
                    user_id=telegram_id,
                )
            except Exception as rep_exc:
                logger.warning("Failed to report purchase error to topic: %s", rep_exc)

    # Check wallet balance before beginning panel operations
    wallet_res = await session.execute(
        select(Wallet.balance).where(Wallet.telegram_id == telegram_id)
    )
    val = wallet_res.scalar_one_or_none()
    if val is None:
        # Ensure a wallet row exists so subsequent atomic UPDATE returns a valid row even if price is 0
        w = await WalletRepository(session).get_wallet(telegram_id)
        current_balance = w.balance
    else:
        current_balance = int(getattr(val, "balance", val) or 0)
    if current_balance < effective_price:
        return PurchaseResult(ok=False, kind="insufficient", new_balance=current_balance)

    # Resolve which panel account to use.
    account: dict | None = chosen_account
    if not create_new and account is None:
        raw_accounts = await remnawave.get_users_by_telegram_id(telegram_id)
        if raw_accounts is None:
            await _report_purchase_err("panel_unreachable", "get_users_by_telegram_id returned None")
            return PurchaseResult(ok=False, kind="failed")
        accounts = filter_active_panel_users(raw_accounts)
        if len(accounts) == 1:
            account = accounts[0]
        elif len(accounts) > 1:
            return PurchaseResult(
                ok=False, kind="needs_account", accounts=accounts
            )
        # len == 0 -> create a new account

    max_p = getattr(service, "max_purchases", None)
    if isinstance(max_p, int) and max_p > 0:
        p_count = getattr(service, "purchases_count", 0)
        p_count_int = int(p_count) if isinstance(p_count, (int, float)) else 0
        if p_count_int >= max_p:
            return PurchaseResult(ok=False, kind="failed")

    now = datetime.now(timezone.utc)
    is_extra_traffic = (service.duration_days == 0 and service.traffic_gb > 0) or (getattr(service, "badge", None) == "traffic")
    is_extra_time = (service.traffic_gb == 0 and service.duration_days > 0) or (getattr(service, "badge", None) == "time")

    if is_extra_traffic or is_extra_time:
        if not _account_has_active_time(account, now):
            return PurchaseResult(ok=False, kind="needs_active_sub")

    strategy = service.traffic_strategy or "NO_RESET"
    order_repo = OrderRepository(session)

    # Generate or validate custom username upfront for new users to eliminate crash window in reconcile
    username = None
    if account is None:
        cleaned_uname, uname_err = validate_panel_username(custom_username)
        if uname_err:
            return PurchaseResult(
                ok=False,
                kind="username_invalid",
                message="نام کاربری نامعتبر است. فقط از حروف و اعداد انگلیسی و _ (۳ تا ۳۲ کاراکتر) استفاده کنید.",
            )
        if cleaned_uname:
            existing_user = await remnawave.get_user_by_username(cleaned_uname)
            if existing_user is not None:
                return PurchaseResult(
                    ok=False,
                    kind="username_taken",
                    message="این نام کاربری قبلاً در پنل ثبت شده است. لطفاً نام دیگری انتخاب کنید.",
                )
            username = cleaned_uname
        else:
            username = await _pick_username(remnawave, telegram_id)

    # 1) Commit a pending order BEFORE touching the panel. If the process
    #    dies mid-purchase, the reconcile job will find this committed row.
    snapshot_json = None
    if account is not None:
        import json
        raw_snap_squads = (
            account.get("activeInternalSquads")
            or account.get("internalSquads")
            or account.get("squads")
            or []
        )
        snap_squad_uuids: list[str] = []
        for sq in raw_snap_squads:
            if isinstance(sq, dict):
                uid = sq.get("uuid") or sq.get("id")
                if uid:
                    snap_squad_uuids.append(str(uid))
            elif isinstance(sq, str) and sq:
                snap_squad_uuids.append(sq)
        snapshot_json = json.dumps({
            "expireAt": account.get("expireAt"),
            "trafficLimitBytes": account.get("trafficLimitBytes"),
            "status": account.get("status") or "ACTIVE",
            "squads": snap_squad_uuids,
            "hwidDeviceLimit": account.get("hwidDeviceLimit"),
            "trafficLimitStrategy": account.get("trafficLimitStrategy"),
        }, ensure_ascii=False)

    pending = await order_repo.create(
        telegram_id=telegram_id,
        service_id=service.id,
        service_name=service.name,
        amount=effective_price,
        duration_days=service.duration_days,
        traffic_gb=service.traffic_gb,
        panel_user_id=int(account["id"]) if account is not None else None,
        panel_username=account.get("username") if account else username,
        subscription_url=None,
        status="pending",
        is_renewal=(account is not None),
        snapshot_data=snapshot_json,
    )
    await session.commit()

    # Atomic coupon reservation
    claimed_usage = None
    if coupon_code and coupon_obj is not None:
        claimed_usage = await coupon_repo.record_usage(
            coupon_obj.id,
            telegram_id,
            order_id=pending.id,
            discount_applied=actual_coupon_discount,
        )
        if claimed_usage is None:
            await order_repo.mark_failed(pending)
            await session.commit()
            return PurchaseResult(ok=False, kind="coupon_exhausted")

    # Atomic service capacity reservation
    service_reserved = False
    was_originally_active = bool(getattr(service, "is_active", True))
    max_p = getattr(service, "max_purchases", None)
    if getattr(service, "id", None) and isinstance(service.id, int) and isinstance(max_p, int) and max_p > 0:
        stmt = (
            update(Service)
            .where(
                Service.id == service.id,
                Service.purchases_count < Service.max_purchases,
            )
            .values(purchases_count=Service.purchases_count + 1)
        )
        upd_res = await session.execute(stmt)
        if getattr(upd_res, "rowcount", 1) == 0:
            if claimed_usage and coupon_obj:
                try:
                    await coupon_repo.release_usage(coupon_obj.id, telegram_id, claimed_usage.id)
                except Exception as c_err:
                    logger.warning("Failed to release coupon usage: %s", c_err)
            await order_repo.mark_failed(pending)
            await session.commit()
            return PurchaseResult(ok=False, kind="capacity_exhausted")
        service_reserved = True
        svc_current = await session.get(Service, service.id)
        if (
            svc_current
            and isinstance(getattr(svc_current, "purchases_count", None), (int, float))
            and isinstance(getattr(svc_current, "max_purchases", None), (int, float))
            and svc_current.purchases_count >= svc_current.max_purchases
        ):
            svc_current.is_active = False
            logger.info("Service %d (%s) reached max purchases (%d). Deactivated.", svc_current.id, getattr(svc_current, "name", ""), svc_current.max_purchases)

    async def _cleanup_failure() -> None:
        if claimed_usage and coupon_obj:
            try:
                await coupon_repo.release_usage(coupon_obj.id, telegram_id, claimed_usage.id)
            except Exception as c_err:
                logger.warning("Failed to release coupon usage: %s", c_err)
        if service_reserved:
            try:
                upd_vals = {
                    "purchases_count": case(
                        (Service.purchases_count > 0, Service.purchases_count - 1),
                        else_=0,
                    )
                }
                if was_originally_active:
                    upd_vals["is_active"] = True
                await session.execute(
                    update(Service)
                    .where(Service.id == service.id)
                    .values(**upd_vals)
                )
            except Exception as s_err:
                logger.warning("Failed to release service capacity: %s", s_err)

    squads_changed = False

    if account is None:
        # Create a brand-new panel user (retry on global username collision).
        store = await get_store_settings(session)
        squad_uuid = service.squad_uuid or store.default_squad_uuid or None
        user = None
        for attempt in range(4):
            if attempt > 0:
                username = await _pick_username(remnawave, telegram_id)
                pending.panel_username = username
                await session.commit()
            user = await remnawave.create_user(
                username=username,
                expire_at_iso=_iso(_expire_from(service.duration_days, now)),
                traffic_limit_bytes=_traffic_bytes(service.traffic_gb, 0, strategy),
                telegram_id=telegram_id,
                traffic_limit_strategy=strategy,
                hwid_device_limit=service.hwid_limit,
                internal_squads=[squad_uuid] if squad_uuid else None,
            )
            if user is not None:
                break
        if user is None:
            await _cleanup_failure()
            await order_repo.mark_failed(pending)
            await session.commit()
            await _report_purchase_err("create_user_failed_4x", "Panel create_user failed 4 times")
            return PurchaseResult(ok=False, kind="failed")
        panel_user_id = user.get("id")
        panel_username = user.get("username")
        subscription_url = user.get("subscriptionUrl")
        if panel_user_id is not None:
            pending.panel_user_id = int(panel_user_id)
            pending.panel_username = panel_username
            pending.subscription_url = subscription_url
            await session.commit()
    else:
        # Renew the existing account (+ reactivate if expiry job disabled it).
        raw_squads = account.get("activeInternalSquads") or account.get("internalSquads") or account.get("squads") or []
        orig_squad_uuids = []
        acc_squad_uuids = set()
        for sq in raw_squads:
            if isinstance(sq, dict):
                u = sq.get("uuid") or sq.get("id")
                if u:
                    acc_squad_uuids.add(str(u))
                    orig_squad_uuids.append(str(u))
            elif isinstance(sq, str):
                acc_squad_uuids.add(sq)
                orig_squad_uuids.append(sq)

        if (is_extra_traffic or is_extra_time) and service.squad_uuid:
            if not acc_squad_uuids or str(service.squad_uuid) not in acc_squad_uuids:
                await _cleanup_failure()
                await order_repo.mark_failed(pending)
                await session.commit()
                return PurchaseResult(ok=False, kind="squad_mismatch")

        is_squad_switch = (
            not is_extra_traffic
            and not is_extra_time
            and bool(service.squad_uuid)
            and (not acc_squad_uuids or str(service.squad_uuid) not in acc_squad_uuids)
        )

        squads_changed = False
        orig_hwid_limit = account.get("hwidDeviceLimit")
        hwid_changed = False
        if is_squad_switch:
            try:
                sq_res = await remnawave.set_user_squads(int(account["id"]), [service.squad_uuid])
                if sq_res is None:
                    raise RuntimeError("Remnawave set_user_squads returned None")
                squads_changed = True
            except Exception as sq_err:
                logger.warning("Failed to update user squad on squad switch: %s", sq_err)
                await _cleanup_failure()
                await order_repo.mark_failed(pending)
                await session.commit()
                await _report_purchase_err("squad_switch_failed", f"set_user_squads failed for acc={account.get('id')}: {sq_err}")
                return PurchaseResult(ok=False, kind="failed")

            if getattr(service, "hwid_limit", None) is not None:
                try:
                    await remnawave.update_user_fields(int(account["id"]), hwidDeviceLimit=service.hwid_limit)
                    hwid_changed = True
                except Exception as hw_err:
                    logger.warning("Failed to update hwid limit on squad switch: %s", hw_err)

        should_reset_traffic = False
        current_expire_str = account.get("expireAt")
        current_expire = _parse_expire(current_expire_str)

        if is_extra_traffic:
            if current_expire is None or current_expire <= now:
                await _cleanup_failure()
                await order_repo.mark_failed(pending)
                await session.commit()
                return PurchaseResult(ok=False, kind="needs_active_sub")
            # Extra Traffic Package (+GB): preserve expiration date, stack traffic limit
            expire_iso = current_expire_str
            traffic = _traffic_bytes(
                service.traffic_gb, int(account.get("trafficLimitBytes") or 0), "NO_RESET"
            )
        elif is_extra_time:
            if current_expire is None or current_expire <= now:
                await _cleanup_failure()
                await order_repo.mark_failed(pending)
                await session.commit()
                return PurchaseResult(ok=False, kind="needs_active_sub")
            # Extra Time Package (+Days): preserve existing traffic limit, extend expiration
            expire_iso = _iso(_expire_from(service.duration_days, current_expire))
            traffic = int(account.get("trafficLimitBytes") or 0)
        elif is_squad_switch:
            # Squad switch: Fresh start from now with new plan limits & reset used traffic
            base = now
            expire_iso = _iso(_expire_from(service.duration_days, base))
            traffic = _traffic_bytes(service.traffic_gb, 0, strategy)
            should_reset_traffic = True
        elif strategy == "NO_RESET":
            base = now
            store_set = await get_store_settings(session)
            grace_raw = getattr(store_set, "expiry_grace_days", 1)
            try:
                grace_days = int(grace_raw)
            except (TypeError, ValueError):
                grace_days = 1
            grace_seconds = max(1, grace_days) * 86400
            is_within_grace = (
                current_expire is not None
                and (current_expire > now or (now - current_expire).total_seconds() <= grace_seconds)
            )
            if is_within_grace:
                # Still active or within grace period -> extend expiration & rollover/stack traffic
                base = current_expire if current_expire > now else now
                expire_iso = _iso(_expire_from(service.duration_days, base))
                traffic = _traffic_bytes(
                    service.traffic_gb, int(account.get("trafficLimitBytes") or 0), strategy
                )
            else:
                # Already expired past grace period -> start fresh from today, defer reset used traffic to Step 3
                expire_iso = _iso(_expire_from(service.duration_days, base))
                traffic = _traffic_bytes(service.traffic_gb, 0, strategy)
                should_reset_traffic = True
        else:
            # Periodic strategies (DAY, WEEK, MONTH): reset days from today, defer reset used traffic to Step 3
            base = now
            expire_iso = _iso(_expire_from(service.duration_days, base))
            traffic = _traffic_bytes(service.traffic_gb, 0, strategy)
            should_reset_traffic = True

        user = await remnawave.update_user_subscription(
            int(account["id"]),
            expire_iso,
            traffic,
            traffic_limit_strategy=service.traffic_strategy or None,
            status="ACTIVE",
        )
        if user is None:
            if squads_changed and orig_squad_uuids:
                try:
                    await remnawave.set_user_squads(int(account["id"]), orig_squad_uuids)
                except Exception as sq_revert_err:
                    logger.warning("Failed to revert user squad after failed update: %s", sq_revert_err)
            if hwid_changed and orig_hwid_limit is not None:
                try:
                    await remnawave.update_user_fields(int(account["id"]), hwidDeviceLimit=orig_hwid_limit)
                except Exception as hw_revert_err:
                    logger.warning("Failed to revert hwid limit after failed update: %s", hw_revert_err)
            await _cleanup_failure()
            await order_repo.mark_failed(pending)
            await session.commit()
            await _report_purchase_err("renew_failed", f"Panel update_user_subscription failed for acc={account.get('id')}")
            return PurchaseResult(ok=False, kind="failed")
        panel_user_id = int(account["id"])
        panel_username = user.get("username") or account.get("username")
        subscription_url = user.get("subscriptionUrl") or account.get(
            "subscriptionUrl"
        )

    # 2) Panel succeeded -> deduct atomically through WalletRepository (records wallet_ledger).
    new_balance = await WalletRepository(session).debit_atomic(
        telegram_id,
        effective_price,
        reason="purchase",
        reference=f"order:{pending.id}",
        note=getattr(service, "name", None),
    )
    if new_balance is None:
        # Balance dropped mid-purchase (double-tap race).
        await _cleanup_failure()

        # Compensate: if a new user was created, delete it so no free service is given.
        if account is None and panel_user_id:
            try:
                await remnawave.delete_user(int(panel_user_id))
            except Exception as exc:
                logger.exception("Failed to delete user %s during compensation: %s", panel_user_id, exc)
        elif account is not None and panel_user_id:
            # Revert renewal back to pre-purchase state to prevent free service
            try:
                await remnawave.update_user_subscription(
                    int(account["id"]),
                    account.get("expireAt"),
                    int(account.get("trafficLimitBytes") or 0),
                    traffic_limit_strategy=account.get("trafficLimitStrategy"),
                    status=account.get("status") or "ACTIVE",
                )
            except Exception as exc:
                logger.exception("Failed to revert renewal for user %s during compensation: %s", panel_user_id, exc)
            if squads_changed and orig_squad_uuids:
                try:
                    await remnawave.set_user_squads(int(account["id"]), orig_squad_uuids)
                except Exception as sq_exc:
                    logger.exception("Failed to revert squads for user %s during compensation: %s", panel_user_id, sq_exc)
            if hwid_changed and orig_hwid_limit is not None:
                try:
                    await remnawave.update_user_fields(int(account["id"]), hwidDeviceLimit=orig_hwid_limit)
                except Exception as hw_exc:
                    logger.exception("Failed to revert hwid limit for user %s during compensation: %s", panel_user_id, hw_exc)
        await order_repo.mark_failed(pending)
        await session.commit()
        await _report_purchase_err("balance_race", "race: balance went below price during purchase")
        return PurchaseResult(ok=False, kind="failed")

    # 3) Finalize the pending order as paid.
    if account is not None and should_reset_traffic and panel_user_id:
        try:
            await remnawave.reset_user_traffic(int(panel_user_id))
        except Exception as exc:
            logger.exception("Failed to reset traffic after successful renewal for %s: %s", panel_user_id, exc)

    await order_repo.mark_paid(pending, panel_user_id, panel_username, subscription_url)

    if getattr(service, "id", None) and isinstance(service.id, int) and not service_reserved:
        try:
            stmt = (
                update(Service)
                .where(Service.id == service.id)
                .values(purchases_count=Service.purchases_count + 1)
            )
            await session.execute(stmt)
        except Exception as svc_err:
            logger.debug("Could not increment service purchases_count: %s", svc_err)

    await session.commit()

    return PurchaseResult(
        ok=True,
        kind="success",
        subscription_url=subscription_url,
        new_balance=int(new_balance),
        panel_user_id=panel_user_id,
        panel_username=panel_username,
        order_id=pending.id,
        squad_changed=squads_changed,
    )


async def resolve_squad_name(remnawave: RemnawaveClient, squad_uuid: str | None) -> str:
    """Return human-readable squad name or a clean fallback."""
    if not squad_uuid:
        return "پیش‌فرض"
    try:
        squads = await remnawave.get_internal_squads() or []
        for sq in squads:
            if isinstance(sq, dict):
                uid = str(sq.get("uuid") or sq.get("id") or "")
                if uid.strip().lower() == str(squad_uuid).strip().lower():
                    return str(sq.get("name") or uid)
    except Exception as exc:
        logger.debug("Failed to resolve squad name: %s", exc)
    return str(squad_uuid)


def calc_price(price: int, discount_amount: int = 0) -> tuple[int, int]:
    """Return (effective_price, sanitized_discount) ensuring non-negative values."""
    discount = max(0, int(discount_amount or 0))
    effective = max(0, int(price or 0) - discount)
    return effective, discount


def receipt_price_lines(
    lang: str,
    original_price: int,
    effective_price: int,
    discount_amount: int = 0,
    coupon_code: str | None = None,
    currency_label: str = "تومان",
    is_confirm_card: bool = False,
    loyalty_discount_amount: int = 0,
) -> list[str]:
    """Generate standardized, RTL-safe price, discount, and total receipt lines."""
    from html import escape

    from bot.common import fmt
    from bot.locales.texts import t

    lines: list[str] = []
    has_coupon = bool(coupon_code and discount_amount > 0)
    has_loyalty = int(loyalty_discount_amount or 0) > 0
    if has_coupon or has_loyalty:
        loyalty_label = "تخفیف وفاداری" if lang == "fa" else "VIP Loyalty"
        if is_confirm_card:
            lines.append(f"💰 {t(lang, 'svc_field_price')} : <b>{fmt(original_price)}</b> {currency_label}")
            if has_coupon:
                lines.append(
                    f"🏷 {t(lang, 'retention_code_label')} (<code>{escape(coupon_code)}</code>) : "
                    f"<b>\u200e-{fmt(discount_amount)}</b> {currency_label}"
                )
            if has_loyalty:
                lines.append(
                    f"💎 {loyalty_label} : <b>\u200e-{fmt(loyalty_discount_amount)}</b> {currency_label}"
                )
            lines.append(f"💵 {t(lang, 'receipt_amount')} : <b>{fmt(effective_price)}</b> {currency_label}")
        else:
            lines.append(f"💰 {t(lang, 'svc_field_price')} : <b>{fmt(original_price)} {currency_label}</b>")
            if has_coupon:
                lines.append(
                    f"🏷 {t(lang, 'retention_code_label')} (<code>{escape(coupon_code)}</code>) : "
                    f"<b>\u200e-{fmt(discount_amount)} {currency_label}</b>"
                )
            if has_loyalty:
                lines.append(
                    f"💎 {loyalty_label} : <b>\u200e-{fmt(loyalty_discount_amount)} {currency_label}</b>"
                )
            lines.append(f"💵 {t(lang, 'receipt_amount')} : <b>{fmt(effective_price)} {currency_label}</b>")
    else:
        label = t(lang, "svc_field_price" if is_confirm_card else "receipt_amount")
        if is_confirm_card:
            lines.append(f"💰 {label} : <b>{fmt(original_price)}</b> {currency_label}")
        else:
            lines.append(f"💰 {label} : <b>{fmt(original_price)} {currency_label}</b>")
    return lines


async def record_coupon_usage_if_any(
    session,
    coupon_code: str | None,
    telegram_id: int,
    order_id: int | None,
    discount_amount: int = 0,
) -> None:
    """Record coupon usage in database if not already recorded."""
    if coupon_code and order_id:
        from sqlalchemy import select

        from bot.db.models import CouponUsage
        existing = await session.execute(
            select(CouponUsage).where(CouponUsage.order_id == order_id)
        )
        if existing.scalar_one_or_none():
            return
        from bot.db.repositories.coupon_repo import CouponRepository
        c_repo = CouponRepository(session)
        cpn = await c_repo.get_by_code(coupon_code)
        if cpn:
            await c_repo.record_usage(cpn.id, telegram_id, order_id, discount_amount)


async def maybe_reward_referrer(
    bot: Any,
    session: Any,
    remnawave: RemnawaveClient,
    user: Any,
    paid_amount: int = 0,
    cache: Any = None,
) -> None:
    """Reward user's inviter with first-purchase GB + spin ticket and optional Affiliate wallet commission."""
    if not getattr(user, "referred_by_id", None):
        return
    store = await get_store_settings(session)
    if not store.referral_enabled:
        return

    from bot.db.models import ReferralReward, User
    from bot.db.repositories.referral_repo import ReferralRepository
    from bot.db.repositories.user_repo import UserRepository
    from bot.locales.texts import t
    from bot.web.cache import invalidate_user_cache

    inviter_tid = int(user.referred_by_id)
    referral_repo = ReferralRepository(session)
    already_rewarded = await referral_repo.has_rewarded(user.telegram_id)
    prior_attempt_res = await session.execute(
        select(ReferralReward.id).where(ReferralReward.referee_id == user.telegram_id).limit(1)
    )
    had_prior_attempt = prior_attempt_res.scalar_one_or_none() is not None

    from bot.services.referral_tiers import resolve_partner_status

    qual_only_paying = getattr(store, "referral_partner_only_paying", True)
    only_paying_flag = qual_only_paying if isinstance(qual_only_paying, bool) else True
    if getattr(store, "referral_partner_tiers_enabled", False) is True:
        qualified_invites = await referral_repo.get_qualified_invites_count(
            inviter_tid, only_paying=only_paying_flag
        )
    else:
        qualified_invites = 0
    partner_info = resolve_partner_status(qualified_invites, store)
    commission_pct = int(partner_info.get("effective_commission_percent") or 0)
    raw_renew = getattr(store, "referral_renew_commission_enabled", False)
    commission_on_renew = raw_renew if isinstance(raw_renew, bool) else False
    commission_toman = 0
    if paid_amount > 0 and commission_pct > 0 and (not had_prior_attempt or commission_on_renew):
        commission_toman = (int(paid_amount) * commission_pct) // 100

    reward_gb = int(store.referral_reward_gb or 0)
    should_give_gb = not already_rewarded and reward_gb > 0
    if not should_give_gb and commission_toman <= 0:
        return

    traffic_rewarded = False
    inviter_accs = None
    if should_give_gb:
        reward = await referral_repo.record_reward(inviter_tid, user.telegram_id, reward_gb)
        inviter_accs = await remnawave.get_users_by_telegram_id(inviter_tid)
        if inviter_accs:
            metered_acc = next(
                (a for a in inviter_accs if int(a.get("trafficLimitBytes") or 0) > 0),
                None,
            )
            if metered_acc:
                cur_limit = int(metered_acc.get("trafficLimitBytes") or 0)
                new_limit = cur_limit + reward_gb * (1024 ** 3)
                try:
                    upd_res = await remnawave.update_user_subscription(
                        int(metered_acc["id"]), metered_acc.get("expireAt"), new_limit
                    )
                    if upd_res is None:
                        logger.warning("Referral traffic update returned None for panel user %s", metered_acc.get("id"))
                        reward.applied = False
                    else:
                        traffic_rewarded = True
                except Exception:
                    logger.exception("Failed to add referral traffic to panel user %s", metered_acc.get("id"))
                    reward.applied = False
            else:
                reward.applied = False
        else:
            reward.applied = False

        if not had_prior_attempt:
            await session.execute(
                update(User)
                .where(User.telegram_id == inviter_tid)
                .values(spin_tickets=func.coalesce(User.spin_tickets, 0) + 1)
            )

    if commission_toman > 0:
        await referral_repo.add_commission(inviter_tid, user.telegram_id, commission_toman)
        await WalletRepository(session).add_balance_atomic(
            inviter_tid,
            commission_toman,
            reason="referral_commission",
            reference=f"ref_from:{user.telegram_id}",
        )

    inviter_user = await UserRepository(session).get_by_telegram_id(inviter_tid)
    await session.commit()

    if cache or getattr(bot, "cache", None):
        await invalidate_user_cache(cache or getattr(bot, "cache", None), inviter_tid)

    inv_lang = (inviter_user.language if inviter_user else None) or "fa"
    try:
        parts: list[str] = []
        if should_give_gb:
            if traffic_rewarded:
                ticket_note = (
                    f"\n\n🎫 <b>{ltr_frag('+1')} شانس چرخش گردونه (تیکت اسپین)</b> نیز به حساب شما اضافه شد!"
                    if inv_lang == "fa"
                    else "\n\n🎫 <b>+1 Lucky Wheel spin ticket</b> has also been credited to your account!"
                )
                parts.append(t(inv_lang, "referral_reward_notify", reward_gb=reward_gb) + ticket_note)
            elif not had_prior_attempt:
                parts.append(
                    "🎉 یکی از دوستان شما با لینک دعوتتان خرید خود را تکمیل کرد!\n\n"
                    f"🎫 <b>{ltr_frag('+1')} شانس چرخش گردونه (تیکت اسپین)</b> به حساب شما اضافه شد!"
                    if inv_lang == "fa"
                    else "🎉 A friend you invited completed their purchase!\n\n🎫 <b>+1 Lucky Wheel spin ticket</b> has also been credited to your account!"
                )
        if commission_toman > 0:
            cur_tier = partner_info.get("current_tier") if isinstance(partner_info, dict) else None
            tier_tag = f" • {cur_tier['icon']} {cur_tier['name_fa' if inv_lang == 'fa' else 'name_en']}" if cur_tier else ""
            parts.append(
                f"💰 <b>پورسانت بازاریابی (Affiliate {commission_pct}%{tier_tag}):</b> "
                f"<b>{commission_toman:,} تومان</b> به کیف پول شما واریز شد!"
                if inv_lang == "fa"
                else f"💰 <b>Affiliate Commission ({commission_pct}%{tier_tag}):</b> "
                f"<b>{commission_toman:,} Toman</b> credited to your wallet!"
            )
        if parts:
            from bot.services.menu import build_tma_open_markup

            tma_kb = build_tma_open_markup(inv_lang, path="/app?tab=profile")
            await bot.send_message(
                inviter_tid,
                "\n\n".join(parts),
                **({"reply_markup": tma_kb} if tma_kb is not None else {}),
            )
    except Exception:
        logger.exception("Failed to notify inviter %s of referral reward", inviter_tid)


async def notify_admin(
    bot: Any,
    user: Any,
    service: Any,
    result: Any,
    session: Any = None,
    coupon_code: str | None = None,
    discount_amount: int = 0,
    loyalty_discount_amount: int = 0,
    full_name: str | None = None,
) -> None:
    """Notify admin chat/topic about a successful service purchase or renewal."""
    from html import escape

    from bot.common import fmt
    from bot.locales.texts import t

    tg_username = f"\u200e@{escape(user.username)}\u200e" if getattr(user, "username", None) else "—"
    total_discount = int(discount_amount or 0) + int(loyalty_discount_amount or 0)
    effective_price, _ = calc_price(service.price, total_discount)
    display_name = escape(full_name or getattr(user, "username", None) or str(getattr(user, "telegram_id", "")))

    price_lines = []
    if coupon_code and discount_amount > 0 and loyalty_discount_amount > 0:
        price_lines.append(f"💰 {t('fa', 'svc_field_price')} : <b>{fmt(service.price)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"🏷 {t('fa', 'retention_code_label')} (<code>{escape(coupon_code)}</code>) : <b>\u200e-{fmt(discount_amount)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"💎 تخفیف وفاداری : <b>\u200e-{fmt(loyalty_discount_amount)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"💵 پرداختی از کیف پول : <b>{fmt(effective_price)}</b> {t('fa', 'svc_currency')}")
    elif coupon_code and discount_amount > 0:
        price_lines.append(f"💰 {t('fa', 'svc_field_price')} : <b>{fmt(service.price)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"🏷 {t('fa', 'retention_code_label')} (<code>{escape(coupon_code)}</code>) : <b>\u200e-{fmt(discount_amount)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"💵 پرداختی از کیف پول : <b>{fmt(effective_price)}</b> {t('fa', 'svc_currency')}")
    elif loyalty_discount_amount > 0:
        price_lines.append(f"💰 {t('fa', 'svc_field_price')} : <b>{fmt(service.price)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"💎 تخفیف وفاداری : <b>\u200e-{fmt(loyalty_discount_amount)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"💵 پرداختی از کیف پول : <b>{fmt(effective_price)}</b> {t('fa', 'svc_currency')}")
    elif discount_amount > 0:
        price_lines.append(f"💰 {t('fa', 'svc_field_price')} : <b>{fmt(service.price)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"🏷 تخفیف ویژه : <b>\u200e-{fmt(discount_amount)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"💵 پرداختی از کیف پول : <b>{fmt(effective_price)}</b> {t('fa', 'svc_currency')}")
    else:
        price_lines.append(f"💰 مبلغ کل : <b>{fmt(service.price)}</b> {t('fa', 'svc_currency')}")
        price_lines.append(f"💵 پرداختی از کیف پول : <b>{fmt(effective_price)}</b> {t('fa', 'svc_currency')}")

    prices_str = "\n".join(price_lines)

    text = (
        f"🛒 <b>{t('fa', 'buy_admin_log')}</b>\n\n"
        f"📦 <b>\u200e{escape(service.name)}\u200e</b>\n"
        f"{prices_str}\n\n"
        f"👤 {display_name} — <code>{getattr(user, 'telegram_id', '')}</code>\n"
        f"🔗 {t('fa', 'svc_requested_username')} : {tg_username}\n"
        f"🔑 <code>{escape(str(getattr(result, 'panel_username', '') or ''))}</code>\n\n"
        f"{t('fa', 'buy_remaining_balance', balance=fmt(getattr(result, 'new_balance', 0)), currency=t('fa', 'svc_currency'))}"
    )
    from bot.services.admin_notifier import send_admin_topic_notification
    await send_admin_topic_notification(
        bot=bot,
        text=text,
        kind="orders",
        session=session,
    )


_maybe_reward_referrer = maybe_reward_referrer
_notify_admin = notify_admin

