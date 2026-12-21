"""Shared helper utilities and authentication guards for Admin Mini App API."""
import re
from typing import Any

from aiohttp import web

from bot.services.rbac import VALID_ADMIN_ROLES, has_admin_permission, permissions_for_role
from bot.web.auth import get_authenticated_user, resolve_cached_auth
from bot.web.db import db_session as db_session
from bot.web.user_common import api_error_response as api_error_response
from bot.web.user_common import parse_json_or_empty as parse_json_or_empty

EMOJI_PATTERN = re.compile(
    r"[\U00010000-\U0010ffff]|[\u200d\u200c\u2600-\u27bf\u2300-\u23ff\u2b50-\u2b55\u203c-\u2049\u2122\u2139\u24c2\u3030\u303d\u3297\u3299]"
)


def check_admin_via_routes(request: web.Request) -> dict[str, Any] | None:
    """Resolve admin auth while respecting monkeypatches on `bot.web.routes_admin._check_admin`."""
    import bot.web.routes_admin as routes_admin

    check_fn = getattr(routes_admin, "_check_admin", _check_admin)
    return check_fn(request)


def check_admin_infra(request: web.Request) -> dict[str, Any] | None:
    """Resolve admin auth while respecting monkeypatches on `bot.web.admin_infra_api._check_admin`."""
    from bot.web import admin_infra_api

    return admin_infra_api._check_admin(request)


async def parse_json_object(
    request: web.Request,
) -> tuple[dict[str, Any] | None, web.Response | None]:
    """Parse an admin request JSON body as a dict or return a standard 400 Invalid JSON response."""
    try:
        body = await request.json()
    except Exception:
        return None, web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return None, web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    return body, None


def _check_admin(request: web.Request) -> dict[str, Any] | None:
    """Validate admin authorization for TMA requests."""
    user = resolve_cached_auth(request, get_authenticated_user)
    if not user or not user.get("is_admin") or user.get("is_preview"):
        return None
    raw_role = user.get("admin_role")
    if raw_role is not None:
        role = str(raw_role).strip().lower()
        if role not in VALID_ADMIN_ROLES:
            return None
    else:
        role = "superadmin"
    user["admin_role"] = role
    user.setdefault("admin_permissions", permissions_for_role(role))
    return user


def require_admin(
    request: web.Request,
    scope: str | None = None,
) -> tuple[dict[str, Any] | None, web.Response | None]:
    """Validate admin authorization and optional RBAC scope."""
    admin = _check_admin(request)
    if not admin:
        return None, web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    if scope and not has_admin_permission(admin.get("admin_role"), scope):
        return None, web.json_response(
            {"ok": False, "error": "Insufficient admin permissions", "required_scope": scope},
            status=403,
        )
    return admin, None


def format_service_name_icon_first(name: str | None) -> str:
    """Format service name to place the icon on the visual left in RTL charts."""
    if not name:
        return "\u200e💎 پلن"
    raw = str(name).strip()
    emojis = "".join(EMOJI_PATTERN.findall(raw)).strip()
    clean_text = EMOJI_PATTERN.sub("", raw).strip()
    if not emojis:
        emojis = "💎"
    return f"\u200e{emojis} {clean_text}" if clean_text else emojis
