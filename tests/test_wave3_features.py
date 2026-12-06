"""Comprehensive test suite for Wave 3 features (Freeze, Flash Sale, Upsell, BIN, Restore, Audit, RBAC, Metrics)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.db.models import (
    AdminLog,
    CardAutoInvoice,
    CryptoInvoice,
    Order,
    Service,
    User,
    Wallet,
)
from bot.db.repositories.admin_log_repo import AdminLogRepository
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.handlers.shop_purchase_views import prepare_bot_discounts
from bot.services.backup_export import create_database_backup
from bot.services.backup_restore import preview_database_backup
from bot.services.bank_bins import resolve_iranian_bank
from bot.services.promotions import (
    compute_contextual_upsell,
    compute_effective_plan_pricing,
    get_active_flash_sale,
)
from bot.services.rbac import (
    has_admin_permission,
    parse_admin_roles_json,
    required_scope_for_admin_path,
    resolve_admin_role,
)
from bot.web.cache import FastCache
from bot.web.server import create_web_app
from tests.test_tma_web import generate_valid_init_data

BOT_TOKEN = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"


def _make_settings(**overrides) -> SimpleNamespace:
    base = dict(
        BOT_TOKEN=BOT_TOKEN,
        ADMIN_IDS=[999001],
        WEB_TRUSTED_ORIGINS=[],
        TIMEZONE="Asia/Tehran",
        CARD_NUMBER="",
        CARD_HOLDER="",
        TOPUP_MIN_AMOUNT=10000,
        TOPUP_MAX_AMOUNT=50000000,
        EXPIRY_GRACE_DAYS=3,
        EXPIRY_REMIND_DAYS="3,1,0",
        ADMIN_TOPIC_TOPUPS=None,
        ADMIN_TOPIC_ORDERS=None,
        ADMIN_TOPIC_SUPPORT=None,
        ADMIN_TOPIC_ALERTS=None,
        ADMIN_TOPIC_REPORTS=None,
        ADMIN_TOPIC_NODES=None,
        ADMIN_TOPIC_CRYPTO=None,
        ADMIN_TOPIC_ERRORS=None,
        ADMIN_TOPIC_SMS_MANUAL=None,
        ADMIN_TOPIC_SMS_LOGS=None,
        CRYPTO_ENABLED=False,
        TON_WALLET_ADDRESS="",
        TON_RATE_TOMAN=200000,
        USDT_RATE_TOMAN=65000,
        BACKUP_PASSWORD="",
        SMS_WEBHOOK_SECRET="",
    )
    base.update(overrides)
    return SimpleNamespace(**base)


def _make_remnawave() -> MagicMock:
    rm = MagicMock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[])
    rm.get_all_panel_users = AsyncMock(return_value=[])
    rm.get_nodes = AsyncMock(return_value=[{"uuid": "n1", "name": "DE-1", "isConnected": True, "isDisabled": False}])
    rm.get_internal_squads = AsyncMock(return_value=[])
    rm.get_hwid_devices = AsyncMock(return_value=[])
    rm.get_hwid_stats = AsyncMock(return_value={})
    rm.get_infra_billing_nodes = AsyncMock(return_value=[])
    rm.get_user_hwid_devices = AsyncMock(return_value=[])
    rm.set_user_status = AsyncMock(return_value={"status": "DISABLED"})
    rm.update_user_subscription = AsyncMock(return_value={"status": "ACTIVE", "expireAt": "2027-01-01T00:00:00Z"})
    return rm


# ---------------------------------------------------------------------------
# 1. Iranian BIN Lookup + 2. Flash Sale + 3. Contextual Upsell
# ---------------------------------------------------------------------------

def test_iranian_bin_lookup() -> None:
    assert resolve_iranian_bank("6219-8610-1234-5678")["code"] == "blubank"
    assert resolve_iranian_bank("6219 8600 1234 5678")["code"] == "saman"
    assert resolve_iranian_bank("6037991122334455")["name_fa"] == "بانک ملی ایران"
    assert resolve_iranian_bank("6104 3377 8899 0011")["code"] == "mellat"
    assert resolve_iranian_bank("123") is None
    assert resolve_iranian_bank("4111111111111111") is None


def test_flash_sale_and_contextual_upsell() -> None:
    now = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    future_iso = (now + timedelta(hours=4)).isoformat()
    past_iso = (now - timedelta(minutes=5)).isoformat()

    active_cfg = SimpleNamespace(
        flash_sale_enabled=True,
        flash_sale_discount_pct=25,
        flash_sale_title="حراج شبانه",
        flash_sale_ends_at=future_iso,
        flash_sale_min_gb=50,
        timezone="UTC",
    )
    fs = get_active_flash_sale(active_cfg, now=now)
    assert fs["active"] is True
    assert fs["discount_percent"] == 25
    assert fs["seconds_left"] == 4 * 3600

    # Min GB threshold checked cleanly
    small = compute_effective_plan_pricing(100_000, 20, 10, fs)
    assert small["flash_discount_percent"] == 0
    assert small["sale_price"] == 90_000

    eligible = compute_effective_plan_pricing(200_000, 80, 10, fs, coupon_discount=15_000)
    # 200k -> -10% (20k) = 180k -> -25% flash (45k) = 135k -> -15k coupon = 120k
    assert eligible["loyalty_discount_amount"] == 20_000
    assert eligible["flash_discount_amount"] == 45_000
    assert eligible["sale_price"] == 135_000
    assert eligible["final_payable"] == 120_000

    expired_cfg = SimpleNamespace(
        flash_sale_enabled=True,
        flash_sale_discount_pct=25,
        flash_sale_title="Expired",
        flash_sale_ends_at=past_iso,
        flash_sale_min_gb=0,
        timezone="UTC",
    )
    assert get_active_flash_sale(expired_cfg, now=now)["active"] is False

    # Contextual Upsell triggers cleanly
    plans = [
        {"id": 1, "name": "Add 20GB", "traffic_gb": 20, "duration_days": 0, "price": 80_000},
        {"id": 2, "name": "Pro 100GB", "traffic_gb": 100, "duration_days": 30, "hwid_limit": 5, "price": 250_000},
    ]
    hi_usage = compute_contextual_upsell(
        {"status": "ACTIVE", "traffic_limit_gb": 50, "traffic_used_gb": 45, "days_left": 12},
        plans,
        lang="fa",
    )
    assert hi_usage and hi_usage["reason"] == "high_usage"
    assert hi_usage["plan"]["id"] == 1

    full_dev = compute_contextual_upsell(
        {"status": "ACTIVE", "traffic_limit_gb": 50, "traffic_used_gb": 10, "hwid_limit": 2, "devices": [{"hwid": "a"}, {"hwid": "b"}], "days_left": 10},
        plans,
        lang="en",
    )
    assert full_dev and full_dev["reason"] == "hwid_full"
    assert full_dev["plan"]["id"] == 2

    assert compute_contextual_upsell({"status": "ACTIVE", "traffic_limit_gb": 50, "traffic_used_gb": 10, "days_left": 15, "is_paused": False}, plans) is None
    assert compute_contextual_upsell({"status": "DISABLED", "is_paused": True, "traffic_limit_gb": 50, "traffic_used_gb": 49}, plans) is None


# ---------------------------------------------------------------------------
# 4. Subscription Freeze / Pause Lifecycle + Auto-Resume + Bot Integration
# ---------------------------------------------------------------------------

@pytest.mark.anyio
async def test_bot_discounts_include_flash_sale(session_factory) -> None:
    future_iso = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    async with session_factory() as session:
        session.add(User(telegram_id=71002, username="flashbot", language="fa"))
        repo = AppSettingRepository(session)
        await repo.set("flash_sale_enabled", "1")
        await repo.set("flash_sale_discount_pct", "20")
        await repo.set("flash_sale_min_gb", "10")
        await repo.set("flash_sale_ends_at", future_iso)
        await session.commit()

        auto_disc, total_disc = await prepare_bot_discounts(
            session, 71002, base_price=100_000, coupon_discount=5_000, traffic_gb=30
        )
        assert auto_disc == 20_000
        assert total_disc == 25_000


# ---------------------------------------------------------------------------
# 5. RBAC, Audit Log Explorer, Dry-Run Backup Preview/Restore, /health, /metrics
# ---------------------------------------------------------------------------

def test_rbac_unit_rules() -> None:
    parsed = parse_admin_roles_json('{"111": "FINANCE", "222": "support", "bad": "finance", "333": "hacker"}')
    assert parsed == {"111": "finance", "222": "support"}

    # .env ADMIN_IDS cannot be downgraded by DB mapping
    assert resolve_admin_role(111, env_admin_ids=[111], delegated_roles={"111": "support"}) == "superadmin"
    assert resolve_admin_role(111, env_admin_ids=[999], delegated_roles=parsed) == "finance"
    assert resolve_admin_role(555, env_admin_ids=[999], delegated_roles=parsed) is None

    assert has_admin_permission("finance", "topups") is True
    assert has_admin_permission("finance", "tickets") is False
    assert has_admin_permission("support", "tickets") is True
    assert has_admin_permission("support", "wallet") is False
    assert has_admin_permission("support", "superadmin_only") is False

    assert required_scope_for_admin_path("/api/admin/settings", "POST") == "superadmin_only"
    assert required_scope_for_admin_path("/api/admin/topups", "GET") == "topups"
    assert required_scope_for_admin_path("/api/admin/logs", "GET") == "logs"


@pytest.mark.anyio
async def test_wave3_web_apis_rbac_audit_restore_freeze_health_metrics(session_factory, tmp_path) -> None:
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=999001, username="super", language="fa"),
            User(telegram_id=888001, username="fin_admin", language="fa"),
            User(telegram_id=888002, username="sup_admin", language="fa"),
            User(telegram_id=777001, username="cust_user", phone_number="09120000000", language="fa"),
            Wallet(telegram_id=777001, balance=150_000),
            Service(id=10, name="Gold 50GB", price=100_000, duration_days=30, traffic_gb=50, is_active=True),
        ])
        await session.flush()
        session.add_all([
            AdminLog(admin_id=999001, action="topup_approve", detail="approved #1 for user 777001", target_user_id=777001),
            AdminLog(admin_id=888002, action="modify_user", detail="extended user 777001", target_user_id=777001),
            CardAutoInvoice(
                invoice_uuid="inv-m-1", telegram_id=777001, base_amount=50000, exact_amount=50123,
                exact_rial=501230, card_number="6219861900001111", card_holder="Test", status="paid",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ),
            CryptoInvoice(
                telegram_id=777001, amount_toman=100000, amount_ton="0.5", nanotons=500000000,
                currency="TON", comment="C1", pay_address="EQTEST", status="pending",
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
            ),
        ])
        repo = AppSettingRepository(session)
        await repo.set("admin_roles_json", json.dumps({"888001": "finance", "888002": "support"}))
        await repo.set("metrics_token", "secret-prom-token-123")
        await repo.set("card_number", "6219861912345678")
        await session.commit()

        # Backup export & dry-run preview verify counts & totals
        bkp_path = await create_database_backup(session, out_dir=tmp_path)
        preview = await preview_database_backup(bkp_path)
        assert preview["counts"]["users"] == 4
        assert "subscription_freezes" not in preview["counts"]
        assert preview["total_wallet_toman"] == 150_000

    remnawave = _make_remnawave()
    future_exp = (datetime.now(timezone.utc) + timedelta(days=12)).isoformat()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[{
        "id": 601,
        "username": "cust601",
        "status": "ACTIVE",
        "expireAt": future_exp,
        "trafficLimitBytes": 50 * (1024 ** 3),
        "usedTrafficBytes": 5 * (1024 ** 3),
        "userTraffic": {"usedTrafficBytes": 5 * (1024 ** 3)},
    }])

    cache = FastCache()
    await cache.set("health:subsys:remnawave_snapshot", {"ok": True}, ttl_seconds=60)
    bot_mock = SimpleNamespace(_me=SimpleNamespace(username="remna_test_bot"), send_message=AsyncMock())
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=remnawave,
        settings=_make_settings(),
        cache=cache,
    )

    h_super = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 999001, "first_name": "Super"})}
    h_fin = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 888001, "first_name": "Fin"})}
    h_sup = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 888002, "first_name": "Sup"})}
    h_user = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 777001, "first_name": "Cust"})}

    async with TestClient(TestServer(app)) as client:
        # 1. /health upgraded readiness probe
        resp_health = await client.get("/health")
        assert resp_health.status == 200
        h_json = await resp_health.json()
        assert h_json["status"] == "ok"
        assert h_json["db"]["status"] == "ok"
        assert h_json["watchers"]["remnawave_snapshot"] is True

        # 2. /metrics fail-closed token auth + Prometheus payload
        assert (await client.get("/metrics")).status == 403
        assert (await client.get("/metrics", headers={"Authorization": "Bearer wrong"})).status == 403
        resp_metrics = await client.get("/metrics", headers={"Authorization": "Bearer secret-prom-token-123"})
        assert resp_metrics.status == 200
        m_text = await resp_metrics.text()
        assert "remnabot_db_up 1" in m_text
        assert "remnabot_panel_nodes_online 1" in m_text
        assert 'remnabot_invoice_funnel_total{channel="card_auto",status="paid"} 1' in m_text
        assert 'remnabot_watcher_up{name="remnawave_snapshot"} 1' in m_text

        # 3. RBAC enforcement across Finance / Support / Superadmin / Regular User
        assert (await client.get("/api/admin/logs", headers=h_user)).status == 403
        assert (await client.get("/api/admin/topups", headers=h_fin)).status == 200
        assert (await client.get("/api/admin/topups", headers=h_sup)).status == 403
        assert (await client.get("/api/admin/settings", headers=h_fin)).status == 403
        assert (await client.get("/api/admin/settings", headers=h_sup)).status == 403
        assert (await client.get("/api/admin/settings", headers=h_super)).status == 200

        # /api/user/me carries role & topup_info carries BIN metadata
        me_fin = await (await client.get("/api/user/me?mode=fast", headers=h_fin)).json()
        assert me_fin["data"]["user"]["is_admin"] is True
        assert me_fin["data"]["user"]["admin_role"] == "finance"

        topup_cfg = await (await client.get("/api/user/topup_info", headers=h_user)).json()
        assert topup_cfg["card_bank_info"]["code"] == "blubank"

        # 4. Audit Log Explorer filters & search (API + Repository)
        async with session_factory() as log_sess:
            repo_rows, repo_total, repo_acts = await AdminLogRepository(log_sess).search_logs(query="777001")
            assert repo_total == 2 and len(repo_rows) == 2 and "modify_user" in repo_acts
        logs_resp = await client.get("/api/admin/logs?action=topup_approve&q=777001", headers=h_fin)
        assert logs_resp.status == 200
        logs_data = await logs_resp.json()
        assert logs_data["total"] == 1
        assert logs_data["logs"][0]["action"] == "topup_approve"
        assert {"topup_approve", "modify_user"} <= set(logs_data["actions"])

        # 5. Dry-Run Backup Preview & Restore endpoints (RBAC + multipart)
        form = aiohttp.FormData()
        form.add_field("file", bkp_path.read_bytes(), filename="backup.json", content_type="application/json")
        assert (await client.post("/api/admin/backup/preview", data=form, headers=h_fin)).status == 403

        form2 = aiohttp.FormData()
        form2.add_field("file", bkp_path.read_bytes(), filename="backup.json", content_type="application/json")
        prev_resp = await client.post("/api/admin/backup/preview", data=form2, headers=h_super)
        assert prev_resp.status == 200
        prev_json = await prev_resp.json()
        assert prev_json["preview"]["total_wallet_toman"] == 150_000
        assert "subscription_freezes" not in prev_json["preview"]["counts"]

        # 6. Removed user freeze endpoint must return 404
        fr_pause = await client.post("/api/user/subscription/freeze", json={"account_id": 601, "action": "pause"}, headers=h_user)
        assert fr_pause.status in (404, 405)


@pytest.mark.anyio
async def test_single_user_delete_rbac_sha256_and_admin_ui_contracts(session_factory) -> None:
    """Verify single-user delete API/RBAC, zero sha1 usage, and updated Admin UI/modal contracts."""
    from sqlalchemy import select

    assert required_scope_for_admin_path("/api/admin/user/delete", "POST") == "users"

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=999001, username="super", language="fa"),
            User(telegram_id=888001, username="fin_admin", language="fa"),
            User(telegram_id=888002, username="sup_admin", language="fa"),
            User(telegram_id=777001, username="cust_user", language="fa"),
            Wallet(telegram_id=777001, balance=120_000),
            Service(id=10, name="Gold 50GB", price=100_000, duration_days=30, traffic_gb=50, is_active=True),
        ])
        await session.flush()
        session.add_all([
            Order(telegram_id=777001, service_id=10, service_name="Gold 50GB", amount=100_000, duration_days=30, traffic_gb=50),
            CardAutoInvoice(
                invoice_uuid="inv-del-1", telegram_id=777001, base_amount=50000, exact_amount=50111,
                exact_rial=501110, card_number="6219861900001111", card_holder="Test", status="pending",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            ),
            CryptoInvoice(
                telegram_id=777001, amount_toman=100000, amount_ton="0.5", nanotons=500000000,
                currency="TON", comment="DEL1", pay_address="EQTEST", status="pending",
                expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
            ),
        ])
        await AppSettingRepository(session).set(
            "admin_roles_json", json.dumps({"888001": "finance", "888002": "support"})
        )
        await session.commit()

    remnawave = _make_remnawave()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[{"id": 601, "username": "cust601", "status": "ACTIVE"}])
    remnawave.delete_user = AsyncMock(return_value=True)

    app = create_web_app(
        bot=SimpleNamespace(_me=SimpleNamespace(username="remna_test_bot"), send_message=AsyncMock()),
        session_factory=session_factory,
        remnawave=remnawave,
        settings=_make_settings(),
        cache=FastCache(),
    )
    h_super = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 999001, "first_name": "Super"})}
    h_fin = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 888001, "first_name": "Fin"})}
    h_sup = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 888002, "first_name": "Sup"})}
    h_user = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 777001, "first_name": "Cust"})}

    async with TestClient(TestServer(app)) as client:
        assert (await client.post("/api/admin/user/delete", json={"telegram_id": 777001}, headers=h_user)).status == 403
        assert (await client.post("/api/admin/user/delete", json={"telegram_id": 777001}, headers=h_fin)).status == 403
        assert (await client.post("/api/admin/user/delete", json={"telegram_id": 999001}, headers=h_super)).status == 400

        remnawave.get_users_by_telegram_id = AsyncMock(return_value=[])
        assert (await client.post("/api/admin/user/delete", json={"telegram_id": 555999}, headers=h_sup)).status == 404

        remnawave.get_users_by_telegram_id = AsyncMock(return_value=[{"id": 601, "username": "cust601", "status": "ACTIVE"}])
        del_resp = await client.post("/api/admin/user/delete", json={"telegram_id": 777001}, headers=h_sup)
        assert del_resp.status == 200
        del_data = await del_resp.json()
        assert del_data["ok"] is True
        assert del_data["deleted_panel_accounts"] == 1
        remnawave.delete_user.assert_awaited_once_with(601)

        # Bot-only user deletion leaves panel accounts untouched and wipes bot DB records
        session_factory_u2 = session_factory
        async with session_factory_u2() as s2:
            s2.add(User(telegram_id=777002, username="bot_only_cust", full_name="Bot Only"))
            await s2.commit()
        remnawave.delete_user.reset_mock()
        bot_only_resp = await client.post(
            "/api/admin/user/delete",
            json={"telegram_id": 777002, "delete_panel": False},
            headers=h_sup,
        )
        assert bot_only_resp.status == 200
        bot_only_data = await bot_only_resp.json()
        assert bot_only_data["ok"] is True and bot_only_data["deleted_from_panel"] is False
        remnawave.delete_user.assert_not_awaited()

    async with session_factory() as verify_sess:
        assert (await verify_sess.execute(select(User).where(User.telegram_id == 777001))).scalar_one_or_none() is None
        assert (await verify_sess.execute(select(Wallet).where(Wallet.telegram_id == 777001))).scalar_one_or_none() is None
        assert (await verify_sess.execute(select(Order).where(Order.telegram_id == 777001))).scalar_one_or_none() is None
        log_row = (await verify_sess.execute(select(AdminLog).where(AdminLog.action == "delete_user", AdminLog.target_user_id == 777001))).scalar_one_or_none()
        assert log_row is not None

    # Security: no hashlib.sha1 anywhere under bot/
    for py_path in Path("bot").rglob("*.py"):
        assert "hashlib.sha1" not in py_path.read_text(encoding="utf-8"), f"Found sha1 in {py_path}"

    # UI / Modal structural contracts
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    settings_modals = Path("bot/web/templates/partials/admin/settings_ops_modals.html").read_text(encoding="utf-8")
    users_modals = Path("bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")

    assert "(RBAC)" not in admin_html
    assert 'id="adminSubAdminRoleModal"' in settings_modals
    assert 'data-act="adminActions.openSubAdminRoleModal" data-arg="support"' in admin_html
    assert 'data-act="adminActions.openSubAdminRoleModal" data-arg="finance"' in admin_html
    assert 'data-act="adminActions.openSubAdminRoleModal" data-arg="superadmin"' in admin_html
    assert admin_html.index('data-arg="superadmin"') < admin_html.index('data-arg="support"')
    assert "ادمین‌های .env همیشه مدیرکل هستند" not in admin_html
    assert "جزئیات و نقش" not in admin_html
    assert 'id="adminRbacAddTid"' not in admin_html
    assert 'badge-optional">اختیاری</span>' in admin_html
    assert "(TxID Verifier)" not in admin_html
    assert "تنظیمات حراج" in admin_html and 'aria-label="تنظیمات حراج"' in admin_html
    assert admin_html.index('id="overviewSubtabContent_traffic"') < admin_html.index('id="openBroadcastModalBtn"')
    assert settings_modals.index('id="subAdminRoleTab_superadmin"') < settings_modals.index('id="subAdminRoleTab_support"')
    assert settings_modals.index('assignDirectSubAdminFromModal') < settings_modals.index('id="subAdminRoleDirectTidInput"')
    assert 'stepFlashSaleField' in settings_modals and '<input type="date"' not in settings_modals
    assert 'id="deleteUserModal"' in users_modals and 'id="deleteUserAlsoPanelChk"' in users_modals

    wallet_modals = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    assert wallet_modals.index('id="copyTonCommentBtn"') < wallet_modals.index('id="cryptoComment"')
    assert 'data-tc-wallet="tonkeeper"' not in wallet_modals
    assert 'id="topupEstimatePreviewText" dir="ltr"' in wallet_modals
    assert "در کادر بالا وارد نمایید" in wallet_modals and "در کادر زیر وارد نمایید" not in wallet_modals

    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    acc_js = Path("bot/web/static/js/app_account_tools.js").read_text(encoding="utf-8")
    assert "bidi-isolate num-bidi\">+${minTrafficText}" in shop_js
    assert "dEl.classList.add('hidden')" in wallet_js
    assert "ipv6: 'IPv6'" in acc_js and "vless: 'WS'" in acc_js
    assert 'placeholder="Backup password"' in settings_modals
    assert 'bidi-isolate font-sans">.json</span>' in settings_modals
    assert 'bidi-isolate font-sans">.zip</span>' in settings_modals
    assert '<select id="auditLogActionFilter"' not in settings_modals
    assert 'id="auditLogActionPickerModal"' in settings_modals
    assert 'id="auditLogDetailModal"' in settings_modals
    assert settings_modals.index('id="auditLogNextBtn"') < settings_modals.index('id="auditLogPrevBtn"')
    assert 'id="auditLogsTotalBadge"' in settings_modals and ">در حال دریافت...<" not in settings_modals
    assert admin_html.count("text-justify") >= 4
    assert "بروزرسانی خودکار نرخ‌های کریپتو/تتر هر 30 دقیقه" in admin_html
    assert "محافظ ضدجهش" not in admin_html
    assert "(Anti-Spike Guard %)" not in admin_html
    assert "سقف تغییر مجاز در هر چرخه</label>" in admin_html
    assert 'id="flashSaleEndsAtTriggerBtn"' in admin_html and 'id="flashSaleExpiryModal"' in settings_modals
    assert 'id="userProfModalDeleteBtn"' in users_modals


@pytest.mark.anyio
async def test_admin_dashboard_subtabs_user_sort_and_plans_bulk_toggle(session_factory) -> None:
    """Verify user sorting (balance/usage/expiry), plans flash_sale+bulk-toggle, and Overview/Users/Services UX."""
    from sqlalchemy import select

    now_utc = datetime.now(timezone.utc)
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=999001, username="super", language="fa"),
            User(telegram_id=888001, username="fin_admin", language="fa"),
            User(telegram_id=888002, username="sup_admin", language="fa"),
            User(telegram_id=777010, username="u_low_bal", language="fa"),
            User(telegram_id=777020, username="u_high_bal", language="fa"),
        ])
        await session.flush()
        session.add_all([
            Wallet(telegram_id=777010, balance=40_000),
            Wallet(telegram_id=777020, balance=300_000),
            Service(id=21, name="Full 30G", price=80_000, duration_days=30, traffic_gb=30, is_active=True, badge="popular"),
            Service(id=22, name="Time +15d", price=30_000, duration_days=15, traffic_gb=0, is_active=True, badge="time"),
            Service(id=23, name="Traffic +10G", price=25_000, duration_days=0, traffic_gb=10, is_active=False, badge="traffic"),
        ])
        repo = AppSettingRepository(session)
        await repo.set("admin_roles_json", json.dumps({"888001": "finance", "888002": "support"}))
        await repo.set("flash_sale_enabled", "1")
        await repo.set("flash_sale_discount_pct", "25")
        await repo.set("flash_sale_title", "Autumn Flash")
        await repo.set("flash_sale_min_gb", "20")
        await repo.set("flash_sale_ends_at", (now_utc + timedelta(hours=6)).isoformat())
        await session.commit()

    remnawave = _make_remnawave()
    panel_rows = [
        {
            "id": 910, "telegramId": 777010, "username": "panel_u10", "status": "ACTIVE",
            "expireAt": (now_utc + timedelta(days=2)).isoformat(),
            "trafficLimitBytes": 50 * (1024 ** 3), "usedTrafficBytes": 42 * (1024 ** 3),
        },
        {
            "id": 920, "telegramId": 777020, "username": "panel_u20", "status": "ACTIVE",
            "expireAt": (now_utc + timedelta(days=20)).isoformat(),
            "trafficLimitBytes": 50 * (1024 ** 3), "usedTrafficBytes": 5 * (1024 ** 3),
        },
    ]
    remnawave.get_all_panel_users = AsyncMock(return_value=panel_rows)

    app = create_web_app(
        bot=SimpleNamespace(_me=SimpleNamespace(username="remna_test_bot"), send_message=AsyncMock()),
        session_factory=session_factory,
        remnawave=remnawave,
        settings=_make_settings(),
        cache=FastCache(),
    )
    h_fin = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 888001, "first_name": "Fin"})}
    h_sup = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 888002, "first_name": "Sup"})}

    async with TestClient(TestServer(app)) as client:
        # 1. Users sort=balance puts 777020 (300k) first + includes panel username
        r_bal = await client.get("/api/admin/users?sort=balance", headers=h_sup)
        assert r_bal.status == 200
        u_bal = (await r_bal.json())["users"]
        assert u_bal[0]["telegram_id"] == 777020
        assert u_bal[0]["panel_account"]["username"] == "panel_u20"

        # 2. Users sort=usage puts 777010 (42GB) first
        r_use = await client.get("/api/admin/users?sort=usage", headers=h_sup)
        assert r_use.status == 200
        assert (await r_use.json())["users"][0]["telegram_id"] == 777010

        # 3. Users sort=expiry puts 777010 (2 days left) first
        r_exp = await client.get("/api/admin/users?sort=expiry", headers=h_sup)
        assert r_exp.status == 200
        assert (await r_exp.json())["users"][0]["telegram_id"] == 777010

        # 4. GET /api/admin/plans carries active flash_sale summary
        r_plans = await client.get("/api/admin/plans", headers=h_fin)
        assert r_plans.status == 200
        plans_json = await r_plans.json()
        assert plans_json["flash_sale"]["discount_percent"] == 25
        assert plans_json["flash_sale"]["title"] == "Autumn Flash"

        # 5. POST /api/admin/plan/bulk-toggle enforces plans RBAC & toggles category
        assert (await client.post("/api/admin/plan/bulk-toggle", json={"category": "full", "is_active": False}, headers=h_sup)).status == 403
        r_bulk = await client.post("/api/admin/plan/bulk-toggle", json={"category": "full", "is_active": False}, headers=h_fin)
        assert r_bulk.status == 200
        assert (await r_bulk.json())["changed_count"] == 1

    async with session_factory() as sess:
        svc_full = (await sess.execute(select(Service).where(Service.id == 21))).scalar_one()
        svc_time = (await sess.execute(select(Service).where(Service.id == 22))).scalar_one()
        assert svc_full.is_active is False
        assert svc_time.is_active is True

    # 6. Admin HTML & Modals UI/UX contracts
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    users_modals = Path("bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")
    overview_slice = admin_html[admin_html.index('id="tab-admin-overview"'):admin_html.index('id="tab-admin-users"')]

    assert "bg-slate-800/80" not in overview_slice
    assert 'id="overviewSubtabBtn_sales"' in overview_slice
    assert 'id="overviewSubtabBtn_users"' in overview_slice
    assert 'id="overviewSubtabBtn_traffic"' in overview_slice
    assert 'id="overviewSubtabContent_sales"' in overview_slice
    assert 'data-sort="usage"' in admin_html and 'data-sort="expiry"' in admin_html and 'data-sort="balance"' in admin_html
    assert 'id="plansFlashSaleBanner"' in admin_html
    assert 'id="planCountBadge_full"' in admin_html and 'id="adminPlansBulkBar"' in admin_html
    assert 'id="userProfModalServiceCard"' in users_modals and 'openModifyFromProfile' not in users_modals


@pytest.mark.anyio
async def test_round4_disabled_filter_mobile_backup_and_openwrt_gatygo(session_factory, tmp_path) -> None:
    """Verify DISABLED users filter, JSON base64 backup preview, OpenWrt/gatygo release sync, and UI polish contracts."""
    import base64

    from bot.handlers.guide import APP_DISPLAY_NAMES, PLATFORMS
    from bot.locales.texts import t
    from bot.web.admin_infra_ssl_releases import GITHUB_REPOS, _extract_github_downloads

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=999001, username="super_admin", language="fa"),
            User(telegram_id=777101, username="u_active", full_name="Active User", language="fa"),
            User(telegram_id=777102, username="u_disabled", full_name="Disabled User", language="fa"),
            User(telegram_id=777103, username="u_expired", full_name="Expired User", language="fa"),
            Wallet(telegram_id=777102, balance=45_000),
        ])
        await session.commit()

    panel_users = [
        {"telegramId": 777101, "username": "u_active", "status": "ACTIVE", "usedTrafficBytes": 0, "trafficLimitBytes": 10 * 1024**3},
        {"telegramId": 777102, "username": "u_disabled", "status": "DISABLED", "usedTrafficBytes": 0, "trafficLimitBytes": 10 * 1024**3},
        {"telegramId": 777103, "username": "u_expired", "status": "EXPIRED", "usedTrafficBytes": 0, "trafficLimitBytes": 10 * 1024**3},
    ]

    remnawave = _make_remnawave()
    remnawave.get_all_panel_users = AsyncMock(return_value=panel_users)
    remnawave.get_all_online_users = AsyncMock(return_value=[])

    async with session_factory() as sess:
        bkp_path = await create_database_backup(sess, out_dir=tmp_path)

    bot_mock = SimpleNamespace(_me=SimpleNamespace(username="remna_test_bot"), send_message=AsyncMock())
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=remnawave,
        settings=_make_settings(),
        cache=FastCache(),
    )

    h_super = {"X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 999001, "first_name": "Super"})}

    async with TestClient(TestServer(app)) as client:
        # 1. Users DISABLED filter returns only 777102
        r_dis = await client.get("/api/admin/users?filter=disabled", headers=h_super)
        assert r_dis.status == 200
        d_dis = await r_dis.json()
        assert [u["telegram_id"] for u in d_dis["users"]] == [777102]
        assert d_dis["users"][0]["is_disabled"] is True

        # 2. JSON base64 Dry-Run Backup Preview (mobile WebView crash-safe payload)
        bkp_b64 = base64.b64encode(bkp_path.read_bytes()).decode("ascii")
        r_prev = await client.post(
            "/api/admin/backup/preview",
            json={"filename": "backup.json", "file_b64": bkp_b64, "replace_existing": True},
            headers=h_super,
        )
        assert r_prev.status == 200
        p_json = await r_prev.json()
        assert p_json["ok"] is True
        assert p_json["preview"]["total_wallet_toman"] == 45_000

    # 3. OpenWrt + gatygo backend GitHub release asset classification & guide registration
    assert GITHUB_REPOS.get("gatygo") == "id-filatov/gatygo"
    gatygo_dl = _extract_github_downloads(
        "gatygo",
        [
            {"name": "gatygo-20261125.1231-r1.apk", "browser_download_url": "https://example.com/gatygo.apk"},
            {"name": "luci-app-gatygo-20261125.1231-r1.apk", "browser_download_url": "https://example.com/luci-app-gatygo.apk"},
        ],
    )
    assert "android" not in gatygo_dl
    assert gatygo_dl["openwrt"]["url"] == "https://example.com/gatygo.apk"
    assert gatygo_dl["openwrt"]["extra_url"] == "https://example.com/luci-app-gatygo.apk"
    assert APP_DISPLAY_NAMES.get("gatygo") == "gatygo" and "openwrt" in PLATFORMS
    assert "OpenWrt" in t("en", "btn_platform_openwrt") and "OpenWrt" in t("fa", "btn_platform_openwrt")

    # 4. UI / static assets / JS contracts for round 4 fixes
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    users_modals = Path("bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")
    tab_nodes = Path("bot/web/templates/partials/admin/tab_nodes.html").read_text(encoding="utf-8")
    acct_modals = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    admin_plans_js = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")
    admin_panel_js = Path("bot/web/static/js/admin_panel.js").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    admin_github_js = Path("bot/web/static/js/admin_github_sync.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    i18n_js = Path("bot/web/static/js/i18n.js").read_text(encoding="utf-8")

    assert 'data-filter="disabled"' in admin_html
    assert "بروزرسانی خودکار و مدیریت نسخه‌ها و لینک‌ها از GitHub" not in admin_html
    assert 'id="adminAppTab_openwrt"' in admin_html and 'id="adminAppsPane_openwrt"' in admin_html
    hero_slice = users_modals[users_modals.find("Hero Identity Box"):users_modals.find("<!-- Details Grid -->")]
    assert 'dir="ltr"' in hero_slice
    assert users_modals.find('id="userProfModalAvatar"') < users_modals.find('id="userProfModalOnlineDot"') < users_modals.find('id="userProfModalFullName"')
    assert "w-7 h-7 rounded-xl card-inset border border-card-border" not in admin_plans_js
    assert "squadBadge" not in admin_panel_js and "بجز" not in admin_panel_js
    assert admin_panel_js.find("SNI:") < admin_panel_js.find("${tags.length")
    assert 'id="restartAllNodesBtn"' in tab_nodes and "ریستارت همه" not in tab_nodes
    assert "پایان حراج:" not in shop_js and "پایان فروش:" in shop_js
    assert "_buildBackupPayload" in admin_settings_js and "onBackupRestoreFileSelected" in admin_settings_js
    assert "openwrt:" in admin_settings_js and "gatygo:" in admin_settings_js
    assert "openwrt:" in admin_github_js and 'data-os="openwrt"' in acct_modals
    assert "openwrt:" in app_js and "gatygo" in app_js and "os_openwrt:" in i18n_js
    assert Path("bot/web/static/img/apps/gatygo.svg").exists()
    assert Path("bot/web/static/img/icons/router.svg").exists()


@pytest.mark.anyio
async def test_round5_hourly_country_budget_restart_modal_users_cards_lightbox_and_apps(session_factory) -> None:
    """Verify user vs admin hourly country attribution, neutral restart button/modal, 3x2 user cards, lightbox nav, and round 6 UI polish."""
    from datetime import datetime, timezone
    from zoneinfo import ZoneInfo

    from bot.db.repositories.traffic_snapshot_repo import TrafficSnapshotRepository
    from bot.handlers.guide import APP_DISPLAY_NAMES, PLATFORMS
    from bot.web.admin_infra_ssl_releases import (
        APPSTORE_IDS,
        GITHUB_REPOS,
        _extract_github_downloads,
    )
    from bot.web.admin_overview_charts import _calc_hourly_distribution
    from bot.web.user_subscription_detail import calc_usage_curves

    # 1. Restored cluster-hourly dominant server attribution with plausibility filter (rejects 62KB TR noise,
    # preserves valid multi-country cluster hour transitions) + admin panel hourly bar flags.

    tz = ZoneInfo("Asia/Tehran")
    now_local = datetime(2026, 12, 4, 15, 0, tzinfo=tz)
    snap_13 = SimpleNamespace(
        timestamp=datetime(2026, 12, 4, 13, 0, tzinfo=tz).astimezone(timezone.utc),
        delta_bytes=350 * (1024**2),
        top_country_code="TR",
    )
    snap_11 = SimpleNamespace(
        timestamp=datetime(2026, 12, 4, 11, 0, tzinfo=tz).astimezone(timezone.utc),
        delta_bytes=200 * (1024**2),
        top_country_code="NL",
    )
    today_bd = [
        {"country_code": "NL", "total_bytes": int(2.35 * (1024**3)), "total_gb": 2.35},
        {"country_code": "TR", "total_bytes": 62_115, "total_gb": 0.0},
    ]
    curves = calc_usage_curves(
        primary={},
        devices=[],
        traffic={},
        used_bytes=int(2.35 * (1024**3)),
        today_used_gb=0.55,
        week_used_gb=2.35,
        panel_user_id=1,
        source_breakdown=today_bd,
        snapshots_24h=[snap_11, snap_13],
        now_dt=now_local,
        tz_name="Asia/Tehran",
        today_breakdown=today_bd,
    )
    assert curves["hourly_usage"]["countries"][6] == "NL"
    assert curves["hourly_usage"]["hourly_countries_24"][13] == "NL"

    # When user has substantial traffic in DE (>= 35% of bucket), hour-level cluster transition is preserved
    de_nl_bd = [
        {"country_code": "NL", "total_bytes": int(1.5 * (1024**3)), "total_gb": 1.5},
        {"country_code": "DE", "total_bytes": int(0.8 * (1024**3)), "total_gb": 0.8},
    ]
    snap_de = SimpleNamespace(
        timestamp=datetime(2026, 12, 4, 13, 0, tzinfo=tz).astimezone(timezone.utc),
        delta_bytes=350 * (1024**2),
        top_country_code="DE",
    )
    curves_multi = calc_usage_curves(
        primary={},
        devices=[],
        traffic={},
        used_bytes=int(2.3 * (1024**3)),
        today_used_gb=0.55,
        week_used_gb=2.3,
        panel_user_id=1,
        source_breakdown=de_nl_bd,
        snapshots_24h=[snap_11, snap_de],
        now_dt=now_local,
        tz_name="Asia/Tehran",
        today_breakdown=de_nl_bd,
    )
    assert curves_multi["hourly_usage"]["countries"][6] == "DE"

    # Admin overview hourly distribution exposes cluster-wide today_countries & yesterday_countries
    async with session_factory() as session:
        t_repo = TrafficSnapshotRepository(session)
        await t_repo.record_snapshot(
            timestamp=datetime(2026, 12, 4, 13, 0, tzinfo=tz).astimezone(timezone.utc),
            total_bytes=2 * (1024**3),
            delta_bytes=2 * (1024**3),
            top_country_code="TR",
        )
        await session.commit()
        admin_hd = await _calc_hourly_distribution(session, now_local.astimezone(timezone.utc))
    assert admin_hd["today_countries"][13] == "TR"
    assert len(admin_hd["today_countries"]) == 24
    assert len(admin_hd["yesterday_countries"]) == 24

    # 2. Restart modal hides "همه سرورهای خوشه" and #restartAllNodesBtn uses neutral card border
    tab_nodes = Path("bot/web/templates/partials/admin/tab_nodes.html").read_text(encoding="utf-8")
    nodes_modals = Path("bot/web/templates/partials/admin/nodes_infra_modals.html").read_text(encoding="utf-8")
    admin_nodes_js = Path("bot/web/static/js/admin_nodes.js").read_text(encoding="utf-8")
    restart_btn = tab_nodes[tab_nodes.find('id="restartAllNodesBtn"'):tab_nodes.find("</button>", tab_nodes.find('id="restartAllNodesBtn"'))]
    assert "همه سرورهای خوشه" not in tab_nodes
    assert "border-amber-500" not in restart_btn and "border-card-border" in restart_btn
    assert 'id="restartNodeTargetSep"' in nodes_modals
    assert "isAllTarget = nodeUuid === '__ALL__'" in admin_nodes_js

    # 3. User card 3x2 grid order, named حذف button, and "تا" expiry label
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    assert "`تا ${expireJalali}`" in admin_users_js and "`انقضا: ${expireJalali}`" not in admin_users_js
    btns_slice = admin_users_js[admin_users_js.find("Quick Action Buttons:"):admin_users_js.find("if (typeof window.hydrateAuthAvatars")]
    assert btns_slice.count("grid grid-cols-3") == 2
    assert btns_slice.find("لینک ساب") < btns_slice.find("حجم و تمدید") < btns_slice.find("موجودی")
    assert btns_slice.find("دستگاه‌ها") < btns_slice.find("مسدود") < btns_slice.find(">حذف<")

    # 4. Media lightbox prev/next gallery controls + Anywhere, RabbitHole, Stash, Flowvy assets & releases
    acct_modals = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    assert 'id="mediaLightboxPrevBtn"' in acct_modals and 'id="mediaLightboxNextBtn"' in acct_modals and 'id="mediaLightboxCounter"' in acct_modals
    assert "window.stepMediaLightbox = stepMediaLightbox" in app_js

    assert GITHUB_REPOS.get("anywhere") == "NodePassProject/Anywhere"
    assert GITHUB_REPOS.get("flowvy") == "flowvy/desktop"
    for app_id, store_id in (("anywhere", "6758235178"), ("rabbithole", "6683309629"), ("stash", "1596063349")):
        assert APPSTORE_IDS.get(app_id) == store_id
    flowvy_dl = _extract_github_downloads(
        "flowvy",
        [{"name": "Flowvy_x64.deb", "browser_download_url": "https://example.com/Flowvy_x64.deb"}],
    )
    assert flowvy_dl["linux"]["url"] == "https://example.com/Flowvy_x64.deb"

    for slug in ("anywhere", "rabbithole", "stash", "flowvy"):
        assert Path(f"bot/web/static/img/apps/{slug}.png").exists()
        assert Path(f"bot/web/static/img/apps/{slug}.webp").exists()
        assert slug in APP_DISPLAY_NAMES
        assert slug in app_js and slug in admin_settings_js
    assert any(name == "Flowvy" for name, _ in PLATFORMS["linux"][1])
    assert any(name == "RabbitHole" for name, _ in PLATFORMS["macos"][1])
    assert any(name == "Anywhere" for name, _ in PLATFORMS["tv"][1])

    # 5. Reversed lightbox prev/next order, GitHub sync scroll-right, Settings UI & Hosts card spacing, Admin hourly bar flags
    lb_nav = acct_modals[acct_modals.find('id="mediaLightboxNav"'):acct_modals.find("</div>", acct_modals.find('id="mediaLightboxNav"'))]
    assert lb_nav.find('id="mediaLightboxNextBtn"') < lb_nav.find('id="mediaLightboxCounter"') < lb_nav.find('id="mediaLightboxPrevBtn"')
    assert "stepMediaLightbox(1)" in app_js and "stepMediaLightbox(-1)" in app_js

    settings_ops = Path("bot/web/templates/partials/admin/settings_ops_modals.html").read_text(encoding="utf-8")
    sync_line = settings_ops[settings_ops.find('id="githubAppSyncListContainer"'):settings_ops.find(">", settings_ops.find('id="githubAppSyncListContainer"'))]
    assert "scroll-right" in sync_line

    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    sup_idx = admin_html.find("چت پشتیبانی درون ربات")
    sup_wrap = admin_html[sup_idx - 160:sup_idx]
    assert "border-t border-[var(--card-border)]" not in sup_wrap

    pub_idx = admin_html.find('id="settingPublicStatusChannel"')
    sec_idx = admin_html.find('id="settingSecondaryBackupChannel"')
    pub_block = admin_html[pub_idx - 220:pub_idx + 120]
    sec_block = admin_html[sec_idx - 160:sec_idx + 120]
    assert '<span class="badge-optional">اختیاری</span>' in pub_block
    assert "(اختیاری)" not in pub_block
    assert 'placeholder="@StatusChannel / -100..."' in pub_block
    assert 'placeholder="-100... / @BackupChannel"' in sec_block
    assert " یا " not in pub_block and " یا " not in sec_block

    admin_panel_js = Path("bot/web/static/js/admin_panel.js").read_text(encoding="utf-8")
    host_card_start = admin_panel_js.find("panelHostsTotalBadge")
    host_card = admin_panel_js[host_card_start:admin_panel_js.find("delegateClick", host_card_start)]
    assert "rounded-2xl border border-card-border space-y-1" in host_card
    assert "pt-1 border-t border-card-border space-y-1" in host_card

    admin_charts_js = Path("bot/web/static/js/admin_charts.js").read_text(encoding="utf-8")
    assert "type: 'bar'" in admin_charts_js
    assert "barCountryFlags" in admin_charts_js
    assert "کشور غالب:" in admin_charts_js
    assert "window.renderAdminHourlyChart = renderAdminHourlyChart;" in admin_charts_js

    # 6. English Gregorian months in Top Consumers leaderboard & Toman placement on right side of "=" in wallet live rate
    from unittest.mock import AsyncMock

    from bot.web.admin_overview_charts import get_periodic_users_bandwidth
    from bot.web.user_profile import _build_user_leaderboard_payload

    mock_rm = AsyncMock()
    mock_rm.get_user_bandwidth_stats = AsyncMock(return_value=[{"countryCode": "NL", "data": [0] * 89 + [4 * (1024**3)]}])
    pbw = await get_periodic_users_bandwidth(
        mock_rm, None, [{"id": 7, "username": "alice", "telegramId": 77, "usedTrafficBytes": 4 * (1024**3)}],
        datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc), is_refresh=True,
    )
    assert pbw["gregorian_available_months"] == ["December", "November", "October"]
    assert "December" in pbw["gregorian_months"]
    assert pbw["gregorian_months"]["December"]["weeks"]["week1"]["label"] == "Week 1"

    lb_en = _build_user_leaderboard_payload(pbw, [{"id": 7}], 77, "7", {"id": 7}, "en")
    assert lb_en["gregorian_available_months"] == ["December", "November", "October"]
    assert lb_en["gregorian_months"]["December"]["top_20"][0]["used_gb"] == 4.0

    reports_hub_js = Path("bot/web/static/js/reports_hub.js").read_text(encoding="utf-8")
    assert "gregorian_available_months" in reports_hub_js
    assert "'Azar': 'December'" in reports_hub_js

    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    assert '1 ${codeEsc} = ${rateFmt} <span dir="rtl">تومان</span></span>' in wallet_js

    # 7. Per-user hourly snapshots, selective active-user country tracking, and Admin Settings switch
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.db.repositories.traffic_snapshot_repo import UserHourlyTrafficSnapshotRepository
    from bot.services.app_settings import get_store_settings
    from bot.services.backup_export import _DECLARATIVE_EXPORT_SPECS
    from bot.services.traffic_monitor import (
        _LAST_COUNTRY_TRAFFIC,
        _LAST_USER_COUNTRY_TRAFFIC,
        record_hourly_traffic_snapshot_once,
    )
    from bot.web.admin_settings_api import get_admin_settings, post_admin_settings

    _LAST_COUNTRY_TRAFFIC.clear()
    _LAST_USER_COUNTRY_TRAFFIC.clear()

    mock_collector_rm = AsyncMock()
    t0 = datetime(2026, 12, 5, 10, 0, tzinfo=timezone.utc)
    t1 = datetime(2026, 12, 5, 11, 0, tzinfo=timezone.utc)
    t2 = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)

    # Hour t0: baseline recorded with delta=0, get_user_bandwidth_stats not called yet
    mock_collector_rm.get_all_panel_users = AsyncMock(return_value=[
        {"id": 101, "usedTrafficBytes": 5 * (1024**3)},
        {"id": 102, "usedTrafficBytes": 2 * (1024**3)},
    ])
    mock_collector_rm.get_nodes = AsyncMock(return_value=[{"countryCode": "NL", "trafficUsedBytes": 7 * (1024**3)}])
    mock_collector_rm.get_user_bandwidth_stats = AsyncMock(return_value=[])
    await record_hourly_traffic_snapshot_once(session_factory, mock_collector_rm, now_utc=t0)
    assert mock_collector_rm.get_user_bandwidth_stats.call_count == 0

    # Hour t1: only uid 101 consumed (+1 GB on DE); idle uid 102 must NOT trigger get_user_bandwidth_stats
    mock_collector_rm.get_all_panel_users.return_value = [
        {"id": 101, "usedTrafficBytes": 6 * (1024**3)},
        {"id": 102, "usedTrafficBytes": 2 * (1024**3)},
    ]
    mock_collector_rm.get_nodes.return_value = [{"countryCode": "NL", "trafficUsedBytes": 8 * (1024**3)}]
    mock_collector_rm.get_user_bandwidth_stats.return_value = [
        {"countryCode": "DE", "data": [1 * (1024**3)]},
        {"countryCode": "NL", "data": [50_000_000]},
    ]
    await record_hourly_traffic_snapshot_once(session_factory, mock_collector_rm, now_utc=t1)
    assert mock_collector_rm.get_user_bandwidth_stats.call_count == 1
    assert mock_collector_rm.get_user_bandwidth_stats.call_args.args[0] == 101

    async with session_factory() as session:
        u_repo = UserHourlyTrafficSnapshotRepository(session)
        rows_101 = await u_repo.get_last_hours(101, 48, now=t2)
        rows_102 = await u_repo.get_last_hours(102, 48, now=t2)
        assert [r.delta_bytes for r in rows_101] == [0, 1 * (1024**3)]
        assert rows_101[-1].top_country_code == "DE"
        assert [r.delta_bytes for r in rows_102] == [0]  # Idle user had no bloat row written

        # Verify calc_usage_curves honors user snapshot deltas + per-user DE vs toggle OFF cluster NL fallback
        c_rows = [SimpleNamespace(timestamp=t1, delta_bytes=1 * (1024**3), top_country_code="NL")]
        u_curves_on = calc_usage_curves(
            primary={}, devices=[], traffic={}, used_bytes=6 * (1024**3),
            today_used_gb=1.0, week_used_gb=1.0, panel_user_id=101,
            source_breakdown=[{"country_code": "NL", "total_bytes": 500_000_000}, {"country_code": "DE", "total_bytes": 500_000_000}],
            snapshots_24h=c_rows, now_dt=t2, tz_name="UTC",
            today_breakdown=[{"country_code": "NL", "total_bytes": 500_000_000}, {"country_code": "DE", "total_bytes": 500_000_000}],
            user_snapshots_24h=rows_101, use_user_hourly_countries=True,
        )
        u_curves_off = calc_usage_curves(
            primary={}, devices=[], traffic={}, used_bytes=6 * (1024**3),
            today_used_gb=1.0, week_used_gb=1.0, panel_user_id=101,
            source_breakdown=[{"country_code": "NL", "total_bytes": 500_000_000}, {"country_code": "DE", "total_bytes": 500_000_000}],
            snapshots_24h=c_rows, now_dt=t2, tz_name="UTC",
            today_breakdown=[{"country_code": "NL", "total_bytes": 500_000_000}, {"country_code": "DE", "total_bytes": 500_000_000}],
            user_snapshots_24h=rows_101, use_user_hourly_countries=False,
        )
        assert u_curves_on["hourly_usage"]["countries"][5] == "DE"
        assert u_curves_off["hourly_usage"]["countries"][5] == "NL"

        # Toggle user_hourly_country_tracking OFF -> skips get_user_bandwidth_stats while still recording delta_bytes
        await AppSettingRepository(session).set("user_hourly_country_tracking", "0")
        await session.commit()
        assert (await get_store_settings(session)).user_hourly_country_tracking is False

    mock_collector_rm.get_user_bandwidth_stats.reset_mock()
    mock_collector_rm.get_all_panel_users.return_value = [
        {"id": 101, "usedTrafficBytes": 7 * (1024**3)},
        {"id": 102, "usedTrafficBytes": 2 * (1024**3)},
    ]
    await record_hourly_traffic_snapshot_once(session_factory, mock_collector_rm, now_utc=t2)
    assert mock_collector_rm.get_user_bandwidth_stats.call_count == 0
    async with session_factory() as session:
        rows_101_t2 = await UserHourlyTrafficSnapshotRepository(session).get_last_hours(101, 48, now=t2 + timedelta(hours=1))
        assert rows_101_t2[-1].delta_bytes == 1 * (1024**3)
        assert rows_101_t2[-1].top_country_code is None

        # Cleanup keeps each user's single latest baseline even for rows older than retention
        await UserHourlyTrafficSnapshotRepository(session).cleanup_older_than(days=0)
        rem_102 = await UserHourlyTrafficSnapshotRepository(session).get_last_hours(102, 48, now=t2)
        assert len(rem_102) == 1

    # Admin Settings GET/POST + UI switch & backup spec verification
    from aiohttp.test_utils import make_mocked_request
    admin_app = {"session_factory": session_factory, "bot_token": "123:abc", "admin_ids": [111], "is_dev": True}
    req_post = make_mocked_request("POST", "/api/admin/settings?user_id=111", app=admin_app)
    req_post._payload = {"user_hourly_country_tracking": True}
    req_post.json = AsyncMock(return_value={"user_hourly_country_tracking": True})
    resp_post = await post_admin_settings(req_post)
    assert resp_post.status == 200
    resp_get = await get_admin_settings(make_mocked_request("GET", "/api/admin/settings?user_id=111", app=admin_app))
    assert '"user_hourly_country_tracking": true' in resp_get.text

    assert 'id="settingUserHourlyCountrySwitch"' in Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    assert "user_hourly_country_tracking" in Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    assert any(spec[0] == "user_traffic_snapshots" for spec in _DECLARATIVE_EXPORT_SPECS)
