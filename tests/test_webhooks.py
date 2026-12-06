"""Tests for Dual-Mode Telegram Webhook/Polling and Real-Time Remnawave Webhooks."""
from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram import Bot, Dispatcher
from aiohttp.test_utils import TestClient, TestServer
from pydantic import ValidationError

from bot.config import Settings
from bot.db.models import AlertSettings, AlertState, ExpiryState, User
from bot.services.alerts import run_alert_check
from bot.services.remnawave_webhook import verify_remnawave_signature
from bot.web.cache import FastCache
from bot.web.server import create_web_app


def _make_settings(**overrides) -> Settings:
    base = {
        "BOT_TOKEN": "123456789:ABCdefGHIjklMNOpqrsTUVwxyz",
        "ADMIN_IDS": [111],
        "ADMIN_CHAT_ID": -1001234567890,
        "DATABASE_URL": "sqlite+aiosqlite:///:memory:",
        "REMNAWAVE_BASE_URL": "https://panel.test.local",
        "REMNAWAVE_TOKEN": "rw_test_token",
    }
    base.update(overrides)
    return Settings(**base)


def _sign_rw(body: bytes, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def test_settings_dual_mode_validation_and_defaults():
    # Default polling mode works without WEB_APP_URL
    polling_cfg = _make_settings()
    assert polling_cfg.BOT_UPDATE_MODE == "polling"
    assert polling_cfg.TELEGRAM_WEBHOOK_PATH == "/webhook/telegram"
    assert polling_cfg.REMNAWAVE_WEBHOOK_ENABLED is False
    assert polling_cfg.REMNAWAVE_WEBHOOK_PATH == "/api/webhooks/remnawave"

    # Path normalization strips trailing slashes and adds leading slash
    norm_cfg = _make_settings(
        TELEGRAM_WEBHOOK_PATH="tg/hook/",
        REMNAWAVE_WEBHOOK_PATH="api/rw/hook/",
    )
    assert norm_cfg.TELEGRAM_WEBHOOK_PATH == "/tg/hook"
    assert norm_cfg.REMNAWAVE_WEBHOOK_PATH == "/api/rw/hook"

    # Webhook mode fails without HTTPS URL
    with pytest.raises(ValidationError):
        _make_settings(BOT_UPDATE_MODE="webhook", WEB_ENABLED=True, WEB_APP_URL="")

    # Webhook mode fails when WEB_ENABLED=False
    with pytest.raises(ValidationError):
        _make_settings(
            BOT_UPDATE_MODE="webhook",
            WEB_ENABLED=False,
            WEB_APP_URL="https://app.example.com",
        )

    # Webhook mode auto-resolves URL and deterministic secret
    wh_cfg = _make_settings(
        BOT_UPDATE_MODE="webhook",
        WEB_ENABLED=True,
        WEB_APP_URL="https://app.example.com/",
    )
    assert wh_cfg.resolved_telegram_webhook_url == "https://app.example.com/webhook/telegram"
    assert len(wh_cfg.resolved_telegram_webhook_secret) == 48


def test_verify_remnawave_signature():
    payload = b'{"scope":"user","event":"user.limited"}'
    secret = "supersecret64hex"
    sig = _sign_rw(payload, secret)

    assert verify_remnawave_signature(payload, sig, secret) is True
    assert verify_remnawave_signature(payload, f"sha256={sig}", secret) is True
    assert verify_remnawave_signature(payload, "deadbeef", secret) is False
    assert verify_remnawave_signature(payload, sig, "") is False
    assert verify_remnawave_signature(payload, "", secret) is False


@pytest.mark.anyio
async def test_telegram_webhook_route_secret_enforcement(session_factory):
    wh_settings = _make_settings(
        BOT_UPDATE_MODE="webhook",
        WEB_ENABLED=True,
        WEB_APP_URL="https://app.example.com",
        TELEGRAM_WEBHOOK_SECRET="tg-secret-token-123",
    )
    bot = Bot(token=wh_settings.BOT_TOKEN)
    remnawave = AsyncMock()
    dp = Dispatcher()
    dp.feed_update = AsyncMock()

    app = create_web_app(
        bot=bot,
        session_factory=session_factory,
        remnawave=remnawave,
        settings=wh_settings,
        cache=FastCache(),
        dp=dp,
    )

    update_payload = {
        "update_id": 1001,
        "message": {
            "message_id": 1,
            "date": 1700000000,
            "chat": {"id": 12345, "type": "private"},
            "text": "/start",
        },
    }
    async with TestClient(TestServer(app)) as client:
        # Missing secret header rejected
        bad_resp = await client.post("/webhook/telegram", json=update_payload)
        assert bad_resp.status == 401
        assert dp.feed_update.await_count == 0

        # Matching secret header accepted and dispatched
        ok_resp = await client.post(
            "/webhook/telegram",
            json=update_payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg-secret-token-123"},
        )
        assert ok_resp.status == 200

    assert dp.feed_update.await_count == 1
    assert dp.feed_update.await_args.kwargs.get("update", dp.feed_update.await_args.args[1] if len(dp.feed_update.await_args.args) > 1 else None).update_id == 1001

    # Polling mode should not mount Telegram webhook endpoint
    poll_bot = Bot(token=wh_settings.BOT_TOKEN)
    poll_settings = _make_settings(BOT_UPDATE_MODE="polling")
    poll_app = create_web_app(
        bot=poll_bot,
        session_factory=session_factory,
        remnawave=remnawave,
        settings=poll_settings,
        cache=FastCache(),
        dp=dp,
    )
    async with TestClient(TestServer(poll_app)) as client:
        miss_resp = await client.post("/webhook/telegram", json=update_payload)
        assert miss_resp.status == 404
    await poll_bot.session.close()


@pytest.mark.anyio
async def test_remnawave_webhook_traffic_depleted_threshold_reset_and_dedup(session_factory, monkeypatch):
    bot = MagicMock()
    bot.send_message = AsyncMock(return_value=MagicMock(message_id=77))
    bot.delete_message = AsyncMock()
    cache = FastCache()
    bot.cache = cache
    remnawave = AsyncMock()

    tg_id = 555001
    async with session_factory() as session:
        session.add(User(telegram_id=tg_id, username="ali", full_name="Ali", language="fa"))
        session.add(AlertSettings(telegram_id=tg_id, traffic_percent=80, expire_days=3))
        await session.commit()

    settings = _make_settings(
        REMNAWAVE_WEBHOOK_ENABLED=True,
        REMNAWAVE_WEBHOOK_SECRET="panel-secret-abc",
    )
    monkeypatch.setattr("bot.services.alerts.get_settings", lambda: settings)
    monkeypatch.setattr("bot.services.remnawave_webhook.get_settings", lambda: settings)

    app = create_web_app(
        bot=bot,
        session_factory=session_factory,
        remnawave=remnawave,
        settings=settings,
        cache=cache,
    )

    async with TestClient(TestServer(app)) as client:
        # 1. Invalid signature -> 401
        raw_bad = json.dumps({"scope": "user", "event": "user.limited", "data": {}}).encode()
        resp_unauth = await client.post(
            "/api/webhooks/remnawave",
            data=raw_bad,
            headers={"Content-Type": "application/json", "X-Remnawave-Signature": "wrong"},
        )
        assert resp_unauth.status == 401

        # 2. Bandwidth threshold event (85% >= 80%) -> instant alert
        thresh_payload = {
            "scope": "user",
            "event": "user.bandwidth_usage_threshold_reached",
            "data": {
                "id": 9001,
                "username": "ali_vpn",
                "telegramId": tg_id,
                "status": "ACTIVE",
                "trafficLimitBytes": 10 * 1024**3,
                "usedTrafficBytes": 85 * 1024**3 // 10,
            },
        }
        raw_thresh = json.dumps(thresh_payload).encode()
        r1 = await client.post(
            "/api/webhooks/remnawave",
            data=raw_thresh,
            headers={
                "Content-Type": "application/json",
                "X-Remnawave-Signature": _sign_rw(raw_thresh, "panel-secret-abc"),
                "X-Remnawave-Timestamp": "2026-12-06T12:00:00Z",
            },
        )
        assert r1.status == 200
        body1 = await r1.json()
        assert body1["handled"] is True
        assert body1["notified"] is True
        assert "85%" in bot.send_message.call_args.kwargs["text"]

        # Exact retry is deduplicated without calling handler again
        r_dup = await client.post(
            "/api/webhooks/remnawave",
            data=raw_thresh,
            headers={
                "Content-Type": "application/json",
                "X-Remnawave-Signature": _sign_rw(raw_thresh, "panel-secret-abc"),
                "X-Remnawave-Timestamp": "2026-12-06T12:00:00Z",
            },
        )
        assert r_dup.status == 200
        assert (await r_dup.json()).get("duplicate") is True
        assert bot.send_message.call_count == 1

        # Periodic poller running right after does NOT send a duplicate 85% alert
        remnawave.get_all_panel_users = AsyncMock(return_value=[thresh_payload["data"]])
        await run_alert_check(bot, session_factory, remnawave)
        assert bot.send_message.call_count == 1

        # 3. Traffic depleted (user.limited) fires instant 100% alert even after 80% warning!
        depleted_payload = {
            "scope": "user",
            "event": "user.limited",
            "data": {
                "id": 9001,
                "username": "ali_vpn",
                "telegramId": tg_id,
                "status": "LIMITED",
                "trafficLimitBytes": 10 * 1024**3,
                "usedTrafficBytes": 10 * 1024**3,
            },
        }
        raw_dep = json.dumps(depleted_payload).encode()
        r2 = await client.post(
            "/api/webhooks/remnawave",
            data=raw_dep,
            headers={
                "Content-Type": "application/json",
                "X-Remnawave-Signature": _sign_rw(raw_dep, "panel-secret-abc"),
                "X-Remnawave-Timestamp": "2026-12-06T12:05:00Z",
            },
        )
        assert r2.status == 200
        assert (await r2.json())["notified"] is True
        assert bot.send_message.call_count == 2
        assert "به پایان رسید" in bot.send_message.call_args.kwargs["text"]

        # 4. Traffic reset re-arms alert state cleanly
        reset_payload = {
            "scope": "user",
            "event": "user.traffic_reset",
            "data": {
                "id": 9001,
                "username": "ali_vpn",
                "telegramId": tg_id,
                "status": "ACTIVE",
                "trafficLimitBytes": 10 * 1024**3,
                "usedTrafficBytes": 0,
            },
        }
        raw_reset = json.dumps(reset_payload).encode()
        r3 = await client.post(
            "/api/webhooks/remnawave",
            data=raw_reset,
            headers={
                "Content-Type": "application/json",
                "X-Remnawave-Signature": _sign_rw(raw_reset, "panel-secret-abc"),
                "X-Remnawave-Timestamp": "2026-12-06T12:10:00Z",
            },
        )
        assert r3.status == 200
        async with session_factory() as session:
            from sqlalchemy import select
            st = (await session.execute(select(AlertState).where(AlertState.account_id == "9001"))).scalar_one()
            assert st.traffic_alerted is False


@pytest.mark.anyio
async def test_remnawave_webhook_user_expired_and_node_events(session_factory, monkeypatch):
    bot = MagicMock()
    bot.send_message = AsyncMock(return_value=MagicMock(message_id=88))
    bot.delete_message = AsyncMock()
    cache = FastCache()
    bot.cache = cache
    remnawave = AsyncMock()

    tg_id = 555002
    async with session_factory() as session:
        session.add(User(telegram_id=tg_id, username="sara", full_name="Sara", language="fa"))
        await session.commit()

    settings = _make_settings(
        REMNAWAVE_WEBHOOK_ENABLED=True,
        REMNAWAVE_WEBHOOK_SECRET="node-and-expiry-secret",
    )
    monkeypatch.setattr("bot.services.expiry.get_settings", lambda: settings)
    monkeypatch.setattr("bot.services.node_monitor.get_settings", lambda: settings)
    monkeypatch.setattr("bot.services.admin_notifier.get_settings", lambda: settings)
    monkeypatch.setattr("bot.services.remnawave_webhook.get_settings", lambda: settings)

    app = create_web_app(
        bot=bot,
        session_factory=session_factory,
        remnawave=remnawave,
        settings=settings,
        cache=cache,
    )

    expired_at = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    async with TestClient(TestServer(app)) as client:
        # 1. User expired webhook notifies user cleanly and persists ExpiryState
        exp_payload = {
            "scope": "user",
            "event": "user.expired",
            "data": {
                "id": 9002,
                "username": "sara_vpn",
                "telegramId": tg_id,
                "status": "EXPIRED",
                "expireAt": expired_at,
            },
        }
        raw_exp = json.dumps(exp_payload).encode()
        resp = await client.post(
            "/api/webhooks/remnawave",
            data=raw_exp,
            headers={
                "Content-Type": "application/json",
                "X-Remnawave-Signature": _sign_rw(raw_exp, "node-and-expiry-secret"),
                "X-Remnawave-Timestamp": "2026-12-06T13:00:00Z",
            },
        )
        assert resp.status == 200
        assert (await resp.json())["notified"] is True
        assert any(
            call.kwargs.get("chat_id") == tg_id or (call.args and call.args[0] == tg_id)
            for call in bot.send_message.call_args_list
        )
        async with session_factory() as session:
            from sqlalchemy import select
            est = (await session.execute(select(ExpiryState).where(ExpiryState.account_id == "9002"))).scalar_one()
            assert est.last_days_left is not None and est.last_days_left < 0

        # 2. Node connection lost & restored webhooks notify admin topic cleanly
        node_lost = {
            "scope": "node",
            "event": "node.connection_lost",
            "data": {
                "id": "node-de-1",
                "name": "DE-Frankfurt",
                "countryCode": "DE",
                "address": "1.2.3.4",
                "usersOnline": 12,
            },
        }
        raw_nl = json.dumps(node_lost).encode()
        r_nl = await client.post(
            "/api/webhooks/remnawave",
            data=raw_nl,
            headers={
                "Content-Type": "application/json",
                "X-Remnawave-Signature": _sign_rw(raw_nl, "node-and-expiry-secret"),
                "X-Remnawave-Timestamp": "2026-12-06T13:01:00Z",
            },
        )
        assert r_nl.status == 200
        assert (await r_nl.json())["notified"] is True
        last_call = bot.send_message.call_args
        sent_text = last_call.kwargs.get("text") or (last_call.args[1] if len(last_call.args) > 1 else "")
        assert "آفلاین" in sent_text
