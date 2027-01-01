"""Real-time Remnawave panel webhook verification and event dispatcher.

Verifies `X-Remnawave-Signature` (HMAC-SHA256 hex digest with
`REMNAWAVE_WEBHOOK_SECRET`) and routes panel events (`user.*`, `node.*`)
through the existing alert, expiry, and node-monitor services while keeping
Mini App / snapshot caches fresh.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timezone
from typing import Any

from aiohttp import web
from sqlalchemy import select

from bot.config import get_settings
from bot.db.models import Order
from bot.db.repositories.alert_repo import AlertRepository
from bot.db.repositories.report_repo import ReportRepository
from bot.db.repositories.user_repo import UserRepository
from bot.services.alerts import process_panel_account_alerts
from bot.services.app_settings import get_store_settings
from bot.services.expiry import _parse_remind_days, process_panel_account_expiry
from bot.services.formatting import now_tz
from bot.services.node_monitor import handle_node_webhook_event
from bot.services.panel_snapshot import SNAPSHOT_CLUSTER_KEY
from bot.web.auth import get_client_ip
from bot.web.cache import invalidate_user_cache

logger = logging.getLogger(__name__)

_DEPLETED_EVENTS = frozenset({
    "user.limited",
    "user.traffic_depleted",
})
_TRAFFIC_THRESHOLD_EVENTS = frozenset({
    "user.bandwidth_usage_threshold_reached",
    "bandwidth_usage_threshold_reached",
})
_EXPIRY_EVENTS = frozenset({
    "user.expired",
    "user.expiration",
    "user.expires_in_72_hours",
    "user.expires_in_48_hours",
    "user.expires_in_24_hours",
    "user.expired_24_hours_ago",
})
_REFRESH_USER_EVENTS = frozenset({
    "user.created",
    "user.modified",
    "user.enabled",
    "user.disabled",
    "user.traffic_reset",
    "user.revoked",
})


def verify_remnawave_signature(
    raw_body: bytes,
    signature: str | None,
    secret: str | None,
) -> bool:
    """Validate Remnawave `X-Remnawave-Signature` HMAC-SHA256 hex digest."""
    clean_secret = (secret or "").strip()
    clean_sig = (signature or "").strip().lower()
    if not clean_secret or not clean_sig:
        return False
    if clean_sig.startswith("sha256="):
        clean_sig = clean_sig[7:].strip()
    expected = hmac.new(
        clean_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, clean_sig)


async def _resolve_account_and_telegram_id(
    session,
    remnawave,
    account_data: dict[str, Any],
) -> tuple[dict[str, Any], int | None]:
    """Resolve missing numeric account `id` or `telegramId` without redundant API calls."""
    account = dict(account_data)
    raw_tg = account.get("telegramId") or account.get("telegram_id")
    tg_id: int | None = None
    if raw_tg is not None and str(raw_tg).strip().lstrip("-").isdigit():
        tg_id = int(str(raw_tg).strip())

    # If panel payload lacks numeric `id` (some events emit uuid/username) or `telegramId`, enrich lazily.
    username = str(account.get("username") or "").strip()
    if (account.get("id") is None or tg_id is None) and username and remnawave and hasattr(remnawave, "get_user_by_username"):
        try:
            fetched = await remnawave.get_user_by_username(username)
            if isinstance(fetched, dict):
                merged = dict(fetched)
                merged.update({k: v for k, v in account.items() if v is not None})
                account = merged
                raw_tg = account.get("telegramId") or account.get("telegram_id")
                if tg_id is None and raw_tg is not None and str(raw_tg).strip().lstrip("-").isdigit():
                    tg_id = int(str(raw_tg).strip())
        except Exception as exc:
            logger.debug("Remnawave webhook user enrichment failed for %s: %s", username, exc)

    # Final fallback via Orders table if Remnawave user record didn't carry telegramId
    if tg_id is None:
        raw_acc_id = account.get("id")
        stmt = None
        if raw_acc_id is not None and str(raw_acc_id).isdigit():
            stmt = select(Order.telegram_id).where(Order.panel_user_id == int(raw_acc_id)).limit(1)
        elif username:
            stmt = select(Order.telegram_id).where(Order.panel_username == username).limit(1)
        if stmt is not None:
            res = await session.execute(stmt)
            found_tid = res.scalar_one_or_none()
            if found_tid is not None:
                tg_id = int(found_tid)

    # Ensure `id` key is present if only `uuid` exists so state tables can key deterministically
    if account.get("id") is None and account.get("uuid"):
        account["id"] = str(account["uuid"])

    return account, tg_id


async def process_remnawave_webhook(
    payload: dict[str, Any],
    *,
    bot,
    session_factory,
    remnawave,
    cache=None,
    settings=None,
) -> dict[str, Any]:
    """Process one verified Remnawave panel webhook event."""
    if not isinstance(payload, dict):
        return {"ok": False, "handled": False, "reason": "invalid_payload"}

    eff_settings = settings or get_settings()
    eff_cache = cache if cache is not None else getattr(bot, "cache", None)
    event = str(payload.get("event") or "").strip().lower()
    scope = str(payload.get("scope") or "").strip().lower()
    data = payload.get("data")
    if not isinstance(data, dict):
        data = {}

    if not event:
        return {"ok": True, "handled": False, "reason": "missing_event"}

    # 1. Node lifecycle & health events
    if scope == "node" or event.startswith("node."):
        notified = await handle_node_webhook_event(
            bot,
            event,
            data,
            session_factory=session_factory,
            cache=eff_cache,
        )
        return {"ok": True, "handled": True, "event": event, "notified": notified}

    # 1b. Real-time HWID new device events (instant alert without waiting for polling sweep)
    if scope == "user_hwid_devices" or event.startswith("user_hwid_devices."):
        if event != "user_hwid_devices.added":
            return {"ok": True, "handled": False, "event": event, "reason": "ignored_hwid_event"}
        raw_user = data.get("user") if isinstance(data.get("user"), dict) else data
        raw_dev = data.get("hwidUserDevice") if isinstance(data.get("hwidUserDevice"), dict) else {}
        if not raw_dev.get("hwid"):
            return {"ok": True, "handled": False, "event": event, "reason": "missing_hwid"}
        notified = False
        async with session_factory() as session:
            account, tg_id = await _resolve_account_and_telegram_id(session, remnawave, raw_user)
            if tg_id is None:
                return {"ok": True, "handled": False, "event": event, "reason": "telegram_id_unresolved"}
            await invalidate_user_cache(eff_cache, tg_id)
            user = await UserRepository(session).get_by_telegram_id(tg_id)
            if user is None:
                return {"ok": True, "handled": False, "event": event, "reason": "unknown_bot_user"}
            from html import escape as _esc

            from bot.db.repositories.device_repo import DeviceRepository
            from bot.services.devices import _send_new_device_alert

            repo = DeviceRepository(session)
            acc_id = str(account.get("id") or raw_dev.get("userUuid") or "")
            known = await repo.get_known_hwids(acc_id)
            if str(raw_dev["hwid"]) not in known:
                notified = await _send_new_device_alert(
                    bot,
                    repo,
                    telegram_id=tg_id,
                    account_id=acc_id,
                    username=_esc(str(account.get("username") or "—")),
                    device=raw_dev,
                    lang=user.language or "fa",
                )
            await session.commit()
        return {"ok": True, "handled": True, "event": event, "notified": notified}

    # 2. User lifecycle / traffic / expiry events
    if not (scope == "user" or event.startswith("user.") or event in _TRAFFIC_THRESHOLD_EVENTS):
        return {"ok": True, "handled": False, "event": event, "reason": "unsupported_event"}

    if eff_cache and hasattr(eff_cache, "delete"):
        try:
            await eff_cache.delete(SNAPSHOT_CLUSTER_KEY)
        except Exception:
            pass

    tz = str(getattr(eff_settings, "TIMEZONE", "Asia/Tehran") or "Asia/Tehran")
    now = now_tz(tz)
    web_app_url = str(getattr(eff_settings, "WEB_APP_URL", "") or "").strip()
    snapshot_started_at = datetime.now(timezone.utc)

    notified = False
    async with session_factory() as session:
        account, tg_id = await _resolve_account_and_telegram_id(session, remnawave, data)
        if tg_id is None:
            return {"ok": True, "handled": False, "event": event, "reason": "telegram_id_unresolved"}

        await invalidate_user_cache(eff_cache, tg_id)

        user = await UserRepository(session).get_by_telegram_id(tg_id)
        if user is None:
            return {"ok": True, "handled": False, "event": event, "reason": "unknown_bot_user"}

        from bot.services.menu import is_clean_scope_enabled

        report_map = await ReportRepository(session).get_or_create_settings_map([tg_id])
        clean_enabled = is_clean_scope_enabled(report_map.get(tg_id), "alerts")
        alert_repo = AlertRepository(session)
        prefs = await alert_repo.get_settings(tg_id)
        lang = user.language or "fa"
        account_id = account.get("id")

        if event == "user.traffic_reset" and account_id is not None:
            state = await alert_repo.get_state(str(account_id), tg_id)
            state.traffic_alerted = False
            if eff_cache and hasattr(eff_cache, "delete"):
                try:
                    await eff_cache.delete(f"alerts:depleted:{account_id}")
                except Exception:
                    pass

        if event in _DEPLETED_EVENTS or event in _TRAFFIC_THRESHOLD_EVENTS:
            notified = await process_panel_account_alerts(
                bot,
                tg_id,
                lang,
                prefs,
                account,
                alert_repo,
                now,
                web_app_url=web_app_url,
                clean_enabled=clean_enabled,
                is_depleted_event=(event in _DEPLETED_EVENTS),
                cache=eff_cache,
            )
        elif event in _EXPIRY_EVENTS or event in _REFRESH_USER_EVENTS:
            if prefs.traffic_percent > 0 or prefs.expire_days > 0:
                notified = await process_panel_account_alerts(
                    bot,
                    tg_id,
                    lang,
                    prefs,
                    account,
                    alert_repo,
                    now,
                    web_app_url=web_app_url,
                    clean_enabled=clean_enabled,
                    cache=eff_cache,
                )
            store = await get_store_settings(session)
            grace = max(0, store.expiry_grace_days)
            remind_days = _parse_remind_days(store.expiry_remind_days)
            expiry_notified = await process_panel_account_expiry(
                bot,
                session,
                remnawave,
                user,
                account,
                store,
                grace,
                remind_days,
                now,
                snapshot_started_at,
                tz=tz,
                web_app_url=web_app_url,
                clean_enabled=clean_enabled,
                cache=eff_cache,
                force_expired_event=(event == "user.expired"),
            )
            notified = notified or expiry_notified

        await session.commit()

    return {"ok": True, "handled": True, "event": event, "telegram_id": tg_id, "notified": notified}


async def post_webhook_remnawave(request: web.Request) -> web.Response:
    """aiohttp HTTP handler for incoming Remnawave panel webhooks."""
    settings = request.app.get("settings") or get_settings()
    cache = request.app.get("cache")
    peer_ip = get_client_ip(request)

    if not getattr(settings, "REMNAWAVE_WEBHOOK_ENABLED", False):
        return web.json_response({"ok": False, "error": "Remnawave webhook is disabled"}, status=403)

    secret = str(getattr(settings, "REMNAWAVE_WEBHOOK_SECRET", "") or "").strip()
    if not secret:
        logger.warning("Remnawave webhook rejected: REMNAWAVE_WEBHOOK_SECRET is empty (ip=%s)", peer_ip)
        return web.json_response({"ok": False, "error": "Remnawave webhook secret is not configured"}, status=403)

    if cache and hasattr(cache, "incr"):
        try:
            req_count = await cache.incr(f"rl:rw_webhook:{peer_ip}", ttl_seconds=60)
            if req_count > 240:
                return web.json_response({"ok": False, "error": "Too many webhook requests"}, status=429)
        except Exception:
            pass

    raw_body = await request.read()
    signature = request.headers.get("X-Remnawave-Signature", "")
    if not verify_remnawave_signature(raw_body, signature, secret):
        logger.warning("Remnawave webhook unauthorized attempt from ip=%s", peer_ip)
        return web.json_response({"ok": False, "error": "Invalid X-Remnawave-Signature"}, status=401)

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON payload"}, status=400)
    if not isinstance(payload, dict):
        return web.json_response({"ok": False, "error": "Payload must be a JSON object"}, status=400)

    # Short idempotency guard against identical retried deliveries (signed body only)
    if cache and hasattr(cache, "set_nx"):
        try:
            dedup_digest = hashlib.sha256(raw_body).hexdigest()[:32]
            if not await cache.set_nx(f"rw:webhook:dedup:{dedup_digest}", "1", ttl_seconds=120):
                return web.json_response({"ok": True, "handled": False, "duplicate": True})
        except Exception:
            pass

    result = await process_remnawave_webhook(
        payload,
        bot=request.app.get("bot"),
        session_factory=request.app.get("session_factory"),
        remnawave=request.app.get("remnawave"),
        cache=cache,
        settings=settings,
    )
    return web.json_response(result, status=200)
