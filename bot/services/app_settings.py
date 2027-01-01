"""Store settings: runtime DB overrides with .env as the fallback."""
import json
import re
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from bot.config import get_settings
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.services.formatting import opt_int as _opt_int


@dataclass
class StoreSettings:
    card_number: str
    card_holder: str
    topup_min_amount: int
    default_squad_uuid: str
    expiry_grace_days: int
    expiry_remind_days: str
    topic_topups: int | None
    topic_orders: int | None
    topic_support: int | None
    topic_alerts: int | None
    support_contact: str
    topic_reports: int | None = None
    topic_nodes: int | None = None
    trial_enabled: bool = True
    trial_traffic_gb: int = 1
    trial_duration_days: int = 1
    referral_enabled: bool = True
    referral_reward_gb: int = 5
    referral_commission_percent: int = 0
    referral_renew_commission_enabled: bool = False
    referral_partner_tiers_enabled: bool = False
    referral_partner_only_paying: bool = True
    referral_partner_tiers_json: str = ""
    support_direct_enabled: bool = True
    topic_crypto: int | None = None
    ton_wallet_address: str = ""
    ton_rate_toman: int = 0
    crypto_enabled: bool = False
    trx_wallet_address: str = ""
    trx_rate_toman: int = 0
    trx_enabled: bool = False
    pol_wallet_address: str = ""
    pol_rate_toman: int = 0
    pol_enabled: bool = False
    bnb_wallet_address: str = ""
    bnb_rate_toman: int = 0
    bnb_enabled: bool = False
    doge_wallet_address: str = ""
    doge_rate_toman: int = 0
    doge_enabled: bool = False
    sol_wallet_address: str = ""
    sol_rate_toman: int = 0
    sol_enabled: bool = False
    xrp_wallet_address: str = ""
    xrp_rate_toman: int = 0
    xrp_enabled: bool = False
    xlm_wallet_address: str = ""
    xlm_rate_toman: int = 0
    xlm_enabled: bool = False
    usdt_rate_toman: int = field(default_factory=lambda: getattr(get_settings(), "USDT_RATE_TOMAN", 0))
    eur_rate_toman: int = 0
    card_enabled: bool = True
    card_auto_enabled: bool = False
    card_manual_receipt_enabled: bool = True
    sms_webhook_secret: str = ""
    sms_forwarder_app: str = "auto"  # auto, forapp, or sms_forwarder
    topic_errors: int | None = None
    access_mode: str = "open"  # open, invite_only, closed
    stars_enabled: bool = False
    stars_rate_toman: int = 1650
    tutorial_channel_url: str = ""
    routing_tutorial_url: str = ""
    client_apps_json: str = ""
    card_require_phone_verification: bool = True
    card_phone_iran_only: bool = True
    birthday_reward_enabled: bool = True
    birthday_reward_traffic_gb: int = 2
    birthday_reward_discount_percent: int = 20
    birthday_custom_message: str = ""
    card_blubank_color: str = "blue"
    card_graphical_view_enabled: bool = True
    card_template: str = "blubank"
    join_gate_enabled: bool = False
    join_gate_channel: str = ""
    topic_backups: int | None = None
    topic_sms_manual: int | None = None
    topic_sms_logs: int | None = None
    auto_clean_reports: bool = True
    topup_max_amount: int = 50000000
    custom_plan_enabled: bool = True
    custom_plan_price_per_gb: int = 4500
    custom_plan_price_per_day: int = 1000
    custom_plan_base_price: int = 100000
    custom_plan_min_gb: int = 5
    custom_plan_max_gb: int = 300
    custom_plan_min_days: int = 10
    custom_plan_max_days: int = 180
    custom_plan_extra_device_percent: int = 15
    loyalty_enabled: bool = True
    loyalty_tiers_json: str = ""
    custom_plan_volume_tiers_json: str = ""
    custom_plan_allowed_squads: str = ""
    store_logo_url: str = ""
    invoice_company_name: str = ""
    visual_tutorials_json: str = ""
    history_page_size: int = 15
    timezone: str = "Asia/Tehran"
    crypto_auto_rate_sync_enabled: bool = False
    crypto_auto_rate_max_delta_pct: int = 15
    public_status_channel: str = ""
    secondary_backup_channel: str = ""
    backup_telegram_keep_count: int = 5
    flash_sale_enabled: bool = False
    flash_sale_discount_pct: int = 0
    flash_sale_title: str = ""
    flash_sale_ends_at: str = ""
    flash_sale_min_gb: int = 0
    wallet_bonus_enabled: bool = False
    wallet_bonus_percent: int = 0
    wallet_bonus_min_amount: int = 0
    wallet_bonus_ends_at: str = ""
    squad_maintenance_json: str = ""
    metrics_token: str = ""
    admin_roles_json: str = ""
    user_hourly_country_tracking: bool = True
    telegram_proxies_json: str = ""
    promo_dns_enabled: bool = False
    promo_dns_title: str = ""
    promo_dns_desc: str = ""
    promo_dns_url: str = ""



