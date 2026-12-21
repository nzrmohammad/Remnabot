"""Multi-Admin RBAC helpers (Single Source of Truth)."""
from __future__ import annotations

import json
import logging
from collections.abc import Collection
from typing import Any

logger = logging.getLogger(__name__)

VALID_ADMIN_ROLES: tuple[str, ...] = ("superadmin", "finance", "support")

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "superadmin": frozenset({"*"}),
    "finance": frozenset({
        "overview",
        "users_read",
        "wallet",
        "topups",
        "plans",
        "coupons",
        "campaigns",
        "logs",
    }),
    "support": frozenset({
        "overview",
        "users_read",
        "users",
        "tickets",
        "logs",
    }),
}

# Prefix -> required permission scope (first matching rule wins)
_ADMIN_ROUTE_SCOPES: tuple[tuple[str, str, str], ...] = (
    # (path_prefix, http_method_or_any, required_scope)
    ("/api/admin/overview", "*", "overview"),
    ("/api/admin/logs", "*", "logs"),
    ("/api/admin/user/wallet", "*", "wallet"),
    ("/api/admin/accounting", "*", "topups"),
    ("/api/admin/topup", "*", "topups"),
    ("/api/admin/crypto", "*", "topups"),
    ("/api/admin/plan", "*", "plans"),
    ("/api/admin/remnawave/squads", "*", "plans"),
    ("/api/admin/coupon", "*", "coupons"),
    ("/api/admin/campaign", "*", "campaigns"),
    ("/api/admin/broadcast", "*", "campaigns"),
    ("/api/admin/ticket", "*", "tickets"),
    ("/api/admin/users/bulk-action", "*", "users"),
    ("/api/admin/users/create", "*", "users"),
    ("/api/admin/user/create", "*", "users"),
    ("/api/admin/user/modify", "*", "users"),
    ("/api/admin/user/revoke_sub", "*", "users"),
    ("/api/admin/user/delete_hwid", "*", "users"),
    ("/api/admin/user/kill_sessions", "*", "users"),
    ("/api/admin/user/toggle_ban", "*", "users"),
    ("/api/admin/user/delete", "*", "users"),
    ("/api/admin/user/profile", "*", "users"),
    ("/api/admin/user/reset_trial", "*", "users"),
    ("/api/admin/users", "GET", "users_read"),
    ("/api/admin/sessions-explorer", "GET", "users_read"),
    ("/api/admin/internal-squads", "GET", "users_read"),
    ("/api/admin/user/check_username", "GET", "users_read"),
    ("/api/admin/user/hwid_devices", "GET", "users_read"),
    ("/api/admin/user/sessions", "GET", "users_read"),
    ("/api/admin/user/srh", "GET", "users_read"),
    ("/api/admin/client-error", "POST", "overview"),
    ("/api/admin/settings", "*", "superadmin_only"),
    ("/api/admin/backup", "*", "superadmin_only"),
    ("/api/admin/media", "*", "superadmin_only"),
    ("/api/admin/infra", "*", "superadmin_only"),
    ("/api/admin/panel", "*", "superadmin_only"),
    ("/api/admin/reconcile", "*", "superadmin_only"),
    ("/api/admin/system-health", "*", "superadmin_only"),
    ("/api/admin/tools", "*", "superadmin_only"),
)

_CACHE_KEY = "tma:rbac:roles:v1"


def parse_admin_roles_json(raw: str | dict[str, Any] | list[Any] | None) -> dict[str, str]:
    """Parse normalized {str(telegram_id): role} map from string/dict/list input."""
    if not raw:
        return {}
    parsed: Any = raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except Exception:
            return {}

    out: dict[str, str] = {}
    if isinstance(parsed, dict):
        for raw_tid, raw_role in parsed.items():
            tid_str = str(raw_tid or "").strip()
            role = str(raw_role or "").strip().lower()
            if tid_str.lstrip("-").isdigit() and role in VALID_ADMIN_ROLES:
                out[str(int(tid_str))] = role
    elif isinstance(parsed, list):
        for item in parsed:
            if not isinstance(item, dict):
                continue
            tid_str = str(item.get("telegram_id") or item.get("id") or "").strip()
            role = str(item.get("role") or "").strip().lower()
            if tid_str.lstrip("-").isdigit() and role in VALID_ADMIN_ROLES:
                out[str(int(tid_str))] = role
    return out


def resolve_admin_role(
    telegram_id: int | str | None,
    *,
    env_admin_ids: Collection[int] | None = None,
    delegated_roles: dict[str, str] | None = None,
) -> str | None:
    """Resolve effective RBAC role; .env ADMIN_IDS remain immutable superadmins."""
    if telegram_id is None:
        return None
    try:
        tid = int(telegram_id)
    except (TypeError, ValueError):
        return None
    if env_admin_ids and tid in env_admin_ids:
        return "superadmin"
    if delegated_roles:
        role = delegated_roles.get(str(tid))
        if role in VALID_ADMIN_ROLES:
            return role
    return None


