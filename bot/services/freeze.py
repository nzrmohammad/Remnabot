"""Subscription Freeze/Pause lifecycle service."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import SubscriptionFreeze
from bot.services.app_settings import StoreSettings, get_store_settings
from bot.services.formatting import parse_iso
from bot.services.remnawave import RemnawaveClient
from bot.web.cache import invalidate_user_cache

logger = logging.getLogger(__name__)


def _utc_now(now: datetime | None = None) -> datetime:
    dt = now or datetime.now(timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def serialize_freeze_state(
    row: SubscriptionFreeze | None,
    *,
    freeze_enabled: bool = True,
    monthly_limit: int = 2,
    max_days: int = 7,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Build normalized per-account freeze payload for Mini App and Telegram Bot."""
    is_paused = bool(row and row.is_paused)
    rem_sec = int(row.remaining_seconds or 0) if (row and is_paused) else 0
    used_total = int(row.total_freezes or 0) if row else 0
    limit = max(0, int(monthly_limit or 0))
    capped_days = min(7, max(1, int(max_days or 7)))
    remaining_quota = max(0, limit - used_total) if limit > 0 else None
    auto_resume_at = None
    if is_paused and row and row.frozen_at:
        frozen_dt = _utc_now(row.frozen_at)
        auto_resume_at = (frozen_dt + timedelta(days=capped_days)).isoformat()
    return {
        "enabled": bool(freeze_enabled),
        "is_paused": is_paused,
        "frozen_at": row.frozen_at.isoformat() if (row and row.frozen_at and is_paused) else None,
        "remaining_seconds": rem_sec,
        "remaining_days": round(rem_sec / 86400, 1) if rem_sec > 0 else 0,
        "used_this_month": used_total,
        "used_total": used_total,
        "monthly_limit": limit,
        "total_limit": limit,
        "remaining_quota": remaining_quota,
        "can_freeze_now": bool(freeze_enabled and not is_paused and (limit == 0 or used_total < limit)),
        "max_days": capped_days,
        "auto_resume_at": auto_resume_at,
        "total_freezes": used_total,
    }


async def get_freeze_status_map(
    session: AsyncSession,
    telegram_id: int,
    *,
    store_settings: StoreSettings | None = None,
    now: datetime | None = None,
) -> dict[str, dict[str, Any]]:
    """Return mapping panel_account_id -> freeze state dict for one user."""
    store = store_settings or await get_store_settings(session)
    res = await session.execute(
        select(SubscriptionFreeze).where(SubscriptionFreeze.telegram_id == telegram_id)
    )
    rows = res.scalars().all()
    return {
        str(row.panel_account_id): serialize_freeze_state(
            row,
            freeze_enabled=store.freeze_enabled,
            monthly_limit=store.freeze_monthly_limit,
            max_days=store.freeze_max_days,
            now=now,
        )
        for row in rows
    }


async def get_paused_account_keys(session: AsyncSession) -> set[tuple[int, str]]:
    """Return {(telegram_id, panel_account_id)} for all currently frozen subscriptions."""
    res = await session.execute(
        select(SubscriptionFreeze.telegram_id, SubscriptionFreeze.panel_account_id).where(
            SubscriptionFreeze.is_paused.is_(True)
        )
    )
    return {(int(tid), str(acc_id)) for tid, acc_id in res.all()}


