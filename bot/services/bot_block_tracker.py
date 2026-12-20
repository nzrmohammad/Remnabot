"""Lightweight SSOT tracker for users who blocked the Telegram bot.

Persists `{str(telegram_id): iso_timestamp}` in `AppSetting("bot_blocked_users_json")`
with FastCache backing so no Alembic schema migration is required.
"""
from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from aiogram.exceptions import TelegramForbiddenError

logger = logging.getLogger(__name__)

SETTING_KEY = "bot_blocked_users_json"
CACHE_KEY = "tma:bot_blocked:map:v1"
_WRITE_LOCK = asyncio.Lock()


def is_bot_blocked_error(exc: BaseException) -> bool:
    """Return True if an exception indicates the user blocked/deactivated the bot."""
    if isinstance(exc, TelegramForbiddenError):
        return True
    msg = str(exc or "").lower()
    return "bot was blocked" in msg or "user is deactivated" in msg or "bot can't initiate conversation" in msg


def parse_blocked_map(raw: str | dict[str, Any] | None) -> dict[str, str]:
    """Normalize persisted JSON string/dict into `{str(tid): iso_ts}`."""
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
    if not isinstance(parsed, dict):
        return {}
    out: dict[str, str] = {}
    for k, v in parsed.items():
        ks = str(k or "").strip()
        if ks.isdigit():
            out[str(int(ks))] = str(v or "")
    return out


async def get_blocked_user_map(session: Any, cache: Any = None) -> dict[str, str]:
    """Return cached `{str(telegram_id): iso_ts}` map of users who blocked the bot."""
    if cache is not None and hasattr(cache, "get"):
        try:
            cached = await cache.get(CACHE_KEY)
            if isinstance(cached, dict):
                return cached
        except Exception:
            pass

    if session is None:
        return {}
    try:
        from bot.db.repositories.app_setting_repo import AppSettingRepository

        raw = await AppSettingRepository(session).get(SETTING_KEY)
        data = parse_blocked_map(raw)
    except Exception as exc:
        logger.debug("Failed reading %s: %s", SETTING_KEY, exc)
        return {}

    if cache is not None and hasattr(cache, "set"):
        try:
            await cache.set(CACHE_KEY, data, ttl_seconds=120)
        except Exception:
            pass
    return data


async def get_blocked_user_ids(session: Any, cache: Any = None) -> set[int]:
    """Return set of integer Telegram IDs marked as having blocked the bot."""
    data = await get_blocked_user_map(session, cache=cache)
    return {int(k) for k in data if k.isdigit()}


async def _persist_blocked_map(session: Any, data: dict[str, str], cache: Any = None) -> None:
    from bot.db.repositories.app_setting_repo import AppSettingRepository

    await AppSettingRepository(session).set(
        SETTING_KEY,
        json.dumps(data, separators=(",", ":"), ensure_ascii=False),
    )
    if cache is not None and hasattr(cache, "set"):
        try:
            await cache.set(CACHE_KEY, data, ttl_seconds=120)
        except Exception:
            pass


async def set_bot_blocked(
    session: Any,
    telegram_id: int,
    *,
    blocked: bool,
    cache: Any = None,
    commit: bool = True,
) -> bool:
    """Mark one user blocked or unblocked; returns True when state changed."""
    if session is None or not telegram_id:
        return False
    tid_key = str(int(telegram_id))
    async with _WRITE_LOCK:
        from bot.db.repositories.app_setting_repo import AppSettingRepository

        raw = await AppSettingRepository(session).get(SETTING_KEY)
        data = parse_blocked_map(raw)
        if blocked:
            if tid_key in data:
                return False
            data[tid_key] = datetime.now(timezone.utc).isoformat()
        else:
            if tid_key not in data:
                return False
            data.pop(tid_key, None)
        await _persist_blocked_map(session, data, cache=cache)
        if commit:
            await session.commit()
    return True


async def set_bot_blocked_batch(
    session_factory: Any,
    telegram_ids: Iterable[int],
    *,
    cache: Any = None,
) -> int:
    """Record multiple newly detected blocked user IDs in one atomic DB write."""
    clean_keys = {str(int(t)) for t in telegram_ids if int(t or 0) > 0}
    if not clean_keys or session_factory is None:
        return 0
    now_iso = datetime.now(timezone.utc).isoformat()
    added = 0
    async with _WRITE_LOCK:
        async with session_factory() as session:
            from bot.db.repositories.app_setting_repo import AppSettingRepository

            raw = await AppSettingRepository(session).get(SETTING_KEY)
            data = parse_blocked_map(raw)
            for k in clean_keys:
                if k not in data:
                    data[k] = now_iso
                    added += 1
            if added:
                await _persist_blocked_map(session, data, cache=cache)
                await session.commit()
    return added