def permissions_for_role(role: str | None) -> list[str]:
    """Return sorted permission scope list for an admin role."""
    r = str(role or "").strip().lower()
    if r == "superadmin":
        return [
            "overview", "users_read", "users", "wallet", "topups",
            "plans", "coupons", "campaigns", "tickets", "logs", "superadmin_only",
        ]
    return sorted(ROLE_PERMISSIONS.get(r, frozenset()))


def has_admin_permission(role: str | None, scope: str | None) -> bool:
    """Check whether role is allowed for the given permission scope."""
    if not scope:
        return str(role or "").lower() in VALID_ADMIN_ROLES
    r = str(role or "").strip().lower()
    if r == "superadmin":
        return True
    perms = ROLE_PERMISSIONS.get(r)
    if not perms:
        return False
    return "*" in perms or scope in perms


def required_scope_for_admin_path(path: str, method: str = "GET") -> str:
    """Map an /api/admin/* endpoint path + method to an RBAC scope."""
    m = str(method or "GET").upper()
    for prefix, rule_method, scope in _ADMIN_ROUTE_SCOPES:
        if path.startswith(prefix) and (rule_method == "*" or rule_method == m):
            return scope
    return "superadmin_only"


async def get_cached_admin_roles(session_factory: Any, cache: Any = None) -> dict[str, str]:
    """Load delegated admin roles mapping from FastCache or DB AppSetting."""
    if cache is not None and hasattr(cache, "get"):
        try:
            cached = await cache.get(_CACHE_KEY)
            if isinstance(cached, dict):
                return cached
        except Exception as exc:
            logger.debug("RBAC roles cache read failed: %s", exc)

    roles_map: dict[str, str] = {}
    if session_factory is not None:
        try:
            from bot.db.repositories.app_setting_repo import AppSettingRepository
            async with session_factory() as session:
                raw = await AppSettingRepository(session).get("admin_roles_json")
                roles_map = parse_admin_roles_json(raw)
        except Exception as exc:
            logger.debug("Failed loading admin_roles_json: %s", exc)
            return {}

    if cache is not None and hasattr(cache, "set"):
        try:
            await cache.set(_CACHE_KEY, roles_map, ttl_seconds=60)
        except Exception as exc:
            logger.debug("RBAC roles cache write failed: %s", exc)
    return roles_map


async def invalidate_admin_roles_cache(cache: Any = None) -> None:
    """Invalidate cached delegated admin RBAC role mapping."""
    if cache is not None and hasattr(cache, "delete"):
        try:
            await cache.delete(_CACHE_KEY)
        except Exception as exc:
            logger.debug("RBAC roles cache invalidation failed: %s", exc)


async def get_effective_admin_role(
    telegram_id: int | str | None,
    *,
    env_admin_ids: Collection[int] | None = None,
    session: Any = None,
    session_factory: Any = None,
    cache: Any = None,
) -> str | None:
    """Resolve effective admin role across .env ADMIN_IDS and DB delegated sub-admins."""
    if env_admin_ids is None:
        from bot.config import get_settings
        env_admin_ids = get_settings().ADMIN_IDS

    direct_role = resolve_admin_role(telegram_id, env_admin_ids=env_admin_ids)
    if direct_role:
        return direct_role

    roles_map: dict[str, str] | None = None
    if cache is not None and hasattr(cache, "get"):
        try:
            cached = await cache.get(_CACHE_KEY)
            if isinstance(cached, dict):
                roles_map = cached
        except Exception as exc:
            logger.debug("RBAC roles cache lookup failed: %s", exc)

    if roles_map is None and session is not None:
        try:
            from bot.db.repositories.app_setting_repo import AppSettingRepository
            raw = await AppSettingRepository(session).get("admin_roles_json")
            roles_map = parse_admin_roles_json(raw)
            if cache is not None and hasattr(cache, "set"):
                try:
                    await cache.set(_CACHE_KEY, roles_map, ttl_seconds=60)
                except Exception as cache_exc:
                    logger.debug("RBAC roles cache populate failed: %s", cache_exc)
        except Exception as exc:
            logger.debug("Failed reading admin_roles_json from active session: %s", exc)
            roles_map = {}
    elif roles_map is None and session_factory is not None:
        roles_map = await get_cached_admin_roles(session_factory, cache)

    return resolve_admin_role(telegram_id, env_admin_ids=env_admin_ids, delegated_roles=roles_map)


async def is_admin_or_subadmin(
    telegram_id: int | str | None,
    *,
    env_admin_ids: Collection[int] | None = None,
    session: Any = None,
    session_factory: Any = None,
    cache: Any = None,
) -> bool:
    """Return True if telegram_id is a .env superadmin OR an active delegated sub-admin."""
    role = await get_effective_admin_role(
        telegram_id,
        env_admin_ids=env_admin_ids,
        session=session,
        session_factory=session_factory,
        cache=cache,
    )
    return bool(role)
