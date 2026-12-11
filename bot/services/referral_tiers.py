"""Single Source of Truth (SSOT) for 4-Tier Affiliate / Partner Commission Levels."""
from __future__ import annotations

import json
from typing import Any

DEFAULT_PARTNER_TIERS: tuple[dict[str, Any], ...] = (
    {
        "level": 1,
        "id": "bronze",
        "icon": "🥉",
        "name_fa": "همکار برنزی",
        "name_en": "Bronze Partner",
        "min_invites": 10,
        "commission_pct": 10,
    },
    {
        "level": 2,
        "id": "silver",
        "icon": "🥈",
        "name_fa": "همکار نقره‌ای",
        "name_en": "Silver Partner",
        "min_invites": 25,
        "commission_pct": 20,
    },
    {
        "level": 3,
        "id": "gold",
        "icon": "🥇",
        "name_fa": "همکار طلایی",
        "name_en": "Gold Partner",
        "min_invites": 50,
        "commission_pct": 35,
    },
    {
        "level": 4,
        "id": "diamond",
        "icon": "💎",
        "name_fa": "همکار الماس",
        "name_en": "Diamond Partner",
        "min_invites": 100,
        "commission_pct": 50,
    },
)


def parse_partner_tiers(raw: str | list[Any] | None) -> list[dict[str, Any]]:
    """Parse and normalize 4 sorted partner tiers from JSON or list input (max 50% commission)."""
    parsed_items: list[Any] = []
    if isinstance(raw, list):
        parsed_items = raw
    elif isinstance(raw, str) and raw.strip():
        try:
            decoded = json.loads(raw.strip())
            if isinstance(decoded, list):
                parsed_items = decoded
        except Exception:
            parsed_items = []

    tiers: list[dict[str, Any]] = []
    for idx, default_tier in enumerate(DEFAULT_PARTNER_TIERS):
        src = parsed_items[idx] if idx < len(parsed_items) and isinstance(parsed_items[idx], dict) else {}
        try:
            min_inv = int(src.get("min_invites", default_tier["min_invites"]))
        except (TypeError, ValueError):
            min_inv = int(default_tier["min_invites"])
        try:
            comm_pct = int(src.get("commission_pct", default_tier["commission_pct"]))
        except (TypeError, ValueError):
            comm_pct = int(default_tier["commission_pct"])

        min_inv = max(1, min(100_000, min_inv))
        comm_pct = max(0, min(50, comm_pct))
        name_fa = str(src.get("name_fa") or default_tier["name_fa"]).strip()[:32] or default_tier["name_fa"]
        name_en = str(src.get("name_en") or default_tier["name_en"]).strip()[:32] or default_tier["name_en"]
        tiers.append({
            "level": idx + 1,
            "id": default_tier["id"],
            "icon": default_tier["icon"],
            "name_fa": name_fa,
            "name_en": name_en,
            "min_invites": min_inv,
            "commission_pct": comm_pct,
        })

    tiers.sort(key=lambda t: (t["min_invites"], t["commission_pct"]))
    for idx, item in enumerate(tiers):
        item["level"] = idx + 1
    return tiers


def sanitize_partner_tiers_json(raw: Any) -> str:
    """Validate and serialize admin-submitted 3 partner tiers to compact JSON."""
    return json.dumps(parse_partner_tiers(raw), ensure_ascii=False)


def _safe_int(raw: Any, low: int, high: int, default: int = 0) -> int:
    if isinstance(raw, bool):
        return default
    try:
        return max(low, min(high, int(raw)))
    except (TypeError, ValueError):
        return default


def resolve_partner_status(
    qualified_invites: int,
    store_settings: Any,
    lang: str = "fa",
) -> dict[str, Any]:
    """Resolve current partner level, next milestone, and effective commission rate."""
    base_pct = _safe_int(getattr(store_settings, "referral_commission_percent", 0), 0, 50, 0)
    enabled = getattr(store_settings, "referral_partner_tiers_enabled", False) is True
    raw_only_paying = getattr(store_settings, "referral_partner_only_paying", True)
    only_paying = raw_only_paying if isinstance(raw_only_paying, bool) else True
    invites = max(0, int(qualified_invites or 0))
    tiers = parse_partner_tiers(getattr(store_settings, "referral_partner_tiers_json", ""))

    current_tier: dict[str, Any] | None = None
    next_tier: dict[str, Any] | None = None
    prev_threshold = 0

    enriched_tiers: list[dict[str, Any]] = []
    for item in tiers:
        unlocked = enabled and invites >= int(item["min_invites"])
        enriched = {
            **item,
            "name": item["name_en"] if lang == "en" else item["name_fa"],
            "unlocked": unlocked,
            "is_current": False,
        }
        if unlocked:
            current_tier = enriched
            prev_threshold = int(item["min_invites"])
        elif next_tier is None and enabled:
            next_tier = enriched
        enriched_tiers.append(enriched)

    if current_tier is not None:
        current_tier["is_current"] = True

    effective_pct = (
        max(base_pct, int(current_tier["commission_pct"]))
        if (enabled and current_tier is not None)
        else base_pct
    )

    if not enabled:
        remaining = 0
        progress_pct = 0
    elif next_tier is None:
        remaining = 0
        progress_pct = 100
    else:
        target = int(next_tier["min_invites"])
        remaining = max(0, target - invites)
        span = max(1, target - prev_threshold)
        progress_pct = max(0, min(100, int(round(((invites - prev_threshold) / span) * 100))))

    return {
        "enabled": enabled,
        "only_paying": only_paying,
        "qualified_invites": invites,
        "base_commission_percent": base_pct,
        "effective_commission_percent": effective_pct,
        "current_tier": current_tier,
        "next_tier": next_tier,
        "remaining_invites": remaining,
        "progress_pct": progress_pct,
        "tiers": enriched_tiers,
    }
