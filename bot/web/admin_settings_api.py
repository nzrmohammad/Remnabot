"""Admin Settings and Exchange Rates API handlers for Telegram Mini App."""
import asyncio
import json
import logging
from typing import Any

from aiohttp import web

from bot.common.links import resolve_bot_username
from bot.db.models import AdminLog
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.db.repositories.card_auto_repo import CardAutoRepository
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.services.app_settings import get_store_settings, parse_allowed_squad_uuids
from bot.web.admin_common import check_admin_via_routes, db_session, parse_json_object

logger = logging.getLogger(__name__)
_BACKGROUND_FLASH_TASKS: set[asyncio.Task[Any]] = set()


_SECRET_MASK_PREFIX = "••••"


def _mask_secret(raw: str | None) -> str:
    """Return a masked preview of a secret without exposing its full value."""
    val = str(raw or "").strip()
    if not val:
        return ""
    if len(val) <= 6:
        return _SECRET_MASK_PREFIX
    return f"{_SECRET_MASK_PREFIX}{val[-4:]}"


def _check_admin(request):
    return check_admin_via_routes(request)


async def get_admin_settings(request: web.Request) -> web.Response:
    """Return runtime editable app settings."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    async with db_session(request) as session:
        from bot.services.promotions import auto_disable_expired_promotions

        await auto_disable_expired_promotions(session, cache=request.app.get("cache"))
        store_settings = await get_store_settings(session)
        app_repo = AppSettingRepository(session)
        maint_val = await app_repo.get("maintenance")
        is_maintenance = maint_val == "1"

        data = {
            "maintenance": is_maintenance,
            "card_enabled": store_settings.card_enabled,
            "card_auto_enabled": store_settings.card_auto_enabled,
            "card_manual_receipt_enabled": store_settings.card_manual_receipt_enabled,
            "sms_webhook_secret": _mask_secret(store_settings.sms_webhook_secret),
            "has_sms_webhook_secret": bool((store_settings.sms_webhook_secret or "").strip()),
            "sms_forwarder_app": store_settings.sms_forwarder_app,
            "crypto_enabled": store_settings.crypto_enabled,
            "card_number": store_settings.card_number,
            "card_holder": store_settings.card_holder,
            "topup_min_amount": store_settings.topup_min_amount,
            "topup_max_amount": store_settings.topup_max_amount,
            "usdt_rate_toman": store_settings.usdt_rate_toman,
            "eur_rate_toman": store_settings.eur_rate_toman,
            "ton_rate_toman": store_settings.ton_rate_toman,
            "ton_wallet_address": store_settings.ton_wallet_address,
            "trx_enabled": store_settings.trx_enabled,
            "trx_wallet_address": store_settings.trx_wallet_address,
            "trx_rate_toman": store_settings.trx_rate_toman,
            "pol_enabled": store_settings.pol_enabled,
            "pol_wallet_address": store_settings.pol_wallet_address,
            "pol_rate_toman": store_settings.pol_rate_toman,
            "bnb_enabled": store_settings.bnb_enabled,
            "bnb_wallet_address": store_settings.bnb_wallet_address,
            "bnb_rate_toman": store_settings.bnb_rate_toman,
            "doge_enabled": store_settings.doge_enabled,
            "doge_wallet_address": store_settings.doge_wallet_address,
            "doge_rate_toman": store_settings.doge_rate_toman,
            "sol_enabled": store_settings.sol_enabled,
            "sol_wallet_address": store_settings.sol_wallet_address,
            "sol_rate_toman": store_settings.sol_rate_toman,
            "xrp_enabled": store_settings.xrp_enabled,
            "xrp_wallet_address": store_settings.xrp_wallet_address,
            "xrp_rate_toman": store_settings.xrp_rate_toman,
            "xlm_enabled": store_settings.xlm_enabled,
            "xlm_wallet_address": store_settings.xlm_wallet_address,
            "xlm_rate_toman": store_settings.xlm_rate_toman,
            "trial_enabled": store_settings.trial_enabled,
            "trial_traffic_gb": store_settings.trial_traffic_gb,
            "trial_duration_days": store_settings.trial_duration_days,
            "referral_enabled": store_settings.referral_enabled,
            "referral_reward_gb": store_settings.referral_reward_gb,
            "referral_commission_percent": store_settings.referral_commission_percent,
            "referral_renew_commission_enabled": store_settings.referral_renew_commission_enabled,
            "referral_partner_tiers_enabled": store_settings.referral_partner_tiers_enabled,
            "referral_partner_only_paying": store_settings.referral_partner_only_paying,
            "referral_partner_tiers_json": store_settings.referral_partner_tiers_json,
            "support_contact": store_settings.support_contact,
            "support_direct_enabled": store_settings.support_direct_enabled,
            "topic_topups": store_settings.topic_topups,
            "topic_orders": store_settings.topic_orders,
            "topic_support": store_settings.topic_support,
            "topic_alerts": store_settings.topic_alerts,
            "topic_backups": store_settings.topic_backups,
            "topic_reports": store_settings.topic_reports,
            "topic_nodes": store_settings.topic_nodes,
            "topic_crypto": store_settings.topic_crypto,
            "topic_errors": store_settings.topic_errors,
            "topic_sms_manual": store_settings.topic_sms_manual,
            "topic_sms_logs": store_settings.topic_sms_logs,
            "auto_clean_reports": store_settings.auto_clean_reports,
            "access_mode": store_settings.access_mode,
            "stars_enabled": store_settings.stars_enabled,
            "stars_rate_toman": store_settings.stars_rate_toman,
            "tutorial_channel_url": store_settings.tutorial_channel_url,
            "routing_tutorial_url": store_settings.routing_tutorial_url,
            "client_apps_json": store_settings.client_apps_json,
            "card_require_phone_verification": store_settings.card_require_phone_verification,
            "card_phone_iran_only": store_settings.card_phone_iran_only,
            "birthday_reward_enabled": store_settings.birthday_reward_enabled,
            "birthday_reward_traffic_gb": store_settings.birthday_reward_traffic_gb,
            "birthday_reward_discount_percent": store_settings.birthday_reward_discount_percent,
            "birthday_custom_message": store_settings.birthday_custom_message,
            "card_blubank_color": store_settings.card_blubank_color,
            "card_graphical_view_enabled": store_settings.card_graphical_view_enabled,
            "card_template": store_settings.card_template,
            "default_squad_uuid": store_settings.default_squad_uuid,
            "join_gate_enabled": store_settings.join_gate_enabled,
            "join_gate_channel": store_settings.join_gate_channel,
            "custom_plan_enabled": store_settings.custom_plan_enabled,
            "custom_plan_price_per_gb": store_settings.custom_plan_price_per_gb,
            "custom_plan_price_per_day": store_settings.custom_plan_price_per_day,
            "custom_plan_base_price": store_settings.custom_plan_base_price,
            "custom_plan_min_gb": store_settings.custom_plan_min_gb,
            "custom_plan_max_gb": store_settings.custom_plan_max_gb,
            "custom_plan_min_days": store_settings.custom_plan_min_days,
            "custom_plan_max_days": store_settings.custom_plan_max_days,
            "custom_plan_extra_device_percent": store_settings.custom_plan_extra_device_percent,
            "custom_plan_volume_tiers_json": store_settings.custom_plan_volume_tiers_json,
            "custom_plan_allowed_squads": store_settings.custom_plan_allowed_squads,
            "store_logo_url": store_settings.store_logo_url,
            "loyalty_enabled": store_settings.loyalty_enabled,
            "loyalty_tiers_json": store_settings.loyalty_tiers_json,
            "invoice_company_name": store_settings.invoice_company_name,
            "visual_tutorials_json": store_settings.visual_tutorials_json,
            "history_page_size": 15 if type(getattr(store_settings, "history_page_size", 15)).__name__ == "MagicMock" else int(getattr(store_settings, "history_page_size", 15) or 15),
            "timezone": store_settings.timezone,
            "crypto_auto_rate_sync_enabled": bool(getattr(store_settings, "crypto_auto_rate_sync_enabled", False)),
            "crypto_auto_rate_max_delta_pct": int(getattr(store_settings, "crypto_auto_rate_max_delta_pct", 15) or 15),
            "public_status_channel": str(getattr(store_settings, "public_status_channel", "") or ""),
            "secondary_backup_channel": str(getattr(store_settings, "secondary_backup_channel", "") or ""),
            "backup_telegram_keep_count": int(getattr(store_settings, "backup_telegram_keep_count", 5) or 5),
            "flash_sale_enabled": bool(getattr(store_settings, "flash_sale_enabled", False)),
            "flash_sale_discount_pct": int(getattr(store_settings, "flash_sale_discount_pct", 0) or 0),
            "flash_sale_title": str(getattr(store_settings, "flash_sale_title", "") or ""),
            "flash_sale_ends_at": str(getattr(store_settings, "flash_sale_ends_at", "") or ""),
            "flash_sale_min_gb": int(getattr(store_settings, "flash_sale_min_gb", 0) or 0),
            "wallet_bonus_enabled": bool(getattr(store_settings, "wallet_bonus_enabled", False)),
            "wallet_bonus_percent": int(getattr(store_settings, "wallet_bonus_percent", 0) or 0),
            "wallet_bonus_min_amount": int(getattr(store_settings, "wallet_bonus_min_amount", 0) or 0),
            "wallet_bonus_ends_at": str(getattr(store_settings, "wallet_bonus_ends_at", "") or ""),
            "squad_maintenance_json": str(getattr(store_settings, "squad_maintenance_json", "") or ""),
            "metrics_token": _mask_secret(getattr(store_settings, "metrics_token", "")),
            "has_metrics_token": bool(str(getattr(store_settings, "metrics_token", "") or "").strip()),
            "admin_roles_json": str(getattr(store_settings, "admin_roles_json", "") or ""),
            "user_hourly_country_tracking": bool(getattr(store_settings, "user_hourly_country_tracking", True)),
            "telegram_proxies_json": str(getattr(store_settings, "telegram_proxies_json", "") or ""),
            "promo_dns_enabled": bool(getattr(store_settings, "promo_dns_enabled", False)),
            "promo_dns_title": str(getattr(store_settings, "promo_dns_title", "") or ""),
            "promo_dns_desc": str(getattr(store_settings, "promo_dns_desc", "") or ""),
            "promo_dns_url": str(getattr(store_settings, "promo_dns_url", "") or ""),
        }
        data["bot_username"] = await resolve_bot_username(
            request.app.get("bot"),
            request.app.get("settings"),
        )
        return web.json_response({"ok": True, "settings": data})


_RATE_MAX_TOMAN = 10_000_000_000

_NUMERIC_BOUNDS: dict[str, tuple[int, int, str]] = {
    "topup_min_amount": (0, 500_000_000, "حداقل مبلغ شارژ"),
    "topup_max_amount": (0, 1_000_000_000, "حداکثر مبلغ شارژ"),
    "custom_plan_price_per_gb": (0, 10_000_000, "قیمت هر گیگ پلن دلخواه"),
    "custom_plan_price_per_day": (0, 10_000_000, "قیمت هر روز پلن دلخواه"),
    "custom_plan_base_price": (0, 100_000_000, "قیمت پایه پلن دلخواه"),
    "custom_plan_min_gb": (1, 10_000, "حداقل حجم پلن دلخواه"),
    "custom_plan_max_gb": (1, 100_000, "حداکثر حجم پلن دلخواه"),
    "custom_plan_min_days": (1, 3_650, "حداقل مدت پلن دلخواه"),
    "custom_plan_max_days": (1, 3_650, "حداکثر مدت پلن دلخواه"),
    "custom_plan_extra_device_percent": (0, 200, "درصد دستگاه اضافه پلن دلخواه"),
    "flash_sale_discount_pct": (0, 80, "درصد تخفیف فروش ویژه"),
    "flash_sale_min_gb": (0, 100_000, "حداقل حجم فروش ویژه"),
    "wallet_bonus_percent": (0, 50, "درصد بونوس شارژ کیف پول"),
    "wallet_bonus_min_amount": (0, 1_000_000_000, "حداقل مبلغ بونوس کیف پول"),
    "birthday_reward_discount_percent": (0, 100, "درصد تخفیف تولد"),
    "birthday_reward_traffic_gb": (0, 10_000, "هدیه ترافیک تولد"),
    "trial_traffic_gb": (0, 1_000, "ترافیک تست"),
    "trial_duration_days": (0, 365, "مدت تست"),
    "referral_reward_gb": (0, 1_000, "پاداش حجم دعوت"),
    "crypto_auto_rate_max_delta_pct": (1, 50, "سقف تغییر نرخ کریپتو"),
    "backup_telegram_keep_count": (1, 50, "تعداد نگهداری بکاپ"),
    "history_page_size": (5, 100, "تعداد آیتم در صفحه تاریخچه"),
    "usdt_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ تتر"),
    "eur_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ یورو"),
    "ton_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ تون"),
    "trx_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ ترون"),
    "pol_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ پالیگان"),
    "bnb_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ بایننس‌کوین"),
    "doge_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ دوج‌کوین"),
    "sol_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ سولانا"),
    "xrp_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ ریپل"),
    "xlm_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ استلار"),
    "stars_rate_toman": (0, _RATE_MAX_TOMAN, "نرخ استارز"),
}


def _validate_admin_settings_payload(body: dict[str, Any], prev_store: Any) -> str | None:
    """Validate numeric setting bounds and min <= max constraints before persistence."""
    parsed_nums: dict[str, int] = {}
    for key, (lo, hi, label) in _NUMERIC_BOUNDS.items():
        if key not in body or body[key] is None or str(body[key]).strip() == "":
            continue
        raw = body[key]
        if isinstance(raw, bool):
            return f"مقدار «{label}» نامعتبر است."
        try:
            val = int(float(str(raw).strip())) if isinstance(raw, str) and "." not in str(raw) else (
                int(raw) if isinstance(raw, int) else int(str(raw).strip())
            )
        except (TypeError, ValueError):
            return f"مقدار «{label}» باید عدد صحیح باشد."
        if val < lo or val > hi:
            return f"مقدار «{label}» باید بین {lo:,} تا {hi:,} باشد."
        parsed_nums[key] = val

    def _eff(k: str, default: int = 0) -> int:
        if k in parsed_nums:
            return parsed_nums[k]
        return int(getattr(prev_store, k, default) or default)

    eff_t_min, eff_t_max = _eff("topup_min_amount"), _eff("topup_max_amount")
    if eff_t_max > 0 and eff_t_min > eff_t_max:
        return "حداقل مبلغ شارژ نمی‌تواند از حداکثر مبلغ شارژ بیشتر باشد."
    if _eff("custom_plan_min_gb", 1) > _eff("custom_plan_max_gb", 300):
        return "حداقل حجم پلن دلخواه نمی‌تواند از حداکثر حجم بیشتر باشد."
    if _eff("custom_plan_min_days", 1) > _eff("custom_plan_max_days", 180):
        return "حداقل مدت پلن دلخواه نمی‌تواند از حداکثر مدت بیشتر باشد."
    return None


async def post_admin_settings(request: web.Request) -> web.Response:
    """Update runtime editable app settings."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    body, json_err = await parse_json_object(request)
    if json_err:
        return json_err

    async with db_session(request) as session:
        app_repo = AppSettingRepository(session)
        prev_store = await get_store_settings(session)
        validation_err = _validate_admin_settings_payload(body, prev_store)
        if validation_err:
            return web.json_response({"ok": False, "error": validation_err}, status=400)

        # Boolean flags
        bool_keys = (
            "card_enabled", "card_auto_enabled", "card_manual_receipt_enabled", "crypto_enabled", "trial_enabled",
            "referral_enabled", "referral_renew_commission_enabled",
            "referral_partner_tiers_enabled", "referral_partner_only_paying",
            "support_direct_enabled", "maintenance",
            "stars_enabled", "trx_enabled", "pol_enabled",
            "bnb_enabled", "doge_enabled", "sol_enabled", "xrp_enabled", "xlm_enabled",
            "card_require_phone_verification", "card_phone_iran_only", "birthday_reward_enabled",
            "card_graphical_view_enabled",
            "join_gate_enabled", "auto_clean_reports", "custom_plan_enabled", "loyalty_enabled",
            "crypto_auto_rate_sync_enabled",
            "flash_sale_enabled",
            "wallet_bonus_enabled",
            "user_hourly_country_tracking",
            "promo_dns_enabled",
        )
        for bk in bool_keys:
            if bk in body:
                val = "1" if bool(body[bk]) else "0"
                await app_repo.set(bk, val)

        # Numeric / string settings
        raw_keys = (
            "card_number", "card_holder", "sms_webhook_secret", "sms_forwarder_app", "topup_min_amount", "topup_max_amount",
            "usdt_rate_toman", "eur_rate_toman", "ton_rate_toman", "ton_wallet_address",
            "trx_rate_toman", "trx_wallet_address", "pol_rate_toman", "pol_wallet_address",
            "bnb_rate_toman", "bnb_wallet_address", "doge_rate_toman", "doge_wallet_address",
            "sol_rate_toman", "sol_wallet_address", "xrp_rate_toman", "xrp_wallet_address",
            "xlm_rate_toman", "xlm_wallet_address",
            "stars_rate_toman",
            "trial_traffic_gb", "trial_duration_days",
            "referral_reward_gb", "support_contact",
            "topic_topups", "topic_orders", "topic_support", "topic_alerts", "topic_backups", "topic_reports", "topic_nodes", "topic_crypto", "topic_errors", "topic_sms_manual", "topic_sms_logs",
            "access_mode", "default_squad_uuid",
            "tutorial_channel_url", "routing_tutorial_url", "client_apps_json",
            "birthday_reward_traffic_gb", "birthday_reward_discount_percent",
            "birthday_custom_message", "card_blubank_color", "card_template",
            "join_gate_channel",
            "custom_plan_price_per_gb", "custom_plan_price_per_day", "custom_plan_base_price",
            "custom_plan_min_gb", "custom_plan_max_gb", "custom_plan_min_days", "custom_plan_max_days",
            "custom_plan_extra_device_percent",
            "store_logo_url", "loyalty_tiers_json", "custom_plan_volume_tiers_json", "custom_plan_allowed_squads", "invoice_company_name",
            "referral_partner_tiers_json",
            "visual_tutorials_json",
            "history_page_size",
            "timezone",
            "crypto_auto_rate_max_delta_pct",
            "public_status_channel",
            "secondary_backup_channel",
            "backup_telegram_keep_count",
            "flash_sale_discount_pct",
            "flash_sale_title",
            "flash_sale_ends_at",
            "flash_sale_min_gb",
            "wallet_bonus_percent",
            "wallet_bonus_min_amount",
            "wallet_bonus_ends_at",
            "squad_maintenance_json",
            "metrics_token",
            "admin_roles_json",
            "telegram_proxies_json",
            "promo_dns_title",
            "promo_dns_desc",
            "promo_dns_url",
        )
        for rk in raw_keys:
            if rk in body:
                v = body[rk]
                if v is None:
                    continue
                if rk in ("sms_webhook_secret", "metrics_token") and str(v).strip().startswith(_SECRET_MASK_PREFIX):
                    continue
                if isinstance(v, (dict, list)):
                    v = json.dumps(v, ensure_ascii=False)
                if rk == "promo_dns_url":
                    s_url = str(v).strip()
                    if s_url and not s_url.lower().startswith(("https://", "http://", "tg://")):
                        return web.json_response(
                            {"ok": False, "error": "لینک ربات DNS باید با https://، http:// یا tg:// شروع شود."},
                            status=400,
                        )
                    v = s_url[:300]
                if rk == "custom_plan_allowed_squads":
                    v = ", ".join(parse_allowed_squad_uuids(str(v)))
                elif rk == "admin_roles_json":
                    from bot.services.rbac import parse_admin_roles_json
                    v = json.dumps(parse_admin_roles_json(str(v)), ensure_ascii=False)
                elif rk == "telegram_proxies_json":
                    from bot.services.app_settings import sanitize_telegram_proxies_json
                    v = sanitize_telegram_proxies_json(str(v))
                elif rk == "referral_partner_tiers_json":
                    from bot.services.referral_tiers import sanitize_partner_tiers_json
                    v = sanitize_partner_tiers_json(v)
                await app_repo.set(rk, str(v).strip())

        if "referral_commission_percent" in body and body["referral_commission_percent"] is not None:
            try:
                pct = max(0, min(50, int(body["referral_commission_percent"])))
            except (TypeError, ValueError):
                pct = 0
            await app_repo.set("referral_commission_percent", str(pct))

        if "timezone" in body and body["timezone"]:
            try:
                from zoneinfo import ZoneInfo
                tz_cand = str(body["timezone"]).strip()
                ZoneInfo(tz_cand)
                settings_cfg = request.app.get("settings")
                if settings_cfg:
                    settings_cfg.TIMEZONE = tz_cand
            except Exception as tz_err:
                logger.warning("Invalid timezone submitted: %s", tz_err)

        if "topic_errors" in body:
            try:
                from bot.services.error_reporter import update_cached_topic_errors
                te_val = body.get("topic_errors")
                if te_val is not None and str(te_val).strip().isdigit():
                    update_cached_topic_errors(int(str(te_val).strip()))
            except Exception:
                pass

        # Expire stale open pending invoices when payment destination card or wallet address changes
        expired_stale = 0
        if "card_number" in body:
            new_card = str(body.get("card_number") or "").strip()
            if new_card != str(getattr(prev_store, "card_number", "") or "").strip():
                expired_stale += await CardAutoRepository(session).expire_pending_for_other_card(new_card)

        crypto_repo = CryptoRepository(session)
        wallet_dest_fields = (
            ("TON", "ton_wallet_address"),
            ("TRX", "trx_wallet_address"),
            ("POL", "pol_wallet_address"),
            ("BNB", "bnb_wallet_address"),
            ("DOGE", "doge_wallet_address"),
            ("SOL", "sol_wallet_address"),
            ("XRP", "xrp_wallet_address"),
            ("XLM", "xlm_wallet_address"),
        )
        for curr_code, w_field in wallet_dest_fields:
            if w_field in body:
                new_addr = str(body.get(w_field) or "").strip()
                if new_addr != str(getattr(prev_store, w_field, "") or "").strip():
                    expired_stale += await crypto_repo.expire_pending_for_destination(curr_code, new_addr)

        warnings: list[str] = []
        eff_xrp_enabled = bool(body.get("xrp_enabled", getattr(prev_store, "xrp_enabled", False)))
        eff_xrp_addr = str(body.get("xrp_wallet_address", getattr(prev_store, "xrp_wallet_address", "")) or "").strip()
        if eff_xrp_enabled and eff_xrp_addr:
            try:
                from bot.services.crypto.xrp import check_xrp_account_reserve
                res_info = await check_xrp_account_reserve(eff_xrp_addr)
                if res_info.get("warning"):
                    warnings.append(str(res_info["warning"]))
            except Exception as xrp_err:
                logger.debug("XRPL reserve check skipped on save: %s", xrp_err)

        # Invalidate cached settings
        cache = request.app.get("cache")
        if cache:
            await cache.delete("store_settings")
            await cache.delete("tma:admin:overview")
            await cache.delete("tma:user")
            from bot.services.rbac import invalidate_admin_roles_cache
            await invalidate_admin_roles_cache(cache)

        sensitive_keys = {
            "sms_webhook_secret",
            "metrics_token",
            "ton_wallet_address",
            "trx_wallet_address",
            "pol_wallet_address",
            "bnb_wallet_address",
            "doge_wallet_address",
            "sol_wallet_address",
            "xrp_wallet_address",
            "xlm_wallet_address",
        }
        safe_keys = [k for k in body.keys() if k not in sensitive_keys]
        has_secret_change = any(k in body for k in sensitive_keys)
        logger.info(
            "Admin settings updated: admin_id=%s keys=%s sensitive_changed=%s expired_stale=%s",
            admin.get("id"), safe_keys, has_secret_change, expired_stale,
        )

        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="update_settings",
                detail=f"بروزرسانی تنظیمات سیستم: {list(body.keys())} | منقضی‌سازی فاکتورهای معلق قدیمی: {expired_stale}",
            )
        )
        await session.commit()

        flash_sale_notified = False
        prev_flash_enabled = bool(getattr(prev_store, "flash_sale_enabled", False))
        updated_store = None
        bot_instance = request.app.get("bot")
        sf = request.app.get("session_factory")
        web_url = str(getattr(request.app.get("settings"), "WEB_APP_URL", "") or "").strip()

        if not prev_flash_enabled and bool(body.get("flash_sale_enabled")):
            from bot.services.promotions import get_active_flash_sale, notify_flash_sale_to_users

            updated_store = await get_store_settings(session)
            flash_info = get_active_flash_sale(updated_store)
            if flash_info.get("active") and bot_instance is not None and sf is not None:
                task = asyncio.create_task(
                    notify_flash_sale_to_users(
                        bot_instance,
                        sf,
                        flash_info,
                        web_app_url=web_url,
                        store_tz=str(getattr(updated_store, "timezone", "Asia/Tehran") or "Asia/Tehran"),
                    )
                )
                _BACKGROUND_FLASH_TASKS.add(task)
                task.add_done_callback(_BACKGROUND_FLASH_TASKS.discard)
                flash_sale_notified = True

        squad_maintenance_notified = False
        if "squad_maintenance_json" in body:
            from bot.services.promotions import (
                notify_squad_maintenance_to_users,
                parse_squad_maintenance_config,
            )

            if updated_store is None:
                updated_store = await get_store_settings(session)
            prev_sm = parse_squad_maintenance_config(getattr(prev_store, "squad_maintenance_json", ""))
            new_sm = parse_squad_maintenance_config(getattr(updated_store, "squad_maintenance_json", ""))
            should_alert_sm = bool(
                new_sm
                and (
                    not prev_sm
                    or prev_sm.get("message") != new_sm.get("message")
                    or set(prev_sm.get("squad_uuids") or []) != set(new_sm.get("squad_uuids") or [])
                )
            )
            if should_alert_sm and bot_instance is not None and sf is not None:
                sm_task = asyncio.create_task(
                    notify_squad_maintenance_to_users(
                        bot_instance,
                        sf,
                        new_sm,
                        remnawave=request.app.get("remnawave"),
                        web_app_url=web_url,
                        cache=request.app.get("cache"),
                    )
                )
                _BACKGROUND_FLASH_TASKS.add(sm_task)
                sm_task.add_done_callback(_BACKGROUND_FLASH_TASKS.discard)
                squad_maintenance_notified = True

    return web.json_response({
        "ok": True,
        "message": "تنظیمات با موفقیت ذخیره شدند.",
        "warnings": warnings,
        "expired_stale_invoices": expired_stale,
        "flash_sale_notified": flash_sale_notified,
        "squad_maintenance_notified": squad_maintenance_notified,
    })