async def get_store_settings(session: AsyncSession) -> StoreSettings:
    repo = AppSettingRepository(session)
    values = await repo.all()
    env = get_settings()

    def _int(val: Any, default: int) -> int:
        try:
            return int(val)
        except (TypeError, ValueError):
            return default

    def _bool(val: Any, default: bool) -> bool:
        if val is None or str(val).strip() == "":
            return default
        return str(val).strip().lower() in ("1", "true", "yes", "on")

    return StoreSettings(
        card_number=values.get("card_number", env.CARD_NUMBER),
        card_holder=values.get("card_holder", env.CARD_HOLDER),
        topup_min_amount=_int(values.get("topup_min_amount"), env.TOPUP_MIN_AMOUNT),
        default_squad_uuid=values.get("default_squad_uuid", ""),
        expiry_grace_days=_int(values.get("expiry_grace_days"), env.EXPIRY_GRACE_DAYS),
        expiry_remind_days=values.get("expiry_remind_days", env.EXPIRY_REMIND_DAYS),
        topic_topups=_opt_int(values.get("topic_topups"), env.ADMIN_TOPIC_TOPUPS),
        topic_orders=_opt_int(values.get("topic_orders"), env.ADMIN_TOPIC_ORDERS),
        topic_support=_opt_int(values.get("topic_support"), env.ADMIN_TOPIC_SUPPORT),
        topic_alerts=_opt_int(values.get("topic_alerts"), env.ADMIN_TOPIC_ALERTS),
        topic_reports=_opt_int(values.get("topic_reports"), getattr(env, "ADMIN_TOPIC_REPORTS", None)),
        topic_nodes=_opt_int(values.get("topic_nodes"), getattr(env, "ADMIN_TOPIC_NODES", None)),
        support_contact=values.get("support_contact", ""),
        trial_enabled=_bool(values.get("trial_enabled"), True),
        trial_traffic_gb=_int(values.get("trial_traffic_gb"), 1),
        trial_duration_days=_int(values.get("trial_duration_days"), 1),
        referral_enabled=_bool(values.get("referral_enabled"), True),
        referral_reward_gb=_int(values.get("referral_reward_gb"), 5),
        referral_commission_percent=max(0, min(50, _int(values.get("referral_commission_percent"), 0))),
        referral_renew_commission_enabled=_bool(values.get("referral_renew_commission_enabled"), False),
        referral_partner_tiers_enabled=_bool(values.get("referral_partner_tiers_enabled"), False),
        referral_partner_only_paying=_bool(values.get("referral_partner_only_paying"), True),
        referral_partner_tiers_json=str(values.get("referral_partner_tiers_json") or "").strip(),
        support_direct_enabled=_bool(values.get("support_direct_enabled"), True),
        topic_crypto=_opt_int(values.get("topic_crypto"), env.ADMIN_TOPIC_CRYPTO),
        ton_wallet_address=values.get("ton_wallet_address", env.TON_WALLET_ADDRESS),
        ton_rate_toman=_int(values.get("ton_rate_toman"), env.TON_RATE_TOMAN),
        crypto_enabled=_bool(values.get("crypto_enabled"), env.CRYPTO_ENABLED),
        trx_wallet_address=values.get("trx_wallet_address", getattr(env, "TRX_WALLET_ADDRESS", "")),
        trx_rate_toman=_int(values.get("trx_rate_toman"), getattr(env, "TRX_RATE_TOMAN", 0)),
        trx_enabled=_bool(values.get("trx_enabled"), getattr(env, "TRX_ENABLED", False)),
        pol_wallet_address=values.get("pol_wallet_address", getattr(env, "POL_WALLET_ADDRESS", "")),
        pol_rate_toman=_int(values.get("pol_rate_toman"), getattr(env, "POL_RATE_TOMAN", 0)),
        pol_enabled=_bool(values.get("pol_enabled"), getattr(env, "POL_ENABLED", False)),
        bnb_wallet_address=values.get("bnb_wallet_address", getattr(env, "BNB_WALLET_ADDRESS", "")),
        bnb_rate_toman=_int(values.get("bnb_rate_toman"), getattr(env, "BNB_RATE_TOMAN", 0)),
        bnb_enabled=_bool(values.get("bnb_enabled"), getattr(env, "BNB_ENABLED", False)),
        doge_wallet_address=values.get("doge_wallet_address", getattr(env, "DOGE_WALLET_ADDRESS", "")),
        doge_rate_toman=_int(values.get("doge_rate_toman"), getattr(env, "DOGE_RATE_TOMAN", 0)),
        doge_enabled=_bool(values.get("doge_enabled"), getattr(env, "DOGE_ENABLED", False)),
        sol_wallet_address=values.get("sol_wallet_address", getattr(env, "SOL_WALLET_ADDRESS", "")),
        sol_rate_toman=_int(values.get("sol_rate_toman"), getattr(env, "SOL_RATE_TOMAN", 0)),
        sol_enabled=_bool(values.get("sol_enabled"), getattr(env, "SOL_ENABLED", False)),
        xrp_wallet_address=values.get("xrp_wallet_address", getattr(env, "XRP_WALLET_ADDRESS", "")),
        xrp_rate_toman=_int(values.get("xrp_rate_toman"), getattr(env, "XRP_RATE_TOMAN", 0)),
        xrp_enabled=_bool(values.get("xrp_enabled"), getattr(env, "XRP_ENABLED", False)),
        xlm_wallet_address=values.get("xlm_wallet_address", getattr(env, "XLM_WALLET_ADDRESS", "")),
        xlm_rate_toman=_int(values.get("xlm_rate_toman"), getattr(env, "XLM_RATE_TOMAN", 0)),
        xlm_enabled=_bool(values.get("xlm_enabled"), getattr(env, "XLM_ENABLED", False)),
        usdt_rate_toman=_int(values.get("usdt_rate_toman"), env.USDT_RATE_TOMAN),
        eur_rate_toman=_int(values.get("eur_rate_toman"), getattr(env, "EUR_RATE_TOMAN", 0) or 0),
        card_enabled=_bool(values.get("card_enabled"), True),
        card_auto_enabled=_bool(values.get("card_auto_enabled"), getattr(env, "CARD_AUTO_ENABLED", False)),
        card_manual_receipt_enabled=_bool(values.get("card_manual_receipt_enabled"), True),
        sms_webhook_secret=str(values.get("sms_webhook_secret") or getattr(env, "SMS_WEBHOOK_SECRET", "")).strip(),
        sms_forwarder_app=str(values.get("sms_forwarder_app") or getattr(env, "SMS_FORWARDER_APP", "auto")).strip().lower(),
        topic_errors=_opt_int(values.get("topic_errors"), env.ADMIN_TOPIC_ERRORS),
        access_mode=str(values.get("access_mode") or "open").strip().lower(),
        stars_enabled=_bool(values.get("stars_enabled"), False),
        stars_rate_toman=_int(values.get("stars_rate_toman"), 1650),
        tutorial_channel_url=str(values.get("tutorial_channel_url") or "").strip(),
        routing_tutorial_url=str(values.get("routing_tutorial_url") or "").strip(),
        client_apps_json=str(values.get("client_apps_json") or "").strip(),
        card_require_phone_verification=_bool(values.get("card_require_phone_verification"), True),
        card_phone_iran_only=_bool(values.get("card_phone_iran_only"), True),
        birthday_reward_enabled=_bool(values.get("birthday_reward_enabled"), True),
        birthday_reward_traffic_gb=_int(values.get("birthday_reward_traffic_gb"), 2),
        birthday_reward_discount_percent=_int(values.get("birthday_reward_discount_percent"), 20),
        birthday_custom_message=str(values.get("birthday_custom_message") or "").strip(),
        card_blubank_color=str(values.get("card_blubank_color") or "blue").strip().lower(),
        card_graphical_view_enabled=_bool(values.get("card_graphical_view_enabled"), True),
        card_template=str(values.get("card_template") or "blubank").strip().lower(),
        join_gate_enabled=_bool(values.get("join_gate_enabled"), False),
        join_gate_channel=str(values.get("join_gate_channel") or "").strip(),
        topic_backups=_opt_int(values.get("topic_backups"), getattr(env, "ADMIN_TOPIC_BACKUPS", None)),
        topic_sms_manual=_opt_int(values.get("topic_sms_manual"), getattr(env, "ADMIN_TOPIC_SMS_MANUAL", None)),
        topic_sms_logs=_opt_int(values.get("topic_sms_logs"), getattr(env, "ADMIN_TOPIC_SMS_LOGS", None)),
        auto_clean_reports=_bool(values.get("auto_clean_reports"), True),
        topup_max_amount=_int(values.get("topup_max_amount"), getattr(env, "TOPUP_MAX_AMOUNT", 50000000)),
        custom_plan_enabled=_bool(values.get("custom_plan_enabled"), True),
        custom_plan_price_per_gb=_int(values.get("custom_plan_price_per_gb"), StoreSettings.custom_plan_price_per_gb),
        custom_plan_price_per_day=_int(values.get("custom_plan_price_per_day"), StoreSettings.custom_plan_price_per_day),
        custom_plan_base_price=_int(values.get("custom_plan_base_price"), StoreSettings.custom_plan_base_price),
        custom_plan_min_gb=_int(values.get("custom_plan_min_gb"), 5),
        custom_plan_max_gb=_int(values.get("custom_plan_max_gb"), 300),
        custom_plan_min_days=_int(values.get("custom_plan_min_days"), 10),
        custom_plan_max_days=_int(values.get("custom_plan_max_days"), 180),
        custom_plan_extra_device_percent=_int(values.get("custom_plan_extra_device_percent"), 15),
        loyalty_enabled=_bool(values.get("loyalty_enabled"), True),
        loyalty_tiers_json=str(values.get("loyalty_tiers_json") or "").strip(),
        custom_plan_volume_tiers_json=str(values.get("custom_plan_volume_tiers_json") or "").strip(),
        custom_plan_allowed_squads=str(values.get("custom_plan_allowed_squads") or "").strip(),
        store_logo_url=str(values.get("store_logo_url") or "").strip(),
        invoice_company_name=str(values.get("invoice_company_name") or "").strip(),
        visual_tutorials_json=str(values.get("visual_tutorials_json") or "").strip(),
        history_page_size=min(max(_int(values.get("history_page_size"), 15), 5), 100),
        timezone=str(values.get("timezone") or getattr(env, "TIMEZONE", "Asia/Tehran") or "Asia/Tehran").strip(),
        crypto_auto_rate_sync_enabled=_bool(values.get("crypto_auto_rate_sync_enabled"), False),
        crypto_auto_rate_max_delta_pct=min(max(_int(values.get("crypto_auto_rate_max_delta_pct"), 15), 3), 50),
        public_status_channel=str(values.get("public_status_channel") or "").strip(),
        secondary_backup_channel=str(values.get("secondary_backup_channel") or "").strip(),
        backup_telegram_keep_count=min(max(_int(values.get("backup_telegram_keep_count"), 5), 1), 20),
        flash_sale_enabled=_bool(values.get("flash_sale_enabled"), False),
        flash_sale_discount_pct=min(max(_int(values.get("flash_sale_discount_pct"), 0), 0), 80),
        flash_sale_title=str(values.get("flash_sale_title") or "").strip()[:64],
        flash_sale_ends_at=str(values.get("flash_sale_ends_at") or "").strip()[:48],
        flash_sale_min_gb=min(max(_int(values.get("flash_sale_min_gb"), 0), 0), 5000),
        wallet_bonus_enabled=_bool(values.get("wallet_bonus_enabled"), False),
        wallet_bonus_percent=min(max(_int(values.get("wallet_bonus_percent"), 0), 0), 50),
        wallet_bonus_min_amount=min(max(_int(values.get("wallet_bonus_min_amount"), 0), 0), 100_000_000),
        wallet_bonus_ends_at=str(values.get("wallet_bonus_ends_at") or "").strip()[:48],
        squad_maintenance_json=str(values.get("squad_maintenance_json") or "").strip(),
        metrics_token=str(values.get("metrics_token") or "").strip(),
        admin_roles_json=str(values.get("admin_roles_json") or "").strip(),
        user_hourly_country_tracking=_bool(values.get("user_hourly_country_tracking"), True),
        telegram_proxies_json=str(values.get("telegram_proxies_json") or "").strip(),
        promo_dns_enabled=_bool(values.get("promo_dns_enabled"), False),
        promo_dns_title=str(values.get("promo_dns_title") or "").strip()[:80],
        promo_dns_desc=str(values.get("promo_dns_desc") or "").strip()[:180],
        promo_dns_url=str(values.get("promo_dns_url") or "").strip()[:300],
    )


