"""Loyalty Tiers Service: DRY and Single Source of Truth for VIP tiers and discounts."""
from __future__ import annotations

import logging
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Order, OrderStatus

logger = logging.getLogger(__name__)

# VIP Loyalty Tiers definition (Single Source of Truth - 7 Tiers)
DEFAULT_LOYALTY_TIERS = [
    {
        "id": "bronze",
        "name": "برنزی",
        "icon": "🥉",
        "min_spent": 0,
        "discount_percent": 0,
        "color": "warn",
        "badge_class": "s-warn-soft border",
        "description": "سطح آغازین باشگاه مشتریان (بدون تخفیف)",
    },
    {
        "id": "silver",
        "name": "نقره‌ای",
        "icon": "🥈",
        "min_spent": 1_000_000,
        "discount_percent": 3,
        "color": "neutral",
        "badge_class": "s-neutral-soft border",
        "description": "3% تخفیف",
    },
    {
        "id": "gold",
        "name": "طلایی",
        "icon": "🥇",
        "min_spent": 2_500_000,
        "discount_percent": 5,
        "color": "warn",
        "badge_class": "s-warn-soft border",
        "description": "5% تخفیف",
    },
    {
        "id": "platinum",
        "name": "پلاتین",
        "icon": "💎",
        "min_spent": 5_000_000,
        "discount_percent": 8,
        "color": "accent",
        "badge_class": "s-accent-soft border",
        "description": "8% تخفیف",
    },
    {
        "id": "ruby",
        "name": "یاقوت",
        "icon": "🔮",
        "min_spent": 8_000_000,
        "discount_percent": 10,
        "color": "purple",
        "badge_class": "s-purple-soft border",
        "description": "10% تخفیف",
    },
    {
        "id": "emerald",
        "name": "زمرد",
        "icon": "❇️",
        "min_spent": 12_000_000,
        "discount_percent": 12,
        "color": "success",
        "badge_class": "s-success-soft border",
        "description": "12% تخفیف",
    },
    {
        "id": "diamond",
        "name": "الماس",
        "icon": "👑",
        "min_spent": 20_000_000,
        "discount_percent": 15,
        "color": "warn",
        "badge_class": "s-warn-soft border",
        "description": "15% تخفیف + پشتیبانی اختصاصی",
    },
]

LOYALTY_TIERS = DEFAULT_LOYALTY_TIERS

VIP_TIER_PERKS: dict[str, dict[str, Any]] = {
    "bronze": {"extra_grace_days": 0, "monthly_wheel_tickets": 0, "vip_support": False},
    "silver": {"extra_grace_days": 0, "monthly_wheel_tickets": 0, "vip_support": False},
    "gold": {"extra_grace_days": 1, "monthly_wheel_tickets": 1, "vip_support": True},
    "platinum": {"extra_grace_days": 1, "monthly_wheel_tickets": 1, "vip_support": True},
    "ruby": {"extra_grace_days": 2, "monthly_wheel_tickets": 1, "vip_support": True},
    "emerald": {"extra_grace_days": 2, "monthly_wheel_tickets": 2, "vip_support": True},
    "diamond": {"extra_grace_days": 3, "monthly_wheel_tickets": 2, "vip_support": True},
}


def get_vip_perks_for_tier(tier_id: str | None) -> dict[str, Any]:
    """Return concrete VIP benefits (extra grace days, monthly free wheel tickets, VIP support)."""
    return dict(VIP_TIER_PERKS.get(str(tier_id or "bronze").lower(), VIP_TIER_PERKS["bronze"]))


