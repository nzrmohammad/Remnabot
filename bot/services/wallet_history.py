"""Unified wallet transaction history & top-up method classification (SSOT for Bot and Mini App)."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime
from sqlalchemy import func, literal, or_, select, union_all

from bot.db.models import (
    AdminLog,
    CardAutoInvoice,
    CryptoInvoice,
    Order,
    OrderStatus,
    RedPacket,
    RedPacketClaim,
    Topup,
    WalletLedger,
    WalletTransfer,
)
from bot.locales.texts import normalize_lang

logger = logging.getLogger(__name__)

_TOPUP_METHOD_MAP: tuple[tuple[str, tuple[str, str]], ...] = (
    ("stars:", ("⭐️ تلگرام استارز", "⭐️ Telegram Stars")),
    ("ton:", ("💎 تون (TON)", "💎 TON")),
    ("trx:", ("🔴 ترون (TRX)", "🔴 TRX")),
    ("pol:", ("🟣 پلیگان (POL)", "🟣 POL")),
    ("voucher:", ("🎟 کارت شارژ", "🎟 Voucher")),
    ("admin:", ("👤 شارژ دستی", "👤 Admin Top-up")),
    ("c2c:", ("⚡️ کارت‌به‌کارت آنی", "⚡️ Instant Card Transfer")),
    ("auto_c2c:", ("⚡️ کارت‌به‌کارت آنی", "⚡️ Instant Card Transfer")),
)

_AMOUNT_EN_RE = re.compile(r"amount=(\d+)")
_AMOUNT_FA_RE = re.compile(r"([\d,]+)\s*تومان")


def classify_topup_method(receipt_hash: str | None, lang: str = "fa") -> tuple[str, str]:
    """Return (method_key, localized_label) for a Topup receipt_hash."""
    raw = str(receipt_hash or "")
    idx = 0 if lang == "fa" else 1
    for prefix, labels in _TOPUP_METHOD_MAP:
        if raw.startswith(prefix):
            return prefix.rstrip(":"), labels[idx]
    return "card", ("💳 کارت به کارت" if lang == "fa" else "💳 Card Transfer")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def format_jalali_dt(dt: Any, tz_name: str) -> str:
    """Format a datetime object into YYYY/MM/DD - HH:MM Jalali string in target timezone."""
    if not dt:
        return ""
    local_dt = dt.astimezone(ZoneInfo(tz_name)) if getattr(dt, "tzinfo", None) else dt
    j_dt = jdatetime.datetime.fromgregorian(datetime=local_dt)
    return f"{j_dt.year}/{j_dt.month:02d}/{j_dt.day:02d} - {j_dt.hour:02d}:{j_dt.minute:02d}"


def _format_tx_date(dt: Any, tz_name: str, lang: str) -> tuple[str, str]:
    """Return (date_jalali, date_formatted) so legacy callers and localized UI both work cleanly."""
    jalali_str = format_jalali_dt(dt, tz_name)
    if normalize_lang(lang) == "fa" or not dt:
        return jalali_str, jalali_str
    local_dt = dt.astimezone(ZoneInfo(tz_name)) if getattr(dt, "tzinfo", None) else dt
    return jalali_str, local_dt.strftime("%Y-%m-%d - %H:%M")


_LEDGER_EXTRA_REASONS: tuple[str, ...] = (
    "voucher_redeem",
    "gift_send",
    "gift_claim",
    "red_packet_refund",
    "referral_commission",
    "happy_hour_bonus",
    "giveaway_prize",
    "pay_link_debit",
    "pay_link_rollback",
)
_LEDGER_LABELS: dict[str, tuple[str, str]] = {
    "voucher_redeem": ("شارژ با کارت هدیه / ووچر", "Voucher Redeem"),
    "gift_send": ("ارسال کارت هدیه", "Gift Card Sent"),
    "gift_claim": ("دریافت کارت هدیه", "Gift Card Claimed"),
    "red_packet_refund": ("استرداد مابقی پاکت شانس", "Red Packet Refund"),
    "referral_commission": ("پورسانت دعوت از دوستان", "Referral Commission"),
    "happy_hour_bonus": ("بونوس هدیه شارژ (Happy Hour)", "Happy Hour Deposit Bonus"),
    "giveaway_prize": ("جایزه قرعه‌کشی زمان‌دار", "Giveaway Prize Credit"),
    "pay_link_debit": ("پرداخت اشتراک برای دوست", "Paid Friend Checkout Link"),
    "pay_link_rollback": ("بازگشت وجه لینک پرداخت ناموفق", "Checkout Link Refund"),
}


async def fetch_user_transactions(
    session: Any,
    telegram_id: int,
    tz_name: str = "Asia/Tehran",
    *,
    include_failed_orders: bool = True,
    limit: int = 50,
    offset: int = 0,
    lang: str = "fa",
) -> list[dict[str, Any]]:
    """Fetch unified wallet movements using DB-level UNION ALL pagination (newest first)."""
    norm_lang = normalize_lang(lang)
    is_fa = norm_lang == "fa"
    unit_label = "تومان" if is_fa else "Toman"
    safe_limit = max(1, min(200, int(limit or 50)))
    safe_offset = max(0, int(offset or 0))
    history_items: list[dict[str, Any]] = []
    try:
        order_filters = [Order.telegram_id == telegram_id]
        if not include_failed_orders:
            order_filters.append(Order.status != OrderStatus.FAILED)

        union_q = union_all(
            select(literal("order").label("kind"), Order.id.label("row_id"), Order.created_at.label("sort_ts")).where(*order_filters),
            select(literal("topup").label("kind"), Topup.id.label("row_id"), Topup.created_at.label("sort_ts")).where(
                Topup.telegram_id == telegram_id
            ),
            select(literal("admin_adjust").label("kind"), AdminLog.id.label("row_id"), AdminLog.created_at.label("sort_ts")).where(
                AdminLog.action.in_(["wallet_charge", "wallet_deduct", "balance_add", "balance_sub"]),
                AdminLog.target_user_id == telegram_id,
            ),
            select(
                literal("card_auto").label("kind"),
                CardAutoInvoice.id.label("row_id"),
                func.coalesce(CardAutoInvoice.paid_at, CardAutoInvoice.created_at).label("sort_ts"),
            ).where(CardAutoInvoice.telegram_id == telegram_id, CardAutoInvoice.status == "paid"),
            select(
                literal("crypto").label("kind"),
                CryptoInvoice.id.label("row_id"),
                func.coalesce(CryptoInvoice.paid_at, CryptoInvoice.created_at).label("sort_ts"),
            ).where(CryptoInvoice.telegram_id == telegram_id, CryptoInvoice.status == "paid"),
            select(
                literal("p2p_transfer").label("kind"),
                WalletTransfer.id.label("row_id"),
                WalletTransfer.created_at.label("sort_ts"),
            ).where(or_(WalletTransfer.sender_telegram_id == telegram_id, WalletTransfer.receiver_telegram_id == telegram_id)),
            select(literal("red_packet_send").label("kind"), RedPacket.id.label("row_id"), RedPacket.created_at.label("sort_ts")).where(
                RedPacket.sender_telegram_id == telegram_id
            ),
            select(literal("red_packet_claim").label("kind"), RedPacketClaim.id.label("row_id"), RedPacketClaim.claimed_at.label("sort_ts")).where(
                RedPacketClaim.telegram_id == telegram_id
            ),
            select(literal("ledger").label("kind"), WalletLedger.id.label("row_id"), WalletLedger.created_at.label("sort_ts")).where(
                WalletLedger.telegram_id == telegram_id,
                WalletLedger.reason.in_(_LEDGER_EXTRA_REASONS),
            ),
        ).subquery()

        page_rows = (
            await session.execute(
                select(union_q.c.kind, union_q.c.row_id)
                .order_by(union_q.c.sort_ts.desc(), union_q.c.row_id.desc())
                .offset(safe_offset)
                .limit(safe_limit)
            )
        ).all()

        ids_by_kind: dict[str, list[int]] = {}
        for kind, row_id in page_rows:
            ids_by_kind.setdefault(str(kind), []).append(int(row_id))

        if ids_by_kind.get("order"):
            orders_res = await session.execute(select(Order).where(Order.id.in_(ids_by_kind["order"])))
            for o in orders_res.scalars().all():
                raw_st = (o.status.value if hasattr(o.status, "value") else str(o.status or "")).lower()
                o_dt = _as_utc(o.created_at)
                if raw_st == "paid":
                    st_text, st_color, is_pos = ("موفق" if is_fa else "Paid"), "emerald", False
                elif raw_st == "refunded":
                    st_text, st_color, is_pos = ("مسترد شده" if is_fa else "Refunded"), "purple", True
                elif raw_st == "pending":
                    st_text, st_color, is_pos = ("در انتظار پرداخت" if is_fa else "Pending"), "amber", False
                else:
                    st_text, st_color, is_pos = ("ناموفق" if is_fa else "Failed"), "rose", False

                d_jalali, d_fmt = _format_tx_date(o.created_at, tz_name, norm_lang)
                history_items.append({
                    "id": o.id,
                    "type": "order",
                    "title": f"{'خرید' if is_fa else 'Purchase'} {o.service_name}",
                    "service_id": o.service_id,
                    "service_name": o.service_name,
                    "is_custom": not bool(o.service_id) and "دلخواه" in (o.service_name or ""),
                    "traffic_gb": o.traffic_gb or 0,
                    "duration_days": o.duration_days or 0,
                    "amount": o.amount,
                    "amount_formatted": f"{o.amount:,} {unit_label}",
                    "is_positive": is_pos,
                    "status": st_text,
                    "raw_status": raw_st,
                    "status_color": st_color,
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": o_dt.timestamp() if o_dt else 0,
                })

        if ids_by_kind.get("topup"):
            topups_res = await session.execute(select(Topup).where(Topup.id.in_(ids_by_kind["topup"])))
            for tp in topups_res.scalars().all():
                t_dt = _as_utc(tp.created_at)
                st = (tp.status or "pending").lower()
                _, method_label = classify_topup_method(getattr(tp, "receipt_hash", None), lang=norm_lang)
                clean_method = method_label.split(" ", 1)[1] if " " in method_label else method_label
                if st == "approved":
                    tp_status = "تایید شده" if is_fa else "Approved"
                elif st == "rejected":
                    tp_status = "رد شده" if is_fa else "Rejected"
                else:
                    tp_status = "در انتظار بررسی" if is_fa else "Pending Review"
                d_jalali, d_fmt = _format_tx_date(tp.created_at, tz_name, norm_lang)
                history_items.append({
                    "id": tp.id,
                    "type": "topup",
                    "title": f"{'افزایش موجودی' if is_fa else 'Top-up'} ({clean_method})",
                    "method_label": method_label,
                    "amount": tp.amount,
                    "amount_formatted": f"{tp.amount:,} {unit_label}",
                    "is_positive": st == "approved",
                    "status": tp_status,
                    "raw_status": st,
                    "status_color": "emerald" if st == "approved" else ("rose" if st == "rejected" else "amber"),
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": t_dt.timestamp() if t_dt else 0,
                })

        if ids_by_kind.get("admin_adjust"):
            admin_logs_res = await session.execute(select(AdminLog).where(AdminLog.id.in_(ids_by_kind["admin_adjust"])))
            for al in admin_logs_res.scalars().all():
                al_dt = _as_utc(al.created_at)
                is_pos = al.action in ("wallet_charge", "balance_add")
                parsed_amt = 0
                m = _AMOUNT_EN_RE.search(al.detail or "") or _AMOUNT_FA_RE.search(al.detail or "")
                if m:
                    try:
                        parsed_amt = int(m.group(1).replace(",", ""))
                    except Exception:
                        parsed_amt = 0
                d_jalali, d_fmt = _format_tx_date(al.created_at, tz_name, norm_lang)
                history_items.append({
                    "id": al.id,
                    "type": "admin_adjust",
                    "title": ("شارژ دستی مدیریت" if is_pos else "کسر دستی مدیریت") if is_fa else ("Admin Credit" if is_pos else "Admin Debit"),
                    "amount": parsed_amt,
                    "amount_formatted": f"{parsed_amt:,} {unit_label}" if parsed_amt else "--",
                    "is_positive": is_pos,
                    "status": "ثبت شد" if is_fa else "Recorded",
                    "raw_status": "approved" if is_pos else "deducted",
                    "status_color": "emerald" if is_pos else "rose",
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": al_dt.timestamp() if al_dt else 0,
                })

        if ids_by_kind.get("card_auto"):
            card_auto_res = await session.execute(select(CardAutoInvoice).where(CardAutoInvoice.id.in_(ids_by_kind["card_auto"])))
            for ca in card_auto_res.scalars().all():
                raw_ca_dt = ca.paid_at or ca.created_at
                ca_dt = _as_utc(raw_ca_dt)
                d_jalali, d_fmt = _format_tx_date(raw_ca_dt, tz_name, norm_lang)
                history_items.append({
                    "id": f"ca_{ca.id}",
                    "type": "card_auto",
                    "title": "افزایش موجودی (کارت به کارت خودکار)" if is_fa else "Top-up (Instant Card Transfer)",
                    "amount": ca.exact_amount,
                    "amount_formatted": f"{ca.exact_amount:,} {unit_label}",
                    "is_positive": True,
                    "status": "تایید خودکار" if is_fa else "Auto-Verified",
                    "raw_status": "paid",
                    "status_color": "emerald",
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": ca_dt.timestamp() if ca_dt else 0,
                })

        if ids_by_kind.get("crypto"):
            crypto_res = await session.execute(select(CryptoInvoice).where(CryptoInvoice.id.in_(ids_by_kind["crypto"])))
            for cr in crypto_res.scalars().all():
                raw_cr_dt = cr.paid_at or cr.created_at
                cr_dt = _as_utc(raw_cr_dt)
                cr_curr = (cr.currency or "TON").upper()
                d_jalali, d_fmt = _format_tx_date(raw_cr_dt, tz_name, norm_lang)
                history_items.append({
                    "id": f"cr_{cr.id}",
                    "type": "crypto",
                    "currency": cr_curr,
                    "title": f"شارژ کیف پول (رمزارز {cr_curr})" if is_fa else f"Wallet Top-up ({cr_curr})",
                    "amount": cr.amount_toman,
                    "amount_formatted": f"{cr.amount_toman:,} {unit_label}",
                    "is_positive": True,
                    "status": "تایید شده" if is_fa else "Approved",
                    "raw_status": "paid",
                    "status_color": "emerald",
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": cr_dt.timestamp() if cr_dt else 0,
                })

        if ids_by_kind.get("p2p_transfer"):
            transfer_res = await session.execute(select(WalletTransfer).where(WalletTransfer.id.in_(ids_by_kind["p2p_transfer"])))
            for tr in transfer_res.scalars().all():
                tr_dt = _as_utc(tr.created_at)
                is_pos = tr.receiver_telegram_id == telegram_id
                d_jalali, d_fmt = _format_tx_date(tr.created_at, tz_name, norm_lang)
                history_items.append({
                    "id": f"tr_{tr.id}",
                    "type": "p2p_transfer",
                    "title": (
                        ("دریافت انتقال کیف پول" if is_pos else "انتقال کیف پول به کاربر")
                        if is_fa
                        else ("Received Wallet Transfer" if is_pos else "Sent Wallet Transfer")
                    ),
                    "amount": tr.amount,
                    "amount_formatted": f"{tr.amount:,} {unit_label}",
                    "is_positive": is_pos,
                    "status": "موفق" if is_fa else "Completed",
                    "raw_status": "paid",
                    "status_color": "emerald" if is_pos else "rose",
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": tr_dt.timestamp() if tr_dt else 0,
                })

        if ids_by_kind.get("red_packet_send"):
            rp_sent_res = await session.execute(select(RedPacket).where(RedPacket.id.in_(ids_by_kind["red_packet_send"])))
            for rp in rp_sent_res.scalars().all():
                rp_dt = _as_utc(rp.created_at)
                d_jalali, d_fmt = _format_tx_date(rp.created_at, tz_name, norm_lang)
                history_items.append({
                    "id": f"rp_{rp.id}",
                    "type": "red_packet_send",
                    "title": (
                        f"ایجاد پاکت شانس گروهی ({rp.claimed_count}/{rp.max_claims})"
                        if is_fa
                        else f"Created Group Red Packet ({rp.claimed_count}/{rp.max_claims})"
                    ),
                    "amount": rp.total_amount,
                    "amount_formatted": f"{rp.total_amount:,} {unit_label}",
                    "is_positive": False,
                    "status": ("مسترد شده" if is_fa else "Refunded") if rp.is_refunded else ("ارسال شده" if is_fa else "Created"),
                    "raw_status": "refunded" if rp.is_refunded else "paid",
                    "status_color": "purple" if rp.is_refunded else "rose",
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": rp_dt.timestamp() if rp_dt else 0,
                })

        if ids_by_kind.get("red_packet_claim"):
            rp_claim_res = await session.execute(select(RedPacketClaim).where(RedPacketClaim.id.in_(ids_by_kind["red_packet_claim"])))
            for cl in rp_claim_res.scalars().all():
                cl_dt = _as_utc(cl.claimed_at)
                d_jalali, d_fmt = _format_tx_date(cl.claimed_at, tz_name, norm_lang)
                history_items.append({
                    "id": f"rpc_{cl.id}",
                    "type": "red_packet_claim",
                    "title": "دریافت پاکت شانس گروهی" if is_fa else "Claimed Group Red Packet",
                    "amount": cl.amount,
                    "amount_formatted": f"{cl.amount:,} {unit_label}",
                    "is_positive": True,
                    "status": "دریافت شد" if is_fa else "Claimed",
                    "raw_status": "paid",
                    "status_color": "emerald",
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": cl_dt.timestamp() if cl_dt else 0,
                })

        if ids_by_kind.get("ledger"):
            ledger_res = await session.execute(select(WalletLedger).where(WalletLedger.id.in_(ids_by_kind["ledger"])))
            for le in ledger_res.scalars().all():
                le_dt = _as_utc(le.created_at)
                is_pos = int(le.amount or 0) > 0
                abs_amt = abs(int(le.amount or 0))
                lbl_pair = _LEDGER_LABELS.get(le.reason, ("تراکنش کیف پول", "Wallet Transaction"))
                d_jalali, d_fmt = _format_tx_date(le.created_at, tz_name, norm_lang)
                history_items.append({
                    "id": f"lg_{le.id}",
                    "type": le.reason,
                    "title": lbl_pair[0] if is_fa else lbl_pair[1],
                    "amount": abs_amt,
                    "amount_formatted": f"{abs_amt:,} {unit_label}",
                    "balance_after": int(le.balance_after or 0),
                    "is_positive": is_pos,
                    "status": ("واریز شد" if is_fa else "Credited") if is_pos else ("کسر شد" if is_fa else "Debited"),
                    "raw_status": "paid",
                    "status_color": "emerald" if is_pos else "rose",
                    "date_jalali": d_jalali,
                    "date_formatted": d_fmt,
                    "timestamp": le_dt.timestamp() if le_dt else 0,
                })

        history_items.sort(key=lambda x: x["timestamp"], reverse=True)
    except Exception as exc:
        logger.warning("Failed to fetch transaction history for %s: %s", telegram_id, exc)

    return history_items
