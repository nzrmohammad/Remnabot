"""Centralized Telegram deep link generators."""
from __future__ import annotations

import contextlib
import inspect
from typing import Any


def _clean_username(raw: Any) -> str:
    return raw.lstrip("@").strip() if isinstance(raw, str) and raw.strip() else ""


async def resolve_bot_username(bot: Any = None, settings: Any = None) -> str:
    """Resolve the active bot username via cached Bot._me, settings, or awaitable bot.me()/get_me()."""
    cached = _clean_username(getattr(getattr(bot, "_me", None), "username", None))
    if cached:
        return cached

    configured = _clean_username(getattr(settings, "BOT_USERNAME", None))
    if configured:
        return configured

    if bot is None:
        return ""

    for attr in ("me", "get_me"):
        fn = getattr(bot, attr, None)
        if not callable(fn):
            continue
        with contextlib.suppress(Exception):
            res = fn()
            if inspect.isawaitable(res):
                me_obj = await res
                uname = _clean_username(getattr(me_obj, "username", None))
                if uname:
                    with contextlib.suppress(Exception):
                        if getattr(bot, "_me", None) is None:
                            bot._me = me_obj
                    return uname
            else:
                uname = _clean_username(getattr(res, "username", None))
                if uname:
                    return uname
    return ""


def ref_link(bot_username: str | None, user_id: int | str) -> str:
    """Generate a referral start deep link for the Telegram bot."""
    uid = str(user_id or "").strip()
    clean = _clean_username(bot_username)
    if clean:
        return f"https://t.me/{clean}?start=ref_{uid}"
    return f"https://t.me/?start=ref_{uid}"


def ad_link(bot_username: str | None, code: str) -> str:
    """Generate an advertising campaign start deep link for the Telegram bot."""
    c = str(code or "").strip()
    clean = _clean_username(bot_username)
    if clean:
        return f"https://t.me/{clean}?start=ad_{c}"
    return f"https://t.me/?start=ad_{c}"


__all__ = ["ref_link", "ad_link", "resolve_bot_username"]