async def is_maintenance(session: AsyncSession) -> bool:
    """True when the admin turned on maintenance mode or access_mode is closed."""
    repo = AppSettingRepository(session)
    value = await repo.get("maintenance")
    if value == "1":
        return True
    acc = await repo.get("access_mode")
    return acc == "closed"


async def set_maintenance(session: AsyncSession, enabled: bool) -> None:
    await AppSettingRepository(session).set("maintenance", "1" if enabled else "0")


def parse_allowed_squad_uuids(raw: str | list[Any] | None) -> list[str]:
    """Parse admin-configured squad UUID allowlist (JSON array or comma/whitespace list)."""
    if not raw:
        return []
    tokens: list[Any]
    if isinstance(raw, (list, tuple, set)):
        tokens = list(raw)
    else:
        text = str(raw).strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
                tokens = parsed if isinstance(parsed, list) else [text]
            except Exception:
                tokens = re.split(r"[\s,;]+", text)
        else:
            tokens = re.split(r"[\s,;]+", text)

    seen: set[str] = set()
    ordered: list[str] = []
    for item in tokens:
        val = str(item or "").strip()
        if val and val not in seen:
            seen.add(val)
            ordered.append(val)
    return ordered


def extract_account_squad_uuids(account: dict[str, Any] | None) -> set[str]:
    """Extract all internal squad UUIDs (lowercased) from a Remnawave user payload."""
    if not isinstance(account, dict):
        return set()
    raw_sqs = (
        account.get("activeInternalSquads")
        or account.get("internalSquads")
        or account.get("activeInternalSquadsUuids")
        or account.get("internalSquadsUuids")
        or account.get("squads")
        or []
    )
    out: set[str] = set()
    for sq in raw_sqs:
        if isinstance(sq, dict):
            u = sq.get("uuid") or sq.get("id")
            if u:
                out.add(str(u).strip().lower())
        elif sq:
            out.add(str(sq).strip().lower())
    return out


