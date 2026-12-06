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


def test_expiry_grace_wording_and_quick_renew_button_clean():
    """Expiry grace text has no '(grace)' jargon and quick renew button drops '(یک کلیک)'/'(1-Click)'."""
    from bot.locales.texts import t
    from bot.services.expiry import _renew_keyboard

    fa_msg = t("fa", "expiry_expired_grace", username="Test2", date="1405/09/13", grace=2)
    assert "(grace)" not in fa_msg and "grace" not in fa_msg.lower()
    assert "2 روز" in fa_msg

    en_msg = t("en", "expiry_expired_grace", username="Test2", date="2026-12-04", grace=2)
    assert "grace" not in en_msg.lower()

    kb_fa = _renew_keyboard("fa", 42)
    btns_fa = [b.text for row in kb_fa.inline_keyboard for b in row]
    assert btns_fa[0] == "⚡ تمدید سریع"
    assert "یک کلیک" not in " ".join(btns_fa)

    kb_en = _renew_keyboard("en", 42)
    btns_en = [b.text for row in kb_en.inline_keyboard for b in row]
    assert btns_en[0] == "⚡ Quick Renew"
    assert "1-Click" not in " ".join(btns_en)


@pytest.mark.anyio
async def test_nightly_report_skips_expired_and_disabled_accounts():
    """Nightly report never sends for DISABLED accounts, >=24h expired, or <24h expired with 0 usage today."""
    from bot.services.reports.nightly import _send_nightly_for_user

    now = datetime(2026, 12, 6, 23, 59, tzinfo=timezone.utc)
    user = User(telegram_id=777001, username="exp_user", language="fa")
    bot = MagicMock(send_message=AsyncMock(), delete_message=AsyncMock())
    remnawave = MagicMock()
    remnawave.get_user_bandwidth_stats = AsyncMock(return_value=[])

    # 1. Expired > 24h ago -> skipped completely
    await _send_nightly_for_user(
        bot, user, remnawave, now,
        accounts=[{"id": 1, "username": "Test2", "status": "EXPIRED", "expireAt": (now - timedelta(hours=25)).isoformat()}],
    )
    bot.send_message.assert_not_called()

    # 2. DISABLED -> skipped completely
    await _send_nightly_for_user(
        bot, user, remnawave, now,
        accounts=[{"id": 2, "username": "DisAcc", "status": "DISABLED", "expireAt": (now + timedelta(days=5)).isoformat()}],
    )
    bot.send_message.assert_not_called()

    # 3. Expired < 24h ago with 0 today usage -> skipped
    await _send_nightly_for_user(
        bot, user, remnawave, now,
        accounts=[{"id": 3, "username": "ZeroExp", "status": "EXPIRED", "expireAt": (now - timedelta(hours=4)).isoformat()}],
    )
    bot.send_message.assert_not_called()

    # 4. Expired < 24h ago WITH traffic today -> sent one last time
    remnawave.get_user_bandwidth_stats = AsyncMock(return_value=[{"name": "DE", "countryCode": "DE", "total": 5 * 1024**2, "data": [5 * 1024**2]}])
    await _send_nightly_for_user(
        bot, user, remnawave, now,
        accounts=[{"id": 4, "username": "UsedToday", "status": "EXPIRED", "expireAt": (now - timedelta(hours=4)).isoformat()}],
    )
    bot.send_message.assert_awaited_once()
    assert "UsedToday" in bot.send_message.call_args[0][1]


@pytest.mark.anyio
async def test_weekly_and_alerts_ignore_disabled_or_long_expired_zero_accounts(session_factory):
    """Weekly report omits zero-usage disabled/stale accounts and alerts skip DISABLED or post-expiry accounts."""
    from bot.db.repositories.alert_repo import AlertRepository
    from bot.services.alerts import _check_user
    from bot.services.reports.weekly import _weekly_text_for_user

    now = datetime(2026, 12, 6, 23, 59, tzinfo=timezone.utc)
    user = User(telegram_id=777002, username="wk_user", language="fa")
    remnawave = MagicMock()
    remnawave.get_user_bandwidth_stats = AsyncMock(return_value=[])

    wk_txt = await _weekly_text_for_user(
        user, remnawave, now,
        accounts=[{"id": 10, "username": "Dead", "status": "DISABLED", "expireAt": (now - timedelta(days=10)).isoformat()}],
    )
    assert wk_txt is None

    async with session_factory() as s:
        arepo = AlertRepository(s)
        prefs = await arepo.get_settings(777002)
        prefs.expire_days = 3
        prefs.traffic_percent = 80
        bot = MagicMock(send_message=AsyncMock())
        await _check_user(
            bot, user, arepo, remnawave, now,
            accounts=[
                {"id": 11, "username": "DisAcc", "status": "DISABLED", "trafficLimitBytes": 1000, "usedTrafficBytes": 999, "expireAt": (now + timedelta(days=1)).isoformat()},
                {"id": 12, "username": "ExpAcc", "status": "EXPIRED", "trafficLimitBytes": 1000, "usedTrafficBytes": 100, "expireAt": (now - timedelta(days=2)).isoformat()},
            ],
        )
        bot.send_message.assert_not_called()


