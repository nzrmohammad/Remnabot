"""Database backup payload validation and restore routines."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select, text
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
    TopupStatus,
    TrafficTransfer,
    User,
    UserHourlyTrafficSnapshot,
    Wallet,
    WalletLedger,
    WalletTransfer,
    WeeklyQuestProgress,
)

logger = logging.getLogger(__name__)

_SERIAL_ID_MODELS = (
    User, Service, Order, Topup, CryptoInvoice, Coupon, CouponUsage,
    ReferralReward, AdminLog, KnownDevice, CardAutoInvoice, BankSmsLog,
    NodeCost, HourlyTrafficSnapshot, UserHourlyTrafficSnapshot, Campaign, GiftCard,
    RedPacket, RedPacketClaim, WalletTransfer, WeeklyQuestProgress, AccountAutoRenew,
    WalletLedger,
)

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
    ("account_auto_renews", AccountAutoRenew),
    ("node_costs", NodeCost),
    ("traffic_snapshots", HourlyTrafficSnapshot),
    ("user_traffic_snapshots", UserHourlyTrafficSnapshot),
    ("campaigns", Campaign),
    ("gift_cards", GiftCard),
    ("card_auto_invoices", CardAutoInvoice),
    ("bank_sms_logs", BankSmsLog),
    ("red_packets", RedPacket),
    ("red_packet_claims", RedPacketClaim),
    ("wallet_transfers", WalletTransfer),
    ("weekly_quest_progress", WeeklyQuestProgress),
    ("scheduled_giveaways", ScheduledGiveaway),
    ("scheduled_giveaway_entries", ScheduledGiveawayEntry),
    ("shared_payment_links", SharedPaymentLink),
    ("traffic_transfers", TrafficTransfer),
    ("wallet_ledger", WalletLedger),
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


def _validate_backup_payload(data: object) -> dict[str, Any]:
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


def _parse_dt(val: Any) -> datetime | None:
    if not val or not isinstance(val, str):
        return None
    try:
        return datetime.fromisoformat(val)
    except Exception:
        return None


_MAX_UNCOMPRESSED_BACKUP_BYTES = 200 * 1024 * 1024  # 200 MB zip-bomb guard


def _load_json_from_zip(zf: Any, *, zip_exc: Exception | None = None) -> Any:
    """Safely locate, size-bound, and JSON-decode the first dump entry inside a ZIP archive."""
    json_names = [n for n in zf.namelist() if n.endswith((".json", ".dump"))]
    if not json_names:
        if zip_exc is not None:
            raise ValueError("No JSON dump found inside ZIP archive") from zip_exc
        raise ValueError("No JSON dump found inside ZIP archive")
    entry_name = json_names[0]
    info = zf.getinfo(entry_name)
    if getattr(info, "file_size", 0) > _MAX_UNCOMPRESSED_BACKUP_BYTES:
        raise ValueError("Backup entry exceeds maximum allowed uncompressed size")
    with zf.open(entry_name) as jf:
        raw = jf.read(_MAX_UNCOMPRESSED_BACKUP_BYTES + 1)
    if len(raw) > _MAX_UNCOMPRESSED_BACKUP_BYTES:
        raise ValueError("Backup entry exceeds maximum allowed uncompressed size")
    return json.loads(raw)


def _read_backup_file(path: Path, password: str | None) -> Any:
    """Read and decode a JSON or encrypted/plain ZIP database backup synchronously."""
    if path.suffix.lower() != ".zip":
        with open(path, encoding="utf-8") as f:
            return json.load(f)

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
            return _load_json_from_zip(zf)
    except ValueError:
        raise
    except (ImportError, Exception) as zip_exc:
        import zipfile
        with zipfile.ZipFile(path, "r") as zf:
            if pwd:
                zf.setpassword(pwd.encode("utf-8"))
            return _load_json_from_zip(zf, zip_exc=zip_exc)


async def _restore_insert_by_pk(
    session: AsyncSession,
    model: Any,
    rows: list[dict[str, Any]],
    pk_key: str,
    builder: Any,
    stats: dict[str, int],
    stat_key: str,
) -> None:
    """Insert backup rows skipping existing records identified by primary key."""
    for row in rows:
        pk_val = row.get(pk_key)
        existing = await session.get(model, pk_val) if pk_val else None
        if not existing:
            session.add(builder(row))
            stats[stat_key] += 1


async def _restore_core_entities(session: AsyncSession, data: dict[str, Any], stats: dict[str, int]) -> None:
    """Restore users, wallets, services, orders, coupons, and settings."""
    for u_data in data.get("users", []):
        tid = u_data.get("telegram_id")
        if not tid:
            continue
        existing_u = (await session.execute(select(User).where(User.telegram_id == tid))).scalar_one_or_none()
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
            if "email" in u_data:
                existing_u.email = u_data.get("email")
            existing_u.birth_date = u_data.get("birth_date", existing_u.birth_date)
            existing_u.auto_renew = u_data.get("auto_renew", existing_u.auto_renew)
            if "menu_message_id" in u_data and existing_u.menu_message_id is None:
                existing_u.menu_message_id = u_data.get("menu_message_id")
            existing_u.wheel_streak = u_data.get("wheel_streak", existing_u.wheel_streak)
            if "spin_tickets" in u_data:
                existing_u.spin_tickets = int(u_data.get("spin_tickets") or 0)
            if "card_theme" in u_data:
                existing_u.card_theme = u_data.get("card_theme")
            if "is_reseller" in u_data:
                existing_u.is_reseller = bool(u_data.get("is_reseller", False))
            if "reseller_discount_pct" in u_data:
                existing_u.reseller_discount_pct = int(u_data.get("reseller_discount_pct") or 0)
            if "reseller_brand_name" in u_data:
                existing_u.reseller_brand_name = u_data.get("reseller_brand_name")
            existing_u.wheel_last_spin_at = _parse_dt(u_data.get("wheel_last_spin_at")) or existing_u.wheel_last_spin_at
            existing_u.last_active_at = _parse_dt(u_data.get("last_active_at")) or existing_u.last_active_at
        else:
            session.add(User(
                telegram_id=tid, username=u_data.get("username"), full_name=u_data.get("full_name"),
                language=u_data.get("language") or "fa", is_verified=u_data.get("is_verified", False),
                is_banned=u_data.get("is_banned", False), has_claimed_trial=u_data.get("has_claimed_trial", False),
                referred_by_id=u_data.get("referred_by_id"), campaign_code=u_data.get("campaign_code"),
                phone_number=u_data.get("phone_number"), email=u_data.get("email"), birth_date=u_data.get("birth_date"),
                auto_renew=u_data.get("auto_renew", False), menu_message_id=u_data.get("menu_message_id"),
                wheel_streak=u_data.get("wheel_streak", 0), spin_tickets=int(u_data.get("spin_tickets") or 0),
                card_theme=u_data.get("card_theme"),
                is_reseller=bool(u_data.get("is_reseller", False)),
                reseller_discount_pct=int(u_data.get("reseller_discount_pct") or 0),
                reseller_brand_name=u_data.get("reseller_brand_name"),
                wheel_last_spin_at=_parse_dt(u_data.get("wheel_last_spin_at")),
                last_active_at=_parse_dt(u_data.get("last_active_at")), created_at=_parse_dt(u_data.get("created_at")),
            ))
        stats["users"] += 1

    await session.flush()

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
            session.add(Service(
                id=s_id, name=s_data.get("name", ""), description=s_data.get("description"),
                badge=s_data.get("badge"), price=s_data.get("price", 0),
                duration_days=s_data.get("duration_days", 30), traffic_gb=s_data.get("traffic_gb", 0),
                is_active=s_data.get("is_active", True), traffic_strategy=s_data.get("traffic_strategy", "NO_RESET"),
                hwid_limit=s_data.get("hwid_limit"), squad_uuid=s_data.get("squad_uuid"),
                max_purchases=s_data.get("max_purchases"), purchases_count=int(s_data.get("purchases_count") or 0),
                sort_order=int(s_data.get("sort_order") or 0),
            ))
        stats["services"] += 1

    await session.flush()

    def _build_order(o: dict[str, Any]) -> Order:
        raw = str(o.get("status", "paid")).lower()
        valid = "paid" if raw in ("completed", "paid") else (raw if raw in ("refunded", "failed", "pending") else "paid")
        return Order(
            id=o.get("id"), telegram_id=o.get("telegram_id"), service_id=o.get("service_id"),
            service_name=o.get("service_name"), amount=o.get("amount", 0),
            duration_days=o.get("duration_days", 30), traffic_gb=o.get("traffic_gb", 0),
            panel_user_id=o.get("panel_user_id"), panel_username=o.get("panel_username"),
            subscription_url=o.get("subscription_url"), status=valid,
            is_renewal=bool(o.get("is_renewal", False)), snapshot_data=o.get("snapshot_data"),
            refunded_at=_parse_dt(o.get("refunded_at")), created_at=_parse_dt(o.get("created_at")),
        )

    await _restore_insert_by_pk(session, Order, data.get("orders", []), "id", _build_order, stats, "orders")

    for c_data in data.get("coupons", []):
        code = c_data.get("code")
        if not code:
            continue
        existing_c = (await session.execute(select(Coupon).where(Coupon.code == code))).scalar_one_or_none()
        if existing_c:
            existing_c.kind = c_data.get("kind", getattr(existing_c, "kind", "discount"))
            existing_c.bound_telegram_id = c_data.get("bound_telegram_id", getattr(existing_c, "bound_telegram_id", None))
            existing_c.discount_percent = c_data.get("discount_percent", existing_c.discount_percent)
            existing_c.discount_amount = c_data.get("discount_amount", existing_c.discount_amount)
            existing_c.max_uses = c_data.get("max_uses", existing_c.max_uses)
            existing_c.used_count = c_data.get("used_count", existing_c.used_count)
            existing_c.is_active = c_data.get("is_active", existing_c.is_active)
        else:
            session.add(Coupon(
                code=code, kind=c_data.get("kind", "discount"),
                bound_telegram_id=c_data.get("bound_telegram_id"),
                discount_percent=c_data.get("discount_percent", 0),
                discount_amount=c_data.get("discount_amount", 0),
                max_uses=c_data.get("max_uses", 0), used_count=c_data.get("used_count", 0),
                expires_at=_parse_dt(c_data.get("expires_at")), is_active=c_data.get("is_active", True),
            ))
        stats["coupons"] += 1

    await session.flush()

    for key, val in data.get("settings", {}).items():
        existing_set = await session.get(AppSetting, key)
        if existing_set:
            existing_set.value = str(val)
        else:
            session.add(AppSetting(key=key, value=str(val)))
        stats["settings"] += 1


async def _restore_telemetry_and_settings(session: AsyncSession, data: dict[str, Any], stats: dict[str, int]) -> None:
    """Restore payments telemetry, support logs, alerts, states, devices, and infra costs."""
    def _build_topup(tp: dict[str, Any]) -> Topup:
        s_str = tp.get("status", "pending")
        s_val = TopupStatus(s_str) if s_str in TopupStatus._value2member_map_ else TopupStatus.PENDING
        return Topup(
            id=tp.get("id"), telegram_id=tp.get("telegram_id"), amount=tp.get("amount", 0),
            status=s_val, receipt_hash=tp.get("receipt_hash"), receipt_photo_id=tp.get("receipt_photo_id"),
            created_at=_parse_dt(tp.get("created_at")), decided_at=_parse_dt(tp.get("decided_at")),
            admin_message_id=tp.get("admin_message_id"),
        )

    await _restore_insert_by_pk(session, Topup, data.get("topups", []), "id", _build_topup, stats, "topups")
    await _restore_insert_by_pk(
        session, CryptoInvoice, data.get("crypto_invoices", []), "id",
        lambda ci: CryptoInvoice(
            id=ci.get("id"), telegram_id=ci.get("telegram_id"), amount_toman=ci.get("amount_toman", 0),
            amount_ton=ci.get("amount_ton", 0.0), nanotons=int(ci.get("nanotons", 0)),
            currency=ci.get("currency", "TON"), comment=ci.get("comment", ""),
            pay_address=ci.get("pay_address", ""), status=ci.get("status", "pending"),
            tx_hash=ci.get("tx_hash"), expires_at=_parse_dt(ci.get("expires_at")),
            created_at=_parse_dt(ci.get("created_at")), paid_at=_parse_dt(ci.get("paid_at")),
        ),
        stats, "crypto_invoices",
    )
    await _restore_insert_by_pk(
        session, CouponUsage, data.get("coupon_usages", []), "id",
        lambda cu: CouponUsage(
            id=cu.get("id"), coupon_id=cu.get("coupon_id"), telegram_id=cu.get("telegram_id"),
            order_id=cu.get("order_id"), discount_applied=cu.get("discount_applied", 0),
            created_at=_parse_dt(cu.get("created_at")),
        ),
        stats, "coupon_usages",
    )
    await _restore_insert_by_pk(
        session, ReferralReward, data.get("referral_rewards", []), "id",
        lambda rr: ReferralReward(
            id=rr.get("id"), inviter_id=rr.get("inviter_id"), referee_id=rr.get("referee_id"),
            reward_gb=rr.get("reward_gb", 0), commission_toman=int(rr.get("commission_toman", 0) or 0),
            applied=rr.get("applied", False), created_at=_parse_dt(rr.get("created_at")),
        ),
        stats, "referral_rewards",
    )
    await _restore_insert_by_pk(
        session, SupportMessage, data.get("support_messages", []), "admin_message_id",
        lambda sm: SupportMessage(
            admin_message_id=sm.get("admin_message_id"), telegram_id=sm.get("telegram_id"),
            created_at=_parse_dt(sm.get("created_at")),
        ),
        stats, "support_messages",
    )
    await _restore_insert_by_pk(
        session, SupportChatMessage, data.get("support_chat_messages", []), "id",
        lambda scm: SupportChatMessage(
            id=scm.get("id"), telegram_id=scm.get("telegram_id"),
            external_msg_id=scm.get("external_msg_id") or "",
            sender=scm.get("sender") or "user", text=scm.get("text") or "",
            created_at=_parse_dt(scm.get("created_at")),
        ),
        stats, "support_chat_messages",
    )

    for a_data in data.get("alert_settings", []):
        tid = a_data.get("telegram_id")
        existing_a = await session.get(AlertSettings, tid) if tid else None
        if existing_a:
            existing_a.traffic_percent = a_data.get("traffic_percent", existing_a.traffic_percent)
            existing_a.expire_days = a_data.get("expire_days", existing_a.expire_days)
        else:
            session.add(AlertSettings(
                telegram_id=tid, traffic_percent=a_data.get("traffic_percent", 80),
                expire_days=a_data.get("expire_days", 3), updated_at=_parse_dt(a_data.get("updated_at")),
            ))
        stats["alert_settings"] += 1

    await _restore_insert_by_pk(
        session, ReportSettings, data.get("report_settings", []), "telegram_id",
        lambda r: ReportSettings(
            telegram_id=r.get("telegram_id"), nightly=r.get("nightly", True),
            weekly=r.get("weekly", True), monthly=r.get("monthly", True),
            clean_reports=r.get("clean_reports", True),
            clean_scopes_json=r.get("clean_scopes_json"),
            last_report_message_id=r.get("last_report_message_id"),
            last_nightly_message_id=r.get("last_nightly_message_id"),
            last_weekly_message_id=r.get("last_weekly_message_id"),
            last_monthly_message_id=r.get("last_monthly_message_id"),
            wheel_notify=r.get("wheel_notify", True), wheel_notified=r.get("wheel_notified", False),
            wheel_last_spin_at=_parse_dt(r.get("wheel_last_spin_at")),
            last_wheel_message_id=r.get("last_wheel_message_id"), updated_at=_parse_dt(r.get("updated_at")),
        ),
        stats, "report_settings",
    )
    await _restore_insert_by_pk(
        session, AdminLog, data.get("admin_logs", []), "id",
        lambda al: AdminLog(
            id=al.get("id"), admin_id=al.get("admin_id"), action=al.get("action", ""),
            detail=al.get("detail"), target_user_id=al.get("target_user_id"),
            created_at=_parse_dt(al.get("created_at")),
        ),
        stats, "admin_logs",
    )

    for ast_data in data.get("alert_states", []):
        acc_id = ast_data.get("account_id")
        existing_ast = await session.get(AlertState, acc_id) if acc_id else None
        if existing_ast:
            existing_ast.traffic_alerted = ast_data.get("traffic_alerted", existing_ast.traffic_alerted)
            existing_ast.expire_alerted = ast_data.get("expire_alerted", existing_ast.expire_alerted)
        else:
            session.add(AlertState(
                account_id=acc_id, telegram_id=ast_data.get("telegram_id"),
                traffic_alerted=ast_data.get("traffic_alerted", False),
                expire_alerted=ast_data.get("expire_alerted", False),
                updated_at=_parse_dt(ast_data.get("updated_at")),
            ))
        stats["alert_states"] += 1

    for es_data in data.get("expiry_states", []):
        acc_id = es_data.get("account_id")
        existing_es = await session.get(ExpiryState, acc_id) if acc_id else None
        if existing_es:
            existing_es.last_days_left = es_data.get("last_days_left", existing_es.last_days_left)
            existing_es.disabled_notified = es_data.get("disabled_notified", existing_es.disabled_notified)
        else:
            session.add(ExpiryState(
                account_id=acc_id, telegram_id=es_data.get("telegram_id"),
                last_days_left=es_data.get("last_days_left"),
                disabled_notified=es_data.get("disabled_notified", False),
                updated_at=_parse_dt(es_data.get("updated_at")),
            ))
        stats["expiry_states"] += 1

    await _restore_insert_by_pk(
        session, KnownDevice, data.get("known_devices", []), "id",
        lambda kd: KnownDevice(
            id=kd.get("id"), telegram_id=kd.get("telegram_id"), account_id=kd.get("account_id"),
            hwid=kd.get("hwid", ""), platform=kd.get("platform"), device_model=kd.get("device_model"),
            created_at=_parse_dt(kd.get("created_at")),
        ),
        stats, "known_devices",
    )
    await _restore_insert_by_pk(
        session, RetentionState, data.get("retention_states", []), "telegram_id",
        lambda ret: RetentionState(
            telegram_id=ret.get("telegram_id"),
            stage=int(ret.get("stage") or 1),
            last_coupon_code=ret.get("last_coupon_code"),
            notified_at=_parse_dt(ret.get("notified_at")),
        ),
        stats, "retention_states",
    )
    for aar_data in data.get("account_auto_renews", []):
        tid, acc_id = aar_data.get("telegram_id"), str(aar_data.get("panel_account_id") or "")
        if not tid or not acc_id:
            continue
        existing_aar = (await session.execute(
            select(AccountAutoRenew).where(
                AccountAutoRenew.telegram_id == tid,
                AccountAutoRenew.panel_account_id == acc_id,
            )
        )).scalar_one_or_none()
        if not existing_aar:
            session.add(AccountAutoRenew(
                id=aar_data.get("id"),
                telegram_id=tid,
                panel_account_id=acc_id,
                enabled=bool(aar_data.get("enabled", True)),
                updated_at=_parse_dt(aar_data.get("updated_at")),
            ))
            stats["account_auto_renews"] += 1
    await _restore_insert_by_pk(
        session, NodeCost, data.get("node_costs", []), "id",
        lambda nc: NodeCost(
            id=nc.get("id"), node_uuid=nc.get("node_uuid"), node_id=nc.get("node_id"),
            node_name=nc.get("node_name"), provider=nc.get("provider"),
            monthly_cost_toman=nc.get("monthly_cost_toman", 0), monthly_cost_eur=nc.get("monthly_cost_eur", 0.0),
            currency=nc.get("currency", "EUR"), due_date=_parse_dt(nc.get("due_date")),
            notes=nc.get("notes"), alert_notified=nc.get("alert_notified", False),
            created_at=_parse_dt(nc.get("created_at")), updated_at=_parse_dt(nc.get("updated_at")),
        ),
        stats, "node_costs",
    )
    await _restore_insert_by_pk(
        session, HourlyTrafficSnapshot, data.get("traffic_snapshots", []), "id",
        lambda hts: HourlyTrafficSnapshot(
            id=hts.get("id"), timestamp=_parse_dt(hts.get("timestamp")),
            total_bytes=hts.get("total_bytes", 0), delta_bytes=hts.get("delta_bytes", 0),
            top_country_code=hts.get("top_country_code"),
            created_at=_parse_dt(hts.get("created_at")),
        ),
        stats, "traffic_snapshots",
    )
    await _restore_insert_by_pk(
        session, Campaign, data.get("campaigns", []), "id",
        lambda c: Campaign(
            id=c.get("id"), code=c.get("code", ""), name=c.get("name", ""),
            cost=c.get("cost", 0), created_at=_parse_dt(c.get("created_at")),
        ),
        stats, "campaigns",
    )


async def _restore_engagement_and_cards(session: AsyncSession, data: dict[str, Any], stats: dict[str, int]) -> None:
    """Restore gift cards, card-auto/SMS pairs, red packets, transfers, and quests."""
    for gc_data in data.get("gift_cards", []):
        gc_code = gc_data.get("code")
        if not gc_code:
            continue
        existing_gc = (await session.execute(select(GiftCard).where(GiftCard.code == gc_code))).scalar_one_or_none()
        if not existing_gc:
            session.add(GiftCard(
                code=gc_code, sender_telegram_id=gc_data.get("sender_telegram_id"),
                sender_name=gc_data.get("sender_name"), receiver_telegram_id=gc_data.get("receiver_telegram_id"),
                receiver_username=gc_data.get("receiver_username"), delivery_type=gc_data.get("delivery_type", "LINK"),
                gift_type=gc_data.get("gift_type", "BALANCE"), amount=gc_data.get("amount", 0),
                service_id=gc_data.get("service_id"), service_name=gc_data.get("service_name"),
                message=gc_data.get("message"), is_claimed=gc_data.get("is_claimed", False),
                claimed_at=_parse_dt(gc_data.get("claimed_at")), claim_resolution=gc_data.get("claim_resolution"),
                claimed_order_id=gc_data.get("claimed_order_id"), created_at=_parse_dt(gc_data.get("created_at")),
            ))
            stats["gift_cards"] += 1

    # Break circular FK between BankSmsLog and CardAutoInvoice
    deferred_sms_matches: list[tuple[int, int]] = []
    for bsl_data in data.get("bank_sms_logs", []):
        bsl_id = bsl_data.get("id")
        existing_bsl = await session.get(BankSmsLog, bsl_id) if bsl_id else None
        if not existing_bsl:
            matched_inv_id = bsl_data.get("matched_invoice_id")
            session.add(BankSmsLog(
                id=bsl_id, sender=bsl_data.get("sender", ""), raw_message=bsl_data.get("raw_message", ""),
                sms_hash=bsl_data.get("sms_hash"), amount_toman=bsl_data.get("amount_toman"),
                bank_detected=bsl_data.get("bank_detected"), matched_invoice_id=None,
                processed=bsl_data.get("processed", False), created_at=_parse_dt(bsl_data.get("created_at")),
            ))
            if bsl_id and matched_inv_id:
                deferred_sms_matches.append((bsl_id, matched_inv_id))
            stats["bank_sms_logs"] += 1

    await session.flush()

    for cai_data in data.get("card_auto_invoices", []):
        inv_uuid = cai_data.get("invoice_uuid")
        if not inv_uuid:
            continue
        existing_cai = (await session.execute(select(CardAutoInvoice).where(CardAutoInvoice.invoice_uuid == inv_uuid))).scalar_one_or_none()
        if not existing_cai:
            session.add(CardAutoInvoice(
                id=cai_data.get("id"), invoice_uuid=inv_uuid, telegram_id=cai_data.get("telegram_id"),
                base_amount=cai_data.get("base_amount", 0), exact_amount=cai_data.get("exact_amount", 0),
                exact_rial=cai_data.get("exact_rial", 0), card_number=cai_data.get("card_number", ""),
                card_holder=cai_data.get("card_holder", ""), status=cai_data.get("status", "expired"),
                sms_log_id=cai_data.get("sms_log_id"), expires_at=_parse_dt(cai_data.get("expires_at")),
                created_at=_parse_dt(cai_data.get("created_at")), paid_at=_parse_dt(cai_data.get("paid_at")),
            ))
            stats["card_auto_invoices"] += 1

    if deferred_sms_matches:
        await session.flush()
        for bsl_id, matched_inv_id in deferred_sms_matches:
            bsl_row = await session.get(BankSmsLog, bsl_id)
            if bsl_row:
                bsl_row.matched_invoice_id = matched_inv_id

    for rp_data in data.get("red_packets", []):
        rp_code = rp_data.get("code")
        if not rp_code:
            continue
        rp_id = rp_data.get("id")
        existing_rp = await session.get(RedPacket, rp_id) if rp_id else None
        if not existing_rp:
            existing_rp = (await session.execute(select(RedPacket).where(RedPacket.code == rp_code))).scalar_one_or_none()
        if not existing_rp:
            session.add(RedPacket(
                id=rp_id, code=rp_code, sender_telegram_id=rp_data.get("sender_telegram_id"),
                sender_name=rp_data.get("sender_name"), split_mode=rp_data.get("split_mode", "RANDOM"),
                total_amount=rp_data.get("total_amount", 0), remaining_amount=rp_data.get("remaining_amount", 0),
                max_claims=rp_data.get("max_claims", 1), claimed_count=rp_data.get("claimed_count", 0),
                message=rp_data.get("message"), is_refunded=rp_data.get("is_refunded", False),
                expires_at=_parse_dt(rp_data.get("expires_at")) or datetime.now(timezone.utc),
                created_at=_parse_dt(rp_data.get("created_at")),
            ))
            stats["red_packets"] += 1

    await session.flush()

    for rpc_data in data.get("red_packet_claims", []):
        rpc_id, pkt_id, tid = rpc_data.get("id"), rpc_data.get("packet_id"), rpc_data.get("telegram_id")
        if not pkt_id or not tid:
            continue
        existing_rpc = await session.get(RedPacketClaim, rpc_id) if rpc_id else None
        if not existing_rpc:
            existing_rpc = (await session.execute(
                select(RedPacketClaim).where(RedPacketClaim.packet_id == pkt_id, RedPacketClaim.telegram_id == tid)
            )).scalar_one_or_none()
        if not existing_rpc:
            session.add(RedPacketClaim(
                id=rpc_id, packet_id=pkt_id, telegram_id=tid, claimer_name=rpc_data.get("claimer_name"),
                amount=rpc_data.get("amount", 0), claimed_at=_parse_dt(rpc_data.get("claimed_at")),
            ))
            stats["red_packet_claims"] += 1

    await _restore_insert_by_pk(
        session, WalletTransfer, data.get("wallet_transfers", []), "id",
        lambda wt: WalletTransfer(
            id=wt.get("id"), sender_telegram_id=wt.get("sender_telegram_id"),
            receiver_telegram_id=wt.get("receiver_telegram_id"), amount=wt.get("amount", 0),
            note=wt.get("note"), created_at=_parse_dt(wt.get("created_at")),
        ),
        stats, "wallet_transfers",
    )

    for wqp_data in data.get("weekly_quest_progress", []):
        wqp_id, tid, w_key, q_id = wqp_data.get("id"), wqp_data.get("telegram_id"), wqp_data.get("week_key"), wqp_data.get("quest_id")
        if not tid or not w_key or not q_id:
            continue
        existing_wqp = await session.get(WeeklyQuestProgress, wqp_id) if wqp_id else None
        if not existing_wqp:
            existing_wqp = (await session.execute(
                select(WeeklyQuestProgress).where(
                    WeeklyQuestProgress.telegram_id == tid,
                    WeeklyQuestProgress.week_key == w_key,
                    WeeklyQuestProgress.quest_id == q_id,
                )
            )).scalar_one_or_none()
        if not existing_wqp:
            session.add(WeeklyQuestProgress(
                id=wqp_id, telegram_id=tid, week_key=w_key, quest_id=q_id,
                progress=wqp_data.get("progress", 0), target=wqp_data.get("target", 1),
                is_claimed=wqp_data.get("is_claimed", False), claimed_at=_parse_dt(wqp_data.get("claimed_at")),
                updated_at=_parse_dt(wqp_data.get("updated_at")),
            ))
            stats["weekly_quest_progress"] += 1

    for g_data in data.get("scheduled_giveaways", []):
        g_code = g_data.get("code")
        if not g_code:
            continue
        g_id = g_data.get("id")
        existing_g = await session.get(ScheduledGiveaway, g_id) if g_id else None
        if not existing_g:
            existing_g = (
                await session.execute(select(ScheduledGiveaway).where(ScheduledGiveaway.code == g_code))
            ).scalar_one_or_none()
        if not existing_g:
            session.add(ScheduledGiveaway(
                id=g_id, code=g_code, title=g_data.get("title", "Giveaway"),
                prize_type=g_data.get("prize_type", "spin_ticket"), prize_value=g_data.get("prize_value", 1),
                max_winners=g_data.get("max_winners", 1), entries_count=g_data.get("entries_count", 0),
                status=g_data.get("status", "active"), winners_json=g_data.get("winners_json"),
                created_by_id=g_data.get("created_by_id", 0),
                ends_at=_parse_dt(g_data.get("ends_at")) or datetime.now(timezone.utc),
                drawn_at=_parse_dt(g_data.get("drawn_at")), created_at=_parse_dt(g_data.get("created_at")),
            ))
            stats["scheduled_giveaways"] += 1

    await session.flush()

    for e_data in data.get("scheduled_giveaway_entries", []):
        e_id, gw_id, tid = e_data.get("id"), e_data.get("giveaway_id"), e_data.get("telegram_id")
        if not gw_id or not tid:
            continue
        existing_e = await session.get(ScheduledGiveawayEntry, e_id) if e_id else None
        if not existing_e:
            existing_e = (
                await session.execute(
                    select(ScheduledGiveawayEntry).where(
                        ScheduledGiveawayEntry.giveaway_id == gw_id,
                        ScheduledGiveawayEntry.telegram_id == tid,
                    )
                )
            ).scalar_one_or_none()
        if not existing_e:
            session.add(ScheduledGiveawayEntry(
                id=e_id, giveaway_id=gw_id, telegram_id=tid,
                display_name=e_data.get("display_name"), created_at=_parse_dt(e_data.get("created_at")),
            ))
            stats["scheduled_giveaway_entries"] += 1

    for pl_data in data.get("shared_payment_links", []):
        pl_code = pl_data.get("code")
        if not pl_code:
            continue
        pl_id = pl_data.get("id")
        existing_pl = await session.get(SharedPaymentLink, pl_id) if pl_id else None
        if not existing_pl:
            existing_pl = (
                await session.execute(select(SharedPaymentLink).where(SharedPaymentLink.code == pl_code))
            ).scalar_one_or_none()
        if not existing_pl:
            session.add(SharedPaymentLink(
                id=pl_id, code=pl_code,
                creator_telegram_id=pl_data.get("creator_telegram_id"),
                service_id=pl_data.get("service_id"),
                service_name=pl_data.get("service_name", ""),
                target_account_id=pl_data.get("target_account_id"),
                target_username=pl_data.get("target_username"),
                custom_username=pl_data.get("custom_username"),
                amount=pl_data.get("amount", 0),
                status=pl_data.get("status", "pending"),
                payer_telegram_id=pl_data.get("payer_telegram_id"),
                order_id=pl_data.get("order_id"),
                expires_at=_parse_dt(pl_data.get("expires_at")) or datetime.now(timezone.utc),
                paid_at=_parse_dt(pl_data.get("paid_at")),
                created_at=_parse_dt(pl_data.get("created_at")),
            ))
            stats["shared_payment_links"] += 1

    await _restore_insert_by_pk(
        session, TrafficTransfer, data.get("traffic_transfers", []), "id",
        lambda tt: TrafficTransfer(
            id=tt.get("id"), telegram_id=tt.get("telegram_id"),
            from_account_id=tt.get("from_account_id", ""), from_username=tt.get("from_username", ""),
            to_account_id=tt.get("to_account_id", ""), to_username=tt.get("to_username", ""),
            transfer_gb=tt.get("transfer_gb", 0), created_at=_parse_dt(tt.get("created_at")),
        ),
        stats, "traffic_transfers",
    )

    for wl_data in data.get("wallet_ledger", []):
        wl_id = wl_data.get("id")
        idem = wl_data.get("idempotency_key")
        existing_wl = await session.get(WalletLedger, wl_id) if wl_id else None
        if not existing_wl and idem:
            existing_wl = (
                await session.execute(select(WalletLedger).where(WalletLedger.idempotency_key == idem))
            ).scalar_one_or_none()
        if not existing_wl:
            session.add(WalletLedger(
                id=wl_id,
                telegram_id=wl_data.get("telegram_id"),
                amount=int(wl_data.get("amount") or 0),
                balance_after=int(wl_data.get("balance_after") or 0),
                reason=wl_data.get("reason") or "",
                reference=wl_data.get("reference"),
                idempotency_key=idem,
                note=wl_data.get("note"),
                created_at=_parse_dt(wl_data.get("created_at")),
            ))
            stats["wallet_ledger"] += 1


async def _create_pre_restore_snapshot(
    session: AsyncSession,
    *,
    password: str | None = None,
    out_dir: str | Path | None = None,
) -> Path | None:
    """Safely capture a local pre-restore safety snapshot before overwriting database records."""
    try:
        user_count = (await session.execute(select(func.count()).select_from(User))).scalar() or 0
        if user_count == 0:
            return None
        from bot.services.backup_export import create_database_backup

        target_dir = Path(out_dir) if out_dir else (Path.cwd() / "backups" / "pre_restore")
        snap_path = await create_database_backup(session, out_dir=target_dir, password=password, require_password=False)
        logger.info("Pre-restore safety snapshot created at %s", snap_path)
        return snap_path
    except Exception as exc:
        logger.warning("Pre-restore safety snapshot skipped/failed cleanly: %s", exc)
        return None


def summarize_backup_payload(data: dict[str, Any]) -> dict[str, Any]:
    """Compute non-mutating entity counts and financial totals for a validated backup payload."""
    counts: dict[str, int] = {}
    for key, _ in _BACKUP_SECTIONS:
        val = data.get(key)
        if isinstance(val, dict):
            counts[key] = len(val)
        elif isinstance(val, list):
            counts[key] = len(val)
        else:
            counts[key] = 0
    wallets = data.get("wallets") or []
    orders = data.get("orders") or []
    return {
        "export_date": str(data.get("export_date") or ""),
        "counts": counts,
        "total_wallet_toman": sum(int(w.get("balance") or 0) for w in wallets if isinstance(w, dict)),
        "total_orders_toman": sum(int(o.get("amount") or 0) for o in orders if isinstance(o, dict)),
    }


def _load_backup_file_sync(file_path: str | Path, password: str | None) -> tuple[Path, dict[str, Any]]:
    path = Path(file_path).resolve()
    if not path.is_file() or path.suffix.lower() not in (".json", ".dump", ".zip"):
        raise ValueError(f"Invalid backup file format or file not found: {path}")
    return path, _read_backup_file(path, password)


async def preview_database_backup(
    file_path: str | Path,
    password: str | None = None,
) -> dict[str, Any]:
    """Read, decrypt, and validate a backup archive without modifying the database."""
    _, raw_data = await asyncio.to_thread(_load_backup_file_sync, file_path, password)
    data = _validate_backup_payload(raw_data)
    return summarize_backup_payload(data)


async def restore_database_backup(
    session: AsyncSession,
    file_path: str | Path,
    password: str | None = None,
    *,
    replace_existing: bool = False,
    create_pre_restore_snapshot: bool = True,
    pre_restore_dir: str | Path | None = None,
) -> dict[str, int]:
    """Restore database records from a JSON or password-protected ZIP backup file."""
    path, raw_data = await asyncio.to_thread(_load_backup_file_sync, file_path, password)
    data = _validate_backup_payload(raw_data)

    if create_pre_restore_snapshot and replace_existing:
        await _create_pre_restore_snapshot(session, password=password, out_dir=pre_restore_dir)

    if replace_existing:
        for _, model_cls in reversed(_BACKUP_SECTIONS):
            await session.execute(delete(model_cls))
        await session.flush()

    stats = {key: 0 for key, _ in _BACKUP_SECTIONS}
    await _restore_core_entities(session, data, stats)
    await _restore_telemetry_and_settings(session, data, stats)
    await _restore_engagement_and_cards(session, data, stats)

    await session.flush()
    await _sync_postgres_sequences(session)
    await session.commit()
    logger.info("Database backup restored from %s: %s", path, stats)
    return stats