def extract_account_squad_uuid(account: dict[str, Any] | None) -> str | None:
    """Extract primary squad UUID from a Remnawave user payload."""
    if not isinstance(account, dict):
        return None
    raw_sqs = (
        account.get("activeInternalSquads")
        or account.get("internalSquads")
        or account.get("activeInternalSquadsUuids")
        or account.get("internalSquadsUuids")
        or account.get("squads")
        or []
    )
    for sq in raw_sqs:
        if isinstance(sq, dict):
            u = sq.get("uuid") or sq.get("id")
            if u:
                return str(u).strip()
        elif sq:
            return str(sq).strip()
    return None


def is_account_authorized_for_custom_plan(
    account: dict[str, Any] | None,
    store_settings: Any,
) -> bool:
    """Check whether account belongs to admin custom_plan_allowed_squads (or allowlist is empty)."""
    allowed = {u.lower() for u in parse_allowed_squad_uuids(getattr(store_settings, "custom_plan_allowed_squads", ""))}
    if not allowed:
        return True
    return bool(extract_account_squad_uuids(account) & allowed)


def resolve_custom_plan_squad(
    requested_squad: str | None,
    store_settings: Any,
    *,
    active_account_squad: str | None = None,
    panel_squad_uuids: set[str] | None = None,
) -> tuple[str | None, str | None]:
    """Resolve and validate a custom plan squad UUID against admin allowlist (fail-closed)."""
    allowed = parse_allowed_squad_uuids(getattr(store_settings, "custom_plan_allowed_squads", ""))
    allowed_set = set(allowed)
    default_sq = (getattr(store_settings, "default_squad_uuid", "") or "").strip() or None
    req_sq = str(requested_squad).strip() if requested_squad is not None and str(requested_squad).strip() else None
    act_sq = str(active_account_squad).strip() if active_account_squad else None

    if req_sq:
        if allowed_set:
            if req_sq not in allowed_set:
                return None, "squad_not_allowed"
        else:
            permitted_implicit = {s for s in (default_sq, act_sq) if s}
            if req_sq not in permitted_implicit:
                return None, "squad_not_allowed"
        if panel_squad_uuids is not None and req_sq not in panel_squad_uuids:
            return None, "squad_not_found"
        return req_sq, None

    if act_sq and (not allowed_set or act_sq in allowed_set):
        return act_sq, None
    if allowed:
        return allowed[0], None
    return default_sq, None


