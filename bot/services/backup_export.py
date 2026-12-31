"""Database backup export utilities and serialization table definitions."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import (
    AccountAutoRenew,
    AdminLog,
    AlertSettings,
    AlertState,
    AppSetting,
    BankSmsLog,
    Campaign,
    CardAutoInvoice,
    Coupon,
    CouponUsage,
    CryptoInvoice,
    ExpiryState,
    GiftCard,
    HourlyTrafficSnapshot,
    KnownDevice,
    NodeCost,
    Order,
    RedPacket,
    RedPacketClaim,
    ReferralReward,
    ReportSettings,
    RetentionState,
    ScheduledGiveaway,
    ScheduledGiveawayEntry,
    Service,
    SharedPaymentLink,
    SupportChatMessage,
    SupportMessage,
    Topup,
    TrafficTransfer,
    User,
    UserHourlyTrafficSnapshot,
    Wallet,
    WalletLedger,
    WalletTransfer,
    WeeklyQuestProgress,
)

logger = logging.getLogger(__name__)


def _serialize_val(val: Any) -> Any:
    """Serialize dates, UUIDs, and Enums to JSON-compatible primitives."""
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, UUID):
        return str(val)
    if hasattr(val, "value"):
        return val.value
    return val


def _json_serializer(obj: Any) -> Any:
    """Fallback JSON encoder hook preserving dates, UUIDs, and Enums."""
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, UUID):
        return str(obj)
    if hasattr(obj, "value"):
        return obj.value
    return str(obj)


async def _stream_all(session: AsyncSession, statement: Any, yield_per: int = 500) -> list[Any]:
    """Fetch rows using stream_scalars with yield_per for memory efficiency, with fallback to execute."""
    if hasattr(session, "stream_scalars"):
        try:
            stream = await session.stream_scalars(statement.execution_options(yield_per=yield_per))
            return [x async for x in stream]
        except Exception:
            pass
    res = await session.execute(statement)
    return list(res.scalars().all())


def _extract_attr(row: Any, field: str, default: Any = None, *, serialize: bool = False) -> Any:
    val = getattr(row, field, default)
    if val is None and default is not None:
        val = default
    return _serialize_val(val) if serialize else val


async def _export_rows(
    session: AsyncSession,
    model: Any,
    fields: tuple[str | tuple[str, Any, bool], ...],
    *,
    stream: bool = False,
) -> list[dict[str, Any]]:
    """Export rows of an ORM model using declarative field specs."""
    rows = await (_stream_all(session, select(model)) if stream else _stream_all_fallback(session, model))
    out: list[dict[str, Any]] = []
    for row in rows:
        item: dict[str, Any] = {}
        for spec in fields:
            if isinstance(spec, str):
                item[spec] = _serialize_val(getattr(row, spec))
            else:
                fname, default, ser = spec
                item[fname] = _extract_attr(row, fname, default, serialize=ser)
        out.append(item)
    return out


async def _stream_all_fallback(session: AsyncSession, model: Any) -> list[Any]:
    res = await session.execute(select(model))
    return list(res.scalars().all())


# Declarative export schema: (section_key, model, field_specs, use_streaming)
# field_specs item is either attribute name (serialized) or (attr, default, serialize_bool).
_DECLARATIVE_EXPORT_SPECS: tuple[tuple[str, Any, tuple[str | tuple[str, Any, bool], ...], bool], ...] = (
    ("users", User, (
        "id", "telegram_id", "username", "full_name", "language", "is_verified",
        "is_banned", "has_claimed_trial", "referred_by_id",
        ("campaign_code", None, False), "phone_number", ("email", None, False), "birth_date", "auto_renew",
        ("menu_message_id", None, False), "wheel_last_spin_at", "wheel_streak",
        ("spin_tickets", 0, False), ("card_theme", None, False),
        ("is_reseller", False, False), ("reseller_discount_pct", 0, False), ("reseller_brand_name", None, False),
        "last_active_at", "created_at", "updated_at",
    ), True),
    ("wallets", Wallet, ("telegram_id", "balance", "updated_at"), False),
    ("services", Service, (
        "id", "name", ("description", None, False), ("badge", None, False), "price",
        "duration_days", "traffic_gb", "is_active", "traffic_strategy", "hwid_limit",
        "squad_uuid", ("max_purchases", None, False), ("purchases_count", 0, False),
        ("sort_order", 0, False), "created_at", "updated_at",
    ), False),
    ("coupons", Coupon, (
        "id", "code", ("kind", "discount", False), ("bound_telegram_id", None, False),
        "discount_percent", "discount_amount", "max_uses", "used_count",
        "expires_at", "is_active", "created_at",
    ), False),
    ("topups", Topup, (
        "id", "telegram_id", "amount", "status", "receipt_hash",
        "receipt_photo_id", "created_at", "decided_at", "admin_message_id",
    ), False),
    ("coupon_usages", CouponUsage, ("id", "coupon_id", "telegram_id", "order_id", "discount_applied", "created_at"), False),
    ("support_messages", SupportMessage, ("admin_message_id", "telegram_id", "created_at"), False),
    ("support_chat_messages", SupportChatMessage, ("id", "telegram_id", "external_msg_id", "sender", "text", "created_at"), False),
    ("alert_settings", AlertSettings, ("telegram_id", "traffic_percent", "expire_days", "updated_at"), False),
    ("report_settings", ReportSettings, (
        "telegram_id", "nightly", "weekly", "monthly", "clean_reports", "clean_scopes_json",
        "last_report_message_id", "last_nightly_message_id", "last_weekly_message_id",
        "last_monthly_message_id", "wheel_notify", "wheel_notified",
        "wheel_last_spin_at", "last_wheel_message_id", "updated_at",
    ), False),
    ("admin_logs", AdminLog, ("id", "admin_id", "action", "detail", "target_user_id", "created_at"), True),
    ("alert_states", AlertState, ("account_id", "telegram_id", "traffic_alerted", "expire_alerted", "updated_at"), False),
    ("expiry_states", ExpiryState, ("account_id", "telegram_id", "last_days_left", "disabled_notified", "updated_at"), False),
    ("known_devices", KnownDevice, ("id", "telegram_id", "account_id", "hwid", "platform", "device_model", "created_at"), True),
    ("retention_states", RetentionState, ("telegram_id", ("stage", 1, False), ("last_coupon_code", None, False), "notified_at"), False),
    ("account_auto_renews", AccountAutoRenew, ("id", "telegram_id", "panel_account_id", "enabled", "updated_at"), False),
    ("node_costs", NodeCost, (
        "id", "node_uuid", "node_id", "node_name", "provider", "monthly_cost_toman",
        "monthly_cost_eur", "currency", "due_date", "notes", "alert_notified",
        "created_at", "updated_at",
    ), False),
    ("traffic_snapshots", HourlyTrafficSnapshot, ("id", "timestamp", "total_bytes", "delta_bytes", ("top_country_code", None, False), "created_at"), True),
    ("user_traffic_snapshots", UserHourlyTrafficSnapshot, ("id", "panel_user_id", "timestamp", "total_bytes", "delta_bytes", ("top_country_code", None, False), "created_at"), True),
    ("campaigns", Campaign, ("id", "code", "name", "cost", "created_at"), False),
    ("gift_cards", GiftCard, (
        "id", "code", "sender_telegram_id", "sender_name", "receiver_telegram_id",
        "receiver_username", "delivery_type", "gift_type", "amount", "service_id",
        "service_name", "message", "is_claimed", "claimed_at",
        ("claim_resolution", None, False), ("claimed_order_id", None, False), "created_at",
    ), False),
    ("card_auto_invoices", CardAutoInvoice, (
        "id", "invoice_uuid", "telegram_id", "base_amount", "exact_amount", "exact_rial",
        "card_number", "card_holder", "status", "sms_log_id", "expires_at",
        "created_at", "paid_at",
    ), False),
    ("bank_sms_logs", BankSmsLog, (
        "id", "sender", "raw_message", ("sms_hash", None, False),
        "amount_toman", "bank_detected", "matched_invoice_id", "processed", "created_at",
    ), True),
    ("red_packets", RedPacket, (
        "id", "code", "sender_telegram_id", "sender_name", "split_mode", "total_amount",
        "remaining_amount", "max_claims", "claimed_count", "message", "is_refunded",
        "expires_at", "created_at",
    ), True),
    ("red_packet_claims", RedPacketClaim, ("id", "packet_id", "telegram_id", "claimer_name", "amount", "claimed_at"), True),
    ("wallet_transfers", WalletTransfer, ("id", "sender_telegram_id", "receiver_telegram_id", "amount", "note", "created_at"), True),
    ("weekly_quest_progress", WeeklyQuestProgress, (
        "id", "telegram_id", "week_key", "quest_id", "progress", "target",
        "is_claimed", "claimed_at", "updated_at",
    ), True),
    ("scheduled_giveaways", ScheduledGiveaway, (
        "id", "code", "title", "prize_type", "prize_value", "max_winners",
        "entries_count", "status", "winners_json", "created_by_id",
        "ends_at", "drawn_at", "created_at",
    ), True),
    ("scheduled_giveaway_entries", ScheduledGiveawayEntry, (
        "id", "giveaway_id", "telegram_id", "display_name", "created_at",
    ), True),
    ("shared_payment_links", SharedPaymentLink, (
        "id", "code", "creator_telegram_id", "service_id", "service_name",
        "target_account_id", "target_username", "custom_username", "amount",
        "status", "payer_telegram_id", "order_id", "expires_at", "paid_at", "created_at",
    ), True),
    ("traffic_transfers", TrafficTransfer, (
        "id", "telegram_id", "from_account_id", "from_username",
        "to_account_id", "to_username", "transfer_gb", "created_at",
    ), True),
    ("wallet_ledger", WalletLedger, (
        "id", "telegram_id", "amount", "balance_after", "reason",
        ("reference", None, False), ("idempotency_key", None, False),
        ("note", None, False), "created_at",
    ), True),
)


async def create_database_backup(
    session: AsyncSession,
    out_dir: str | Path | None = None,
    password: str | None = None,
    *,
    require_password: bool = False,
) -> Path:
    """Export all primary database tables to a JSON backup file (or AES-256 ZIP)."""
    from bot.services import backup as backup_mod

    pwd_clean = (password or "").strip()
    if require_password and not pwd_clean:
        raise RuntimeError("BACKUP_PASSWORD is required to create an encrypted backup archive.")

    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y%m%d_%H%M%S")
    data: dict[str, Any] = {"export_date": now.isoformat()}

    for key, model, fields, stream in _DECLARATIVE_EXPORT_SPECS:
        data[key] = await _export_rows(session, model, fields, stream=stream)

    # Custom row transformations for models needing computed normalization
    orders_raw = await _stream_all(session, select(Order))
    data["orders"] = [
        {
            "id": o.id,
            "telegram_id": o.telegram_id,
            "service_id": o.service_id,
            "service_name": o.service_name,
            "amount": o.amount,
            "duration_days": o.duration_days,
            "traffic_gb": o.traffic_gb,
            "panel_user_id": o.panel_user_id,
            "panel_username": o.panel_username,
            "subscription_url": o.subscription_url,
            "status": o.status if isinstance(o.status, str) else getattr(o.status, "value", str(o.status)),
            "is_renewal": getattr(o, "is_renewal", False),
            "refunded_at": _serialize_val(o.refunded_at),
            "snapshot_data": getattr(o, "snapshot_data", None),
            "created_at": _serialize_val(o.created_at),
        }
        for o in orders_raw
    ]

    settings_res = await session.execute(select(AppSetting))
    data["settings"] = {s.key: s.value for s in settings_res.scalars().all()}

    crypto_raw = await _stream_all(session, select(CryptoInvoice))
    data["crypto_invoices"] = [
        {
            "id": ci.id,
            "telegram_id": ci.telegram_id,
            "amount_toman": ci.amount_toman,
            "amount_ton": ci.amount_ton,
            "nanotons": int(ci.nanotons) if ci.nanotons is not None else 0,
            "currency": getattr(ci, "currency", "TON") or "TON",
            "comment": ci.comment,
            "pay_address": ci.pay_address,
            "status": ci.status,
            "tx_hash": ci.tx_hash,
            "expires_at": _serialize_val(ci.expires_at),
            "created_at": _serialize_val(ci.created_at),
            "paid_at": _serialize_val(ci.paid_at),
        }
        for ci in crypto_raw
    ]

    referral_res = await session.execute(select(ReferralReward))
    data["referral_rewards"] = [
        {
            "id": rr.id,
            "inviter_id": rr.inviter_id,
            "referee_id": rr.referee_id,
            "reward_gb": rr.reward_gb,
            "commission_toman": int(getattr(rr, "commission_toman", 0) or 0),
            "applied": rr.applied,
            "created_at": _serialize_val(rr.created_at),
        }
        for rr in referral_res.scalars().all()
    ]

    target_dir = backup_mod._resolve_backup_output_dir(out_dir)
    file_path = target_dir / f"remnabot_backup_{timestamp}.json"

    def _write_file() -> None:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=_json_serializer)

    await asyncio.to_thread(_write_file)

    if password:
        zip_path = await asyncio.to_thread(backup_mod.create_encrypted_backup_archive, file_path, password)
        if zip_path and zip_path.is_file():
            logger.info("Encrypted database backup created at %s", zip_path)
            return zip_path
        file_path.unlink(missing_ok=True)
        raise RuntimeError("Failed to create encrypted database backup archive")

    logger.info("Database backup created at %s", file_path)
    return file_path