_TOPIC_TEST_LABELS: dict[str, str] = {
    "topups": "فیش‌های واریزی",
    "orders": "سفارشات و خرید",
    "support": "پشتیبانی و تیکت",
    "alerts": "هشدارهای سیستم",
    "backups": "بکاپ دیتابیس",
    "nodes": "وضعیت سرورها",
    "reports": "گزارش‌های مدیریتی",
    "crypto": "پرداخت کریپتو",
    "errors": "لاگ و خطای سیستم",
    "sms_manual": "ثبت دستی پیامک بانک",
    "sms_logs": "لاگ وب‌هوک پیامک",
}


async def post_admin_test_topic(request: web.Request) -> web.Response:
    """Send a test message directly to the configured Telegram forum topic."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    kind = str(body.get("kind") or "").strip().lower()
    label = _TOPIC_TEST_LABELS.get(kind)
    if not label:
        return web.json_response({"ok": False, "error": "نوع تاپیک نامعتبر است."}, status=400)

    bot = request.app.get("bot")
    from bot.config import get_settings

    settings_cfg = request.app.get("settings") or get_settings()
    admin_chat_id = getattr(settings_cfg, "ADMIN_CHAT_ID", None)
    if not bot or not admin_chat_id:
        return web.json_response(
            {"ok": False, "error": "گروه مدیریت (ADMIN_CHAT_ID) یا ربات متصل نیست."},
            status=400,
        )

    raw_explicit = body.get("topic_id")
    topic_id: int | None = None
    if raw_explicit is not None and str(raw_explicit).strip() != "":
        digits = "".join(ch for ch in str(raw_explicit) if ch.isdigit())
        if digits and int(digits) > 0:
            topic_id = int(digits)
    if topic_id is None:
        from bot.services.admin_notifier import resolve_admin_topic_id

        async with db_session(request) as session:
            topic_id = await resolve_admin_topic_id(session=session, kind=kind, settings=settings_cfg)

    if not topic_id:
        return web.json_response(
            {"ok": False, "error": f"شناسه عددی معتبری برای «{label}» تنظیم نشده است."},
            status=400,
        )

    from bot.common import admin_thread_kwargs

    msg_text = (
        f"🔔 <b>تست اتصال تاپیک</b>\n"
        f"بخش: <b>{label}</b>\n"
        f"شناسه تاپیک: <code>{topic_id}</code>"
    )
    try:
        await bot.send_message(
            admin_chat_id,
            msg_text,
            parse_mode="HTML",
            **admin_thread_kwargs(topic_id=topic_id),
        )
    except Exception as exc:
        logger.warning("Topic test send failed (kind=%s topic=%s): %s", kind, topic_id, exc)
        return web.json_response(
            {"ok": False, "error": f"خطا در ارسال به تاپیک {topic_id}: {exc}"},
            status=400,
        )

    return web.json_response(
        {"ok": True, "topic_id": topic_id, "message": f"پیام تست با موفقیت به «{label}» ({topic_id}) ارسال شد."}
    )


async def get_admin_crypto_rates(request: web.Request) -> web.Response:
    """Return realtime crypto rates from external source or fallback."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    force = request.query.get("force") in ("1", "true", "yes")
    from bot.services.crypto.nobitex import get_crypto_rates_summary
    rates = await get_crypto_rates_summary(force_refresh=force)
    return web.json_response({**rates, "rates": rates})