def normalize_telegram_proxy_url(raw_url: str | None) -> dict[str, Any] | None:
    """Validate and normalize an MTProto proxy link (`tg://proxy?...` or `https://t.me/proxy?...`)."""
    from urllib.parse import parse_qsl, urlencode, urlparse

    text = str(raw_url or "").strip()
    if not text or len(text) > 1024:
        return None
    try:
        parsed = urlparse(text)
    except Exception:
        return None

    scheme = parsed.scheme.lower()
    host = (parsed.netloc or "").lower()
    path = (parsed.path or "").strip("/").lower()
    if scheme == "tg":
        if host != "proxy":
            return None
    elif scheme in ("http", "https"):
        if host not in ("t.me", "telegram.me", "www.t.me", "www.telegram.me") or path != "proxy":
            return None
    else:
        return None

    params = dict(parse_qsl(parsed.query, keep_blank_values=False))
    server = str(params.get("server") or "").strip()
    port_raw = str(params.get("port") or "").strip()
    secret = str(params.get("secret") or "").strip()
    if not server or len(server) > 255 or any(ch.isspace() for ch in server):
        return None
    if not port_raw.isdigit():
        return None
    port = int(port_raw)
    if port < 1 or port > 65535:
        return None
    if not secret or len(secret) > 512 or any(ch.isspace() for ch in secret):
        return None

    canonical_qs = urlencode({"server": server, "port": str(port), "secret": secret})
    return {
        "url": f"https://t.me/proxy?{canonical_qs}",
        "tg_url": f"tg://proxy?{canonical_qs}",
        "server": server,
        "port": port,
    }


