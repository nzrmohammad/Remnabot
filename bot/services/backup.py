"""Database backup export service."""
import asyncio
import json
import logging
from datetime import date, datetime, timezone
from pathlib import Path
from uuid import UUID

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import admin_thread_kwargs
from bot.db.models import (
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
    Service,
    SupportChatMessage,
    SupportMessage,
    Topup,
    TopupStatus,
    User,
    Wallet,
    WalletTransfer,
    WeeklyQuestProgress,
)
from bot.services.formatting import now_tz

logger = logging.getLogger(__name__)


def _serialize_val(val):
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if isinstance(val, UUID):
        return str(val)
    if hasattr(val, "value"):
        return val.value
    return val


def _json_serializer(obj):
    if isinstance(obj, (datetime, date)):
        return obj.isoformat()
    if isinstance(obj, UUID):
        return str(obj)
    if hasattr(obj, "value"):
        return obj.value
    return str(obj)


_SERIAL_ID_MODELS = (
    User, Service, Order, Topup, CryptoInvoice, Coupon, CouponUsage,
    ReferralReward, AdminLog, KnownDevice, CardAutoInvoice, BankSmsLog,
    NodeCost, HourlyTrafficSnapshot, Campaign, GiftCard,
    RedPacket, RedPacketClaim, WalletTransfer, WeeklyQuestProgress,
)


async def _sync_postgres_sequences(session: AsyncSession) -> None:
    """Advance PostgreSQL serial sequences past max(id) after explicit-ID restores."""
    bind = session.get_bind() if hasattr(session, "get_bind") else getattr(session, "bind", None)
    dialect = getattr(bind, "dialect", None)
    if getattr(dialect, "name", None) != "postgresql":
        return
    for model in _SERIAL_ID_MODELS:
        max_id = (await session.execute(select(func.max(model.id)))).scalar_one_or_none()
        if max_id is not None:
            await session.execute(
                text("SELECT setval(pg_get_serial_sequence(:tbl, 'id'), :val, true)"),
                {"tbl": model.__tablename__, "val": int(max_id)},
            )


async def _stream_all(session: AsyncSession, statement, yield_per: int = 500) -> list:
    """Fetch rows using stream_scalars with yield_per for memory efficiency, with fallback to execute."""
    if hasattr(session, "stream_scalars"):
        try:
            stream = await session.stream_scalars(statement.execution_options(yield_per=yield_per))
            return [x async for x in stream]
        except Exception:
            pass
    res = await session.execute(statement)
    return list(res.scalars().all())