async def pause_subscription(
    session: AsyncSession,
    remnawave: RemnawaveClient,
    telegram_id: int,
    account: dict[str, Any],
    *,
    cache: Any = None,
    now: datetime | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    """Freeze an active subscription in the panel while banking remaining time."""
    store = await get_store_settings(session)
    if not store.freeze_enabled:
        return False, "freeze_disabled", {}

    acc_id = account.get("id")
    if acc_id is None:
        return False, "account_not_found", {}
    acc_key = str(acc_id)

    cur = _utc_now(now)
    month_key = cur.strftime("%Y-%m")
    row = (
        await session.execute(
            select(SubscriptionFreeze).where(
                SubscriptionFreeze.telegram_id == telegram_id,
                SubscriptionFreeze.panel_account_id == acc_key,
            )
        )
    ).scalar_one_or_none()

    if row and row.is_paused:
        return False, "already_paused", serialize_freeze_state(
            row,
            freeze_enabled=store.freeze_enabled,
            monthly_limit=store.freeze_monthly_limit,
            max_days=store.freeze_max_days,
            now=cur,
        )

    status = str(account.get("status") or "").upper()
    if status != "ACTIVE":
        return False, "not_active", {}

    expire_dt = parse_iso(account.get("expireAt"))
    if expire_dt is None:
        return False, "unlimited_no_freeze", {}

    rem_seconds = int((_utc_now(expire_dt) - cur).total_seconds())
    if rem_seconds < 3600:
        return False, "too_close_to_expiry", {}

    used_total = int(row.total_freezes or 0) if row else 0
    used_month = int(row.freeze_count_month or 0) if (row and row.last_freeze_month == month_key) else 0
    if store.freeze_monthly_limit > 0 and used_total >= store.freeze_monthly_limit:
        return False, "monthly_limit_reached", serialize_freeze_state(
            row,
            freeze_enabled=store.freeze_enabled,
            monthly_limit=store.freeze_monthly_limit,
            max_days=store.freeze_max_days,
            now=cur,
        )

    panel_target = acc_id if str(acc_id).isdigit() else (account.get("uuid") or acc_id)
    updated = await remnawave.set_user_status(panel_target, "DISABLED")
    if updated is None:
        return False, "panel_error", {}

    if row is None:
        row = SubscriptionFreeze(
            telegram_id=telegram_id,
            panel_account_id=acc_key,
        )
        session.add(row)

    row.is_paused = True
    row.frozen_at = cur
    row.remaining_seconds = rem_seconds
    row.freeze_count_month = used_month + 1
    row.last_freeze_month = month_key
    row.total_freezes = int(row.total_freezes or 0) + 1
    await session.commit()

    if cache is not None:
        await invalidate_user_cache(cache, telegram_id)

    return True, "paused", serialize_freeze_state(
        row,
        freeze_enabled=store.freeze_enabled,
        monthly_limit=store.freeze_monthly_limit,
        max_days=store.freeze_max_days,
        now=cur,
    )


async def resume_subscription(
    session: AsyncSession,
    remnawave: RemnawaveClient,
    telegram_id: int,
    account: dict[str, Any],
    *,
    cache: Any = None,
    now: datetime | None = None,
) -> tuple[bool, str, dict[str, Any]]:
    """Unfreeze a paused subscription, extending expireAt by preserved remaining_seconds."""
    store = await get_store_settings(session)
    acc_id = account.get("id")
    if acc_id is None:
        return False, "account_not_found", {}
    acc_key = str(acc_id)
    cur = _utc_now(now)

    row = (
        await session.execute(
            select(SubscriptionFreeze).where(
                SubscriptionFreeze.telegram_id == telegram_id,
                SubscriptionFreeze.panel_account_id == acc_key,
            )
        )
    ).scalar_one_or_none()
    if not row or not row.is_paused:
        return False, "not_paused", {}

    rem_seconds = max(60, int(row.remaining_seconds or 0))
    new_expire = cur + timedelta(seconds=rem_seconds)
    panel_id = int(acc_id) if str(acc_id).isdigit() else acc_id

    updated = await remnawave.update_user_subscription(
        panel_id,
        expire_at=new_expire,
        status="ACTIVE",
    )
    if updated is None:
        return False, "panel_error", {}

    row.is_paused = False
    row.frozen_at = None
    row.remaining_seconds = 0
    await session.commit()

    if cache is not None:
        await invalidate_user_cache(cache, telegram_id)

    state = serialize_freeze_state(
        row,
        freeze_enabled=store.freeze_enabled,
        monthly_limit=store.freeze_monthly_limit,
        max_days=store.freeze_max_days,
        now=cur,
    )
    state["new_expire_at"] = new_expire.isoformat()
    return True, "resumed", state


async def auto_resume_overdue_freezes(
    bot: Any,
    session: AsyncSession,
    remnawave: RemnawaveClient,
    panel_by_tid: dict[int, list[dict[str, Any]]],
    *,
    cache: Any = None,
    now: datetime | None = None,
) -> tuple[int, set[tuple[int, str]]]:
    """Auto-resume frozen accounts exceeding freeze_max_days; return (resumed_count, still_paused_keys)."""
    store = await get_store_settings(session)
    cur = _utc_now(now)
    max_days = min(7, max(1, int(store.freeze_max_days or 7)))
    cutoff = cur - timedelta(days=max_days)

    rows = (
        await session.execute(
            select(SubscriptionFreeze).where(SubscriptionFreeze.is_paused.is_(True))
        )
    ).scalars().all()

    resumed_count = 0
    still_paused: set[tuple[int, str]] = set()
    for row in rows:
        tid = int(row.telegram_id)
        acc_key = str(row.panel_account_id)
        frozen_dt = _utc_now(row.frozen_at) if row.frozen_at else None
        if frozen_dt is not None and frozen_dt <= cutoff:
            accounts = panel_by_tid.get(tid) or []
            account = next((a for a in accounts if str(a.get("id")) == acc_key), None)
            if account is not None:
                ok, _code, _state = await resume_subscription(
                    session, remnawave, tid, account, cache=cache, now=cur
                )
                if ok:
                    resumed_count += 1
                    try:
                        await bot.send_message(
                            tid,
                            (
                                f"❄️▶️ اشتراک <code>{account.get('username', acc_key)}</code> پس از پایان حداکثر "
                                f"مدت توقف ({store.freeze_max_days} روز) به‌صورت خودکار مجدداً فعال شد."
                            ),
                        )
                    except Exception:
                        pass
                    continue
        still_paused.add((tid, acc_key))

    return resumed_count, still_paused
