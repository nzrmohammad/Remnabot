"""Common authorization and security guards."""
from typing import Any

import bot.config as _bot_config


def is_admin(user_id: int) -> bool:
    """Return True if the user_id is in configured ADMIN_IDS."""
    return user_id in _bot_config.get_settings().ADMIN_IDS


async def is_authorized_admin(
    user_id: int | None,
    scope: str = "superadmin_only",
    *,
    session: Any = None,
    session_factory: Any = None,
    cache: Any = None,
    sync_check: Any = None,
) -> bool:
    """Authorize bot admin actions across .env ADMIN_IDS, DB RBAC roles, and test _is_admin overrides."""
    if user_id is None:
        return False
    uid = int(user_id)

    if sync_check is not None:
        is_default_guard = (
            getattr(sync_check, "__name__", "") == "is_admin"
            and getattr(sync_check, "__module__", "") in ("bot.common", "bot.common.guards")
        )
        if not is_default_guard:
            return bool(sync_check(uid))
        if sync_check(uid):
            return True

    from bot.services.rbac import get_effective_admin_role, has_admin_permission

    role = await get_effective_admin_role(
        uid,
        session=session,
        session_factory=session_factory,
        cache=cache,
    )
    return bool(role and has_admin_permission(role, scope))


async def authorize_callback(
    call: Any,
    scope: str = "superadmin_only",
    *,
    session: Any = None,
    session_factory: Any = None,
    bot: Any = None,
    cache: Any = None,
    sync_check: Any = None,
    lang: str = "fa",
) -> bool:
    """Check RBAC permission for a CallbackQuery and show alert if unauthorized."""
    user = getattr(call, "from_user", None)
    uid = getattr(user, "id", None)
    eff_cache = cache if cache is not None else (getattr(bot, "cache", None) if bot is not None else None)
    if await is_authorized_admin(
        uid,
        scope,
        session=session,
        session_factory=session_factory,
        cache=eff_cache,
        sync_check=sync_check,
    ):
        return True
    from bot.locales.texts import t
    await call.answer(t(lang, "not_authorized"), show_alert=True)
    return False


def safe_split_cb(data: str | None, min_parts: int, separator: str = ":") -> list[str] | None:
    """Safely split callback data and assert minimum number of parts.

    Returns the list of parts if length >= min_parts, otherwise None.
    """
    if not data or not isinstance(data, str):
        return None
    parts = data.split(separator)
    if len(parts) < min_parts:
        return None
    return parts
