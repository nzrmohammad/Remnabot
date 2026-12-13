from typing import Any

"""Common constants and formatting helpers for reports."""
import logging
from datetime import datetime, timezone

from bot.services.formatting import country_flag, human_bytes, parse_iso

logger = logging.getLogger(__name__)

NIGHTLY_HOUR, NIGHTLY_MINUTE = 23, 59
WEEKLY_HOUR, WEEKLY_MINUTE = 23, 59
MONTHLY_HOUR, MONTHLY_MINUTE = 23, 59
FRIDAY = 4  # datetime.weekday(): Monday=0 … Friday=4

# python weekday() → localized day name.
WEEKDAYS = {
    "fa": ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"],
    "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
}

MAX_BREAKDOWN_DAYS = 90


def _weekday_name(dt: datetime, lang: str) -> str:
    if lang == "fa":
        try:
            import jdatetime

            jd = jdatetime.datetime.fromgregorian(datetime=dt)
            return jdatetime.date.j_weekdays_fa[jd.weekday()]
        except Exception as exc:
            logger.warning("Failed to determine Jalali weekday name: %s", exc)
    names = WEEKDAYS.get(lang, WEEKDAYS["en"])
    return names[dt.weekday()]


def _node_label(row: dict) -> str:
    return f"{country_flag(row.get('countryCode'))} {row.get('name') or '—'}"


def make_node_flag_map(nodes_or_series: list[dict]) -> dict[str, str]:
    """Map node names to country flag representation.
    If multiple nodes share the same country, the first is 'FLAG', subsequent
    nodes are numbered: 'FLAG 2', 'FLAG 3', etc.
    """
    country_nodes: dict[str, list[str]] = {}
    for r in nodes_or_series:
        cc = (r.get("countryCode") or "").upper()
        name = r.get("name") or r.get("nodeName") or "—"
        if cc not in country_nodes:
            country_nodes[cc] = []
        if name not in country_nodes[cc]:
            country_nodes[cc].append(name)

    label_map: dict[str, str] = {}
    for cc, names in country_nodes.items():
        flag = country_flag(cc)
        for idx, name in enumerate(names):
            label_map[name] = flag if idx == 0 else f"{flag} {idx + 1}"
    return label_map


def is_nightly_account_eligible(account: dict, now: datetime) -> bool:
    """Exclude disabled accounts and any account expired >= 24h ago from nightly reports."""
    status = str(account.get("status") or "").upper()
    if status == "DISABLED":
        return False
    expire_at = parse_iso(account.get("expireAt"))
    if expire_at is None:
        return True
    if expire_at.tzinfo is None:
        expire_at = expire_at.replace(tzinfo=now.tzinfo or timezone.utc)
    if (now - expire_at).total_seconds() >= 86400:
        return False
    return True


def is_periodic_account_relevant(
    account: dict,
    period_start: datetime,
    period_total: int,
) -> bool:
    """Keep active/non-disabled accounts, or expired/disabled ones only if they had traffic in-period."""
    if period_total > 0:
        return True
    status = str(account.get("status") or "").upper()
    if status == "DISABLED":
        return False
    expire_at = parse_iso(account.get("expireAt"))
    if expire_at is not None:
        if expire_at.tzinfo is None:
            expire_at = expire_at.replace(tzinfo=period_start.tzinfo or timezone.utc)
        if expire_at < period_start:
            return False
    return True


def _series_rows(series: list[dict]) -> list[dict]:
    """Normalize + sort a bandwidth-stats series by total, drop empty nodes."""
    rows = [r for r in series if int(r.get("total") or 0) > 0]
    return sorted(rows, key=lambda r: int(r.get("total") or 0), reverse=True)


def _breakdown_lines(rows: list[dict], value_key: int | None = None) -> list[str]:
    """One line per node. value_key: index into `data` (per-day
    value) or None to use the range total."""
    lines = []
    for row in rows:
        if value_key is None:
            value = int(row.get("total") or 0)
        else:
            data = row.get("data") or []
            value = int(data[value_key]) if value_key < len(data) else 0
        if value <= 0:
            continue
        lines.append(f"{_node_label(row)} : {human_bytes(value)}")
    return lines