async def ensure_monthly_vip_wheel_tickets(
    session: AsyncSession,
    telegram_id: int,
    perks: dict[str, Any],
    cache: Any = None,
) -> int:
    """Idempotently grant monthly free Lucky Wheel tickets for VIP tiers (Gold+)."""
    grant_count = int(perks.get("monthly_wheel_tickets") or 0)
    if grant_count <= 0:
        return 0

    from datetime import datetime, timezone

    from bot.db.models import User
    from bot.db.repositories.app_setting_repo import AppSettingRepository

    month_key = datetime.now(timezone.utc).strftime("%Y-%m")
    cache_key = f"vip:wheel_grant:{telegram_id}:{month_key}"
    if cache and hasattr(cache, "get"):
        try:
            if await cache.get(cache_key):
                return 0
        except Exception:
            pass

    app_repo = AppSettingRepository(session)
    setting_key = f"vip_wt:{telegram_id}"
    last_month = await app_repo.get(setting_key)
    if last_month == month_key:
        if cache and hasattr(cache, "set"):
            try:
                await cache.set(cache_key, "1", ttl_seconds=86400 * 32)
            except Exception:
                pass
        return 0

    user = (await session.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one_or_none()
    if not user:
        return 0

    user.spin_tickets = int(getattr(user, "spin_tickets", 0) or 0) + grant_count
    await app_repo.set(setting_key, month_key)
    await session.flush()
    if cache and hasattr(cache, "set"):
        try:
            await cache.set(cache_key, "1", ttl_seconds=86400 * 32)
        except Exception:
            pass
    return grant_count

_LOYALTY_EN_NAMES: dict[str, str] = {
    "bronze": "Bronze",
    "silver": "Silver",
    "gold": "Gold",
    "platinum": "Platinum",
    "ruby": "Ruby",
    "emerald": "Emerald",
    "diamond": "Diamond",
}


def localize_loyalty_data(data: dict[str, Any], lang: str = "fa") -> dict[str, Any]:
    """Return localized loyalty payload copy when English UI is active."""
    if not isinstance(data, dict) or str(lang or "").strip().lower().split("-")[0].split("_")[0] != "en":
        return data

    def _desc(tier_id: str, pct: int) -> str:
        if pct <= 0:
            return "Starter loyalty tier (no discount)"
        if tier_id == "diamond":
            return f"{pct}% discount + Priority Support"
        return f"{pct}% discount"

    out = dict(data)
    tid = str(out.get("tier_id") or "bronze").lower()
    if not out.get("enabled", True):
        out["name"] = "Disabled"
        out["description"] = "Loyalty club is currently disabled."
    else:
        out["name"] = _LOYALTY_EN_NAMES.get(tid, out.get("name", ""))
        out["description"] = _desc(tid, int(out.get("discount_percent") or 0))

    nxt = out.get("next_tier")
    if isinstance(nxt, dict):
        nxt_id = str(nxt.get("id") or "").lower()
        nxt_copy = dict(nxt)
        nxt_copy["name"] = _LOYALTY_EN_NAMES.get(nxt_id, nxt.get("name", ""))
        out["next_tier"] = nxt_copy
        out["next_tier_name"] = nxt_copy["name"]

    if isinstance(out.get("all_tiers"), list):
        localized_tiers = []
        for t in out["all_tiers"]:
            if not isinstance(t, dict):
                localized_tiers.append(t)
                continue
            t_id = str(t.get("id") or "").lower()
            tc = dict(t)
            tc["name"] = _LOYALTY_EN_NAMES.get(t_id, tc.get("name", ""))
            tc["description"] = _desc(t_id, int(tc.get("discount_percent") or 0))
            localized_tiers.append(tc)
        out["all_tiers"] = localized_tiers

    return out


async def get_configured_loyalty_tiers(session: AsyncSession | None = None) -> list[dict[str, Any]]:
    """Return active loyalty tiers, merged with admin-configured thresholds & discounts if present."""
    if session is None:
        return DEFAULT_LOYALTY_TIERS

    try:
        import json

        from bot.db.repositories.app_setting_repo import AppSettingRepository
        repo = AppSettingRepository(session)
        raw_json = await repo.get("loyalty_tiers_json")
        if not raw_json:
            return DEFAULT_LOYALTY_TIERS
        custom_cfg = json.loads(raw_json)
        if not isinstance(custom_cfg, dict):
            return DEFAULT_LOYALTY_TIERS
        # Automatically upgrade legacy uncustomized defaults (300k, 700k) to current DEFAULT_LOYALTY_TIERS
        if custom_cfg.get("silver", {}).get("min_spent") == 300_000 and custom_cfg.get("gold", {}).get("min_spent") == 700_000:
            return DEFAULT_LOYALTY_TIERS

        merged_tiers: list[dict[str, Any]] = []
        for default_tier in DEFAULT_LOYALTY_TIERS:
            tid = default_tier["id"]
            tier_copy = dict(default_tier)
            if tid in custom_cfg and isinstance(custom_cfg[tid], dict):
                c = custom_cfg[tid]
                if "min_spent" in c and isinstance(c["min_spent"], (int, float)):
                    tier_copy["min_spent"] = max(0, int(c["min_spent"]))
                if "discount_percent" in c and isinstance(c["discount_percent"], (int, float)):
                    tier_copy["discount_percent"] = max(0, min(100, int(c["discount_percent"])))
                if tier_copy["discount_percent"] > 0:
                    tier_copy["description"] = f"{tier_copy['discount_percent']}% تخفیف"
                else:
                    tier_copy["description"] = "سطح آغازین باشگاه مشتریان (بدون تخفیف)"
            merged_tiers.append(tier_copy)
        # Keep sorted by min_spent
        merged_tiers.sort(key=lambda x: x["min_spent"])
        return merged_tiers
    except Exception as exc:
        logger.debug("Failed parsing custom loyalty tiers, fallback to defaults: %s", exc)
        return DEFAULT_LOYALTY_TIERS


async def get_user_loyalty(
    session: AsyncSession,
    telegram_id: int,
    cache: Any = None,
    lang: str = "fa",
) -> dict[str, Any]:
    """Calculate and return user loyalty tier, total spending, progress, and perks."""
    from bot.services.app_settings import get_store_settings

    store_settings = await get_store_settings(session)
    if not store_settings.loyalty_enabled:
        return localize_loyalty_data({
            "enabled": False,
            "tier": "NONE",
            "tier_id": "bronze",
            "name": "غیرفعال",
            "icon": "⚪️",
            "discount_percent": 0,
            "color": "neutral",
            "badge_class": "s-neutral-soft border",
            "description": "باشگاه مشتریان در حال حاضر غیرفعال است.",
            "total_spent": 0,
            "amount_to_next": 0,
            "progress_percent": 0,
            "next_tier": None,
            "next_tier_name": None,
            "next_tier_icon": None,
            "next_tier_discount": None,
            "next_tier_threshold": None,
            "is_max_tier": True,
            "all_tiers": [],
        }, lang)

    cache_key = f"loyalty:user:v2:{telegram_id}"
    if cache and hasattr(cache, "get"):
        try:
            cached = await cache.get(cache_key)
            if cached and isinstance(cached, dict) and "tier_id" in cached:
                return localize_loyalty_data(cached, lang)
        except Exception as exc:
            logger.debug("Failed reading loyalty cache for %s: %s", telegram_id, exc)

    active_tiers = await get_configured_loyalty_tiers(session)

    # Calculate total spent on successful orders
    spent_query = select(func.coalesce(func.sum(Order.amount), 0)).where(
        Order.telegram_id == telegram_id,
        Order.status == OrderStatus.PAID.value,
    )
    res = await session.execute(spent_query)
    total_spent = int(res.scalar() or 0)

    current_tier = active_tiers[0]
    next_tier = None

    for i, tier in enumerate(active_tiers):
        if total_spent >= tier["min_spent"]:
            current_tier = tier
            next_tier = active_tiers[i + 1] if i + 1 < len(active_tiers) else None
        else:
            break

    amount_to_next = 0
    progress_percent = 100
    if next_tier:
        needed = next_tier["min_spent"] - current_tier["min_spent"]
        current_in_tier = total_spent - current_tier["min_spent"]
        amount_to_next = max(0, next_tier["min_spent"] - total_spent)
        progress_percent = int(min(100, max(0, (current_in_tier / needed) * 100))) if needed > 0 else 100

    next_tier_obj = None
    if next_tier:
        next_tier_obj = {
            "id": next_tier["id"],
            "name": next_tier["name"],
            "icon": next_tier["icon"],
            "discount_percent": next_tier["discount_percent"],
            "min_spent": next_tier["min_spent"],
            "remaining_amount": amount_to_next,
        }

    current_tier_id = str(current_tier["id"]).lower()
    perks = get_vip_perks_for_tier(current_tier_id)

    from bot.db.models import User

    u_row = (await session.execute(select(User).where(User.telegram_id == telegram_id))).scalar_one_or_none()
    raw_reseller = getattr(u_row, "is_reseller", False) if u_row else False
    is_reseller = raw_reseller if isinstance(raw_reseller, bool) else False
    raw_r_disc = getattr(u_row, "reseller_discount_pct", 0) if is_reseller else 0
    reseller_disc = (
        max(0, min(50, int(raw_r_disc)))
        if isinstance(raw_r_disc, (int, float)) and not isinstance(raw_r_disc, bool)
        else 0
    )
    raw_r_brand = getattr(u_row, "reseller_brand_name", None) if is_reseller else None
    reseller_brand = raw_r_brand.strip() if isinstance(raw_r_brand, str) else ""

    tier_disc = int(current_tier["discount_percent"] or 0)
    eff_disc = max(tier_disc, reseller_disc)
    disc_source = "reseller" if reseller_disc > tier_disc else "loyalty"

    data = {
        "enabled": True,
        "tier": current_tier["id"].upper(),
        "tier_id": current_tier["id"],
        "name": current_tier["name"],
        "icon": current_tier["icon"],
        "discount_percent": eff_disc,
        "loyalty_discount_percent": tier_disc,
        "effective_discount_source": disc_source,
        "color": current_tier["color"],
        "badge_class": current_tier["badge_class"],
        "description": current_tier["description"],
        "perks": perks,
        "reseller": {
            "is_reseller": is_reseller,
            "discount_percent": reseller_disc,
            "brand_name": reseller_brand,
        },
        "total_spent": total_spent,
        "amount_to_next": amount_to_next,
        "progress_percent": progress_percent,
        "next_tier": next_tier_obj,
        "next_tier_name": next_tier["name"] if next_tier else None,
        "next_tier_icon": next_tier["icon"] if next_tier else None,
        "next_tier_discount": next_tier["discount_percent"] if next_tier else None,
        "next_tier_threshold": next_tier["min_spent"] if next_tier else None,
        "is_max_tier": next_tier is None,
        "all_tiers": [
            {
                "id": t["id"],
                "name": t["name"],
                "icon": t["icon"],
                "min_spent": t["min_spent"],
                "discount_percent": t["discount_percent"],
                "perks": get_vip_perks_for_tier(t["id"]),
                "description": t["description"],
            }
            for t in active_tiers
        ],
    }

    if cache and hasattr(cache, "set"):
        try:
            await cache.set(cache_key, data, ttl_seconds=60)
        except Exception as exc:
            logger.debug("Failed setting loyalty cache for %s: %s", telegram_id, exc)

    return localize_loyalty_data(data, lang)


def apply_loyalty_discount(base_price: int, discount_percent: int) -> tuple[int, int]:
    """Calculate discounted price and discount amount. Returns (discount_amount, final_price)."""
    if discount_percent <= 0 or base_price <= 0:
        return 0, base_price
    pct = max(0, min(100, discount_percent))
    discount_amount = int((base_price * pct) / 100)
    final_price = max(0, base_price - discount_amount)
    return discount_amount, final_price