async def create_database_backup(
    session: AsyncSession,
    out_dir: str | Path | None = None,
    password: str | None = None,
    *,
    require_password: bool = False,
) -> Path:
    """Export all primary database tables to a JSON backup file."""
    pwd_clean = (password or "").strip()
    if require_password and not pwd_clean:
        raise RuntimeError("BACKUP_PASSWORD is required to create an encrypted backup archive.")
    now = datetime.now(timezone.utc)
    timestamp = now.strftime("%Y%m%d_%H%M%S")

    # 1. Users
    users_raw = await _stream_all(session, select(User))
    users = [
        {
            "id": u.id,
            "telegram_id": u.telegram_id,
            "username": u.username,
            "full_name": u.full_name,
            "language": u.language,
            "is_verified": u.is_verified,
            "is_banned": u.is_banned,
            "has_claimed_trial": u.has_claimed_trial,
            "referred_by_id": u.referred_by_id,
            "campaign_code": getattr(u, "campaign_code", None),
            "phone_number": u.phone_number,
            "birth_date": _serialize_val(u.birth_date),
            "auto_renew": u.auto_renew,
            "menu_message_id": getattr(u, "menu_message_id", None),
            "wheel_last_spin_at": _serialize_val(u.wheel_last_spin_at),
            "wheel_streak": u.wheel_streak,
            "spin_tickets": getattr(u, "spin_tickets", 0),
            "card_theme": getattr(u, "card_theme", None),
            "last_active_at": _serialize_val(u.last_active_at),
            "created_at": _serialize_val(u.created_at),
        }
        for u in users_raw
    ]

    # 2. Wallets
    wallets_res = await session.execute(select(Wallet))
    wallets = [
        {"telegram_id": w.telegram_id, "balance": w.balance}
        for w in wallets_res.scalars().all()
    ]

    # 3. Orders
    orders_raw = await _stream_all(session, select(Order))
    orders = [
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

    # 4. Services
    services_res = await session.execute(select(Service))
    services = [
        {
            "id": s.id,
            "name": s.name,
            "description": getattr(s, "description", None),
            "badge": getattr(s, "badge", None),
            "price": s.price,
            "duration_days": s.duration_days,
            "traffic_gb": s.traffic_gb,
            "is_active": s.is_active,
            "traffic_strategy": s.traffic_strategy,
            "hwid_limit": s.hwid_limit,
            "squad_uuid": s.squad_uuid,
            "max_purchases": getattr(s, "max_purchases", None),
            "purchases_count": getattr(s, "purchases_count", 0),
            "sort_order": getattr(s, "sort_order", 0),
        }
        for s in services_res.scalars().all()
    ]

    # 5. Coupons
    coupons_res = await session.execute(select(Coupon))
    coupons = [
        {
            "id": c.id,
            "code": c.code,
            "kind": getattr(c, "kind", "discount"),
            "bound_telegram_id": getattr(c, "bound_telegram_id", None),
            "discount_percent": c.discount_percent,
            "discount_amount": c.discount_amount,
            "max_uses": c.max_uses,
            "used_count": c.used_count,
            "expires_at": _serialize_val(c.expires_at),
            "is_active": c.is_active,
        }
        for c in coupons_res.scalars().all()
    ]

    # 6. App Settings
    settings_res = await session.execute(select(AppSetting))
    settings = {s.key: s.value for s in settings_res.scalars().all()}

    # 7. Topups
    topups_res = await session.execute(select(Topup))
    topups = [
        {
            "id": tp.id,
            "telegram_id": tp.telegram_id,
            "amount": tp.amount,
            "status": tp.status.value if hasattr(tp.status, "value") else str(tp.status),
            "receipt_hash": tp.receipt_hash,
            "receipt_photo_id": tp.receipt_photo_id,
            "created_at": _serialize_val(tp.created_at),
            "decided_at": _serialize_val(tp.decided_at),
            "admin_message_id": tp.admin_message_id,
        }
        for tp in topups_res.scalars().all()
    ]

    # 8. Crypto Invoices
    crypto_raw = await _stream_all(session, select(CryptoInvoice))
    crypto_invoices = [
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

    # 9. Coupon Usages
    coupon_usages_res = await session.execute(select(CouponUsage))
    coupon_usages = [
        {
            "id": cu.id,
            "coupon_id": cu.coupon_id,
            "telegram_id": cu.telegram_id,
            "order_id": cu.order_id,
            "discount_applied": cu.discount_applied,
            "created_at": _serialize_val(cu.created_at),
        }
        for cu in coupon_usages_res.scalars().all()
    ]

    # 10. Referral Rewards
    referral_res = await session.execute(select(ReferralReward))
    referral_rewards = [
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

    # 11. Support Messages
    support_res = await session.execute(select(SupportMessage))
    support_messages = [
        {
            "admin_message_id": sm.admin_message_id,
            "telegram_id": sm.telegram_id,
            "created_at": _serialize_val(sm.created_at),
        }
        for sm in support_res.scalars().all()
    ]

    support_chat_res = await session.execute(select(SupportChatMessage))
    support_chat_messages = [
        {
            "id": scm.id,
            "telegram_id": scm.telegram_id,
            "external_msg_id": scm.external_msg_id,
            "sender": scm.sender,
            "text": scm.text,
            "created_at": _serialize_val(scm.created_at),
        }
        for scm in support_chat_res.scalars().all()
    ]

    # 12. AlertSettings
    alert_settings_res = await session.execute(select(AlertSettings))
    alert_settings = [
        {
            "telegram_id": a.telegram_id,
            "traffic_percent": a.traffic_percent,
            "expire_days": a.expire_days,
            "updated_at": _serialize_val(a.updated_at),
        }
        for a in alert_settings_res.scalars().all()
    ]

    # 13. ReportSettings
    report_settings_res = await session.execute(select(ReportSettings))
    report_settings = [
        {
            "telegram_id": r.telegram_id,
            "nightly": r.nightly,
            "weekly": r.weekly,
            "monthly": r.monthly,
            "clean_reports": r.clean_reports,
            "last_report_message_id": r.last_report_message_id,
            "last_nightly_message_id": r.last_nightly_message_id,
            "last_weekly_message_id": r.last_weekly_message_id,
            "last_monthly_message_id": r.last_monthly_message_id,
            "wheel_notify": r.wheel_notify,
            "wheel_notified": r.wheel_notified,
            "wheel_last_spin_at": _serialize_val(r.wheel_last_spin_at),
            "last_wheel_message_id": r.last_wheel_message_id,
            "updated_at": _serialize_val(r.updated_at),
        }
        for r in report_settings_res.scalars().all()
    ]

    # 14. AdminLog
    admin_logs_raw = await _stream_all(session, select(AdminLog))
    admin_logs = [
        {
            "id": al.id,
            "admin_id": al.admin_id,
            "action": al.action,
            "detail": al.detail,
            "target_user_id": al.target_user_id,
            "created_at": _serialize_val(al.created_at),
        }
        for al in admin_logs_raw
    ]

    # 15. AlertState
    alert_state_res = await session.execute(select(AlertState))
    alert_states = [
        {
            "account_id": ast.account_id,
            "telegram_id": ast.telegram_id,
            "traffic_alerted": ast.traffic_alerted,
            "expire_alerted": ast.expire_alerted,
            "updated_at": _serialize_val(ast.updated_at),
        }
        for ast in alert_state_res.scalars().all()
    ]

    # 16. ExpiryState
    expiry_state_res = await session.execute(select(ExpiryState))
    expiry_states = [
        {
            "account_id": es.account_id,
            "telegram_id": es.telegram_id,
            "last_days_left": es.last_days_left,
            "disabled_notified": es.disabled_notified,
            "updated_at": _serialize_val(es.updated_at),
        }
        for es in expiry_state_res.scalars().all()
    ]

    # 17. KnownDevice
    known_devices_raw = await _stream_all(session, select(KnownDevice))
    known_devices = [
        {
            "id": kd.id,
            "telegram_id": kd.telegram_id,
            "account_id": kd.account_id,
            "hwid": kd.hwid,
            "platform": kd.platform,
            "device_model": kd.device_model,
            "created_at": _serialize_val(kd.created_at),
        }
        for kd in known_devices_raw
    ]

    # 18. RetentionState
    retention_res = await session.execute(select(RetentionState))
    retention_states = [
        {
            "telegram_id": ret.telegram_id,
            "notified_at": _serialize_val(ret.notified_at),
        }
        for ret in retention_res.scalars().all()
    ]

    # 19. NodeCost
    node_costs_res = await session.execute(select(NodeCost))
    node_costs = [
        {
            "id": nc.id,
            "node_uuid": nc.node_uuid,
            "node_id": nc.node_id,
            "node_name": nc.node_name,
            "provider": nc.provider,
            "monthly_cost_toman": nc.monthly_cost_toman,
            "monthly_cost_eur": nc.monthly_cost_eur,
            "currency": nc.currency,
            "due_date": _serialize_val(nc.due_date),
            "notes": nc.notes,
            "alert_notified": nc.alert_notified,
            "created_at": _serialize_val(nc.created_at),
            "updated_at": _serialize_val(nc.updated_at),
        }
        for nc in node_costs_res.scalars().all()
    ]

    # 20. HourlyTrafficSnapshot
    traffic_snapshots_raw = await _stream_all(session, select(HourlyTrafficSnapshot))
    traffic_snapshots = [
        {
            "id": hts.id,
            "timestamp": _serialize_val(hts.timestamp),
            "total_bytes": hts.total_bytes,
            "delta_bytes": hts.delta_bytes,
            "created_at": _serialize_val(hts.created_at),
        }
        for hts in traffic_snapshots_raw
    ]

    # 21. Campaign
    campaigns_res = await session.execute(select(Campaign))
    campaigns = [
        {
            "id": cmp.id,
            "code": cmp.code,
            "name": cmp.name,
            "cost": cmp.cost,
            "created_at": _serialize_val(cmp.created_at),
        }
        for cmp in campaigns_res.scalars().all()
    ]

    # 22. GiftCards
    gifts_res = await session.execute(select(GiftCard))
    gift_cards = [
        {
            "id": gc.id,
            "code": gc.code,
            "sender_telegram_id": gc.sender_telegram_id,
            "sender_name": gc.sender_name,
            "receiver_telegram_id": gc.receiver_telegram_id,
            "receiver_username": gc.receiver_username,
            "delivery_type": gc.delivery_type,
            "gift_type": gc.gift_type,
            "amount": gc.amount,
            "service_id": gc.service_id,
            "service_name": gc.service_name,
            "message": gc.message,
            "is_claimed": gc.is_claimed,
            "claimed_at": _serialize_val(gc.claimed_at),
            "claim_resolution": getattr(gc, "claim_resolution", None),
            "claimed_order_id": getattr(gc, "claimed_order_id", None),
            "created_at": _serialize_val(gc.created_at),
        }
        for gc in gifts_res.scalars().all()
    ]

    # 23. CardAutoInvoice
    card_auto_res = await session.execute(select(CardAutoInvoice))
    card_auto_invoices = [
        {
            "id": cai.id,
            "invoice_uuid": cai.invoice_uuid,
            "telegram_id": cai.telegram_id,
            "base_amount": cai.base_amount,
            "exact_amount": cai.exact_amount,
            "exact_rial": cai.exact_rial,
            "card_number": cai.card_number,
            "card_holder": cai.card_holder,
            "status": cai.status,
            "sms_log_id": cai.sms_log_id,
            "expires_at": _serialize_val(cai.expires_at),
            "created_at": _serialize_val(cai.created_at),
            "paid_at": _serialize_val(cai.paid_at),
        }
        for cai in card_auto_res.scalars().all()
    ]

    # 24. BankSmsLog
    bank_sms_raw = await _stream_all(session, select(BankSmsLog))
    bank_sms_logs = [
        {
            "id": bsl.id,
            "sender": bsl.sender,
            "raw_message": bsl.raw_message,
            "sms_hash": getattr(bsl, "sms_hash", None),
            "amount_toman": bsl.amount_toman,
            "bank_detected": bsl.bank_detected,
            "matched_invoice_id": bsl.matched_invoice_id,
            "processed": bsl.processed,
            "created_at": _serialize_val(bsl.created_at),
        }
        for bsl in bank_sms_raw
    ]

    # 25. RedPacket
    rp_raw = await _stream_all(session, select(RedPacket))
    red_packets = [
        {
            "id": rp.id,
            "code": rp.code,
            "sender_telegram_id": rp.sender_telegram_id,
            "sender_name": rp.sender_name,
            "split_mode": rp.split_mode,
            "total_amount": rp.total_amount,
            "remaining_amount": rp.remaining_amount,
            "max_claims": rp.max_claims,
            "claimed_count": rp.claimed_count,
            "message": rp.message,
            "is_refunded": rp.is_refunded,
            "expires_at": _serialize_val(rp.expires_at),
            "created_at": _serialize_val(rp.created_at),
        }
        for rp in rp_raw
    ]

    # 26. RedPacketClaim
    rpc_raw = await _stream_all(session, select(RedPacketClaim))
    red_packet_claims = [
        {
            "id": rpc.id,
            "packet_id": rpc.packet_id,
            "telegram_id": rpc.telegram_id,
            "claimer_name": rpc.claimer_name,
            "amount": rpc.amount,
            "claimed_at": _serialize_val(rpc.claimed_at),
        }
        for rpc in rpc_raw
    ]

    # 27. WalletTransfer
    wt_raw = await _stream_all(session, select(WalletTransfer))
    wallet_transfers = [
        {
            "id": wt.id,
            "sender_telegram_id": wt.sender_telegram_id,
            "receiver_telegram_id": wt.receiver_telegram_id,
            "amount": wt.amount,
            "note": wt.note,
            "created_at": _serialize_val(wt.created_at),
        }
        for wt in wt_raw
    ]

    # 28. WeeklyQuestProgress
    wqp_raw = await _stream_all(session, select(WeeklyQuestProgress))
    weekly_quest_progress = [
        {
            "id": wqp.id,
            "telegram_id": wqp.telegram_id,
            "week_key": wqp.week_key,
            "quest_id": wqp.quest_id,
            "progress": wqp.progress,
            "target": wqp.target,
            "is_claimed": wqp.is_claimed,
            "claimed_at": _serialize_val(wqp.claimed_at),
            "updated_at": _serialize_val(wqp.updated_at),
        }
        for wqp in wqp_raw
    ]

    data = {
        "export_date": now.isoformat(),
        "users": users,
        "wallets": wallets,
        "orders": orders,
        "services": services,
        "coupons": coupons,
        "settings": settings,
        "topups": topups,
        "crypto_invoices": crypto_invoices,
        "coupon_usages": coupon_usages,
        "referral_rewards": referral_rewards,
        "support_messages": support_messages,
        "support_chat_messages": support_chat_messages,
        "alert_settings": alert_settings,
        "report_settings": report_settings,
        "admin_logs": admin_logs,
        "alert_states": alert_states,
        "expiry_states": expiry_states,
        "known_devices": known_devices,
        "retention_states": retention_states,
        "node_costs": node_costs,
        "traffic_snapshots": traffic_snapshots,
        "campaigns": campaigns,
        "gift_cards": gift_cards,
        "card_auto_invoices": card_auto_invoices,
        "bank_sms_logs": bank_sms_logs,
        "red_packets": red_packets,
        "red_packet_claims": red_packet_claims,
        "wallet_transfers": wallet_transfers,
        "weekly_quest_progress": weekly_quest_progress,
    }

    target_dir = Path(out_dir) if out_dir else Path.cwd() / "backups"
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        # Test writability
        test_file = target_dir / ".write_test"
        test_file.touch()
        test_file.unlink(missing_ok=True)
    except (PermissionError, OSError) as e:
        import tempfile
        logger.warning("Directory %s is not writable (%s), falling back to temp dir", target_dir, e)
        target_dir = Path(tempfile.gettempdir()) / "backups"
        target_dir.mkdir(parents=True, exist_ok=True)

    file_path = target_dir / f"remnabot_backup_{timestamp}.json"

    def _write_file():
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2, default=_json_serializer)

    await asyncio.to_thread(_write_file)

    if password:
        zip_path = await asyncio.to_thread(create_encrypted_backup_archive, file_path, password)
        if zip_path and zip_path.is_file():
            logger.info("Encrypted database backup created at %s", zip_path)
            return zip_path
        file_path.unlink(missing_ok=True)
        raise RuntimeError("Failed to create encrypted database backup archive")

    logger.info("Database backup created at %s", file_path)
    return file_path


_BACKUP_SECTIONS: tuple[tuple[str, type], ...] = (
    ("users", User),
    ("wallets", Wallet),
    ("services", Service),
    ("orders", Order),
    ("coupons", Coupon),
    ("settings", AppSetting),
    ("topups", Topup),
    ("crypto_invoices", CryptoInvoice),
    ("coupon_usages", CouponUsage),
    ("referral_rewards", ReferralReward),
    ("support_messages", SupportMessage),
    ("support_chat_messages", SupportChatMessage),
    ("alert_settings", AlertSettings),
    ("report_settings", ReportSettings),
    ("admin_logs", AdminLog),
    ("alert_states", AlertState),
    ("expiry_states", ExpiryState),
    ("known_devices", KnownDevice),
    ("retention_states", RetentionState),
    ("node_costs", NodeCost),
    ("traffic_snapshots", HourlyTrafficSnapshot),
    ("campaigns", Campaign),
    ("gift_cards", GiftCard),
    ("card_auto_invoices", CardAutoInvoice),
    ("bank_sms_logs", BankSmsLog),
    ("red_packets", RedPacket),
    ("red_packet_claims", RedPacketClaim),
    ("wallet_transfers", WalletTransfer),
    ("weekly_quest_progress", WeeklyQuestProgress),
)


def _validate_backup_payload(data: object) -> dict:
    """Validate decoded backup structure before writing any records to the database."""
    if not isinstance(data, dict):
        raise ValueError("Invalid backup payload: expected JSON object.")
    section_keys = {k for k, _ in _BACKUP_SECTIONS}
    if "export_date" not in data and not any(k in data for k in section_keys):
        raise ValueError("Invalid backup payload: unrecognized backup format.")
    for key, _ in _BACKUP_SECTIONS:
        if key not in data:
            continue
        rows = data[key]
        if key == "settings":
            if not isinstance(rows, dict):
                raise ValueError("Invalid backup payload section 'settings': expected object.")
            continue
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"Invalid backup payload section '{key}': expected list of objects.")
    return data


async def restore_database_backup(
    session: AsyncSession,
    file_path: str | Path,
    password: str | None = None,
    *,
    replace_existing: bool = False,
) -> dict[str, int]:
    """Restore database records from a JSON or password-protected ZIP backup file."""
    path = Path(file_path).resolve()
    if not path.is_file() or path.suffix.lower() not in (".json", ".dump", ".zip"):
        raise ValueError(f"Invalid backup file format or file not found: {path}")

    def _read_file():
        if path.suffix.lower() == ".zip":
            pwd = (password or "").strip()
            if not pwd:
                try:
                    from bot.config import get_settings
                    settings = get_settings()
                    pwd = (getattr(settings, "BACKUP_PASSWORD", "") or getattr(settings, "BACKUP_ENCRYPTION_KEY", "") or "").strip()
                except Exception:
                    pwd = ""
            try:
                import pyzipper
                with pyzipper.AESZipFile(path, "r") as zf:
                    if pwd:
                        zf.setpassword(pwd.encode("utf-8"))
                    json_names = [n for n in zf.namelist() if n.endswith((".json", ".dump"))]
                    if not json_names:
                        raise ValueError("No JSON dump found inside ZIP archive")
                    with zf.open(json_names[0]) as jf:
                        return json.load(jf)
            except ValueError:
                raise
            except (ImportError, Exception) as zip_exc:
                import zipfile
                with zipfile.ZipFile(path, "r") as zf:
                    if pwd:
                        zf.setpassword(pwd.encode("utf-8"))
                    json_names = [n for n in zf.namelist() if n.endswith((".json", ".dump"))]
                    if not json_names:
                        raise ValueError("No JSON dump found inside ZIP archive") from zip_exc
                    with zf.open(json_names[0]) as jf:
                        return json.load(jf)
        else:
            with open(path, encoding="utf-8") as f:
                return json.load(f)

    data = _validate_backup_payload(await asyncio.to_thread(_read_file))

    if replace_existing:
        for _, model_cls in reversed(_BACKUP_SECTIONS):
            await session.execute(delete(model_cls))
        await session.flush()

    stats = {key: 0 for key, _ in _BACKUP_SECTIONS}

    def _parse_dt(val):
        if not val or not isinstance(val, str):
            return None
        try:
            return datetime.fromisoformat(val)
        except Exception:
            return None

    # 1. Users
    for u_data in data.get("users", []):
        tid = u_data.get("telegram_id")
        if not tid:
            continue
        res = await session.execute(select(User).where(User.telegram_id == tid))
        existing_u = res.scalar_one_or_none()
        if existing_u:
            existing_u.username = u_data.get("username", existing_u.username)
            if "full_name" in u_data:
                existing_u.full_name = u_data.get("full_name")
            existing_u.language = u_data.get("language", existing_u.language)
            existing_u.is_verified = u_data.get("is_verified", existing_u.is_verified)
            existing_u.is_banned = u_data.get("is_banned", existing_u.is_banned)
            existing_u.has_claimed_trial = u_data.get("has_claimed_trial", existing_u.has_claimed_trial)
            if "campaign_code" in u_data and not existing_u.campaign_code:
                existing_u.campaign_code = u_data.get("campaign_code")
            existing_u.phone_number = u_data.get("phone_number", existing_u.phone_number)
            existing_u.birth_date = u_data.get("birth_date", existing_u.birth_date)
            existing_u.auto_renew = u_data.get("auto_renew", existing_u.auto_renew)
            if "menu_message_id" in u_data and existing_u.menu_message_id is None:
                existing_u.menu_message_id = u_data.get("menu_message_id")
            existing_u.wheel_streak = u_data.get("wheel_streak", existing_u.wheel_streak)
            if "spin_tickets" in u_data:
                existing_u.spin_tickets = int(u_data.get("spin_tickets") or 0)
            if "card_theme" in u_data:
                existing_u.card_theme = u_data.get("card_theme")
            existing_u.wheel_last_spin_at = _parse_dt(u_data.get("wheel_last_spin_at")) or existing_u.wheel_last_spin_at
            existing_u.last_active_at = _parse_dt(u_data.get("last_active_at")) or existing_u.last_active_at
        else:
            session.add(
                User(
                    telegram_id=tid,
                    username=u_data.get("username"),
                    full_name=u_data.get("full_name"),
                    language=u_data.get("language") or "fa",
                    is_verified=u_data.get("is_verified", False),
                    is_banned=u_data.get("is_banned", False),
                    has_claimed_trial=u_data.get("has_claimed_trial", False),
                    referred_by_id=u_data.get("referred_by_id"),
                    campaign_code=u_data.get("campaign_code"),
                    phone_number=u_data.get("phone_number"),
                    birth_date=u_data.get("birth_date"),
                    auto_renew=u_data.get("auto_renew", False),
                    menu_message_id=u_data.get("menu_message_id"),
                    wheel_streak=u_data.get("wheel_streak", 0),
                    spin_tickets=int(u_data.get("spin_tickets") or 0),
                    card_theme=u_data.get("card_theme"),
                    wheel_last_spin_at=_parse_dt(u_data.get("wheel_last_spin_at")),
                    last_active_at=_parse_dt(u_data.get("last_active_at")),
                    created_at=_parse_dt(u_data.get("created_at")),
                )
            )
        stats["users"] += 1

    await session.flush()

    # 2. Wallets
    for w_data in data.get("wallets", []):
        tid = w_data.get("telegram_id")
        if not tid:
            continue
        existing_w = await session.get(Wallet, tid)
        if existing_w:
            existing_w.balance = w_data.get("balance", existing_w.balance)
        else:
            session.add(Wallet(telegram_id=tid, balance=w_data.get("balance", 0)))
        stats["wallets"] += 1

    # 3. Services
    for s_data in data.get("services", []):
        s_id = s_data.get("id")
        existing_s = await session.get(Service, s_id) if s_id else None
        if existing_s:
            existing_s.name = s_data.get("name", existing_s.name)
            if "description" in s_data:
                existing_s.description = s_data.get("description")
            if "badge" in s_data:
                existing_s.badge = s_data.get("badge")
            existing_s.price = s_data.get("price", existing_s.price)
            existing_s.duration_days = s_data.get("duration_days", existing_s.duration_days)
            existing_s.traffic_gb = s_data.get("traffic_gb", existing_s.traffic_gb)
            existing_s.is_active = s_data.get("is_active", existing_s.is_active)
            existing_s.traffic_strategy = s_data.get("traffic_strategy", existing_s.traffic_strategy)
            existing_s.hwid_limit = s_data.get("hwid_limit", existing_s.hwid_limit)
            existing_s.squad_uuid = s_data.get("squad_uuid", existing_s.squad_uuid)
            if "max_purchases" in s_data:
                existing_s.max_purchases = s_data.get("max_purchases")
            if "purchases_count" in s_data:
                existing_s.purchases_count = int(s_data.get("purchases_count") or 0)
            if "sort_order" in s_data:
                existing_s.sort_order = int(s_data.get("sort_order") or 0)
        else:
            session.add(
                Service(
                    id=s_id,
                    name=s_data.get("name", ""),
                    description=s_data.get("description"),
                    badge=s_data.get("badge"),
                    price=s_data.get("price", 0),
                    duration_days=s_data.get("duration_days", 30),
                    traffic_gb=s_data.get("traffic_gb", 0),
                    is_active=s_data.get("is_active", True),
                    traffic_strategy=s_data.get("traffic_strategy", "NO_RESET"),
                    hwid_limit=s_data.get("hwid_limit"),
                    squad_uuid=s_data.get("squad_uuid"),
                    max_purchases=s_data.get("max_purchases"),
                    purchases_count=int(s_data.get("purchases_count") or 0),
                    sort_order=int(s_data.get("sort_order") or 0),
                )
            )
        stats["services"] += 1

    await session.flush()

    # 4. Orders
    for o_data in data.get("orders", []):
        o_id = o_data.get("id")
        existing_o = await session.get(Order, o_id) if o_id else None
        if not existing_o:
            raw_status = str(o_data.get("status", "paid")).lower()
            if raw_status in ("completed", "paid"):
                valid_status = "paid"
            elif raw_status in ("refunded", "failed", "pending"):
                valid_status = raw_status
            else:
                valid_status = "paid"

            session.add(
                Order(
                    id=o_id,
                    telegram_id=o_data.get("telegram_id"),
                    service_id=o_data.get("service_id"),
                    service_name=o_data.get("service_name"),
                    amount=o_data.get("amount", 0),
                    duration_days=o_data.get("duration_days", 30),
                    traffic_gb=o_data.get("traffic_gb", 0),
                    panel_user_id=o_data.get("panel_user_id"),
                    panel_username=o_data.get("panel_username"),
                    subscription_url=o_data.get("subscription_url"),
                    status=valid_status,
                    is_renewal=bool(o_data.get("is_renewal", False)),
                    snapshot_data=o_data.get("snapshot_data"),
                    refunded_at=_parse_dt(o_data.get("refunded_at")),
                    created_at=_parse_dt(o_data.get("created_at")),
                )
            )
            stats["orders"] += 1

    # 5. Coupons
    for c_data in data.get("coupons", []):
        code = c_data.get("code")
        if not code:
            continue
        res = await session.execute(select(Coupon).where(Coupon.code == code))
        existing_c = res.scalar_one_or_none()
        if existing_c:
            existing_c.kind = c_data.get("kind", getattr(existing_c, "kind", "discount"))
            existing_c.bound_telegram_id = c_data.get("bound_telegram_id", getattr(existing_c, "bound_telegram_id", None))
            existing_c.discount_percent = c_data.get("discount_percent", existing_c.discount_percent)
            existing_c.discount_amount = c_data.get("discount_amount", existing_c.discount_amount)
            existing_c.max_uses = c_data.get("max_uses", existing_c.max_uses)
            existing_c.used_count = c_data.get("used_count", existing_c.used_count)
            existing_c.is_active = c_data.get("is_active", existing_c.is_active)
        else:
            session.add(
                Coupon(
                    code=code,
                    kind=c_data.get("kind", "discount"),
                    bound_telegram_id=c_data.get("bound_telegram_id"),
                    discount_percent=c_data.get("discount_percent", 0),
                    discount_amount=c_data.get("discount_amount", 0),
                    max_uses=c_data.get("max_uses", 0),
                    used_count=c_data.get("used_count", 0),
                    expires_at=_parse_dt(c_data.get("expires_at")),
                    is_active=c_data.get("is_active", True),
                )
            )
        stats["coupons"] += 1

    await session.flush()

    # 6. App Settings
    settings_dict = data.get("settings", {})
    for key, val in settings_dict.items():
        existing_set = await session.get(AppSetting, key)
        if existing_set:
            existing_set.value = str(val)
        else:
            session.add(AppSetting(key=key, value=str(val)))
        stats["settings"] += 1

    # 7. Topups
    for tp_data in data.get("topups", []):
        tp_id = tp_data.get("id")
        existing_tp = await session.get(Topup, tp_id) if tp_id else None
        if not existing_tp:
            status_str = tp_data.get("status", "pending")
            status_val = TopupStatus(status_str) if status_str in TopupStatus._value2member_map_ else TopupStatus.PENDING
            session.add(
                Topup(
                    id=tp_id,
                    telegram_id=tp_data.get("telegram_id"),
                    amount=tp_data.get("amount", 0),
                    status=status_val,
                    receipt_hash=tp_data.get("receipt_hash"),
                    receipt_photo_id=tp_data.get("receipt_photo_id"),
                    created_at=_parse_dt(tp_data.get("created_at")),
                    decided_at=_parse_dt(tp_data.get("decided_at")),
                    admin_message_id=tp_data.get("admin_message_id"),
                )
            )
            stats["topups"] += 1

    # 8. Crypto Invoices
    for ci_data in data.get("crypto_invoices", []):
        ci_id = ci_data.get("id")
        existing_ci = await session.get(CryptoInvoice, ci_id) if ci_id else None
        if not existing_ci:
            session.add(
                CryptoInvoice(
                    id=ci_id,
                    telegram_id=ci_data.get("telegram_id"),
                    amount_toman=ci_data.get("amount_toman", 0),
                    amount_ton=ci_data.get("amount_ton", 0.0),
                    nanotons=int(ci_data.get("nanotons", 0)),
                    currency=ci_data.get("currency", "TON"),
                    comment=ci_data.get("comment", ""),
                    pay_address=ci_data.get("pay_address", ""),
                    status=ci_data.get("status", "pending"),
                    tx_hash=ci_data.get("tx_hash"),
                    expires_at=_parse_dt(ci_data.get("expires_at")),
                    created_at=_parse_dt(ci_data.get("created_at")),
                    paid_at=_parse_dt(ci_data.get("paid_at")),
                )
            )
            stats["crypto_invoices"] += 1

    # 9. Coupon Usages
    for cu_data in data.get("coupon_usages", []):
        cu_id = cu_data.get("id")
        existing_cu = await session.get(CouponUsage, cu_id) if cu_id else None
        if not existing_cu:
            session.add(
                CouponUsage(
                    id=cu_id,
                    coupon_id=cu_data.get("coupon_id"),
                    telegram_id=cu_data.get("telegram_id"),
                    order_id=cu_data.get("order_id"),
                    discount_applied=cu_data.get("discount_applied", 0),
                    created_at=_parse_dt(cu_data.get("created_at")),
                )
            )
            stats["coupon_usages"] += 1

    # 10. Referral Rewards
    for rr_data in data.get("referral_rewards", []):
        rr_id = rr_data.get("id")
        existing_rr = await session.get(ReferralReward, rr_id) if rr_id else None
        if not existing_rr:
            session.add(
                ReferralReward(
                    id=rr_id,
                    inviter_id=rr_data.get("inviter_id"),
                    referee_id=rr_data.get("referee_id"),
                    reward_gb=rr_data.get("reward_gb", 0),
                    commission_toman=int(rr_data.get("commission_toman", 0) or 0),
                    applied=rr_data.get("applied", False),
                    created_at=_parse_dt(rr_data.get("created_at")),
                )
            )
            stats["referral_rewards"] += 1

    # 11. Support Messages
    for sm_data in data.get("support_messages", []):
        sm_id = sm_data.get("admin_message_id")
        existing_sm = await session.get(SupportMessage, sm_id) if sm_id else None
        if not existing_sm:
            session.add(
                SupportMessage(
                    admin_message_id=sm_id,
                    telegram_id=sm_data.get("telegram_id"),
                    created_at=_parse_dt(sm_data.get("created_at")),
                )
            )
            stats["support_messages"] += 1

    for scm_data in data.get("support_chat_messages", []):
        scm_id = scm_data.get("id")
        existing_scm = await session.get(SupportChatMessage, scm_id) if scm_id else None
        if not existing_scm:
            session.add(
                SupportChatMessage(
                    id=scm_id,
                    telegram_id=scm_data.get("telegram_id"),
                    external_msg_id=scm_data.get("external_msg_id") or "",
                    sender=scm_data.get("sender") or "user",
                    text=scm_data.get("text") or "",
                    created_at=_parse_dt(scm_data.get("created_at")),
                )
            )
            stats["support_chat_messages"] += 1

    # 12. AlertSettings
    for a_data in data.get("alert_settings", []):
        tid = a_data.get("telegram_id")
        existing_a = await session.get(AlertSettings, tid) if tid else None
        if existing_a:
            existing_a.traffic_percent = a_data.get("traffic_percent", existing_a.traffic_percent)
            existing_a.expire_days = a_data.get("expire_days", existing_a.expire_days)
        else:
            session.add(
                AlertSettings(
                    telegram_id=tid,
                    traffic_percent=a_data.get("traffic_percent", 80),
                    expire_days=a_data.get("expire_days", 3),
                    updated_at=_parse_dt(a_data.get("updated_at")),
                )
            )
        stats["alert_settings"] += 1

    # 13. ReportSettings
    for r_data in data.get("report_settings", []):
        tid = r_data.get("telegram_id")
        existing_r = await session.get(ReportSettings, tid) if tid else None
        if not existing_r:
            session.add(
                ReportSettings(
                    telegram_id=tid,
                    nightly=r_data.get("nightly", True),
                    weekly=r_data.get("weekly", True),
                    monthly=r_data.get("monthly", True),
                    clean_reports=r_data.get("clean_reports", False),
                    last_report_message_id=r_data.get("last_report_message_id"),
                    last_nightly_message_id=r_data.get("last_nightly_message_id"),
                    last_weekly_message_id=r_data.get("last_weekly_message_id"),
                    last_monthly_message_id=r_data.get("last_monthly_message_id"),
                    wheel_notify=r_data.get("wheel_notify", True),
                    wheel_notified=r_data.get("wheel_notified", False),
                    wheel_last_spin_at=_parse_dt(r_data.get("wheel_last_spin_at")),
                    last_wheel_message_id=r_data.get("last_wheel_message_id"),
                    updated_at=_parse_dt(r_data.get("updated_at")),
                )
            )
            stats["report_settings"] += 1

    # 14. AdminLog
    for al_data in data.get("admin_logs", []):
        al_id = al_data.get("id")
        existing_al = await session.get(AdminLog, al_id) if al_id else None
        if not existing_al:
            session.add(
                AdminLog(
                    id=al_id,
                    admin_id=al_data.get("admin_id"),
                    action=al_data.get("action", ""),
                    detail=al_data.get("detail"),
                    target_user_id=al_data.get("target_user_id"),
                    created_at=_parse_dt(al_data.get("created_at")),
                )
            )
            stats["admin_logs"] += 1

    # 15. AlertState
    for ast_data in data.get("alert_states", []):
        acc_id = ast_data.get("account_id")
        existing_ast = await session.get(AlertState, acc_id) if acc_id else None
        if existing_ast:
            existing_ast.traffic_alerted = ast_data.get("traffic_alerted", existing_ast.traffic_alerted)
            existing_ast.expire_alerted = ast_data.get("expire_alerted", existing_ast.expire_alerted)
        else:
            session.add(
                AlertState(
                    account_id=acc_id,
                    telegram_id=ast_data.get("telegram_id"),
                    traffic_alerted=ast_data.get("traffic_alerted", False),
                    expire_alerted=ast_data.get("expire_alerted", False),
                    updated_at=_parse_dt(ast_data.get("updated_at")),
                )
            )
        stats["alert_states"] += 1

    # 16. ExpiryState
    for es_data in data.get("expiry_states", []):
        acc_id = es_data.get("account_id")
        existing_es = await session.get(ExpiryState, acc_id) if acc_id else None
        if existing_es:
            existing_es.last_days_left = es_data.get("last_days_left", existing_es.last_days_left)
            existing_es.disabled_notified = es_data.get("disabled_notified", existing_es.disabled_notified)
        else:
            session.add(
                ExpiryState(
                    account_id=acc_id,
                    telegram_id=es_data.get("telegram_id"),
                    last_days_left=es_data.get("last_days_left"),
                    disabled_notified=es_data.get("disabled_notified", False),
                    updated_at=_parse_dt(es_data.get("updated_at")),
                )
            )
        stats["expiry_states"] += 1

    # 17. KnownDevice
    for kd_data in data.get("known_devices", []):
        kd_id = kd_data.get("id")
        existing_kd = await session.get(KnownDevice, kd_id) if kd_id else None
        if not existing_kd:
            session.add(
                KnownDevice(
                    id=kd_id,
                    telegram_id=kd_data.get("telegram_id"),
                    account_id=kd_data.get("account_id"),
                    hwid=kd_data.get("hwid", ""),
                    platform=kd_data.get("platform"),
                    device_model=kd_data.get("device_model"),
                    created_at=_parse_dt(kd_data.get("created_at")),
                )
            )
            stats["known_devices"] += 1

    # 18. RetentionState
    for ret_data in data.get("retention_states", []):
        tid = ret_data.get("telegram_id")
        existing_ret = await session.get(RetentionState, tid) if tid else None
        if not existing_ret:
            session.add(
                RetentionState(
                    telegram_id=tid,
                    notified_at=_parse_dt(ret_data.get("notified_at")),
                )
            )
            stats["retention_states"] += 1

    # 19. NodeCost
    for nc_data in data.get("node_costs", []):
        nc_id = nc_data.get("id")
        existing_nc = await session.get(NodeCost, nc_id) if nc_id else None
        if not existing_nc:
            session.add(
                NodeCost(
                    id=nc_id,
                    node_uuid=nc_data.get("node_uuid"),
                    node_id=nc_data.get("node_id"),
                    node_name=nc_data.get("node_name"),
                    provider=nc_data.get("provider"),
                    monthly_cost_toman=nc_data.get("monthly_cost_toman", 0),
                    monthly_cost_eur=nc_data.get("monthly_cost_eur", 0.0),
                    currency=nc_data.get("currency", "EUR"),
                    due_date=_parse_dt(nc_data.get("due_date")),
                    notes=nc_data.get("notes"),
                    alert_notified=nc_data.get("alert_notified", False),
                    created_at=_parse_dt(nc_data.get("created_at")),
                    updated_at=_parse_dt(nc_data.get("updated_at")),
                )
            )
            stats["node_costs"] += 1

    # 20. HourlyTrafficSnapshot
    for hts_data in data.get("traffic_snapshots", []):
        hts_id = hts_data.get("id")
        existing_hts = await session.get(HourlyTrafficSnapshot, hts_id) if hts_id else None
        if not existing_hts:
            session.add(
                HourlyTrafficSnapshot(
                    id=hts_id,
                    timestamp=_parse_dt(hts_data.get("timestamp")),
                    total_bytes=hts_data.get("total_bytes", 0),
                    delta_bytes=hts_data.get("delta_bytes", 0),
                    created_at=_parse_dt(hts_data.get("created_at")),
                )
            )
            stats["traffic_snapshots"] += 1

    # 21. Campaign
    for cmp_data in data.get("campaigns", []):
        cmp_id = cmp_data.get("id")
        existing_cmp = await session.get(Campaign, cmp_id) if cmp_id else None
        if not existing_cmp:
            session.add(
                Campaign(
                    id=cmp_id,
                    code=cmp_data.get("code", ""),
                    name=cmp_data.get("name", ""),
                    cost=cmp_data.get("cost", 0),
                    created_at=_parse_dt(cmp_data.get("created_at")),
                )
            )
            stats["campaigns"] += 1

    # 22. GiftCards
    for gc_data in data.get("gift_cards", []):
        gc_code = gc_data.get("code")
        if not gc_code:
            continue
        existing_gc = (await session.execute(select(GiftCard).where(GiftCard.code == gc_code))).scalar_one_or_none()
        if not existing_gc:
            session.add(
                GiftCard(
                    code=gc_code,
                    sender_telegram_id=gc_data.get("sender_telegram_id"),
                    sender_name=gc_data.get("sender_name"),
                    receiver_telegram_id=gc_data.get("receiver_telegram_id"),
                    receiver_username=gc_data.get("receiver_username"),
                    delivery_type=gc_data.get("delivery_type", "LINK"),
                    gift_type=gc_data.get("gift_type", "BALANCE"),
                    amount=gc_data.get("amount", 0),
                    service_id=gc_data.get("service_id"),
                    service_name=gc_data.get("service_name"),
                    message=gc_data.get("message"),
                    is_claimed=gc_data.get("is_claimed", False),
                    claimed_at=_parse_dt(gc_data.get("claimed_at")),
                    claim_resolution=gc_data.get("claim_resolution"),
                    claimed_order_id=gc_data.get("claimed_order_id"),
                    created_at=_parse_dt(gc_data.get("created_at")),
                )
            )
            stats["gift_cards"] += 1

    # 23. BankSmsLog (insert without matched_invoice_id first to break circular FK)
    deferred_sms_matches: list[tuple[int, int]] = []
    for bsl_data in data.get("bank_sms_logs", []):
        bsl_id = bsl_data.get("id")
        existing_bsl = await session.get(BankSmsLog, bsl_id) if bsl_id else None
        if not existing_bsl:
            matched_inv_id = bsl_data.get("matched_invoice_id")
            session.add(
                BankSmsLog(
                    id=bsl_id,
                    sender=bsl_data.get("sender", ""),
                    raw_message=bsl_data.get("raw_message", ""),
                    sms_hash=bsl_data.get("sms_hash"),
                    amount_toman=bsl_data.get("amount_toman"),
                    bank_detected=bsl_data.get("bank_detected"),
                    matched_invoice_id=None,
                    processed=bsl_data.get("processed", False),
                    created_at=_parse_dt(bsl_data.get("created_at")),
                )
            )
            if bsl_id and matched_inv_id:
                deferred_sms_matches.append((bsl_id, matched_inv_id))
            stats["bank_sms_logs"] += 1

    await session.flush()

    # 24. CardAutoInvoice
    for cai_data in data.get("card_auto_invoices", []):
        inv_uuid = cai_data.get("invoice_uuid")
        if not inv_uuid:
            continue
        existing_cai = (
            await session.execute(select(CardAutoInvoice).where(CardAutoInvoice.invoice_uuid == inv_uuid))
        ).scalar_one_or_none()
        if not existing_cai:
            session.add(
                CardAutoInvoice(
                    id=cai_data.get("id"),
                    invoice_uuid=inv_uuid,
                    telegram_id=cai_data.get("telegram_id"),
                    base_amount=cai_data.get("base_amount", 0),
                    exact_amount=cai_data.get("exact_amount", 0),
                    exact_rial=cai_data.get("exact_rial", 0),
                    card_number=cai_data.get("card_number", ""),
                    card_holder=cai_data.get("card_holder", ""),
                    status=cai_data.get("status", "expired"),
                    sms_log_id=cai_data.get("sms_log_id"),
                    expires_at=_parse_dt(cai_data.get("expires_at")),
                    created_at=_parse_dt(cai_data.get("created_at")),
                    paid_at=_parse_dt(cai_data.get("paid_at")),
                )
            )
            stats["card_auto_invoices"] += 1

    if deferred_sms_matches:
        await session.flush()
        for bsl_id, matched_inv_id in deferred_sms_matches:
            bsl_row = await session.get(BankSmsLog, bsl_id)
            if bsl_row:
                bsl_row.matched_invoice_id = matched_inv_id

    # 25. RedPacket
    for rp_data in data.get("red_packets", []):
        rp_code = rp_data.get("code")
        if not rp_code:
            continue
        rp_id = rp_data.get("id")
        existing_rp = await session.get(RedPacket, rp_id) if rp_id else None
        if not existing_rp:
            existing_rp = (
                await session.execute(select(RedPacket).where(RedPacket.code == rp_code))
            ).scalar_one_or_none()
        if not existing_rp:
            session.add(
                RedPacket(
                    id=rp_id,
                    code=rp_code,
                    sender_telegram_id=rp_data.get("sender_telegram_id"),
                    sender_name=rp_data.get("sender_name"),
                    split_mode=rp_data.get("split_mode", "RANDOM"),
                    total_amount=rp_data.get("total_amount", 0),
                    remaining_amount=rp_data.get("remaining_amount", 0),
                    max_claims=rp_data.get("max_claims", 1),
                    claimed_count=rp_data.get("claimed_count", 0),
                    message=rp_data.get("message"),
                    is_refunded=rp_data.get("is_refunded", False),
                    expires_at=_parse_dt(rp_data.get("expires_at")) or datetime.now(timezone.utc),
                    created_at=_parse_dt(rp_data.get("created_at")),
                )
            )
            stats["red_packets"] += 1

    await session.flush()

    # 26. RedPacketClaim
    for rpc_data in data.get("red_packet_claims", []):
        rpc_id = rpc_data.get("id")
        pkt_id = rpc_data.get("packet_id")
        tid = rpc_data.get("telegram_id")
        if not pkt_id or not tid:
            continue
        existing_rpc = await session.get(RedPacketClaim, rpc_id) if rpc_id else None
        if not existing_rpc:
            existing_rpc = (
                await session.execute(
                    select(RedPacketClaim).where(
                        RedPacketClaim.packet_id == pkt_id,
                        RedPacketClaim.telegram_id == tid,
                    )
                )
            ).scalar_one_or_none()
        if not existing_rpc:
            session.add(
                RedPacketClaim(
                    id=rpc_id,
                    packet_id=pkt_id,
                    telegram_id=tid,
                    claimer_name=rpc_data.get("claimer_name"),
                    amount=rpc_data.get("amount", 0),
                    claimed_at=_parse_dt(rpc_data.get("claimed_at")),
                )
            )
            stats["red_packet_claims"] += 1

    # 27. WalletTransfer
    for wt_data in data.get("wallet_transfers", []):
        wt_id = wt_data.get("id")
        existing_wt = await session.get(WalletTransfer, wt_id) if wt_id else None
        if not existing_wt:
            session.add(
                WalletTransfer(
                    id=wt_id,
                    sender_telegram_id=wt_data.get("sender_telegram_id"),
                    receiver_telegram_id=wt_data.get("receiver_telegram_id"),
                    amount=wt_data.get("amount", 0),
                    note=wt_data.get("note"),
                    created_at=_parse_dt(wt_data.get("created_at")),
                )
            )
            stats["wallet_transfers"] += 1

    # 28. WeeklyQuestProgress
    for wqp_data in data.get("weekly_quest_progress", []):
        wqp_id = wqp_data.get("id")
        tid = wqp_data.get("telegram_id")
        w_key = wqp_data.get("week_key")
        q_id = wqp_data.get("quest_id")
        if not tid or not w_key or not q_id:
            continue
        existing_wqp = await session.get(WeeklyQuestProgress, wqp_id) if wqp_id else None
        if not existing_wqp:
            existing_wqp = (
                await session.execute(
                    select(WeeklyQuestProgress).where(
                        WeeklyQuestProgress.telegram_id == tid,
                        WeeklyQuestProgress.week_key == w_key,
                        WeeklyQuestProgress.quest_id == q_id,
                    )
                )
            ).scalar_one_or_none()
        if not existing_wqp:
            session.add(
                WeeklyQuestProgress(
                    id=wqp_id,
                    telegram_id=tid,
                    week_key=w_key,
                    quest_id=q_id,
                    progress=wqp_data.get("progress", 0),
                    target=wqp_data.get("target", 1),
                    is_claimed=wqp_data.get("is_claimed", False),
                    claimed_at=_parse_dt(wqp_data.get("claimed_at")),
                    updated_at=_parse_dt(wqp_data.get("updated_at")),
                )
            )
            stats["weekly_quest_progress"] += 1

    await session.flush()
    await _sync_postgres_sequences(session)
    await session.commit()
    logger.info("Database backup restored from %s: %s", path, stats)
    return stats


BACKUP_HOUR = 1
BACKUP_MINUTE = 30


def _seconds_until_backup(hour: int = BACKUP_HOUR, minute: int = BACKUP_MINUTE) -> float:
    from datetime import timedelta

    from bot.config import get_settings
    from bot.services.formatting import now_tz

    now = now_tz(get_settings().TIMEZONE)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max(1.0, (target - now).total_seconds())


def create_encrypted_backup_archive(json_path: Path, password: str | None = None) -> Path | None:
    """Compress JSON dump into a ZIP archive protected with pyzipper AES-256 when password is set.

    Removes raw unencrypted JSON after compression.
    """
    import zipfile

    zip_path = json_path.with_suffix(".zip")
    pwd = (password or "").strip()

    if pwd:
        try:
            import pyzipper
            with pyzipper.AESZipFile(
                zip_path,
                "w",
                compression=pyzipper.ZIP_DEFLATED,
                encryption=pyzipper.WZ_AES,
            ) as zf:
                zf.setpassword(pwd.encode("utf-8"))
                zf.write(json_path, arcname=json_path.name)
            try:
                json_path.unlink(missing_ok=True)
            except Exception as exc:
                logger.warning("Could not unlink json_path: %s", exc)
            return zip_path
        except Exception as exc:
            logger.critical("pyzipper encryption failed: %s. Aborting backup to prevent unencrypted plaintext leak.", exc)
            try:
                json_path.unlink(missing_ok=True)
            except Exception:
                pass
            return None

    # Standard zip archive (only when encryption was not requested)
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(json_path, arcname=json_path.name)
    try:
        json_path.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Could not unlink json_path: %s", exc)
    return zip_path


async def auto_backup_loop(bot, session_factory) -> None:
    """Daily automated backup loop sending database export to admin chat/topic at 01:30 AM."""
    import asyncio
    import os

    from aiogram.types import FSInputFile

    from bot.config import get_settings
    from bot.services.app_settings import get_store_settings

    logger.info("Starting auto database backup loop (target: %02d:%02d)", BACKUP_HOUR, BACKUP_MINUTE)
    while True:
        wait = _seconds_until_backup(BACKUP_HOUR, BACKUP_MINUTE)
        logger.info("Auto database backup scheduled in %.0f s (at %02d:%02d)", wait, BACKUP_HOUR, BACKUP_MINUTE)
        await asyncio.sleep(wait)
        try:
            settings = get_settings()
            admin_chat_id = settings.ADMIN_CHAT_ID
            if admin_chat_id:
                async with session_factory() as session:
                    backup_pwd = (getattr(settings, "BACKUP_PASSWORD", "") or os.environ.get("BACKUP_PASSWORD", "") or "").strip()
                    if not backup_pwd:
                        logger.critical(
                            "Automated database backup skipped: BACKUP_PASSWORD is not set. "
                            "Refusing to create backup with predictable/default encryption keys."
                        )
                        store = await get_store_settings(session)
                        thread_kwargs = admin_thread_kwargs(store, settings, kind="alerts")
                        try:
                            await bot.send_message(
                                chat_id=admin_chat_id,
                                text=(
                                    "⚠️ <b>هشدار امنیتی سیستم بکاپ خودکار</b>\n\n"
                                    "متغیر <code>BACKUP_PASSWORD</code> در فایل <code>.env</code> مقداردهی نشده است. "
                                    "جهت جلوگیری از نشت داده‌های حساس دیتابیس (API Keys، کلیدها و اطلاعات مالی)، ایجاد نسخه پشتیبان خودکار تا زمان تنظیم رمز متوقف شد.\n\n"
                                    "👉 لطفاً یک رمز عبور قوی در متغیر <code>BACKUP_PASSWORD</code> در <code>.env</code> قرار دهید."
                                ),
                                **thread_kwargs,
                            )
                        except Exception as alert_err:
                            logger.warning("Failed alerting admin about missing BACKUP_PASSWORD: %s", alert_err)
                        continue

                    backup_path = await create_database_backup(
                        session, password=backup_pwd, require_password=True
                    )
                    if not backup_path or not backup_path.is_file():
                        logger.error("Failed to generate encrypted backup archive.")
                        continue

                    store = await get_store_settings(session)
                    thread_kwargs = admin_thread_kwargs(store, settings, kind="backups")
                    if not thread_kwargs:
                        # Fallback to alerts if backups topic not explicitly set
                        thread_kwargs = admin_thread_kwargs(store, settings, kind="alerts")

                    from bot.db.repositories.app_setting_repo import AppSettingRepository
                    app_repo = AppSettingRepository(session)

                    # Delete previous backup message to always keep only the latest backup in chat
                    prev_backup_record = await app_repo.get("last_admin_backup_msg_record")
                    if prev_backup_record:
                        try:
                            prev_data = json.loads(prev_backup_record)
                            prev_cid = prev_data.get("chat_id")
                            prev_mid = prev_data.get("message_id")
                            if prev_cid and prev_mid:
                                await bot.delete_message(chat_id=prev_cid, message_id=prev_mid)
                                logger.info("Deleted previous backup message %s in chat %s", prev_mid, prev_cid)
                        except Exception as del_err:
                            logger.debug("Could not delete previous backup message: %s", del_err)

                    has_pwd = bool(backup_pwd)
                    backup_time_str = now_tz(getattr(settings, "TIMEZONE", "Asia/Tehran")).strftime('%Y-%m-%d %H:%M:%S')
                    caption = (
                        "💾 <b>نسخه پشتیبان خودکار دیتابیس (ساعت 01:30 بامداد)</b>\n\n"
                        f"📅 تاریخ: <code>{backup_time_str}</code>\n"
                        f"🔐 وضعیت رمزگذاری: <b>{'رمزدار (AES-256)' if has_pwd else 'فشرده‌سازی استاندارد'}</b>\n"
                        "📦 فایل شامل نسخه پشتیبان جداول ضروری (کاربران، کیف پول، سفارشات، سرویس‌ها، کدهای تخفیف، تنظیمات) می‌باشد."
                    )
                    doc = FSInputFile(backup_path, filename=backup_path.name)
                    sent_msg = await bot.send_document(
                        chat_id=admin_chat_id,
                        document=doc,
                        caption=caption,
                        **thread_kwargs,
                    )
                    if sent_msg and getattr(sent_msg, "message_id", None):
                        await app_repo.set(
                            "last_admin_backup_msg_record",
                            json.dumps({"chat_id": admin_chat_id, "message_id": sent_msg.message_id}),
                        )
                        await session.commit()

                    topic_id = thread_kwargs.get("message_thread_id")
                    logger.info("Auto database backup delivered to %s (topic: %s)", admin_chat_id, topic_id)
                    try:
                        from bot.services.panel_snapshot import record_subsystem_heartbeat
                        await record_subsystem_heartbeat(
                            getattr(bot, "cache", None), "auto_backup", status="ok", detail=backup_path.name
                        )
                    except Exception:
                        pass

                    # Automated 7-day local backup & temporary receipt retention cleanup
                    try:
                        now_ts = datetime.now(timezone.utc).timestamp()
                        retention_secs = 7 * 86400
                        backups_dir = Path("backups")
                        if backups_dir.exists():
                            for old_f in backups_dir.glob("remnabot_backup_*"):
                                if old_f.is_file() and (now_ts - old_f.stat().st_mtime) > retention_secs:
                                    old_f.unlink(missing_ok=True)
                                    logger.info("Purged expired local backup file: %s", old_f.name)
                        receipts_dir = Path("data/receipts")
                        if receipts_dir.exists():
                            for old_r in receipts_dir.glob("receipt_*"):
                                if old_r.is_file() and (now_ts - old_r.stat().st_mtime) > retention_secs:
                                    old_r.unlink(missing_ok=True)
                                    logger.info("Purged expired local receipt file: %s", old_r.name)
                    except Exception as clean_err:
                        logger.warning("Error cleaning expired backups: %s", clean_err)
        except Exception as exc:
            logger.exception("Failed to execute scheduled database backup: %s", exc)
        # Sleep 120s to ensure we roll past 01:30
        await asyncio.sleep(120)
