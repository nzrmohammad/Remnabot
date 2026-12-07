"""Admin accounting CSV export service with UTF-8 BOM and formula-injection protection."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import CardAutoInvoice, CryptoInvoice, Order, Topup, User

_DANGEROUS_CSV_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _safe_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet CSV formula injection (CWE-1236) cleanly."""
    text = "" if value is None else str(value)
    if text and text[0] in _DANGEROUS_CSV_PREFIXES:
        return "'" + text
    return text


async def build_accounting_csv(
    session: AsyncSession,
    *,
    kind: str = "all",
    days: int = 30,
) -> tuple[bytes, int]:
    """Build UTF-8-SIG (BOM) CSV ledger for orders, topups, card-auto, and crypto invoices."""
    clean_kind = str(kind or "all").strip().lower()
    if clean_kind not in {"all", "orders", "topups", "card_auto", "crypto"}:
        clean_kind = "all"

    try:
        days_val = int(days)
    except (TypeError, ValueError):
        days_val = 30
    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=days_val)
        if days_val > 0
        else None
    )

    users_res = await session.execute(select(User.telegram_id, User.username))
    usernames = {int(tid): (uname or "") for tid, uname in users_res.all()}

    rows: list[tuple[datetime, list[str]]] = []
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)

    def _norm_dt(dt: datetime | None) -> datetime:
        if dt is None:
            return epoch
        return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

    if clean_kind in ("all", "orders"):
        stmt = select(Order)
        if cutoff is not None:
            stmt = stmt.where(Order.created_at >= cutoff)
        for o in (await session.execute(stmt)).scalars().all():
            dt = _norm_dt(o.created_at)
            rows.append((
                dt,
                [
                    "order",
                    f"ORD-{o.id}",
                    dt.strftime("%Y-%m-%d %H:%M:%S"),
                    str(o.telegram_id),
                    _safe_csv_cell(usernames.get(int(o.telegram_id), "")),
                    _safe_csv_cell(o.service_name),
                    str(int(o.amount or 0)),
                    _safe_csv_cell(o.status),
                ],
            ))

    if clean_kind in ("all", "topups"):
        stmt = select(Topup)
        if cutoff is not None:
            stmt = stmt.where(Topup.created_at >= cutoff)
        for tp in (await session.execute(stmt)).scalars().all():
            dt = _norm_dt(tp.created_at)
            rows.append((
                dt,
                [
                    "topup",
                    f"TOP-{tp.id}",
                    dt.strftime("%Y-%m-%d %H:%M:%S"),
                    str(tp.telegram_id),
                    _safe_csv_cell(usernames.get(int(tp.telegram_id), "")),
                    _safe_csv_cell(tp.receipt_hash or "manual"),
                    str(int(tp.amount or 0)),
                    _safe_csv_cell(tp.status),
                ],
            ))

    if clean_kind in ("all", "card_auto"):
        stmt = select(CardAutoInvoice)
        if cutoff is not None:
            stmt = stmt.where(CardAutoInvoice.created_at >= cutoff)
        for ca in (await session.execute(stmt)).scalars().all():
            dt = _norm_dt(ca.paid_at or ca.created_at)
            rows.append((
                dt,
                [
                    "card_auto",
                    f"CA-{ca.id}",
                    dt.strftime("%Y-%m-%d %H:%M:%S"),
                    str(ca.telegram_id),
                    _safe_csv_cell(usernames.get(int(ca.telegram_id), "")),
                    _safe_csv_cell(f"card-auto ({ca.exact_amount:,})"),
                    str(int(ca.base_amount or ca.exact_amount or 0)),
                    _safe_csv_cell(ca.status),
                ],
            ))

    if clean_kind in ("all", "crypto"):
        stmt = select(CryptoInvoice)
        if cutoff is not None:
            stmt = stmt.where(CryptoInvoice.created_at >= cutoff)
        for cr in (await session.execute(stmt)).scalars().all():
            dt = _norm_dt(cr.paid_at or cr.created_at)
            curr = (cr.currency or "TON").upper()
            rows.append((
                dt,
                [
                    "crypto",
                    f"CR-{cr.id}",
                    dt.strftime("%Y-%m-%d %H:%M:%S"),
                    str(cr.telegram_id),
                    _safe_csv_cell(usernames.get(int(cr.telegram_id), "")),
                    _safe_csv_cell(f"{curr} {cr.amount_ton or ''}".strip()),
                    str(int(cr.amount_toman or 0)),
                    _safe_csv_cell(cr.status),
                ],
            ))

    rows.sort(key=lambda r: r[0], reverse=True)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Kind", "Reference_ID", "Date_UTC", "Telegram_ID", "Username", "Description", "Amount_Toman", "Status"])
    for _, row_cells in rows:
        writer.writerow(row_cells)

    return ("\ufeff" + buf.getvalue()).encode("utf-8"), len(rows)
