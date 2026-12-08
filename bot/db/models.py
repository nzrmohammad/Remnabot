import enum
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
    false,
    func,
    text,
    true,
)
from sqlalchemy import (
    Enum as SA_Enum,
)
from sqlalchemy.orm import Mapped, mapped_column

from bot.db.base import Base

# Compatibility fix for SQLAlchemy 2.0 type hint evaluation under Python 3.14 (PEP 649)
try:
    import sqlalchemy.event.registry
    import sqlalchemy.sql.base
    from sqlalchemy.event import dispatcher
    sqlalchemy.sql.base.dispatcher = dispatcher
    sqlalchemy.event.registry.dispatcher = dispatcher
except Exception:
    pass


class TopupStatus(enum.StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class OrderStatus(enum.StrEnum):
    PAID = "paid"
    REFUNDED = "refunded"
    PENDING = "pending"
    FAILED = "failed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    full_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    language: Mapped[str | None] = mapped_column(String(4), nullable=True)

    # The single "menu message" that we always edit (clean-UI pattern).
    menu_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    # True once the user's Telegram ID was found in the Remnawave panel.
    is_verified: Mapped[bool] = mapped_column(Boolean, default=False)

    # Updated on every interaction (used for the "online" admin filter).
    last_active_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Banned users cannot interact with the bot.
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False)

    # Free trial claimed once per Telegram ID.
    has_claimed_trial: Mapped[bool] = mapped_column(Boolean, default=False)

    # The telegram_id of the user who referred this user.
    referred_by_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, index=True
    )

    # Phone number (if verified/entered by user)
    phone_number: Mapped[str | None] = mapped_column(String(32), nullable=True, unique=True, index=True)

    # Optional email address (reserved for off-Telegram web login & notifications)
    email: Mapped[str | None] = mapped_column(String(254), nullable=True, unique=True, index=True)

    # Birth date (YYYY/MM/DD or user-specified date string)
    birth_date: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Ad Campaign code (if joined via ad_xxx deep link)
    campaign_code: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)

    # Auto-renew active subscription when expiring using wallet balance
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    # Lucky wheel growth features
    wheel_streak: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    wheel_last_spin_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    spin_tickets: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    card_theme: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Integrated Reseller (sub-seller) role & custom branding
    is_reseller: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    reseller_discount_pct: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    reseller_brand_name: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AlertSettings(Base):
    """Per-user thresholds for the automatic usage/expiry alerts.

    A value of 0 disables that alert type.
    """

    __tablename__ = "alert_settings"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    traffic_percent: Mapped[int] = mapped_column(Integer, default=85)
    expire_days: Mapped[int] = mapped_column(Integer, default=3)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Service(Base):
    """A purchasable plan shown in the «Services» section.

    The admin manages these from the admin panel; they are not hardcoded.
    price is in Toman; duration_days and traffic_gb use 0 for "unlimited".
    """

    __tablename__ = "services"
    __table_args__ = (
        CheckConstraint("price >= 0", name="ck_services_price_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    price: Mapped[int] = mapped_column(BigInteger, default=0)        # Toman
    duration_days: Mapped[int] = mapped_column(Integer, default=0)   # 0 = unlimited
    traffic_gb: Mapped[int] = mapped_column(Integer, default=0)      # 0 = unlimited
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Traffic reset strategy sent to the panel (NO_RESET/DAY/WEEK/MONTH/...).
    traffic_strategy: Mapped[str] = mapped_column(String(16), default="NO_RESET")
    # Max HWID devices; None -> use the panel default.
    hwid_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Internal squad UUID; None -> use the store-wide default.
    squad_uuid: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Optional marketing badge (bestseller/popular/economic/vip/traffic/None)
    badge: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # Optional maximum purchase limit (e.g. 5 purchases then auto-deactivates; None = unlimited)
    max_purchases: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    # Current completed purchase count
    purchases_count: Mapped[int] = mapped_column(Integer, default=0)
    # Display order in store & admin listings (lower comes first; ties broken by price, id)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0")

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Wallet(Base):
    """Per-user wallet balance in Toman."""

    __tablename__ = "wallets"
    __table_args__ = (
        CheckConstraint("balance >= 0", name="ck_wallets_balance_non_negative"),
    )

    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), primary_key=True
    )
    balance: Mapped[int] = mapped_column(BigInteger, default=0)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Topup(Base):
    """Card-to-card top-up request: user sends a receipt, admin approves."""

    __tablename__ = "topups"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_topups_amount_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[int] = mapped_column(BigInteger)          # Toman
    status: Mapped[str] = mapped_column(
        SA_Enum(TopupStatus, native_enum=False, values_callable=lambda obj: [e.value for e in obj]),
        default=TopupStatus.PENDING.value,
        index=True,
    )  # pending/approved/rejected
    # Stable receipt fingerprint (photo/document file_unique_id or text hash)
    # used to reject the same receipt submitted twice.
    receipt_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True, index=True)
    # Telegram photo file_id for direct viewing by admins in TMA
    receipt_photo_id: Mapped[str | None] = mapped_column(String(256), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Message ID in admin chat/topic for syncing status updates
    admin_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)


