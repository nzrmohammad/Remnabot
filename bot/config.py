"""Application configuration loaded from .env via pydantic-settings."""
import hashlib
from functools import lru_cache
from typing import Any, Literal

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Telegram ---
    BOT_TOKEN: str
    BOT_UPDATE_MODE: Literal["polling", "webhook"] = "polling"
    TELEGRAM_WEBHOOK_PATH: str = "/webhook/telegram"
    TELEGRAM_WEBHOOK_URL: str = ""     # Optional override; defaults to WEB_APP_URL + TELEGRAM_WEBHOOK_PATH
    TELEGRAM_WEBHOOK_SECRET: str = ""  # Optional X-Telegram-Bot-Api-Secret-Token
    TELEGRAM_WEBHOOK_DROP_PENDING: bool = False
    ADMIN_IDS: list[int] = []          # e.g. [111,222] or "111, 222"
    ADMIN_CHAT_ID: int                 # supergroup/channel that receives alerts

    # --- Admin Forum Topics (Optional, for Supergroups with topics enabled) ---
    ADMIN_TOPIC_TOPUPS: int | None = None   # Topic ID for receipts and top-ups
    ADMIN_TOPIC_ORDERS: int | None = None   # Topic ID for purchase logs
    ADMIN_TOPIC_SUPPORT: int | None = None  # Topic ID for support messages
    ADMIN_TOPIC_ALERTS: int | None = None   # Topic ID for system/reconcile alerts
    ADMIN_TOPIC_REPORTS: int | None = None  # Topic ID for executive daily/nightly/weekly reports
    ADMIN_TOPIC_NODES: int | None = None    # Topic ID for server connect/disconnect and health alerts
    ADMIN_TOPIC_CRYPTO: int | None = None   # Topic ID for crypto rates and payments
    ADMIN_TOPIC_ERRORS: int | None = None   # Topic ID for system error logs and exceptions
    ADMIN_TOPIC_BACKUPS: int | None = None  # Topic ID for database backup archives
    ADMIN_TOPIC_SMS_MANUAL: int | None = None  # Topic ID for manual bank SMS pasting
    ADMIN_TOPIC_SMS_LOGS: int | None = None  # Topic ID for incoming bank SMS webhook and processing decisions

    # --- Crypto (TON, TRX, POL, BNB, DOGE, SOL, XRP & XLM on-chain top-up) ---
    TON_WALLET_ADDRESS: str = ""
    TON_RATE_TOMAN: int = 0
    CRYPTO_ENABLED: bool = False
    TRX_WALLET_ADDRESS: str = ""
    TRX_RATE_TOMAN: int = 0
    TRX_ENABLED: bool = False
    POL_WALLET_ADDRESS: str = ""
    POL_RATE_TOMAN: int = 0
    POL_ENABLED: bool = False
    BNB_WALLET_ADDRESS: str = ""
    BNB_RATE_TOMAN: int = 0
    BNB_ENABLED: bool = False
    DOGE_WALLET_ADDRESS: str = ""
    DOGE_RATE_TOMAN: int = 0
    DOGE_ENABLED: bool = False
    SOL_WALLET_ADDRESS: str = ""
    SOL_RATE_TOMAN: int = 0
    SOL_ENABLED: bool = False
    XRP_WALLET_ADDRESS: str = ""
    XRP_RATE_TOMAN: int = 0
    XRP_ENABLED: bool = False
    XLM_WALLET_ADDRESS: str = ""
    XLM_RATE_TOMAN: int = 0
    XLM_ENABLED: bool = False
    USDT_RATE_TOMAN: int = 0
    EUR_RATE_TOMAN: int = 0
    IRAN_PROXY: str = ""
    TONCENTER_API_KEY: str = ""
    POLYGON_RPC_URLS: str = ""
    BSC_RPC_URLS: str = ""
    SOLANA_RPC_URLS: str = ""

    # --- Database ---
    DATABASE_URL: str                  # postgresql+asyncpg://user:pass@host:5432/dbname

    # --- Remnawave panel ---
    REMNAWAVE_BASE_URL: str            # e.g. https://panel.example.com
    REMNAWAVE_TOKEN: str               # API token created in the panel
    REMNAWAVE_WEBHOOK_ENABLED: bool = False
    REMNAWAVE_WEBHOOK_PATH: str = "/api/webhooks/remnawave"
    REMNAWAVE_WEBHOOK_SECRET: str = "" # Matches Remnawave WEBHOOK_SECRET_HEADER (HMAC-SHA256)

    # --- Misc ---
    TIMEZONE: str = "Asia/Tehran"      # used for "today's usage" and report dates
    ALERT_CHECK_INTERVAL_MINUTES: int = 180   # how often the alert job runs
    LOG_LEVEL: str = "INFO"            # DEBUG, INFO, WARNING, ERROR, CRITICAL
    LOG_FILE: str = ""                 # Optional path to rotating log file, e.g. logs/bot.log

    # --- Wallet (card-to-card top-up) ---
    CARD_NUMBER: str = ""              # e.g. 6037-9917-1234-5678 (empty → top-up disabled)
    CARD_HOLDER: str = ""              # card owner's name shown to the user
    CARD_AUTO_ENABLED: bool = False    # automated card-to-card via SMS forwarder
    SMS_WEBHOOK_SECRET: str = ""       # secret token to authenticate incoming SMS webhooks
    SMS_FORWARDER_APP: str = "auto"    # preferred forwarder app: auto, forapp, or sms_forwarder
    TOPUP_MIN_AMOUNT: int = 10000      # Toman
    TOPUP_MAX_AMOUNT: int = 50_000_000 # Toman

    # --- Expiry lifecycle ---
    EXPIRY_GRACE_DAYS: int = 3         # days after expire before auto-disable
    EXPIRY_CHECK_INTERVAL_MINUTES: int = 60
    EXPIRY_REMIND_DAYS: str = "3,1,0"  # comma-separated days-left to remind

    # --- FSM storage (production) ---
    # e.g. REDIS_URL=redis://localhost:6379/0 — empty keeps MemoryStorage.
    REDIS_URL: str = ""

    # --- Web & Telegram Mini App (TMA) ---
    WEB_ENABLED: bool = True
    WEB_HOST: str = "127.0.0.1"
    WEB_PORT: int = 8080
    WEB_APP_URL: str = ""              # e.g. https://tma.yourdomain.com
    DNS_LEAK_DOMAIN: str = ""          # Optional wildcard domain for DNS leak probe, e.g. leak.yourdomain.com
    DNS_LEAK_LOCAL_URL: str = "http://127.0.0.1:8053"
    ABUSEIPDB_API_KEY: str = ""        # Optional AbuseIPDB v2 key for IP blacklist/reputation scoring (cached 6h)

    # --- Backup & Security ---
    BACKUP_PASSWORD: str = ""
    TRUSTED_PROXY_IPS: str = ""        # Optional comma-separated proxy IPs/CIDRs (defaults to loopback/private + Cloudflare)
    SENTRY_DSN: str = ""               # Optional Sentry DSN for production error tracking

    @field_validator("ADMIN_IDS", mode="before")
    @classmethod
    def parse_admin_ids(cls, v: Any) -> list[int]:
        if isinstance(v, list):
            return [int(x) for x in v]
        if isinstance(v, int):
            return [v]
        if isinstance(v, str):
            v = v.strip()
            if not v:
                return []
            if v.startswith("[") and v.endswith("]"):
                import json
                try:
                    return [int(x) for x in json.loads(v)]
                except Exception:
                    v = v[1:-1]
            parts = [p.strip() for p in v.replace(" ", ",").split(",") if p.strip()]
            try:
                return [int(p) for p in parts]
            except ValueError as err:
                raise ValueError(f"bad ADMIN_IDS: {v}") from err
        return []

    @field_validator(
        "ADMIN_TOPIC_TOPUPS",
        "ADMIN_TOPIC_ORDERS",
        "ADMIN_TOPIC_SUPPORT",
        "ADMIN_TOPIC_ALERTS",
        "ADMIN_TOPIC_REPORTS",
        "ADMIN_TOPIC_NODES",
        "ADMIN_TOPIC_CRYPTO",
        "ADMIN_TOPIC_ERRORS",
        "ADMIN_TOPIC_BACKUPS",
        "ADMIN_TOPIC_SMS_MANUAL",
        "ADMIN_TOPIC_SMS_LOGS",
        mode="before",
    )
    @classmethod
    def empty_str_to_none(cls, v: Any) -> int | None:
        if v is None or v == "":
            return None
        return int(v)

    @field_validator("REMNAWAVE_BASE_URL")
    @classmethod
    def strip_trailing_slash(cls, v: str) -> str:
        return v.rstrip("/")

    @field_validator("BOT_UPDATE_MODE", mode="before")
    @classmethod
    def normalize_update_mode(cls, v: Any) -> str:
        raw = str(v or "polling").strip().lower()
        return raw or "polling"

    @field_validator("TELEGRAM_WEBHOOK_PATH", "REMNAWAVE_WEBHOOK_PATH", mode="before")
    @classmethod
    def normalize_webhook_path(cls, v: Any) -> str:
        raw = str(v or "").strip()
        if not raw:
            return "/"
        if not raw.startswith("/"):
            raw = "/" + raw
        return raw.rstrip("/") or "/"

    @field_validator("TIMEZONE")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        try:
            from zoneinfo import ZoneInfo

            ZoneInfo(v)
        except Exception as err:
            raise ValueError(f"Invalid TIMEZONE: {v!r} (e.g. Asia/Tehran)") from err
        return v

    @property
    def resolved_telegram_webhook_url(self) -> str:
        explicit = (self.TELEGRAM_WEBHOOK_URL or "").strip()
        if explicit:
            return explicit
        base = (self.WEB_APP_URL or "").strip().rstrip("/")
        if not base:
            return ""
        return f"{base}{self.TELEGRAM_WEBHOOK_PATH}"

    @property
    def resolved_telegram_webhook_secret(self) -> str:
        explicit = (self.TELEGRAM_WEBHOOK_SECRET or "").strip()
        if explicit:
            return explicit
        return hashlib.sha256(f"remnabot:tg_webhook:{self.BOT_TOKEN}".encode()).hexdigest()[:48]

    @model_validator(mode="after")
    def validate_cross_field_settings(self) -> "Settings":
        if self.CARD_AUTO_ENABLED and not (self.CARD_NUMBER and self.CARD_NUMBER.strip()):
            import logging
            logging.getLogger(__name__).warning(
                "CARD_AUTO_ENABLED is True but CARD_NUMBER is empty. Auto card-to-card top-up disabled."
            )
            self.CARD_AUTO_ENABLED = False
        if self.BOT_UPDATE_MODE == "webhook":
            if not self.WEB_ENABLED:
                raise ValueError("BOT_UPDATE_MODE='webhook' requires WEB_ENABLED=true")
            webhook_url = self.resolved_telegram_webhook_url
            if not webhook_url.lower().startswith("https://"):
                raise ValueError(
                    "BOT_UPDATE_MODE='webhook' requires TELEGRAM_WEBHOOK_URL or WEB_APP_URL starting with https://"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
