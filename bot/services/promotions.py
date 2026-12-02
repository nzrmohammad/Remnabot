"""Promotions engine: Flash Sale window pricing and Contextual Upgrade Upsell."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from bot.services.formatting import ltr_frag
from bot.services.loyalty import apply_loyalty_discount

logger = logging.getLogger(__name__)


def _parse_flash_end(raw: str | None, tz_name: str = "Asia/Tehran") -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    norm = text.replace("Z", "+00:00").replace(" ", "T") if " " in text and "T" not in text else text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(norm)
    except ValueError:
        return None
    if dt.tzinfo is None:
        try:
            dt = dt.replace(tzinfo=ZoneInfo(tz_name or "Asia/Tehran"))
        except Exception:
            dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_active_flash_sale(store_settings: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """Return active Flash Sale metadata after validating enable flag, discount %, and end timestamp."""
    enabled = bool(getattr(store_settings, "flash_sale_enabled", False))
    pct = min(max(int(getattr(store_settings, "flash_sale_discount_pct", 0) or 0), 0), 80)
    min_gb = max(0, int(getattr(store_settings, "flash_sale_min_gb", 0) or 0))
    title = str(getattr(store_settings, "flash_sale_title", "") or "").strip()
    tz_name = str(getattr(store_settings, "timezone", "Asia/Tehran") or "Asia/Tehran")
    ends_raw = str(getattr(store_settings, "flash_sale_ends_at", "") or "").strip()

    empty = {
        "active": False,
        "discount_percent": 0,
        "title": title,
        "ends_at": None,
        "seconds_left": None,
        "min_gb": min_gb,
    }
    if not enabled or pct <= 0:
        return empty

    current_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    ends_dt = _parse_flash_end(ends_raw, tz_name)
    seconds_left: int | None = None
    if ends_dt is not None:
        diff = int((ends_dt - current_utc).total_seconds())
        if diff <= 0:
            return empty
        seconds_left = diff

    return {
        "active": True,
        "discount_percent": pct,
        "title": title,
        "ends_at": ends_dt.isoformat() if ends_dt else None,
        "seconds_left": seconds_left,
        "min_gb": min_gb,
    }


def compute_effective_plan_pricing(
    base_price: int,
    traffic_gb: int,
    loyalty_percent: int,
    flash_sale: dict[str, Any] | None = None,
    *,
    coupon_discount: int = 0,
) -> dict[str, int]:
    """Unified SSOT pricing calculator stacking Loyalty/Reseller + Flash Sale + Coupon."""
    base = max(0, int(base_price or 0))
    gb = max(0, int(traffic_gb or 0))
    loy_amt, after_loyalty = apply_loyalty_discount(base, int(loyalty_percent or 0))

    flash_pct = 0
    if isinstance(flash_sale, dict) and flash_sale.get("active"):
        min_gb = max(0, int(flash_sale.get("min_gb") or 0))
        if gb >= min_gb:
            flash_pct = min(80, max(0, int(flash_sale.get("discount_percent") or 0)))

    flash_amt = int((after_loyalty * flash_pct) / 100) if flash_pct > 0 and after_loyalty > 0 else 0
    auto_discount = min(base, loy_amt + flash_amt)
    sale_price = max(0, base - auto_discount)

    coupon_amt = max(0, int(coupon_discount or 0))
    total_discount = min(base, auto_discount + coupon_amt)
    final_payable = max(0, base - total_discount)

    return {
        "original_price": base,
        "loyalty_discount_amount": loy_amt,
        "flash_discount_percent": flash_pct,
        "flash_discount_amount": flash_amt,
        "auto_discount_amount": auto_discount,
        "sale_price": sale_price,
        "coupon_discount_amount": coupon_amt,
        "total_discount_amount": total_discount,
        "final_payable": final_payable,
    }


def compute_contextual_upsell(
    active_sub: dict[str, Any] | None,
    plans: list[dict[str, Any]] | None = None,
    *,
    lang: str = "fa",
) -> dict[str, Any] | None:
    """Recommend a targeted 1-tap upgrade when quota >= 85%, device slots full, or expiring soon."""
    if not isinstance(active_sub, dict):
        return None
    status = str(active_sub.get("status") or "").upper()
    if status in ("DISABLED", "DELETED"):
        return None
    if bool(active_sub.get("is_paused")):
        return None

    is_en = str(lang or "fa").lower().startswith("en")
    catalog = [p for p in (plans or []) if isinstance(p, dict)]

    limit_gb = float(active_sub.get("traffic_limit_gb") or 0)
    used_gb = float(active_sub.get("traffic_used_gb") or 0)
    pct = int(round((used_gb / limit_gb) * 100)) if limit_gb > 0 else 0
    rem_gb = max(0.0, limit_gb - used_gb) if limit_gb > 0 else None

    if limit_gb > 0 and (pct >= 85 or (rem_gb is not None and rem_gb <= 2.5)):
        addon = next(
            (p for p in catalog if int(p.get("traffic_gb") or 0) > 0 and int(p.get("duration_days") or 0) == 0),
            None,
        )
        bigger = next(
            (p for p in catalog if int(p.get("traffic_gb") or 0) > limit_gb and int(p.get("duration_days") or 0) > 0),
            None,
        )
        target = addon or bigger or (catalog[0] if catalog else None)
        if is_en:
            title = f"{pct}% of your traffic is used"
            subtitle = "Top up data immediately without changing your subscription link."
            cta = "Add Data Now"
        else:
            title = f"حجم سرویس شما به {pct}% رسیده است"
            subtitle = "پیش از قطع اتصال، با یک لمس حجم اضافه یا تمدید آنی تهیه کنید."
            cta = "خرید حجم اضافه / تمدید"
        return {
            "reason": "high_usage",
            "usage_percent": min(100, pct),
            "badge": "Traffic Alert" if is_en else "هشدار حجم",
            "title": title,
            "subtitle": subtitle,
            "cta_label": cta,
            "action": "buy_plan" if target else "open_shop",
            "plan": target,
        }

    hwid_limit = int(active_sub.get("hwid_limit") or 0)
    devices_cnt = len(active_sub.get("devices") or [])
    if hwid_limit > 0 and devices_cnt >= hwid_limit:
        multi_plan = next((p for p in catalog if int(p.get("hwid_limit") or 0) > hwid_limit), None)
        if is_en:
            title = f"All {hwid_limit} device slots are occupied"
            subtitle = "Upgrade your plan for extra simultaneous devices or manage connected sessions."
            cta = "Upgrade Devices"
        else:
            title = f"ظرفیت {hwid_limit} دستگاه همزمان تکمیل شده است"
            subtitle = "برای اتصال همزمان دستگاه‌های بیشتر، بسته چندکاربره یا دلخواه بسازید."
            cta = "ارتقای تعداد دستگاه"
        return {
            "reason": "hwid_full",
            "devices_count": devices_cnt,
            "hwid_limit": hwid_limit,
            "badge": "Device Limit" if is_en else "تکمیل ظرفیت دستگاه",
            "title": title,
            "subtitle": subtitle,
            "cta_label": cta,
            "action": "buy_plan" if multi_plan else "custom_plan",
            "plan": multi_plan,
        }

    days_left = active_sub.get("days_left")
    if isinstance(days_left, (int, float)) and 0 <= days_left <= 3:
        renew_plan = next((p for p in catalog if int(p.get("duration_days") or 0) >= 30), catalog[0] if catalog else None)
        d_int = int(days_left)
        if is_en:
            title = f"Only {d_int} day(s) remaining on this subscription"
            subtitle = "Renew now to carry forward unused balance/continuity without interruption."
            cta = "Quick Renew"
        else:
            title = f"تنها {d_int} روز تا پایان اعتبار اشتراک باقی مانده"
            subtitle = "همین حالا تمدید کنید تا سرویس بدون وقفه و قطعی فعال بماند."
            cta = "تمدید سریع اشتراک"
        return {
            "reason": "expiring_soon",
            "days_left": d_int,
            "badge": "Renewal Reminder" if is_en else "یادآور تمدید",
            "title": title,
            "subtitle": subtitle,
            "cta_label": cta,
            "action": "buy_plan" if renew_plan else "open_shop",
            "plan": renew_plan,
        }

    return None


def format_flash_banner_text(flash_sale: dict[str, Any], lang: str = "fa") -> str:
    """Concise single-line label for bot notifications or shop headers."""
    if not flash_sale or not flash_sale.get("active"):
        return ""
    pct = int(flash_sale.get("discount_percent") or 0)
    min_gb = int(flash_sale.get("min_gb") or 0)
    title = flash_sale.get("title") or ("Flash Sale" if lang == "en" else "فروش ویژه")
    if lang == "en":
        cond = f" on {min_gb}+ GB plans" if min_gb > 0 else ""
        return f"⚡ {title}: {pct}% extra off{cond}!"
    cond = f" برای بسته‌های بالای {ltr_frag(f'{min_gb} GB')}" if min_gb > 0 else ""
    return f"⚡ {title}: {pct}% تخفیف شگفت‌انگیز{cond}"