async def get_financial_metrics(session: Any, since_utc: datetime, until_utc: datetime | None = None) -> dict[str, int]:
    """Calculate centralized financial metrics (orders vs topups) in a given UTC interval without double counting."""
    from sqlalchemy import func, select

    from bot.db.models import Order, Topup

    # 1. Paid store orders (actual service purchases)
    orders_stmt = select(
        func.count(Order.id),
        func.coalesce(func.sum(Order.amount), 0),
    ).where(
        Order.created_at >= since_utc,
        Order.status == "paid",
    )
    if until_utc is not None:
        orders_stmt = orders_stmt.where(Order.created_at <= until_utc)
    orders_res = await session.execute(orders_stmt)
    orders_row = orders_res.one()
    orders_count = int(orders_row[0] or 0)
    orders_revenue = int(orders_row[1] or 0)

    # 2. Approved wallet topups (actual cash inflow)
    topups_stmt = select(
        func.count(Topup.id),
        func.coalesce(func.sum(Topup.amount), 0),
    ).where(
        Topup.decided_at >= since_utc,
        Topup.status == "approved",
    )
    if until_utc is not None:
        topups_stmt = topups_stmt.where(Topup.decided_at <= until_utc)
    topups_res = await session.execute(topups_stmt)
    topups_row = topups_res.one()
    topups_count = int(topups_row[0] or 0)
    topups_amount = int(topups_row[1] or 0)

    return {
        "orders_count": orders_count,
        "orders_revenue": orders_revenue,
        "topups_count": topups_count,
        "topups_amount": topups_amount,
    }


async def get_financial_metrics_today(session: Any, start_of_day_utc: datetime) -> dict[str, int]:
    """Calculate centralized financial metrics for today (orders vs topups) without double counting."""
    return await get_financial_metrics(session, start_of_day_utc)


def format_financial_summary(fin: dict[str, int], fmt_fn=None) -> str:
    """Format orders and topups financial summary string consistently."""
    if fmt_fn is None:
        def fmt_fn(v: int) -> str:
            return f"{v:,}"

    orders_count = fin.get("orders_count", 0)
    orders_revenue = fin.get("orders_revenue", 0)
    topups_count = fin.get("topups_count", 0)
    topups_amount = fin.get("topups_amount", 0)

    if orders_count > 0 and topups_count > 0:
        return f"{orders_count} خرید ({fmt_fn(orders_revenue)} ت) | {topups_count} واریز ({fmt_fn(topups_amount)} ت)"
    elif orders_count > 0:
        return f"{orders_count} خرید ({fmt_fn(orders_revenue)} تومان)"
    elif topups_count > 0:
        return f"{topups_count} واریز نقدی ({fmt_fn(topups_amount)} تومان)"
    return "0"


async def clean_prior_user_report(
    bot: Any,
    chat_id: int,
    target_msg_id: int | None,
    *,
    lang: str = "fa",
    cache: Any = None,
    cache_key: str | None = None,
) -> None:
    """Delete previous user report message; collapse it via edit if Telegram blocks >48h private delete."""
    eff_mid = target_msg_id
    if not eff_mid and cache and cache_key and hasattr(cache, "get"):
        try:
            cached_val = await cache.get(cache_key)
            if isinstance(cached_val, int) or (isinstance(cached_val, str) and cached_val.isdigit()):
                eff_mid = int(cached_val)
        except Exception:
            eff_mid = None
    if not eff_mid:
        return

    try:
        await bot.delete_message(chat_id, int(eff_mid))
        return
    except Exception as exc:
        err_l = str(exc).lower()
        if any(p in err_l for p in ("can't be deleted", "cant be deleted", "too old", "for everyone")):
            placeholder = (
                "🗂 <i>گزارش قبلی با گزارش جدید جایگزین شد.</i>"
                if lang == "fa"
                else "🗂 <i>Previous report replaced by a newer report.</i>"
            )
            try:
                await bot.edit_message_text(
                    chat_id=chat_id,
                    message_id=int(eff_mid),
                    text=placeholder,
                    reply_markup=None,
                    parse_mode="HTML",
                )
                return
            except Exception as edit_exc:
                logger.debug("Fallback edit for >48h report msg %s failed: %s", eff_mid, edit_exc)
        logger.warning("Failed to delete last report message %s: %s", eff_mid, exc)


async def save_user_report_msg_id(
    prefs: Any,
    attr_name: str,
    msg: Any,
    *,
    cache: Any = None,
    cache_key: str | None = None,
) -> None:
    """Persist latest sent report message_id on ReportSettings and optional Redis cache."""
    mid = getattr(msg, "message_id", None)
    if type(mid) is not int:
        return
    if prefs is not None:
        setattr(prefs, attr_name, mid)
        if attr_name == "last_nightly_message_id":
            prefs.last_report_message_id = mid
    if cache and cache_key and hasattr(cache, "set"):
        try:
            await cache.set(cache_key, mid, ttl_seconds=86400 * 35)
        except Exception:
            pass