class Order(Base):
    """A completed auto-activated purchase (service bought with wallet balance)."""

    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint("amount >= 0", name="ck_orders_amount_non_negative"),
        Index("ix_orders_status_created_at", "status", "created_at"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    service_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("services.id", ondelete="SET NULL"), nullable=True, index=True
    )
    service_name: Mapped[str] = mapped_column(String(128))   # snapshot
    amount: Mapped[int] = mapped_column(BigInteger)          # Toman paid
    duration_days: Mapped[int] = mapped_column(Integer, default=0)
    traffic_gb: Mapped[int] = mapped_column(Integer, default=0)
    panel_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    panel_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    subscription_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    # paid = done, refunded = money returned, pending = panel call in-flight
    # (crash window), failed = panel error / deducted-race, never charged.
    status: Mapped[str] = mapped_column(
        SA_Enum(OrderStatus, native_enum=False, values_callable=lambda obj: [e.value for e in obj]),
        default=OrderStatus.PAID.value,
    )
    refunded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_renewal: Mapped[bool] = mapped_column(Boolean, default=False, server_default='0')
    snapshot_data: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class AdminLog(Base):
    """Audit trail of admin actions (balance changes, refunds, ...)."""

    __tablename__ = "admin_logs"
    __table_args__ = (
        Index("ix_admin_logs_action_created", "action", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    admin_id: Mapped[int] = mapped_column(BigInteger, index=True)
    action: Mapped[str] = mapped_column(String(32))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_user_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class SupportMessage(Base):
    """Maps an admin-chat support message back to the user who sent it,
    so an admin reply can be routed to the right chat."""

    __tablename__ = "support_messages"

    admin_message_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AppSetting(Base):
    """Runtime-editable store settings (override the .env defaults).

    Managed from the admin panel; the .env value is the fallback.
    """

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ReportSettings(Base):
    """Per-user on/off switches for nightly/weekly/monthly reports,
    automatic cleanup of old reports, and lucky wheel reminders."""

    __tablename__ = "report_settings"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    nightly: Mapped[bool] = mapped_column(Boolean, default=True)
    weekly: Mapped[bool] = mapped_column(Boolean, default=True)
    monthly: Mapped[bool] = mapped_column(Boolean, default=True)
    clean_reports: Mapped[bool] = mapped_column(Boolean, default=True)
    clean_scopes_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_report_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_nightly_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_weekly_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    last_monthly_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    wheel_notify: Mapped[bool] = mapped_column(Boolean, default=True)
    wheel_notified: Mapped[bool] = mapped_column(Boolean, default=False)
    wheel_last_spin_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_wheel_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AlertState(Base):
    """Remembers which alerts were already sent per panel account, so a
    threshold crossing fires exactly once (and re-arms after a renewal)."""

    __tablename__ = "alert_state"

    # The panel account identifier (numeric user id, stored as text).
    account_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    traffic_alerted: Mapped[bool] = mapped_column(Boolean, default=False)
    expire_alerted: Mapped[bool] = mapped_column(Boolean, default=False)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ExpiryState(Base):
    """Tracks expiry-lifecycle notices per panel account.

    `last_days_left` avoids re-sending the same reminder every hour;
    `disabled_notified` ensures the disabled notice fires once.
    """

    __tablename__ = "expiry_state"

    account_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    last_days_left: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disabled_notified: Mapped[bool] = mapped_column(Boolean, default=False)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class KnownDevice(Base):
    """Tracks known HWID devices per panel account to notify user on new device connection."""

    __tablename__ = "known_devices"
    __table_args__ = (
        UniqueConstraint("account_id", "hwid", name="uq_known_devices_account_hwid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    account_id: Mapped[str] = mapped_column(String(40), index=True)
    hwid: Mapped[str] = mapped_column(String(128), index=True)
    platform: Mapped[str | None] = mapped_column(String(64), nullable=True)
    device_model: Mapped[str | None] = mapped_column(String(128), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Coupon(Base):
    """Discount / promo code or credit voucher."""

    __tablename__ = "coupons"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    kind: Mapped[str] = mapped_column(String(16), default="discount")  # "discount" or "voucher"
    bound_telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    discount_percent: Mapped[int] = mapped_column(Integer, default=0)
    discount_amount: Mapped[int] = mapped_column(BigInteger, default=0)
    max_uses: Mapped[int] = mapped_column(Integer, default=0)  # 0 = unlimited
    used_count: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CouponUsage(Base):
    """Tracks which user used which coupon to prevent duplicate uses."""

    __tablename__ = "coupon_usages"
    __table_args__ = (
        UniqueConstraint("coupon_id", "telegram_id", name="uq_coupon_usages_coupon_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    coupon_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("coupons.id", ondelete="CASCADE"), index=True
    )
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    order_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("orders.id", ondelete="SET NULL"), nullable=True, index=True
    )
    discount_applied: Mapped[int] = mapped_column(BigInteger, default=0)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ReferralReward(Base):
    """Tracks referral invitations and granted rewards."""

    __tablename__ = "referral_rewards"
    __table_args__ = (
        UniqueConstraint("referee_id", name="uq_referral_rewards_referee"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    inviter_id: Mapped[int] = mapped_column(BigInteger, index=True)
    referee_id: Mapped[int] = mapped_column(BigInteger, index=True)
    reward_gb: Mapped[int] = mapped_column(Integer, default=5)
    commission_toman: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0")
    applied: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RetentionState(Base):
    """Tracks automated multi-stage retention notices sent to expired users."""

    __tablename__ = "retention_state"

    telegram_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    stage: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    last_coupon_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    notified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class AccountAutoRenew(Base):
    """Per-panel-account auto-renewal override preference."""

    __tablename__ = "account_auto_renews"
    __table_args__ = (
        UniqueConstraint("telegram_id", "panel_account_id", name="uq_account_auto_renew_user_acc"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    panel_account_id: Mapped[str] = mapped_column(String(64), index=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class BigIntDecimal(TypeDecorator):
    """Large integer stored as Numeric(38, 0) in DB to support EVM 18-decimal wei."""

    impl = Numeric(38, 0)
    cache_ok = True

    def process_result_value(self, value, dialect):
        return int(value) if value is not None else None


class CryptoInvoice(Base):
    """Invoice for on-chain cryptocurrency (TON, TRX, POL) wallet top-up."""

    __tablename__ = "crypto_invoices"
    __table_args__ = (
        Index(
            "uq_crypto_pending_currency_nanotons",
            "currency",
            "nanotons",
            unique=True,
            postgresql_where=(text("status = 'pending' AND nanotons > 0")),
            sqlite_where=(text("status = 'pending' AND nanotons > 0")),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    amount_toman: Mapped[int] = mapped_column(BigInteger)
    amount_ton: Mapped[str] = mapped_column(String(32))
    nanotons: Mapped[int] = mapped_column(BigIntDecimal, default=0)
    currency: Mapped[str] = mapped_column(String(16), default="TON", server_default="TON", index=True)
    comment: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    pay_address: Mapped[str] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending / paid / expired / cancelled
    tx_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True, index=True)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class CardAutoInvoice(Base):
    """Invoice for automated card-to-card top-up via SMS forwarding & amount suffix matching."""

    __tablename__ = "card_auto_invoices"
    __table_args__ = (
        Index(
            "uq_card_auto_pending_amount",
            "exact_amount",
            unique=True,
            postgresql_where=(text("status = 'pending'")),
            sqlite_where=(text("status = 'pending'")),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    base_amount: Mapped[int] = mapped_column(BigInteger)
    exact_amount: Mapped[int] = mapped_column(BigInteger, index=True)  # in Tomans
    exact_rial: Mapped[int] = mapped_column(BigInteger)               # in Rials
    card_number: Mapped[str] = mapped_column(String(32))
    card_holder: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)  # pending / paid / expired / cancelled
    sms_log_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("bank_sms_logs.id", ondelete="SET NULL"), nullable=True, index=True
    )

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    paid_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class BankSmsLog(Base):
    """Log of incoming SMS messages forwarded from bank phone."""

    __tablename__ = "bank_sms_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    sender: Mapped[str] = mapped_column(String(64), index=True)
    raw_message: Mapped[str] = mapped_column(Text)
    sms_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True, index=True)
    amount_toman: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    bank_detected: Mapped[str | None] = mapped_column(String(32), nullable=True)
    matched_invoice_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("card_auto_invoices.id", use_alter=True, name="fk_bank_sms_matched_invoice", ondelete="SET NULL"), nullable=True, index=True
    )
    processed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class NodeCost(Base):
    """Infrastructure cost and billing details for Remnawave nodes / servers."""

    __tablename__ = "node_costs"

    id: Mapped[int] = mapped_column(primary_key=True)
    node_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    node_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    node_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(64), nullable=True)  # Hetzner, OVH, etc.
    monthly_cost_toman: Mapped[int] = mapped_column(BigInteger, default=0)
    monthly_cost_eur: Mapped[float] = mapped_column(Float, default=0.0)
    currency: Mapped[str | None] = mapped_column(String(8), default="EUR", nullable=True)
    due_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    alert_notified: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class HourlyTrafficSnapshot(Base):
    """Hourly traffic consumption metrics across the entire Remnawave cluster."""

    __tablename__ = "hourly_traffic_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    total_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    delta_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    top_country_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class UserHourlyTrafficSnapshot(Base):
    """Hourly traffic consumption snapshot recorded per Remnawave user."""

    __tablename__ = "user_hourly_traffic_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    panel_user_id: Mapped[int] = mapped_column(Integer, index=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    total_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    delta_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    top_country_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("panel_user_id", "timestamp", name="uq_user_hourly_snapshot_user_ts"),
    )


class Campaign(Base):
    """Ad / marketing campaign tracking deep links."""

    __tablename__ = "campaigns"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64))
    cost: Mapped[int] = mapped_column(BigInteger, default=0)  # Toman spent on this ad
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class GiftCard(Base):
    """Gift card / voucher for balance or service subscription."""

    __tablename__ = "gift_cards"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    sender_telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    sender_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    receiver_telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    receiver_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    delivery_type: Mapped[str] = mapped_column(String(16), default="LINK")  # "DIRECT" or "LINK"
    gift_type: Mapped[str] = mapped_column(String(16))  # "BALANCE" or "SERVICE"
    amount: Mapped[int] = mapped_column(BigInteger, default=0)  # Toman (if BALANCE)
    service_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    service_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    message: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_claimed: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    claim_resolution: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    claimed_order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SupportChatMessage(Base):
    """Persistent support chat message transcript stored in PostgreSQL."""

    __tablename__ = "support_chat_messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, index=True)
    external_msg_id: Mapped[str] = mapped_column(String(64), default="")
    sender: Mapped[str] = mapped_column(String(16))  # "user" | "admin" | "system"
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class RedPacket(Base):
    """Group gift / Red Packet splitting wallet balance across multiple recipients."""

    __tablename__ = "red_packets"
    __table_args__ = (
        CheckConstraint("total_amount > 0", name="ck_red_packets_total_positive"),
        CheckConstraint("remaining_amount >= 0", name="ck_red_packets_remaining_non_negative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    sender_telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    sender_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    split_mode: Mapped[str] = mapped_column(String(16), default="RANDOM")  # "EQUAL" | "RANDOM"
    total_amount: Mapped[int] = mapped_column(BigInteger)
    remaining_amount: Mapped[int] = mapped_column(BigInteger)
    max_claims: Mapped[int] = mapped_column(Integer)
    claimed_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    message: Mapped[str | None] = mapped_column(String(256), nullable=True)
    is_refunded: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RedPacketClaim(Base):
    """Per-user claim record ensuring strict single claim per participant per RedPacket."""

    __tablename__ = "red_packet_claims"

    id: Mapped[int] = mapped_column(primary_key=True)
    packet_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("red_packets.id", ondelete="CASCADE"), index=True
    )
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    claimer_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    claimed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("packet_id", "telegram_id", name="uq_red_packet_claim_user"),
    )


class WalletTransfer(Base):
    """Direct Peer-to-Peer wallet balance transfer ledger."""

    __tablename__ = "wallet_transfers"

    id: Mapped[int] = mapped_column(primary_key=True)
    sender_telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    receiver_telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[int] = mapped_column(BigInteger)
    note: Mapped[str | None] = mapped_column(String(160), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class WeeklyQuestProgress(Base):
    """Weekly interactive quest tracker rewarding Lucky Wheel spin tickets only."""

    __tablename__ = "weekly_quest_progress"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    week_key: Mapped[str] = mapped_column(String(16), index=True)
    quest_id: Mapped[str] = mapped_column(String(32))
    progress: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    target: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    is_claimed: Mapped[bool] = mapped_column(Boolean, default=False)
    claimed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    __table_args__ = (
        UniqueConstraint("telegram_id", "week_key", "quest_id", name="uq_weekly_quest_user_week"),
    )


class ScheduledGiveaway(Base):
    """Scheduled timed giveaway drop with automatic random winner draw."""

    __tablename__ = "scheduled_giveaways"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    title: Mapped[str] = mapped_column(String(128))
    prize_type: Mapped[str] = mapped_column(String(24), default="spin_ticket")  # "spin_ticket" | "wallet_credit"
    prize_value: Mapped[int] = mapped_column(BigInteger, default=1)
    max_winners: Mapped[int] = mapped_column(Integer, default=1)
    entries_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)  # active | drawing | completed | cancelled
    winners_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by_id: Mapped[int] = mapped_column(BigInteger, default=0)
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    drawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ScheduledGiveawayEntry(Base):
    """Unique participant registration for a scheduled giveaway."""

    __tablename__ = "scheduled_giveaway_entries"

    id: Mapped[int] = mapped_column(primary_key=True)
    giveaway_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("scheduled_giveaways.id", ondelete="CASCADE"), index=True
    )
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    display_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        UniqueConstraint("giveaway_id", "telegram_id", name="uq_giveaway_entry_user"),
    )


class SharedPaymentLink(Base):
    """Pay-for-Me / Split-Pay checkout link settled atomically by a friend's wallet."""

    __tablename__ = "shared_payment_links"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    creator_telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    service_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    service_name: Mapped[str] = mapped_column(String(128))
    target_account_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    custom_username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[str] = mapped_column(String(16), default="pending", index=True)
    payer_telegram_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True, index=True)
    order_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class TrafficTransfer(Base):
    """Audit record of self-service GB quota moved between one user's panel accounts."""

    __tablename__ = "traffic_transfers"

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    from_account_id: Mapped[str] = mapped_column(String(64))
    from_username: Mapped[str] = mapped_column(String(64))
    to_account_id: Mapped[str] = mapped_column(String(64))
    to_username: Mapped[str] = mapped_column(String(64))
    transfer_gb: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class WalletLedger(Base):
    """Append-only double-entry-style audit ledger for every wallet balance mutation."""

    __tablename__ = "wallet_ledger"
    __table_args__ = (
        CheckConstraint("balance_after >= 0", name="ck_wallet_ledger_balance_non_negative"),
        Index("ix_wallet_ledger_tg_created", "telegram_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.telegram_id", ondelete="CASCADE"), index=True
    )
    amount: Mapped[int] = mapped_column(BigInteger)  # signed Toman delta (+ credit, - debit)
    balance_after: Mapped[int] = mapped_column(BigInteger)
    reason: Mapped[str] = mapped_column(String(48), index=True)
    reference: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    note: Mapped[str | None] = mapped_column(String(256), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )





