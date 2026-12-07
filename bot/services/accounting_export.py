"""Admin accounting CSV export service with UTF-8 BOM, chunked streaming, and CSV injection guard."""
from __future__ import annotations

import csv
import io
from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import CardAutoInvoice, CryptoInvoice, Order, Topup, User, WalletLedger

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
    if clean_kind not in {"all", "orders", "topups", "card_auto", "crypto", "ledger"}:
        clean_kind = "all"

    try:
        days_val = int(days)
    except (TypeError, ValueError):
        days_val = 30
    cutoff = datetime.now(timezone.utc) - timedelta(days=days_val) if days_val > 0 else None
    step = max(50, min(2000, int(batch_size or 500)))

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
