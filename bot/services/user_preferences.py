"""Single Source of Truth (SSOT) for extended per-user personalization & alert preferences."""
from __future__ import annotations

import json
from typing import Any

from bot.db.repositories.app_setting_repo import AppSettingRepository

USER_PREFS_PREFIX = "user_prefs:"
SILENT_ALERT_CACHE_PREFIX = "silent_alerts:"

VALID_ACCENT_COLORS = ("blue", "emerald", "purple", "amber", "rose")
VALID_GAUGE_MODES = ("remaining", "used")
VALID_GAUGE_STYLES = ("standard", "segmented", "minimal")
VALID_LEADERBOARD_MODES = ("telegram", "alias", "anonymous")
VALID_UNIT_FORMATS = ("auto", "gb_only")
VALID_DATE_FORMATS = ("days_first", "date_first")
VALID_HAPTIC_PROFILES = ("all", "important", "off")
VALID_SURFACE_STYLES = ("classic", "glass")
VALID_GLASS_OPACITIES = ("clear", "balanced", "frosted")
VALID_PROFILE_LAYOUTS = ("tabs", "classic")


def default_user_prefs() -> dict[str, Any]:
    """Return baseline personalization preferences for any user."""
    return {
        "accent_color": "blue",
        "surface_style": "classic",
        "surface_style_manual": False,
        "glass_opacity": "clear",
        "profile_layout": "tabs",
        "gauge_mode": "remaining",
        "gauge_style": "standard",
        "unit_format": "auto",
        "date_format": "days_first",
        "haptic_profile": "all",
        "silent_bot_alerts": False,
        "leaderboard_alias_mode": "telegram",
        "leaderboard_alias_name": "",
        "card_invoice_name": "",
        "account_alerts": {},
    }


def sanitize_user_prefs(raw: Any) -> dict[str, Any]:
    """Normalize and bounds-check incoming preference dicts."""
    prefs = default_user_prefs()
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except Exception:
            raw = {}
    if not isinstance(raw, dict):
        return prefs

    if str(raw.get("accent_color") or "").lower() in VALID_ACCENT_COLORS:
        prefs["accent_color"] = str(raw["accent_color"]).lower()
    if str(raw.get("surface_style") or "").lower() in VALID_SURFACE_STYLES:
        prefs["surface_style"] = str(raw["surface_style"]).lower()
    if "surface_style_manual" in raw:
        prefs["surface_style_manual"] = bool(raw["surface_style_manual"])
    if str(raw.get("glass_opacity") or "").lower() in VALID_GLASS_OPACITIES:
        prefs["glass_opacity"] = str(raw["glass_opacity"]).lower()
    if str(raw.get("profile_layout") or "").lower() in VALID_PROFILE_LAYOUTS:
        prefs["profile_layout"] = str(raw["profile_layout"]).lower()
    if str(raw.get("gauge_mode") or "").lower() in VALID_GAUGE_MODES:
        prefs["gauge_mode"] = str(raw["gauge_mode"]).lower()
    raw_gs = str(raw.get("gauge_style") or "").lower()
    if raw_gs == "neon":
        raw_gs = "segmented"
    if raw_gs in VALID_GAUGE_STYLES:
        prefs["gauge_style"] = raw_gs
    if str(raw.get("unit_format") or "").lower() in VALID_UNIT_FORMATS:
        prefs["unit_format"] = str(raw["unit_format"]).lower()
    if str(raw.get("date_format") or "").lower() in VALID_DATE_FORMATS:
        prefs["date_format"] = str(raw["date_format"]).lower()
    if str(raw.get("haptic_profile") or "").lower() in VALID_HAPTIC_PROFILES:
        prefs["haptic_profile"] = str(raw["haptic_profile"]).lower()
    if "silent_bot_alerts" in raw:
        prefs["silent_bot_alerts"] = bool(raw["silent_bot_alerts"])
    if str(raw.get("leaderboard_alias_mode") or "").lower() in VALID_LEADERBOARD_MODES:
        prefs["leaderboard_alias_mode"] = str(raw["leaderboard_alias_mode"]).lower()
    if isinstance(raw.get("leaderboard_alias_name"), str):
        prefs["leaderboard_alias_name"] = raw["leaderboard_alias_name"].strip()[:32]
    if isinstance(raw.get("card_invoice_name"), str):
        prefs["card_invoice_name"] = raw["card_invoice_name"].strip()[:48]

    raw_acc_alerts = raw.get("account_alerts")
    if isinstance(raw_acc_alerts, dict):
        clean_acc: dict[str, dict[str, int]] = {}
        for acc_k, acc_v in list(raw_acc_alerts.items())[:25]:
            key_s = str(acc_k or "").strip()[:32]
            if not key_s or not isinstance(acc_v, dict):
                continue
            entry: dict[str, int] = {}
            if "traffic_percent" in acc_v:
                try:
                    entry["traffic_percent"] = max(0, min(99, int(acc_v["traffic_percent"])))
                except (TypeError, ValueError):
                    pass
            if "expire_days" in acc_v:
                try:
                    entry["expire_days"] = max(0, min(30, int(acc_v["expire_days"])))
                except (TypeError, ValueError):
                    pass
            if entry:
                clean_acc[key_s] = entry
        prefs["account_alerts"] = clean_acc

    return prefs


