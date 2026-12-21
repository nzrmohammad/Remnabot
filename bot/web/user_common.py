"""Shared helper utilities and authentication guards for User Mini App API."""
from typing import Any

from aiohttp import web

from bot.locales.texts import normalize_lang, t
from bot.web.auth import get_authenticated_user, get_client_ip, require_auth, resolve_cached_auth
from bot.web.db import db_session


def get_request_lang(request: web.Request, user: dict[str, Any] | None = None) -> str:
    """Resolve normalized request language from query/header or Telegram user info."""
    raw = request.query.get("lang") or request.headers.get("X-App-Language")
    if not raw and isinstance(user, dict):
        raw = user.get("language") or user.get("language_code")
    return normalize_lang(raw)


def resolve_tma_lang(request: web.Request, db_user: Any = None) -> str:
    """Resolve active Mini App UI language: explicit query/header > persisted user language > default 'fa'."""
    raw = (
        request.query.get("lang")
        or request.headers.get("X-App-Language")
        or (getattr(db_user, "language", None) if db_user is not None else None)
    )
    return normalize_lang(raw)


async def parse_json_dict(request: web.Request) -> tuple[dict[str, Any] | None, web.Response | None]:
    """Safely parse request body as a JSON dict. Returns (data, None) or (None, 400 response)."""
    lang = get_request_lang(request, _check_user(request))
    try:
        data = await request.json()
        if not isinstance(data, dict):
            return None, web.json_response({"ok": False, "message": t(lang, "err_invalid_json")}, status=400)
        return data, None
    except Exception:
        return None, web.json_response({"ok": False, "message": t(lang, "err_invalid_json")}, status=400)


async def parse_json_or_empty(request: web.Request) -> dict[str, Any]:
    """Safely parse request body as a JSON dict, returning {} on malformed or non-object payloads."""
    try:
        body = await request.json()
        return body if isinstance(body, dict) else {}
    except Exception:
        return {}


def api_error_response(
    request: web.Request,
    exc: BaseException | str,
    message: str,
    *,
    status: int = 500,
    note: str | None = None,
    log: Any = None,
    log_msg: str | None = None,
    error_key: str = "error",
) -> web.Response:
    """Log exception cleanly, attach real error context for 5xx alerts, and return a safe JSON response."""
    from bot.services.error_reporter import attach_request_error

    if log is not None:
        if isinstance(exc, BaseException):
            log.exception("%s: %s", log_msg or message, exc)
        else:
            log.error("%s: %s", log_msg or message, exc)
    attach_request_error(request, exc, note=note)
    return web.json_response({"ok": False, error_key: message}, status=status)


def format_support_link(raw_contact: str) -> str:
    """Normalize Telegram username/URL into a clickable https support URL."""
    raw = (raw_contact or "").strip()
    if not raw or raw in ("—", "-"):
        return ""
    if raw.startswith(("http://", "https://")):
        return raw
    if raw.startswith("t.me/"):
        return f"https://{raw}"
    if raw.startswith("@"):
        return f"https://t.me/{raw[1:]}"
    return f"https://t.me/{raw}"


def _check_user(request: web.Request) -> dict[str, Any] | None:
    """Validate user authorization for TMA requests (reusing cached middleware auth)."""
    return resolve_cached_auth(request, get_authenticated_user)


def require_user(request: web.Request) -> tuple[dict[str, Any] | None, web.Response | None]:
    """Helper returning (user, None) or (None, 401/403 response)."""
    user = _check_user(request)
    if not user:
        return None, web.json_response(
            {"ok": False, "error": "Unauthorized"},
            status=401,
        )

    # Check ban status from request or user auth dictionary
    is_banned = request.get("is_banned")
    if is_banned is None:
        is_banned = user.get("is_banned")

    if is_banned:
        lang = get_request_lang(request, user)
        return None, web.json_response(
            {
                "ok": False,
                "error": "banned",
                "message": t(lang, "err_account_banned"),
            },
            status=403,
        )
    return user, None


def is_user_invited(db_user: Any, panel_users: list | None = None) -> bool:
    """Return True if an existing user is admitted under invite-only mode."""
    if db_user is not None and (
        getattr(db_user, "referred_by_id", None)
        or getattr(db_user, "campaign_code", None)
        or getattr(db_user, "is_verified", False)
    ):
        return True
    if panel_users:
        return any(str(u.get("status") or "").upper() != "DELETED" for u in panel_users)
    return False


async def enforce_invite_only(
    session: Any,
    telegram_id: int,
    user_auth: dict[str, Any],
    remnawave: Any = None,
    store: Any = None,
) -> web.Response | None:
    """Block uninvited users on mutating TMA actions when access_mode == 'invite_only'."""
    from sqlalchemy.ext.asyncio import AsyncSession

    if user_auth.get("is_admin", False):
        return None
    if not isinstance(session, AsyncSession):
        return None

    from bot.db.repositories.user_repo import UserRepository
    from bot.services.app_settings import get_store_settings

    if store is None:
        store = await get_store_settings(session)
    if getattr(store, "access_mode", "open") != "invite_only":
        return None

    db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
    if is_user_invited(db_user):
        return None

    if remnawave is not None:
        try:
            panel_users = await remnawave.get_users_by_telegram_id(telegram_id)
            if is_user_invited(db_user, panel_users):
                return None
        except Exception:
            pass

    inv_lang = normalize_lang(getattr(db_user, "language", None) or user_auth.get("language_code"))
    return web.json_response(
        {
            "ok": False,
            "error": "invite_only",
            "message": t(inv_lang, "err_invite_only_api"),
        },
        status=403,
    )


__all__ = [
    "_check_user",
    "get_request_lang",
    "require_user",
    "require_auth",
    "get_client_ip",
    "db_session",
    "is_user_invited",
    "enforce_invite_only",
]