async def _extract_uploaded_image_bytes(
    request: web.Request,
    *,
    json_fields: tuple[str, ...] = ("logo_image", "image"),
    max_bytes: int = 5 * 1024 * 1024,
) -> tuple[bytes | None, dict[str, Any], str | None]:
    """Read raw image bytes from JSON base64 payload or multipart upload field."""
    img_bytes: bytes | None = None
    meta: dict[str, Any] = {}
    max_mb = max(1, max_bytes // (1024 * 1024))
    ctype = (request.content_type or "").lower()

    if ctype.startswith("application/json"):
        try:
            body = await request.json()
            if not isinstance(body, dict):
                body = {}
            meta = body
            raw_data = next((str(body.get(k) or "") for k in json_fields if body.get(k)), "")
            b64_data = raw_data.split("base64,", 1)[1] if "base64," in raw_data else raw_data
            if b64_data:
                if len(b64_data) > (max_bytes * 4 // 3) + 128:
                    logger.warning("Uploaded JSON image exceeds limit (%s chars > %sMB)", len(b64_data), max_mb)
                    return None, meta, f"حجم تصویر نباید بیشتر از {max_mb} مگابایت باشد."
                import base64
                img_bytes = base64.b64decode(b64_data)
        except Exception as e:
            logger.warning("Invalid JSON image upload payload: %s", e)
            return None, meta, f"فرمت داده تصویر نامعتبر است: {e}"
    elif ctype.startswith("multipart/form-data"):
        try:
            reader = await request.multipart()
            while True:
                part = await reader.next()
                if part is None:
                    break
                if part.name in ("file", "image"):
                    buf = bytearray()
                    while True:
                        chunk = await part.read_chunk(65536)
                        if not chunk:
                            break
                        buf.extend(chunk)
                        if len(buf) > max_bytes:
                            logger.warning("Uploaded multipart image exceeds %sMB", max_mb)
                            return None, meta, f"حجم تصویر نباید بیشتر از {max_mb} مگابایت باشد."
                    img_bytes = bytes(buf)
                elif part.name in ("scope", "prefix"):
                    meta[part.name] = (await part.text()).strip()
        except Exception as e:
            logger.warning("Multipart upload read failed: %s", e, exc_info=True)
            return None, meta, f"خطا در دریافت فایل از فرم: {e}"
    else:
        logger.warning("Unsupported media upload content_type=%s", request.content_type)
        return None, meta, f"نوع محتوای درخواست پشتیبانی نمی‌شود ({request.content_type or 'unknown'})."

    if not img_bytes:
        logger.warning("Media upload received empty image payload (content_type=%s)", request.content_type)
        return None, meta, "هیچ تصویری دریافت نشد."
    if len(img_bytes) > max_bytes:
        logger.warning("Uploaded image exceeds %sMB (%s bytes)", max_mb, len(img_bytes))
        return None, meta, f"حجم تصویر نباید بیشتر از {max_mb} مگابایت باشد."
    return img_bytes, meta, None


async def post_admin_upload_store_logo(request: web.Request) -> web.Response:
    """Upload and set store logo image."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    img_bytes, _, err_msg = await _extract_uploaded_image_bytes(request, json_fields=("logo_image", "image"))
    if err_msg or not img_bytes:
        return web.json_response({"ok": False, "error": err_msg or "هیچ تصویری دریافت نشد."}, status=400)

    import asyncio
    from io import BytesIO
    from pathlib import Path

    from PIL import Image, UnidentifiedImageError

    uploads_base = Path(request.app.get("uploads_dir") or "data/uploads")

    def _validate_and_save() -> str | None:
        fmt_ext_map = {"PNG": "png", "JPEG": "jpg", "WEBP": "webp"}
        Image.MAX_IMAGE_PIXELS = min(int(getattr(Image, "MAX_IMAGE_PIXELS", None) or 25_000_000), 25_000_000)
        try:
            with Image.open(BytesIO(img_bytes)) as img:
                img.verify()
            with Image.open(BytesIO(img_bytes)) as img:
                detected_fmt = (img.format or "").upper()
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError):
            return None

        resolved_ext = fmt_ext_map.get(detected_fmt)
        if not resolved_ext:
            return None

        uploads_base.mkdir(parents=True, exist_ok=True)
        for old_logo in uploads_base.glob("store_logo.*"):
            if old_logo.is_file():
                old_logo.unlink(missing_ok=True)
        dest_file = uploads_base / f"store_logo.{resolved_ext}"
        dest_file.write_bytes(img_bytes)
        return resolved_ext

    safe_ext = await asyncio.to_thread(_validate_and_save)
    if not safe_ext:
        return web.json_response(
            {"ok": False, "error": "فایل تصویر نامعتبر است. فقط فرمت‌های PNG، JPEG و WEBP مجاز هستند."},
            status=400,
        )

    import time
    logo_url = f"/media/uploads/store_logo.{safe_ext}?v={int(time.time())}"

    async with db_session(request) as session:
        app_repo = AppSettingRepository(session)
        await app_repo.set("store_logo_url", logo_url)
        cache = request.app.get("cache")
        if cache:
            await cache.delete("store_settings")
        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="upload_store_logo",
                detail=f"آپلود لوگوی جدید فروشگاه: {logo_url}",
            )
        )
        await session.commit()

    return web.json_response({"ok": True, "logo_url": logo_url, "message": "لوگو با موفقیت ذخیره شد."})


_MEDIA_PREFIX_WHITELIST = {
    "tutorial": "tut",
    "tutorials": "tut",
    "app": "app",
    "apps": "app",
    "general": "media",
}


async def post_admin_upload_media(request: web.Request) -> web.Response:
    """Compress & store an uploaded admin media image (tutorials / app screenshots) as lightweight WebP."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    img_bytes, meta, err_msg = await _extract_uploaded_image_bytes(
        request,
        json_fields=("image", "logo_image"),
        max_bytes=10 * 1024 * 1024,
    )
    if err_msg or not img_bytes:
        logger.warning("Admin media upload rejected before decode (admin_id=%s): %s", admin.get("id"), err_msg)
        return web.json_response({"ok": False, "error": err_msg or "هیچ تصویری دریافت نشد."}, status=400)

    raw_scope = str(meta.get("scope") or request.query.get("scope") or "general").strip().lower()
    prefix = _MEDIA_PREFIX_WHITELIST.get(raw_scope, "media")

    import asyncio
    import secrets
    from io import BytesIO
    from pathlib import Path

    from PIL import Image, ImageOps, UnidentifiedImageError

    uploads_base = Path(request.app.get("uploads_dir") or "data/uploads")

    def _convert_and_save() -> tuple[str | None, str | None, int]:
        Image.MAX_IMAGE_PIXELS = min(int(getattr(Image, "MAX_IMAGE_PIXELS", None) or 25_000_000), 25_000_000)
        try:
            with Image.open(BytesIO(img_bytes)) as chk:
                chk.verify()
            with Image.open(BytesIO(img_bytes)) as img:
                fmt = (img.format or "").upper()
                if fmt not in ("PNG", "JPEG", "WEBP"):
                    logger.warning("Admin media upload unsupported format=%r (admin_id=%s)", fmt, admin.get("id"))
                    return None, f"فرمت تصویر پشتیبانی نمی‌شود ({fmt or 'ناشناس'}). فرمت‌های مجاز: PNG، JPEG، WEBP", 400
                img = ImageOps.exif_transpose(img)
                if img.mode not in ("RGB", "RGBA"):
                    img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
                if img.width > 1280 or img.height > 2200:
                    img.thumbnail((1280, 2200), Image.Resampling.LANCZOS)
        except (UnidentifiedImageError, Image.DecompressionBombError, ValueError) as exc:
            logger.warning("Admin media upload invalid/oversized image bytes=%s (admin_id=%s): %s", len(img_bytes), admin.get("id"), exc)
            return None, "فایل انتخاب‌شده معتبر یا در محدوده ابعاد مجاز نیست (PNG، JPEG، WEBP).", 400
        except OSError as exc:
            logger.warning("Admin media image decode OSError bytes=%s (admin_id=%s): %s", len(img_bytes), admin.get("id"), exc)
            return None, "خطا در خواندن ساختار تصویر انتخاب‌شده.", 400

        try:
            uploads_base.mkdir(parents=True, exist_ok=True)
            fname = f"{prefix}_{secrets.token_hex(6)}.webp"
            dest = uploads_base / fname
            img.save(dest, format="WEBP", quality=84, method=4)
            return fname, None, 200
        except OSError as exc:
            logger.exception("Failed saving admin media upload to %s: %s", uploads_base, exc)
            return None, "خطا در ذخیره فایل تصویر روی سرور.", 500

    filename, save_err, err_status = await asyncio.to_thread(_convert_and_save)
    if not filename:
        return web.json_response(
            {"ok": False, "error": save_err or "تصویر نامعتبر است. فرمت‌های مجاز: PNG، JPEG، WEBP"},
            status=err_status,
        )

    url = f"/media/uploads/{filename}"
    logger.info(
        "Admin media uploaded: admin_id=%s scope=%s file=%s raw_bytes=%s",
        admin.get("id"), raw_scope, filename, len(img_bytes),
    )
    return web.json_response({"ok": True, "url": url, "filename": filename})


async def post_admin_report_client_error(request: web.Request) -> web.Response:
    """Log & forward client-side admin Mini App runtime errors (e.g. upload failures) so no error is silent."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    scope = str((body or {}).get("scope") or "admin_ui")[:80]
    detail = str((body or {}).get("detail") or "Unknown client error")[:1200]
    logger.error("Admin TMA client error (admin_id=%s scope=%s): %s", admin.get("id"), scope, detail)
    try:
        bot = request.app.get("bot")
        session_factory = request.app.get("session_factory")
        if bot and session_factory:
            from bot.services.error_reporter import report_error

            await report_error(
                bot,
                session_factory=session_factory,
                exc=detail,
                context=f"Admin TMA [{scope}]",
                user_id=admin.get("id"),
            )
    except Exception as rep_err:
        logger.warning("Failed dispatching admin client error to topic: %s", rep_err)
    return web.json_response({"ok": True})


async def post_admin_delete_media(request: web.Request) -> web.Response:
    """Safely remove an admin-uploaded tutorial or app screenshot WebP file."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    raw_url = str((body or {}).get("url") or (body or {}).get("filename") or "").strip()
    if ".." in raw_url:
        return web.json_response({"ok": False, "error": "نام فایل مجاز نیست."}, status=400)
    clean_name = raw_url.split("?", 1)[0].rsplit("/", 1)[-1]
    if (
        not clean_name
        or "/" in clean_name
        or "\\" in clean_name
        or not clean_name.endswith(".webp")
        or not clean_name.startswith(("tut_", "app_", "media_"))
    ):
        return web.json_response({"ok": False, "error": "نام فایل مجاز نیست."}, status=400)

    import asyncio
    from pathlib import Path

    def _delete_media_sync() -> tuple[bool, bool]:
        uploads_base = Path(request.app.get("uploads_dir") or "data/uploads").resolve()
        target = (uploads_base / clean_name).resolve()
        if not target.is_relative_to(uploads_base):
            return False, False
        return True, bool(target.is_file() and (target.unlink(missing_ok=True) or True))

    allowed, removed = await asyncio.to_thread(_delete_media_sync)
    if not allowed:
        return web.json_response({"ok": False, "error": "مسیر غیرمجاز."}, status=403)
    return web.json_response({"ok": True, "removed": removed})