async def get_user_prefs(session: Any, telegram_id: int, cache: Any = None) -> dict[str, Any]:
    """Load sanitized user customization preferences and warm silent-alert cache flag."""
    tid = int(telegram_id)
    try:
        raw = await AppSettingRepository(session).get(f"{USER_PREFS_PREFIX}{tid}")
        prefs = sanitize_user_prefs(raw)
    except Exception:
        prefs = default_user_prefs()
    if cache and hasattr(cache, "set"):
        try:
            await cache.set(
                f"{SILENT_ALERT_CACHE_PREFIX}{tid}",
                "1" if prefs["silent_bot_alerts"] else "0",
                ttl_seconds=86400 * 30,
            )
        except Exception:
            pass
    return prefs


async def update_user_prefs(
    session: Any, telegram_id: int, updates: dict[str, Any], cache: Any = None
) -> dict[str, Any]:
    """Merge partial updates into persisted user preferences cleanly."""
    tid = int(telegram_id)
    repo = AppSettingRepository(session)
    current = await get_user_prefs(session, tid)

    merged = dict(current)
    for k in (
        "accent_color",
        "surface_style",
        "surface_style_manual",
        "glass_opacity",
        "profile_layout",
        "gauge_mode",
        "gauge_style",
        "unit_format",
        "date_format",
        "haptic_profile",
        "silent_bot_alerts",
        "leaderboard_alias_mode",
        "leaderboard_alias_name",
        "card_invoice_name",
    ):
        if k in updates:
            merged[k] = updates[k]
    if "surface_style" in updates and "surface_style_manual" not in updates:
        merged["surface_style_manual"] = True

    if isinstance(updates.get("account_alerts"), dict):
        acc_map = dict(current.get("account_alerts") or {})
        for acc_k, acc_v in updates["account_alerts"].items():
            key_s = str(acc_k or "").strip()[:32]
            if not key_s:
                continue
            if acc_v is None:
                acc_map.pop(key_s, None)
            elif isinstance(acc_v, dict):
                acc_map[key_s] = acc_v
        merged["account_alerts"] = acc_map

    cleaned = sanitize_user_prefs(merged)
    await repo.set(f"{USER_PREFS_PREFIX}{tid}", json.dumps(cleaned, ensure_ascii=False))
    if cache and hasattr(cache, "set"):
        try:
            await cache.set(
                f"{SILENT_ALERT_CACHE_PREFIX}{tid}",
                "1" if cleaned["silent_bot_alerts"] else "0",
                ttl_seconds=86400 * 30,
            )
        except Exception:
            pass
    return cleaned


def resolve_account_alert_thresholds(
    user_prefs: dict[str, Any] | None,
    global_alert_settings: Any,
    account_id: str | int,
) -> tuple[int, int]:
    """Resolve effective (traffic_percent, expire_days) with per-account overrides."""
    base_tp = int(getattr(global_alert_settings, "traffic_percent", 0) or 0)
    base_ed = int(getattr(global_alert_settings, "expire_days", 0) or 0)
    if not isinstance(user_prefs, dict):
        return base_tp, base_ed
    acc_map = user_prefs.get("account_alerts")
    if not isinstance(acc_map, dict):
        return base_tp, base_ed
    override = acc_map.get(str(account_id))
    if not isinstance(override, dict):
        return base_tp, base_ed
    tp = int(override["traffic_percent"]) if "traffic_percent" in override else base_tp
    ed = int(override["expire_days"]) if "expire_days" in override else base_ed
    return max(0, min(99, tp)), max(0, min(30, ed))
