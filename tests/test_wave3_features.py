"""Comprehensive test suite for Wave 3 features (Freeze, Flash Sale, Upsell, BIN, Restore, Audit, RBAC, Metrics)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.db.models import (
    AdminLog,
    CardAutoInvoice,
    CryptoInvoice,
    Service,
    SubscriptionFreeze,
    User,
    Wallet,
)
from bot.db.repositories.admin_log_repo import AdminLogRepository
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.handlers.shop_purchase_views import prepare_bot_discounts
from bot.services.backup_export import create_database_backup
from bot.services.backup_restore import preview_database_backup, restore_database_backup
from bot.services.bank_bins import resolve_iranian_bank
from bot.services.freeze import (
    auto_resume_overdue_freezes,
    pause_subscription,
    resume_subscription,
)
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
async def test_subscription_freeze_pause_resume_and_auto_resume(session_factory) -> None:
    now = datetime(2026, 12, 3, 12, 0, tzinfo=timezone.utc)
    remnawave = _make_remnawave()
    cache = FastCache()

    async with session_factory() as session:
        session.add(User(telegram_id=71001, username="freezer", language="fa"))
        repo = AppSettingRepository(session)
        await repo.set("freeze_enabled", "1")
        await repo.set("freeze_monthly_limit", "1")
        await repo.set("freeze_max_days", "7")
        await session.commit()

        acc = {
            "id": 501,
            "username": "u501",
            "status": "ACTIVE",
            "expireAt": (now + timedelta(days=10)).isoformat(),
        }
        ok, code, st = await pause_subscription(session, remnawave, 71001, acc, cache=cache, now=now)
        assert ok is True and code == "paused"
        assert st["is_paused"] is True
        assert st["remaining_seconds"] == 10 * 86400
        assert st["used_this_month"] == 1
        remnawave.set_user_status.assert_awaited_once_with(501, "DISABLED")

        # Resuming 3 days later restores 10 full remaining days ahead of resume timestamp
        resume_time = now + timedelta(days=3)
        acc["status"] = "DISABLED"
        ok_res, code_res, st_res = await resume_subscription(
            session, remnawave, 71001, acc, cache=cache, now=resume_time
        )
        assert ok_res is True and code_res == "resumed"
        assert st_res["is_paused"] is False
        assert remnawave.update_user_subscription.await_count == 1
        call_kwargs = remnawave.update_user_subscription.call_args.kwargs
        assert call_kwargs["status"] == "ACTIVE"
        assert call_kwargs["expire_at"] == resume_time + timedelta(days=10)

        # Second freeze in same month hits freeze_monthly_limit=1
        acc["status"] = "ACTIVE"
        ok2, code2, _ = await pause_subscription(session, remnawave, 71001, acc, cache=cache, now=resume_time)
        assert ok2 is False and code2 == "monthly_limit_reached"

        # Auto-resume overdue paused record directly
        freeze_row = (await session.execute(
            SubscriptionFreeze.__table__.select().where(SubscriptionFreeze.telegram_id == 71001)
        )).first()
        assert freeze_row is not None
        row_obj = await session.get(SubscriptionFreeze, freeze_row.id)
        row_obj.is_paused = True
        row_obj.frozen_at = now - timedelta(days=8)
        row_obj.remaining_seconds = 5 * 86400
        await session.commit()

        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        resumed_cnt, still_paused = await auto_resume_overdue_freezes(
            bot_mock,
            session,
            remnawave,
            {71001: [acc]},
            cache=cache,
            now=now,
        )
        assert resumed_cnt == 1
        assert still_paused == set()
        bot_mock.send_message.assert_awaited_once()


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
            SubscriptionFreeze(telegram_id=777001, panel_account_id="601", is_paused=False, freeze_count_month=0),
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

        # Backup export & dry-run preview verify SubscriptionFreeze parity too
        bkp_path = await create_database_backup(session, out_dir=tmp_path)
        preview = await preview_database_backup(bkp_path)
        assert preview["counts"]["users"] == 4
        assert preview["counts"]["subscription_freezes"] == 1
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
        assert prev_json["preview"]["counts"]["subscription_freezes"] == 1

        # 6. User Freeze Toggle Web API
        fr_pause = await client.post("/api/user/subscription/freeze", json={"account_id": 601, "action": "pause"}, headers=h_user)
        assert fr_pause.status == 200
        fr_pause_json = await fr_pause.json()
        assert fr_pause_json["freeze"]["is_paused"] is True

        fr_resume = await client.post("/api/user/subscription/freeze", json={"account_id": 601, "action": "resume"}, headers=h_user)
        assert fr_resume.status == 200
        assert (await fr_resume.json())["freeze"]["is_paused"] is False


@pytest.mark.anyio
async def test_restore_roundtrip_preserves_subscription_freezes(session_factory, tmp_path) -> None:
    async with session_factory() as session:
        session.add(User(telegram_id=95001, username="rt_freeze", language="fa"))
        await session.flush()
        session.add(SubscriptionFreeze(telegram_id=95001, panel_account_id="888", is_paused=True, remaining_seconds=432000, total_freezes=2))
        await session.commit()
        bkp = await create_database_backup(session, out_dir=tmp_path)

    async with session_factory() as session:
        stats = await restore_database_backup(session, bkp, replace_existing=True, create_pre_restore_snapshot=False)
        assert stats["subscription_freezes"] == 1
        row = (await session.execute(
            SubscriptionFreeze.__table__.select().where(SubscriptionFreeze.telegram_id == 95001)
        )).first()
        assert row is not None and row.is_paused is True and row.total_freezes == 2