@pytest.mark.anyio
async def test_support_diagnose_connection_troubleshooter(session_factory):
    """Support entry exposes auto-troubleshooter and support:diagnose detects quota/device/node issues."""
    from bot.db.repositories.user_repo import UserRepository
    from bot.handlers.support import support_diagnose_connection, support_entry
    from bot.services.connection_check import diagnose_user_connection

    now = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    remna = MagicMock()
    remna.get_users_by_telegram_id = AsyncMock(return_value=[
        {
            "id": 77,
            "username": "diag_acc",
            "status": "ACTIVE",
            "trafficLimitBytes": 10 * 1024**3,
            "usedTrafficBytes": 10 * 1024**3,
            "expireAt": (now + timedelta(days=10)).isoformat(),
            "hwidDeviceLimit": 2,
        }
    ])
    remna.get_user_hwid_devices = AsyncMock(return_value=[{"hwid": "d1"}, {"hwid": "d2"}])
    remna.get_nodes = AsyncMock(return_value=[{"name": "DE", "isConnected": True}])

    diag = await diagnose_user_connection(remna, 9911, lang="fa", now=now)
    assert diag["ok"] is True
    assert diag["needs_renew"] is True
    assert diag["needs_devices"] is True
    assert "سقف دستگاه‌ها" in diag["text"]
    assert "حجم ترافیک تمام شده" in diag["text"]

    async with session_factory() as s:
        urepo = UserRepository(s)
        call = MagicMock()
        call.from_user = MagicMock(id=9911, username="diag_u")
        call.answer = AsyncMock()
        state = MagicMock(clear=AsyncMock(), set_state=AsyncMock())
        bot = MagicMock()

        with patch("bot.handlers.support.render_menu", AsyncMock()) as mock_render:
            await support_entry(call, bot, urepo, state)
            entry_markup = mock_render.call_args[0][4]
            entry_cbs = [b.callback_data for row in entry_markup.inline_keyboard for b in row if b.callback_data]
            assert "support:diagnose" in entry_cbs

            await support_diagnose_connection(call, bot, urepo, state, remnawave=remna)
            diag_markup = mock_render.call_args[0][4]
            diag_cbs = [b.callback_data for row in diag_markup.inline_keyboard for b in row if b.callback_data]
            assert "svc:renacc:77" in diag_cbs
            assert "acc:devices:77" in diag_cbs
            assert "menu:single_configs" in diag_cbs
            assert "menu:support" in diag_cbs


@pytest.mark.anyio
async def test_tma_deeplink_keyboards_clean_lifecycle_and_metrics_ui():
    """Expiry/alert keyboards build clean ?tab=shop&v= URLs, clean lifecycle notices delete previous msg, and UI files match."""
    from pathlib import Path

    from bot.services.alerts import _alert_keyboard
    from bot.services.expiry import _renew_keyboard
    from bot.services.menu import send_clean_user_notice
    from bot.web.cache import FastCache
    from bot.web.server import build_versioned_tma_url

    url = build_versioned_tma_url("https://app.example.com", "/app?tab=shop")
    assert url.startswith("https://app.example.com/app?tab=shop&v=")
    assert url.count("?") == 1

    kb_exp = _renew_keyboard("fa", 42, web_app_url="https://app.example.com")
    web_btns_exp = [b for row in kb_exp.inline_keyboard for b in row if getattr(b, "web_app", None)]
    assert len(web_btns_exp) == 1 and "tab=shop" in web_btns_exp[0].web_app.url

    kb_al = _alert_keyboard("fa", 42, web_app_url="https://app.example.com")
    web_btns_al = [b for row in kb_al.inline_keyboard for b in row if getattr(b, "web_app", None)]
    assert len(web_btns_al) == 1 and "tab=shop" in web_btns_al[0].web_app.url

    cache = FastCache()
    bot = MagicMock()
    bot.delete_message = AsyncMock()
    bot.send_message = AsyncMock(side_effect=[SimpleNamespace(message_id=101), SimpleNamespace(message_id=202)])
    await send_clean_user_notice(bot, 555, "msg1", cache=cache, cache_key="clean:expiry:555:42", clean_enabled=True)
    await send_clean_user_notice(bot, 555, "msg2", cache=cache, cache_key="clean:expiry:555:42", clean_enabled=True)
    bot.delete_message.assert_awaited_once_with(chat_id=555, message_id=101)
    assert await cache.get("clean:expiry:555:42") == 202

    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    assert 'data-act="generateRandomMetricsToken"' in admin_html
    assert 'data-act="copyMetricsToken"' in admin_html
    assert "window.generateRandomMetricsToken" in settings_js
    assert Path("deploy/prometheus.yml.example").is_file()
    assert Path("CHANGELOG.md").is_file()
    assert Path("CONTRIBUTING.md").is_file()
    assert Path(".github/ISSUE_TEMPLATE/bug_report.yml").is_file()

