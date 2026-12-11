"""Admin accounting CSV export service with UTF-8 BOM, chunked streaming, and CSV injection guard."""
from __future__ import annotations

import csv
import io
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import (
    CardAutoInvoice,
    CryptoInvoice,
    Order,
    OrderStatus,
    ReferralReward,
    Topup,
    User,
    WalletLedger,
)

_DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_CSV_HEADERS = [
    "Kind",
    "Reference_ID",
    "Date_UTC",
    "Telegram_ID",
    "Username",
    "Description",
    "Amount_Toman",
    "Status",
]


def _safe_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet CSV formula injection (CWE-1236) cleanly."""
    text = "" if value is None else str(value)
    if text and text[0] in _DANGEROUS_CSV_PREFIXES:
        return "'" + text
    return text


def _norm_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _format_csv_rows(rows: list[list[str]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerows(rows)
    return buf.getvalue()


async def _fetch_usernames_for_batch(session: AsyncSession, tids: set[int]) -> dict[int, str]:
    if not tids:
        return {}
    res = await session.execute(
        select(User.telegram_id, User.username).where(User.telegram_id.in_(tids))
    )
    return {int(tid): (uname or "") for tid, uname in res.all()}


async def iter_accounting_csv_chunks(
    session: AsyncSession,
    *,
    kind: str = "all",
    days: int = 30,
    batch_size: int = 500,
) -> AsyncIterator[tuple[bytes, int]]:
    """Yield UTF-8 CSV byte chunks row-by-row via paginated DB batches to bound memory usage."""
    clean_kind = str(kind or "all").strip().lower()
    if clean_kind not in {"all", "orders", "topups", "card_auto", "crypto", "ledger", "partners"}:
        clean_kind = "all"

    try:
        days_val = int(days)
    except (TypeError, ValueError):
        days_val = 30
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_val) if days_val > 0 else None
    step = max(50, min(2000, int(batch_size or 500)))

    if clean_kind == "partners":
        partner_headers = [
            "Kind",
            "Partner_ID",
            "Joined_UTC",
            "Telegram_ID",
            "Username",
            "Summary",
            "Commission_Toman",
            "Role",
        ]
        yield ("\ufeff" + _format_csv_rows([partner_headers])).encode("utf-8"), 0

        partners_res = await session.execute(
            select(User)
            .where(
                or_(
                    User.is_reseller.is_(True),
                    User.telegram_id.in_(
                        select(User.referred_by_id).where(User.referred_by_id.is_not(None))
                    ),
                )
            )
            .order_by(User.created_at.desc(), User.id.desc())
        )
        partner_users = list(partners_res.scalars().all())
        if not partner_users:
            return
        ptids = [int(u.telegram_id) for u in partner_users]
        inv_res = await session.execute(
            select(User.referred_by_id, func.count(User.id))
            .where(User.referred_by_id.in_(ptids))
            .group_by(User.referred_by_id)
        )
        inv_map = {int(tid): int(cnt or 0) for tid, cnt in inv_res.all() if tid is not None}

        rw_stmt = (
            select(ReferralReward.inviter_id, func.coalesce(func.sum(ReferralReward.commission_toman), 0))
            .where(ReferralReward.inviter_id.in_(ptids))
            .group_by(ReferralReward.inviter_id)
        )
        if cutoff is not None:
            rw_stmt = rw_stmt.where(ReferralReward.created_at >= cutoff)
        rw_map = {int(tid): int(tot or 0) for tid, tot in (await session.execute(rw_stmt)).all() if tid is not None}

        sales_stmt = (
            select(User.referred_by_id, func.count(Order.id), func.coalesce(func.sum(Order.amount), 0))
            .join(User, User.telegram_id == Order.telegram_id)
            .where(
                User.referred_by_id.in_(ptids),
                Order.status == OrderStatus.PAID.value,
            )
            .group_by(User.referred_by_id)
        )
        if cutoff is not None:
            sales_stmt = sales_stmt.where(Order.created_at >= cutoff)
        sales_map = {
            int(tid): (int(cnt or 0), int(amt or 0))
            for tid, cnt, amt in (await session.execute(sales_stmt)).all()
            if tid is not None
        }

        csv_rows: list[list[str]] = []
        for u in partner_users:
            tid = int(u.telegram_id)
            inv_cnt = inv_map.get(tid, 0)
            ord_cnt, sales_amt = sales_map.get(tid, (0, 0))
            comm_amt = rw_map.get(tid, 0)
            role_lbl = "reseller_partner" if (getattr(u, "is_reseller", False) and inv_cnt > 0) else ("reseller" if getattr(u, "is_reseller", False) else "partner")
            desc = f"Invites={inv_cnt}; PaidOrders={ord_cnt}; SalesToman={sales_amt}; ResellerDisc={int(getattr(u, 'reseller_discount_pct', 0) or 0)}%"
            csv_rows.append([
                "partner",
                f"PRT-{tid}",
                _norm_utc(getattr(u, "created_at", None)).strftime("%Y-%m-%d %H:%M:%S"),
                str(tid),
                _safe_csv_cell(getattr(u, "username", "") or ""),
                _safe_csv_cell(desc),
                str(comm_amt),
                role_lbl,
            ])
        if csv_rows:
            yield _format_csv_rows(csv_rows).encode("utf-8"), len(csv_rows)
        return

    yield ("\ufeff" + _format_csv_rows([_CSV_HEADERS])).encode("utf-8"), 0

    specs: tuple[tuple[str, Any, Any, Any], ...] = (
        ("orders", Order, Order.created_at, lambda o, u: [
            "order", f"ORD-{o.id}", _norm_utc(o.created_at).strftime("%Y-%m-%d %H:%M:%S"),
            str(o.telegram_id), _safe_csv_cell(u.get(int(o.telegram_id), "")),
            _safe_csv_cell(o.service_name), str(int(o.amount or 0)), _safe_csv_cell(o.status),
        ]),
        ("topups", Topup, Topup.created_at, lambda tp, u: [
            "topup", f"TOP-{tp.id}", _norm_utc(tp.created_at).strftime("%Y-%m-%d %H:%M:%S"),
            str(tp.telegram_id), _safe_csv_cell(u.get(int(tp.telegram_id), "")),
            _safe_csv_cell(tp.receipt_hash or "manual"), str(int(tp.amount or 0)), _safe_csv_cell(tp.status),
        ]),
        ("card_auto", CardAutoInvoice, CardAutoInvoice.created_at, lambda ca, u: [
            "card_auto", f"CA-{ca.id}", _norm_utc(ca.paid_at or ca.created_at).strftime("%Y-%m-%d %H:%M:%S"),
            str(ca.telegram_id), _safe_csv_cell(u.get(int(ca.telegram_id), "")),
            _safe_csv_cell(f"card-auto ({ca.exact_amount:,})"),
            str(int(ca.base_amount or ca.exact_amount or 0)), _safe_csv_cell(ca.status),
        ]),
        ("crypto", CryptoInvoice, CryptoInvoice.created_at, lambda cr, u: [
            "crypto", f"CR-{cr.id}", _norm_utc(cr.paid_at or cr.created_at).strftime("%Y-%m-%d %H:%M:%S"),
            str(cr.telegram_id), _safe_csv_cell(u.get(int(cr.telegram_id), "")),
            _safe_csv_cell(f"{(cr.currency or 'TON').upper()} {cr.amount_ton or ''}".strip()),
            str(int(cr.amount_toman or 0)), _safe_csv_cell(cr.status),
        ]),
        ("ledger", WalletLedger, WalletLedger.created_at, lambda le, u: [
            "ledger", f"WLG-{le.id}", _norm_utc(le.created_at).strftime("%Y-%m-%d %H:%M:%S"),
            str(le.telegram_id), _safe_csv_cell(u.get(int(le.telegram_id), "")),
            _safe_csv_cell(f"{le.reason}" + (f" ({le.reference})" if le.reference else "")),
            str(int(le.amount or 0)), _safe_csv_cell(f"bal={int(le.balance_after or 0)}"),
        ]),
    )

    for spec_kind, model, ts_col, row_builder in specs:
        if clean_kind == "all" and spec_kind == "ledger":
            continue
        if clean_kind not in ("all", spec_kind):
            continue
        offset = 0
        while True:
            stmt = select(model).order_by(ts_col.desc(), model.id.desc()).offset(offset).limit(step)
            if cutoff is not None:
                stmt = stmt.where(ts_col >= cutoff)
            batch = (await session.execute(stmt)).scalars().all()
            if not batch:
                break
            tids = {int(item.telegram_id) for item in batch if getattr(item, "telegram_id", None) is not None}
            usernames = await _fetch_usernames_for_batch(session, tids)
            csv_rows = [row_builder(item, usernames) for item in batch]
            yield _format_csv_rows(csv_rows).encode("utf-8"), len(csv_rows)
            if len(batch) < step:
                break
            offset += step


async def build_accounting_csv(
    session: AsyncSession,
    *,
    kind: str = "all",
    days: int = 30,
) -> tuple[bytes, int]:
    """Build UTF-8-SIG (BOM) CSV ledger (collects streamed chunks for Bot document upload)."""
    buf = bytearray()
    total_rows = 0
    async for chunk_bytes, count in iter_accounting_csv_chunks(session, kind=kind, days=days):
        buf.extend(chunk_bytes)
        total_rows += count
    return bytes(buf), total_rows
