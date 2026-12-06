"""Regression tests for pre-release security, RBAC, caching, and reliability fixes."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request

from bot.db.models import CardAutoInvoice, Coupon, User


@pytest.mark.anyio
async def test_metrics_fail_closed_when_token_unconfigured(session_factory):
    """GET /metrics must return 403 in production if metrics_token is empty."""
    from bot.web.cache import FastCache
    from bot.web.server import create_web_app

    settings = SimpleNamespace(BOT_TOKEN="123:abc", ADMIN_IDS=[1], TIMEZONE="Asia/Tehran", WEB_APP_URL="")
    app = create_web_app(
        bot=SimpleNamespace(_me=SimpleNamespace(username="test_bot")),
        session_factory=session_factory,
        remnawave=MagicMock(),
        settings=settings,
        cache=FastCache(),
        is_dev=False,
    )
    async with TestClient(TestServer(app)) as client:
        resp = await client.get("/metrics")
        assert resp.status == 403


@pytest.mark.anyio
async def test_xrp_and_xlm_routes_use_sensitive_rate_limit_bucket():
    """/api/user/topup/xrp* and /xlm* POST routes must hit the 20/min sensitive bucket."""
    from aiohttp import web

    from bot.web.server import _API_MAX_SENSITIVE, _api_buckets, api_rate_limit_middleware

    _api_buckets.clear()
    ok_handler = AsyncMock(return_value=web.json_response({"ok": True}))

    for path in ("/api/user/topup/xrp", "/api/user/topup/xrp/verify", "/api/user/topup/xlm", "/api/user/topup/xlm/verify"):
        _api_buckets.clear()
        for _ in range(_API_MAX_SENSITIVE):
            req = make_mocked_request("POST", path, app={"is_dev": False, "cache": None})
            req["user"] = {"id": 555001}
            resp = await api_rate_limit_middleware(req, ok_handler)
            assert resp.status == 200
        blocked_req = make_mocked_request("POST", path, app={"is_dev": False, "cache": None})
        blocked_req["user"] = {"id": 555001}
        blocked_resp = await api_rate_limit_middleware(blocked_req, ok_handler)
        assert blocked_resp.status == 429


@pytest.mark.anyio
async def test_fastcache_clear_wipes_app_cache_preserves_rate_limits_and_fsm():
    """FastCache.clear() clears L1 + app Redis keys while preserving tma:rl:* and fsm:*."""
    from bot.web.cache import FastCache

    stored = {
        b"tma:user:1": b"u1",
        b"tma:rbac:roles:v1": b"{}",
        b"loyalty:user:v2:1": b"l1",
        b"wheel:user_coupons:1": b"[]",
        b"tma:rl:user:1:gen": b"5",
        b"fsm:123:123:state": b"active",
    }
    deleted: list[bytes] = []

    class FakeRedis:
        async def scan_iter(self, match: str):
            prefix = match.rstrip("*")
            for k in list(stored.keys()):
                if k.decode().startswith(prefix):
                    yield k

        async def delete(self, *keys):
            deleted.extend(keys)
            for k in keys:
                stored.pop(k, None)

    cache = FastCache(redis_client=FakeRedis())
    await cache.set("tma:admin:overview", {"ok": True}, ttl_seconds=60)
    await cache.clear()

    assert await cache.get("tma:admin:overview") is None
    assert b"tma:user:1" in deleted
    assert b"tma:rbac:roles:v1" in deleted
    assert b"loyalty:user:v2:1" in deleted
    assert b"wheel:user_coupons:1" in deleted
    assert b"tma:rl:user:1:gen" in stored
    assert b"fsm:123:123:state" in stored


@pytest.mark.anyio
async def test_admin_errors_do_not_leak_raw_exceptions(session_factory):
    """ASN 500 and backup preview/restore 400 errors must not expose raw internal exception text."""
    from bot.web.admin_health_api import post_admin_backup_preview
    from bot.web.admin_infra_tools import get_admin_tools_asn_prefixes
    from tests.test_wave3_features import BOT_TOKEN, generate_valid_init_data

    init_hdr = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 1, "first_name": "Super"})}
    app_stub = {"bot_token": BOT_TOKEN, "admin_ids": [1]}

    req_asn = make_mocked_request("GET", "/api/admin/tools/asn-prefixes?asn=13335", headers=init_hdr, app=app_stub)
    fake_session_ctx = MagicMock()
    fake_session_ctx.__aenter__ = AsyncMock(side_effect=RuntimeError("SECRET_INTERNAL_TRACE_XYZ"))
    fake_session_ctx.__aexit__ = AsyncMock(return_value=False)

    with patch("bot.services.http_client.shared_http_session", return_value=fake_session_ctx):
        resp_asn = await get_admin_tools_asn_prefixes(req_asn)
    assert resp_asn.status == 500
    assert "SECRET_INTERNAL_TRACE_XYZ" not in resp_asn.text

    req_bkp = make_mocked_request("POST", "/api/admin/backup/preview", headers=init_hdr, app=app_stub)
    with (
        patch("bot.web.admin_health_api._extract_uploaded_backup", AsyncMock(return_value=("dummy.zip", "pw", False, None))),
        patch("bot.web.admin_health_api.preview_database_backup", AsyncMock(side_effect=RuntimeError("SECRET_SQL_PATH_999"))),
        patch("bot.web.admin_health_api.os.unlink"),
    ):
        resp_bkp = await post_admin_backup_preview(req_bkp)
    assert resp_bkp.status == 400
    assert "SECRET_SQL_PATH_999" not in resp_bkp.text


@pytest.mark.anyio
async def test_bot_rbac_subadmin_menu_and_handlers(session_factory):
    """Delegated finance/support sub-admins see scoped bot menus and pass authorized sub-handlers."""
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.db.repositories.user_repo import UserRepository
    from bot.handlers.admin import admin_panel
    from bot.handlers.admin_topups import topups_list
    from bot.handlers.admin_user_bans import admin_ban_user
    from bot.handlers.admin_user_wallet import balance_change_start
    from bot.web.cache import FastCache

    super_id, fin_id, sup_id, reg_id = 90001, 90002, 90003, 90004
    async with session_factory() as s:
        s.add_all([
            User(telegram_id=fin_id, username="fin_sub", language="fa"),
            User(telegram_id=sup_id, username="sup_sub", language="fa"),
            User(telegram_id=reg_id, username="reg_user", language="fa"),
        ])
        await AppSettingRepository(s).set(
            "admin_roles_json",
            json.dumps({str(fin_id): "finance", str(sup_id): "support"}),
        )
        await s.commit()

    cache = FastCache()
    mock_settings = SimpleNamespace(ADMIN_IDS=[super_id], ADMIN_CHAT_ID=-1001, WEB_APP_URL="https://app.test")

    def _make_call(uid: int, data: str = "menu:admin"):
        c = MagicMock()
        c.from_user = MagicMock(id=uid, username=f"u{uid}", language_code="fa")
        c.data = data
        c.answer = AsyncMock()
        return c

    with patch("bot.config.get_settings", return_value=mock_settings):
        bot = MagicMock(cache=cache)
        state = AsyncMock()
        rendered_kbs: dict[int, list[str]] = {}

        async def _capture_render(_bot, user, _repo, _text, markup, **_kw):
            rendered_kbs[user.telegram_id] = [
                btn.callback_data
                for row in markup.inline_keyboard
                for btn in row
                if btn.callback_data
            ]

        with patch("bot.handlers.admin.render_menu", side_effect=_capture_render):
            async with session_factory() as s:
                urepo = UserRepository(s)
                await admin_panel(_make_call(fin_id), bot, urepo, state, session=s)
                await admin_panel(_make_call(sup_id), bot, urepo, state, session=s)

        assert "adm:sales" in rendered_kbs[fin_id]
        assert "adm:services" in rendered_kbs[fin_id]
        assert "adm:settings" not in rendered_kbs[fin_id]
        assert "adm:backup" not in rendered_kbs[fin_id]
        assert "adm:users" in rendered_kbs[sup_id]
        assert "adm:sales" not in rendered_kbs[sup_id]
        assert "adm:settings" not in rendered_kbs[sup_id]

        # Finance allowed on topups & wallet, denied on user ban
        async with session_factory() as s:
            urepo = UserRepository(s)
            with patch("bot.handlers.admin_topups.render_menu", AsyncMock()):
                call_fin_tp = _make_call(fin_id, "adm:topups")
                await topups_list(call_fin_tp, bot, urepo, s)
                call_fin_tp.answer.assert_awaited()
                assert call_fin_tp.answer.call_args.kwargs.get("show_alert") is not True

            with patch("bot.handlers.admin_user_wallet.render_menu", AsyncMock()):
                call_fin_wal = _make_call(fin_id, f"adm:ubal:add:{reg_id}")
                await balance_change_start(call_fin_wal, bot, urepo, s, state)
                assert call_fin_wal.answer.call_args.kwargs.get("show_alert") is not True

            call_fin_ban = _make_call(fin_id, f"adm:ban:{reg_id}")
            await admin_ban_user(call_fin_ban, bot, urepo, s, MagicMock(), cache=cache)
            assert call_fin_ban.answer.call_args.kwargs.get("show_alert") is True

            # Support allowed on user ban, denied on topups
            call_sup_tp = _make_call(sup_id, "adm:topups")
            await topups_list(call_sup_tp, bot, urepo, s)
            assert call_sup_tp.answer.call_args.kwargs.get("show_alert") is True

            with patch("bot.handlers.admin_user_bans.telegram_user_detail", AsyncMock()):
                call_sup_ban = _make_call(sup_id, f"adm:ban:{reg_id}")
                await admin_ban_user(call_sup_ban, bot, urepo, s, MagicMock(), cache=cache)
                assert call_sup_ban.answer.call_args.kwargs.get("show_alert") is not True


@pytest.mark.anyio
async def test_card_auto_expired_grace_window_unique_only(session_factory):
    """Late SMS matches uniquely expired invoice within 30m grace, but rejects >30m or ambiguous duplicates."""
    from bot.db.repositories.card_auto_repo import CardAutoRepository

    now = datetime.now(timezone.utc)
    async with session_factory() as s:
        s.add_all([
            CardAutoInvoice(
                invoice_uuid="c2c_grace_ok",
                telegram_id=101,
                base_amount=50000,
                exact_amount=50011,
                exact_rial=500110,
                card_number="6219",
                card_holder="Test",
                status="pending",
                expires_at=now - timedelta(minutes=5),
            ),
            CardAutoInvoice(
                invoice_uuid="c2c_too_old",
                telegram_id=102,
                base_amount=60000,
                exact_amount=60022,
                exact_rial=600220,
                card_number="6219",
                card_holder="Test",
                status="pending",
                expires_at=now - timedelta(minutes=45),
            ),
            CardAutoInvoice(
                invoice_uuid="c2c_dup_1",
                telegram_id=103,
                base_amount=70000,
                exact_amount=70033,
                exact_rial=700330,
                card_number="6219",
                card_holder="Test",
                status="expired",
                expires_at=now - timedelta(minutes=4),
            ),
            CardAutoInvoice(
                invoice_uuid="c2c_dup_2",
                telegram_id=104,
                base_amount=70000,
                exact_amount=70033,
                exact_rial=700330,
                card_number="6219",
                card_holder="Test",
                status="expired",
                expires_at=now - timedelta(minutes=8),
            ),
        ])
        await s.commit()

        repo = CardAutoRepository(s)
        ok_inv = await repo.claim_and_mark_paid(50011)
        assert ok_inv is not None and ok_inv.invoice_uuid == "c2c_grace_ok" and ok_inv.status == "paid"

        old_inv = await repo.claim_and_mark_paid(60022)
        assert old_inv is None

        dup_inv = await repo.claim_and_mark_paid(70033)
        assert dup_inv is None


@pytest.mark.anyio
async def test_wheel_status_recovers_bound_coupons_from_db(session_factory):
    """get_wheel_status recovers bound WHEEL coupons from DB when FastCache has been cleared."""
    from bot.services.wheel_service import get_wheel_status
    from bot.web.cache import FastCache

    tid = 812345
    async with session_factory() as s:
        s.add(User(telegram_id=tid, username="wheel_db_u"))
        s.add(
            Coupon(
                code="WHEEL10_ABCD1234",
                discount_percent=10,
                discount_amount=0,
                max_uses=1,
                used_count=0,
                is_active=True,
                bound_telegram_id=tid,
                expires_at=datetime.now(timezone.utc) + timedelta(days=5),
            )
        )
        await s.commit()

        status = await get_wheel_status(s, FastCache(), tid)
        codes = [c["code"] for c in status["user_coupons"]]
        assert "WHEEL10_ABCD1234" in codes


@pytest.mark.anyio
async def test_crypto_rpc_and_toncenter_api_key_settings():
    """resolve_rpc_list prioritizes custom .env URLs, and TON sends X-API-Key header when configured."""
    from bot.services.crypto.chains import resolve_rpc_list
    from bot.services.crypto.ton import fetch_ton_transactions

    fake_cfg = SimpleNamespace(
        POLYGON_RPC_URLS="https://custom-poly.rpc/, https://polygon-rpc.com",
        TONCENTER_API_KEY="ton-secret-key",
    )
    with patch("bot.config.get_settings", return_value=fake_cfg):
        rpcs = resolve_rpc_list("POLYGON_RPC_URLS", ["https://polygon-rpc.com", "https://1rpc.io/matic"])
        assert rpcs == ["https://custom-poly.rpc", "https://polygon-rpc.com", "https://1rpc.io/matic"]

    captured_headers: dict[str, str] = {}

    class FakeResp:
        status = 200

        async def json(self):
            return {"ok": True, "result": []}

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class FakeSession:
        def get(self, _url, headers=None):
            if headers:
                captured_headers.update(headers)
            return FakeResp()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    with (
        patch("bot.services.crypto.ton.get_settings", return_value=fake_cfg),
        patch("bot.services.crypto.ton.shared_http_session", return_value=FakeSession()),
    ):
        await fetch_ton_transactions("EQTEST")
    assert captured_headers.get("X-API-Key") == "ton-secret-key"