def parse_telegram_proxies(
    raw: str | list[Any] | None,
    *,
    active_only: bool = True,
) -> list[dict[str, Any]]:
    """Parse and sanitize configured MTProto proxy entries from StoreSettings JSON."""
    if not raw:
        return []
    items: Any = raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            items = json.loads(text)
        except Exception:
            return []
    if not isinstance(items, list):
        return []

    out: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    for entry in items[:30]:
        if isinstance(entry, str):
            entry = {"url": entry, "title": "", "enabled": True}
        if not isinstance(entry, dict):
            continue
        norm = normalize_telegram_proxy_url(entry.get("url") or entry.get("tg_url"))
        if not norm:
            continue
        enabled = bool(entry.get("enabled", True))
        if active_only and not enabled:
            continue
        if norm["url"] in seen_urls:
            continue
        seen_urls.add(norm["url"])
        title = str(entry.get("title") or "").strip()[:64] or f"{norm['server']}:{norm['port']}"
        out.append({
            "title": title,
            "url": norm["url"],
            "tg_url": norm["tg_url"],
            "server": norm["server"],
            "port": norm["port"],
            "enabled": enabled,
        })
    return out


def sanitize_telegram_proxies_json(raw: str | list[Any] | None) -> str:
    """Return canonical compact JSON for valid MTProto proxies."""
    proxies = parse_telegram_proxies(raw, active_only=False)
    compact = [
        {"title": p["title"], "url": p["url"], "enabled": p["enabled"]}
        for p in proxies
    ]
    return json.dumps(compact, ensure_ascii=False)
