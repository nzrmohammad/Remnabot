"""Regression tests for ReportSettings race guard, avatar/name sync, node alert cleanup, user country flags, and 3-tier partner commissions."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import make_mocked_request

from bot.db.models import Order, OrderStatus, User, Wallet
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.db.repositories.report_repo import ReportRepository
from bot.services.app_settings import StoreSettings
from bot.services.node_monitor import handle_node_webhook_event
from bot.services.purchases import maybe_reward_referrer
from bot.services.referral_tiers import resolve_partner_status, sanitize_partner_tiers_json
from bot.web.admin_settings_api import get_admin_settings, post_admin_settings
from bot.web.admin_users_list import _ONLINE_COUNTRIES_CACHE, get_admin_users
from bot.web.auth import sign_session_token, verify_session_token
from bot.web.cache import FastCache
from bot.web.user_nodes import get_user_avatar
from bot.web.user_profile import get_user_me
from tests.test_tma_web import generate_valid_init_data


@pytest.mark.anyio
async def test_report_settings_concurrent_get_and_map_no_integrity_error(tmp_path) -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from bot.db.models import Base

    db_file = tmp_path / "test_report_race.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    local_sf = async_sessionmaker(engine, expire_on_commit=False)

    tid = 112137406
    try:
        async with local_sf() as s:
            s.add(User(telegram_id=tid, username="race_usr", full_name="Race User"))
            await s.commit()

        async def _worker() -> None:
            async with local_sf() as s:
                repo = ReportRepository(s)
                row = await repo.get_settings(tid)
                assert int(row.telegram_id) == tid
                await s.commit()

        await asyncio.gather(_worker(), _worker(), _worker())

        async with local_sf() as s:
            m = await ReportRepository(s).get_or_create_settings_map([tid, tid])
            assert tid in m
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_avatar_source_change_invalidation_and_user_me_name_sync(session_factory) -> None:
    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    tid = 884422

    tok, _ = sign_session_token(
        {"id": tid, "first_name": "Ali", "last_name": "Rezaei", "username": "ali_new", "photo_url": "https://t.me/i/userpic/1.jpg"},
        bot_token,
    )
    claims = verify_session_token(tok, bot_token)
    assert claims is not None
    assert claims["first_name"] == "Ali"
    assert claims["last_name"] == "Rezaei"

    async with session_factory() as s:
        s.add(User(telegram_id=tid, username="ali_old", full_name="Old Name"))
        await s.commit()

    cache = FastCache()
    photo_v1 = b"\xff\xd8\xff\xe0OLD"
    photo_v2 = b"\xff\xd8\xff\xe0NEW"

    # Seed v1 cached avatar under initial photo_url hash
    init_v1 = generate_valid_init_data(bot_token, {"id": tid, "first_name": "Old", "username": "ali_old"})
    bot_mock = MagicMock()
    bot_mock.get_user_profile_photos = AsyncMock(
        side_effect=[
            SimpleNamespace(total_count=1, photos=[[SimpleNamespace(file_id="f1")]]),
            SimpleNamespace(total_count=1, photos=[[SimpleNamespace(file_id="f2")]]),
        ]
    )
    bot_mock.get_file = AsyncMock(side_effect=[SimpleNamespace(file_path="a.jpg"), SimpleNamespace(file_path="b.jpg")])

    async def _dl(_path, destination):
        destination.write(photo_v1 if _dl.calls == 0 else photo_v2)
        _dl.calls += 1

    _dl.calls = 0
    bot_mock.download_file = AsyncMock(side_effect=_dl)

    app_state = {
        "bot": bot_mock,
        "bot_token": bot_token,
        "admin_ids": [],
        "is_dev": False,
        "cache": cache,
        "session_factory": session_factory,
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran", IRAN_PROXY=""),
        "remnawave": SimpleNamespace(
            get_users_by_telegram_id=AsyncMock(return_value=[]),
            get_nodes=AsyncMock(return_value=[]),
            get_internal_squads=AsyncMock(return_value=[]),
        ),
    }

    req_av1 = make_mocked_request(
        "GET",
        f"/api/user/avatar?user_id={tid}&url=https%3A%2F%2Ft.me%2Fi%2Fuserpic%2F1.jpg",
        headers={"X-Telegram-Init-Data": init_v1},
        app=app_state,
    )
    resp_av1 = await get_user_avatar(req_av1)
    assert resp_av1.status == 200
    assert resp_av1.body == photo_v1
    assert "max-age=300" in (resp_av1.headers.get("Cache-Control") or "")

    # Changing photo_url immediately invalidates cache & fetches new photo
    req_av2 = make_mocked_request(
        "GET",
        f"/api/user/avatar?user_id={tid}&url=https%3A%2F%2Ft.me%2Fi%2Fuserpic%2F2.jpg",
        headers={"X-Telegram-Init-Data": init_v1},
        app=app_state,
    )
    resp_av2 = await get_user_avatar(req_av2)
    assert resp_av2.status == 200
    assert resp_av2.body == photo_v2

    # Warm cache with old name, then call /api/user/me with updated Telegram name -> updates cached response AND DB
    init_old = generate_valid_init_data(bot_token, {"id": tid, "first_name": "Old", "username": "ali_old"})
    req_me1 = make_mocked_request("GET", "/api/user/me?mode=fast", headers={"X-Telegram-Init-Data": init_old}, app=app_state)
    r1 = await get_user_me(req_me1)
    assert r1.status == 200

    init_new = generate_valid_init_data(
        bot_token,
        {"id": tid, "first_name": "Mohammad", "last_name": "Kiani", "username": "moh_new", "photo_url": "https://t.me/i/2.jpg"},
    )
    req_me2 = make_mocked_request("GET", "/api/user/me?mode=fast", headers={"X-Telegram-Init-Data": init_new}, app=app_state)
    r2 = await get_user_me(req_me2)
    assert r2.status == 200
    d2 = json.loads(r2.text)["data"]["user"]
    assert d2["full_name"] == "Mohammad Kiani"
    assert d2["first_name"] == "Mohammad"
    assert d2["username"] == "moh_new"

    async with session_factory() as s:
        from sqlalchemy import select
        u = (await s.execute(select(User).where(User.telegram_id == tid))).scalar_one_or_none()
        assert u is not None
        assert u.full_name == "Mohammad Kiani"
        assert u.username == "moh_new"


@pytest.mark.anyio
async def test_node_offline_and_recovery_alerts_delete_previous_message(session_factory) -> None:
    async with session_factory() as s:
        await AppSettingRepository(s).set("topic_nodes", "555")
        await s.commit()

    cache = FastCache()
    sent_ids = iter([101, 102])
    bot_mock = MagicMock()
    bot_mock.send_message = AsyncMock(
        side_effect=lambda *_args, **_kw: SimpleNamespace(message_id=next(sent_ids), chat=SimpleNamespace(id=-1001234567890))
    )
    bot_mock.delete_message = AsyncMock(return_value=True)

    node_payload = {"uuid": "node-de-1", "name": "Germany-1", "address": "1.2.3.4", "countryCode": "DE", "usersOnline": 12}

    ok1 = await handle_node_webhook_event(bot_mock, "node.connection_lost", node_payload, session_factory=session_factory, cache=cache)
    assert ok1 is True
    assert bot_mock.delete_message.call_count == 0

    ok2 = await handle_node_webhook_event(bot_mock, "node.connection_restored", node_payload, session_factory=session_factory, cache=cache)
    assert ok2 is True
    bot_mock.delete_message.assert_awaited_once_with(chat_id=-1001234567890, message_id=101)


@pytest.mark.anyio
async def test_admin_users_includes_connected_country_flags(session_factory) -> None:
    _ONLINE_COUNTRIES_CACHE.clear()
    async with session_factory() as s:
        s.add_all([
            User(telegram_id=5001, username="u_live", full_name="Live User"),
            User(telegram_id=5002, username="u_last", full_name="Last User"),
        ])
        await s.commit()

    remna = SimpleNamespace(
        get_all_panel_users=AsyncMock(
            return_value=[
                {"id": 11, "uuid": "uuid-11", "telegramId": 5001, "username": "live_acc", "status": "ACTIVE"},
                {
                    "id": 12,
                    "uuid": "uuid-12",
                    "telegramId": 5002,
                    "username": "last_acc",
                    "status": "ACTIVE",
                    "userTraffic": {"lastConnectedNodeUuid": "node-tr-1"},
                },
            ]
        ),
        get_live_sessions_explorer=AsyncMock(
            return_value={
                "all_online_users": [
                    {"userId": 11, "username": "live_acc", "nodeConnections": [{"nodeName": "Germany-1", "countryCode": "DE", "ips": ["1.1.1.1"]}]}
                ],
                "top_active_users": [],
                "multi_ip_users": [],
            }
        ),
        get_active_sessions=AsyncMock(return_value=[]),
        get_all_hwid_devices=AsyncMock(return_value=[]),
        get_nodes=AsyncMock(return_value=[{"uuid": "node-tr-1", "name": "Turkey-1", "countryCode": "TR"}]),
    )

    app = {
        "bot_token": "123:abc",
        "admin_ids": [1],
        "is_dev": True,
        "session_factory": session_factory,
        "cache": FastCache(),
        "remnawave": remna,
    }
    req = make_mocked_request("GET", "/api/admin/users?page=1&limit=20&refresh=1", app=app)
    resp = await get_admin_users(req)
    assert resp.status == 200
    items = {u["telegram_id"]: u for u in json.loads(resp.text)["users"]}
    assert items[5001]["is_online"] is True
    assert items[5001]["connected_countries"][0]["code"] == "DE"
    assert items[5001]["connected_countries"][0]["is_live"] is True
    assert items[5002]["is_online"] is False
    assert items[5002]["connected_countries"][0]["code"] == "TR"
    assert items[5002]["connected_countries"][0]["is_live"] is False


@pytest.mark.anyio
async def test_partner_four_tier_commissions_admin_api_and_payout(session_factory) -> None:
    tiers_json = sanitize_partner_tiers_json([
        {"min_invites": 5, "commission_pct": 10},
        {"min_invites": 25, "commission_pct": 20},
        {"min_invites": 50, "commission_pct": 35},
        {"min_invites": 100, "commission_pct": 50},
    ])
    fake_store = StoreSettings(
        card_number="",
        card_holder="",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
        referral_commission_percent=5,
        referral_partner_tiers_enabled=True,
        referral_partner_only_paying=True,
        referral_partner_tiers_json=tiers_json,
    )
    s_low = resolve_partner_status(2, fake_store)
    assert s_low["effective_commission_percent"] == 5
    assert s_low["next_tier"]["min_invites"] == 5

    s_t4 = resolve_partner_status(100, fake_store)
    assert s_t4["effective_commission_percent"] == 50
    assert s_t4["current_tier"]["level"] == 4
    assert len(s_t4["tiers"]) == 4

    # Seed DB: 2 paying invites + 1 unpaid dummy invite (should not count when only_paying=True), tier1 at min=2 -> 40%
    async with session_factory() as s:
        s.add(User(telegram_id=9001, username="partner", full_name="Partner"))
        s.add(Wallet(telegram_id=9001, balance=0))
        # 2 paying referrals
        for rid in (9101, 9102):
            s.add(User(telegram_id=rid, username=f"u_{rid}", referred_by_id=9001))
            await s.flush()
            s.add(Order(telegram_id=rid, service_name="Plan", amount=100_000, status=OrderStatus.PAID))
        # 1 unpaid referral
        s.add(User(telegram_id=9103, username="dummy", referred_by_id=9001))

        srepo = AppSettingRepository(s)
        await srepo.set("referral_enabled", "1")
        await srepo.set("referral_reward_gb", "0")
        await srepo.set("referral_commission_percent", "5")
        await srepo.set("referral_partner_tiers_enabled", "1")
        await srepo.set("referral_partner_only_paying", "1")
        await srepo.set(
            "referral_partner_tiers_json",
            sanitize_partner_tiers_json([
                {"min_invites": 2, "commission_pct": 40},
                {"min_invites": 25, "commission_pct": 45},
                {"min_invites": 50, "commission_pct": 48},
                {"min_invites": 100, "commission_pct": 50},
            ]),
        )
        await s.commit()

    # Check payout uses 40% (100,000 * 40% = 40,000 Toman)
    async with session_factory() as s:
        from sqlalchemy import select
        referee2 = (await s.execute(select(User).where(User.telegram_id == 9102))).scalar_one()
        bot_mock = MagicMock(send_message=AsyncMock())
        remna_mock = MagicMock()
        await maybe_reward_referrer(
            bot=bot_mock,
            session=s,
            remnawave=remna_mock,
            user=referee2,
            paid_amount=100_000,
        )
        from sqlalchemy import select
        w = (await s.execute(select(Wallet).where(Wallet.telegram_id == 9001))).scalar_one()
        assert w.balance == 40_000

    # Admin API settings save & get round-trip (clamps max at 50% across 4 tiers)
    admin_app = {"bot_token": "123:abc", "admin_ids": [1], "is_dev": True, "session_factory": session_factory, "cache": FastCache()}
    req_post = make_mocked_request("POST", "/api/admin/settings", app=admin_app)
    req_post.json = AsyncMock(
        return_value={
            "referral_partner_tiers_enabled": True,
            "referral_partner_only_paying": False,
            "referral_partner_tiers_json": [
                {"min_invites": 10, "commission_pct": 10},
                {"min_invites": 25, "commission_pct": 20},
                {"min_invites": 50, "commission_pct": 35},
                {"min_invites": 100, "commission_pct": 95},  # clamped cleanly to 50%
            ],
        }
    )
    resp_save = await post_admin_settings(req_post)
    assert resp_save.status == 200

    req_get = make_mocked_request("GET", "/api/admin/settings", app=admin_app)
    resp_get = await get_admin_settings(req_get)
    assert resp_get.status == 200
    s_data = json.loads(resp_get.text)["settings"]
    assert s_data["referral_partner_tiers_enabled"] is True
    assert s_data["referral_partner_only_paying"] is False
    saved_tiers = json.loads(s_data["referral_partner_tiers_json"])
    assert len(saved_tiers) == 4
    assert saved_tiers[3]["min_invites"] == 100
    assert saved_tiers[3]["commission_pct"] == 50

    # UI wiring, Mini App button helper, flag-only pill & dashboard renew checks
    from bot.services.menu import build_tma_open_markup

    tma_kb = build_tma_open_markup("fa", web_app_url="https://app.example.com", path="/app?tab=wallet")
    assert tma_kb is not None
    assert "مشاهده در مینی‌اپ" in tma_kb.inline_keyboard[0][0].text

    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    tab_profile = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    assert "settingRefPartnerTiersEnabled" in admin_html
    assert "settingPartnerTier4Pct" in admin_html
    assert 'data-filter="partners"' in admin_html
    assert "adminUsersCountryChips" in admin_html
    assert "profilePartnerProgramBox" in tab_profile
    assert "profilePartnerDailyStrip" in tab_profile
    assert "copyReferralPromoBtn" in tab_profile
    assert "تمدید سریع همین سرویس" not in app_js
    assert '.nav-btn[data-tab="tab-shop"]' in app_js
    assert "openShopPlanCheckoutById" in app_js
    assert "window.openShopPlanCheckoutById = openShopPlanCheckoutById;" in shop_js
    assert "<span>${escapeHtml(code)}</span>" not in admin_users_js


@pytest.mark.anyio
async def test_alert_repository_concurrent_get_no_integrity_error(tmp_path) -> None:
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from bot.db.models import Base
    from bot.db.repositories.alert_repo import AlertRepository

    db_file = tmp_path / "test_alert_race.db"
    engine = create_async_engine(f"sqlite+aiosqlite:///{db_file}")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    local_sf = async_sessionmaker(engine, expire_on_commit=False)

    tid = 77112233
    try:
        async with local_sf() as s:
            s.add(User(telegram_id=tid, username="alert_usr", full_name="Alert User"))
            await s.commit()

        async def _worker() -> None:
            async with local_sf() as s:
                repo = AlertRepository(s)
                settings_row = await repo.get_settings(tid)
                state_row = await repo.get_state("acc-100", tid)
                assert settings_row.telegram_id == tid
                assert state_row.account_id == "acc-100"
                await s.commit()

        await asyncio.gather(_worker(), _worker())
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_admin_users_partners_and_country_filters(session_factory) -> None:
    from bot.db.models import ReferralReward

    async with session_factory() as s:
        s.add(User(telegram_id=6001, username="p_leader", full_name="Partner Leader", is_reseller=False))
        s.add(User(telegram_id=6002, username="normal_u", full_name="Normal User", referred_by_id=6001))
        await s.flush()
        s.add(Order(telegram_id=6002, service_name="Gold", amount=200_000, status=OrderStatus.PAID))
        s.add(ReferralReward(inviter_id=6001, referee_id=6002, reward_gb=1, commission_toman=20_000, applied=True))
        await s.commit()

    panel_users = [
        {"id": 10, "uuid": "p-10", "telegramId": 6001, "username": "u6001", "status": "ACTIVE", "lastConnectedNode": {"countryCode": "DE", "nodeName": "Frankfurt 1"}},
        {"id": 11, "uuid": "p-11", "telegramId": 6002, "username": "u6002", "status": "ACTIVE", "lastConnectedNode": {"countryCode": "NL", "nodeName": "Amsterdam 1"}},
    ]
    remna_mock = MagicMock()
    remna_mock.get_all_panel_users = AsyncMock(return_value=panel_users)
    remna_mock.get_live_sessions_explorer = AsyncMock(return_value={"sessions": []})
    remna_mock.get_hwid_devices_stats = AsyncMock(return_value=[])
    remna_mock.get_nodes = AsyncMock(return_value=[])

    _ONLINE_COUNTRIES_CACHE.clear()
    app = {"remnawave": remna_mock, "session_factory": session_factory, "bot_token": "123:abc", "admin_ids": [1], "is_dev": True, "cache": FastCache()}

    req_partners = make_mocked_request("GET", "/api/admin/users?filter=partners", app=app)
    resp_p = await get_admin_users(req_partners)
    assert resp_p.status == 200
    data_p = json.loads(resp_p.text)
    assert [u["telegram_id"] for u in data_p["users"]] == [6001]
    assert data_p["users"][0]["partner_summary"]["invites_count"] == 1
    assert data_p["users"][0]["partner_summary"]["earned_commission"] == 20_000
    assert {c["code"] for c in data_p["available_countries"]} >= {"DE", "NL"}

    req_country = make_mocked_request("GET", "/api/admin/users?country=DE", app=app)
    resp_c = await get_admin_users(req_country)
    assert resp_c.status == 200
    data_c = json.loads(resp_c.text)
    assert [u["telegram_id"] for u in data_c["users"]] == [6001]


@pytest.mark.anyio
async def test_user_me_last_service_id_and_today_commissions(session_factory) -> None:
    from bot.db.models import Service, WalletLedger

    bot_token = "123456:ABCDEF-test-token"
    tid = 81001
    async with session_factory() as s:
        s.add(User(telegram_id=tid, username="renewer", full_name="Renewer"))
        s.add(Wallet(telegram_id=tid, balance=50_000))
        srv_full = Service(name="🥇 Gold 50GB", price=150_000, duration_days=30, traffic_gb=50, is_active=True)
        srv_addon = Service(name="⚡ +5GB", price=25_000, duration_days=0, traffic_gb=5, badge="traffic", is_active=True)
        s.add_all([srv_full, srv_addon])
        await s.flush()
        full_id, addon_id = int(srv_full.id), int(srv_addon.id)
        s.add(Order(telegram_id=tid, service_id=full_id, service_name=srv_full.name, amount=150_000, duration_days=30, traffic_gb=50, panel_user_id=501, panel_username="acc_501", status=OrderStatus.PAID))
        s.add(Order(telegram_id=tid, service_id=addon_id, service_name=srv_addon.name, amount=25_000, duration_days=0, traffic_gb=5, panel_user_id=501, panel_username="acc_501", status=OrderStatus.PAID))
        s.add(WalletLedger(telegram_id=tid, amount=30_000, balance_after=50_000, reason="referral_commission", reference="order#77"))
        await AppSettingRepository(s).set("referral_partner_tiers_enabled", "1")
        await AppSettingRepository(s).set("referral_commission_percent", "10")
        await s.commit()

    remna_mock = MagicMock()
    remna_mock.get_users_by_telegram_id = AsyncMock(return_value=[
        {
            "id": 501,
            "uuid": "uuid-501",
            "username": "acc_501",
            "status": "ACTIVE",
            "trafficLimitBytes": 50 * (1024**3),
            "usedTrafficBytes": 45 * (1024**3),
            "userTraffic": {"usedTrafficBytes": 45 * (1024**3)},
        }
    ])
    remna_mock.get_nodes = AsyncMock(return_value=[])
    remna_mock.get_user_hwid_devices = AsyncMock(return_value=[])
    remna_mock.get_user_bandwidth_stats = AsyncMock(return_value=[])
    app = {
        "remnawave": remna_mock,
        "session_factory": session_factory,
        "bot_token": bot_token,
        "admin_ids": [],
        "is_dev": False,
        "cache": FastCache(),
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran", IRAN_PROXY=""),
    }

    init_data = generate_valid_init_data(bot_token, {"id": tid, "username": "renewer", "first_name": "Renewer"})
    req = make_mocked_request("GET", "/api/user/me", headers={"X-Telegram-Init-Data": init_data}, app=app)
    resp = await get_user_me(req)
    assert resp.status == 200
    payload = json.loads(resp.text)["data"]
    assert payload["active_sub"]["last_service_id"] == full_id
    assert payload["accounts"][0]["last_service_id"] == full_id
    assert payload["referral_partner"]["today_commission"] == 30_000
    assert len(payload["referral_partner"]["recent_commissions"]) == 1
    assert payload["referral_partner"]["recent_commissions"][0]["amount"] == 30_000
    assert payload["active_sub"]["auto_renew_price"] == 150_000
    assert payload["active_sub"]["auto_renew_shortage"] == 100_000


@pytest.mark.anyio
async def test_accounting_export_partners_and_ledger_csv(session_factory) -> None:
    from bot.db.models import ReferralReward, WalletLedger
    from bot.web.admin_topups import get_admin_accounting_export_csv

    async with session_factory() as s:
        s.add(User(telegram_id=7101, username="p_master", full_name="Partner Master", is_reseller=True, reseller_discount_pct=20))
        s.add(User(telegram_id=7102, username="p_buyer", full_name="Buyer", referred_by_id=7101))
        await s.flush()
        s.add(Order(telegram_id=7102, service_name="Gold", amount=250_000, status=OrderStatus.PAID))
        s.add(ReferralReward(inviter_id=7101, referee_id=7102, reward_gb=2, commission_toman=50_000, applied=True))
        s.add(WalletLedger(telegram_id=7101, amount=50_000, balance_after=50_000, reason="referral_commission", reference="ord#1"))
        await s.commit()

    app = {"session_factory": session_factory, "bot_token": "123:abc", "admin_ids": [1], "is_dev": True, "cache": FastCache()}
    req_p = make_mocked_request("GET", "/api/admin/accounting/export.csv?kind=partners&days=30", app=app)
    resp_p = await get_admin_accounting_export_csv(req_p)
    assert resp_p.status == 200
    csv_p = resp_p.body.decode("utf-8-sig")
    assert "PRT-7101" in csv_p
    assert "Invites=1; PaidOrders=1; SalesToman=250000" in csv_p
    assert "50000" in csv_p

    req_l = make_mocked_request("GET", "/api/admin/accounting/export.csv?kind=ledger&days=30", app=app)
    resp_l = await get_admin_accounting_export_csv(req_l)
    assert resp_l.status == 200
    assert "referral_commission" in resp_l.body.decode("utf-8-sig")


@pytest.mark.anyio
async def test_admin_user_referrals_revenue_split_and_ui_wiring(session_factory) -> None:
    from datetime import datetime, timezone

    from bot.db.models import ReferralReward
    from bot.web.admin_overview_nodes import calc_cluster_kpis
    from bot.web.admin_users_detail import get_admin_user_referrals

    async with session_factory() as s:
        s.add(User(telegram_id=7200, username="root_inv", full_name="Root Inviter"))
        s.add(User(telegram_id=7201, username="mid_partner", full_name="Mid Partner", referred_by_id=7200))
        s.add(User(telegram_id=7202, username="leaf_buyer", full_name="Leaf Buyer", referred_by_id=7201))
        await s.flush()
        s.add(Order(telegram_id=7202, service_name="New Plan", amount=120_000, is_renewal=False, status=OrderStatus.PAID))
        s.add(Order(telegram_id=7202, service_name="Renew Plan", amount=80_000, is_renewal=True, status=OrderStatus.PAID))
        s.add(ReferralReward(inviter_id=7201, referee_id=7202, reward_gb=1, commission_toman=20_000, applied=True))
        await s.commit()

    app = {"session_factory": session_factory, "bot_token": "123:abc", "admin_ids": [1], "is_dev": True, "cache": FastCache()}
    req_ref = make_mocked_request("GET", "/api/admin/user/referrals?telegram_id=7201", app=app)
    resp_ref = await get_admin_user_referrals(req_ref)
    assert resp_ref.status == 200
    ref_data = json.loads(resp_ref.text)
    assert ref_data["referred_by"]["telegram_id"] == 7200
    assert ref_data["total_invites"] == 1
    assert ref_data["total_sales_toman"] == 200_000
    assert ref_data["total_commission_toman"] == 20_000

    remna_mock = MagicMock()
    remna_mock.get_nodes = AsyncMock(return_value=[])
    async with session_factory() as s:
        kpis, *_ = await calc_cluster_kpis(
            s,
            remna_mock,
            datetime.now(timezone.utc),
            panel_snapshot={"panel_users": [], "nodes": [], "stats": {}},
        )
    assert kpis["new_sales_30d_toman"] == 120_000
    assert kpis["renewals_30d_toman"] == 80_000
    assert kpis["top_partners"][0]["telegram_id"] == 7201

    components_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    tab_profile = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    tab_wallet = Path("bot/web/templates/partials/app/tab_wallet.html").read_text(encoding="utf-8")
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    assert "profile-badge-live" in components_css
    assert "avatar-check-pulse" in components_css
    assert "profile-badge-live" in tab_profile
    assert "avatar-check-pulse" in tab_profile
    assert "walletCreateVoucherBtn" not in tab_wallet
    assert "تولید کد هدیه از موجودی کیف پول" not in tab_wallet
    assert "bg-transparent border-emerald-500/45" in admin_users_js
    assert "bg-emerald-500/15" not in admin_users_js
    assert "outlineOnly: true" in admin_users_js
    assert "+${toEnglishDigits(tier.min_invites)}" in app_js
    assert "%${toEnglishDigits(tier.commission_pct)}" in app_js
    assert "openSubHealthCheckModal" not in app_js
    assert "dashboardAutoRenewWarnBar" in app_js
    assert "settingToggleAutoRenewShortage" in tab_profile
    assert "h-[22px]" in admin_users_js
    assert "resellerBadgeHtml" in admin_users_js


@pytest.mark.anyio
async def test_auto_renew_shortage_notify_toggle_and_clean_dm(session_factory) -> None:
    from datetime import datetime, timedelta, timezone

    from bot.db.models import Service
    from bot.services.auto_renew import process_auto_renewals
    from bot.web.user_nodes import post_user_settings

    bot_token = "123456:ABCDEF-test-token"
    tid = 88001
    async with session_factory() as s:
        s.add(User(telegram_id=tid, username="ar_user", full_name="AR User", auto_renew=True))
        s.add(Wallet(telegram_id=tid, balance=40_000))
        srv = Service(name="Silver", price=100_000, duration_days=30, traffic_gb=50, is_active=True)
        s.add(srv)
        await s.flush()
        s.add(Order(telegram_id=tid, service_id=srv.id, service_name="Silver", amount=100_000, duration_days=30, traffic_gb=50, panel_user_id=701, panel_username="ar_acc", status=OrderStatus.PAID))
        await s.commit()

    cache = FastCache()
    app = {
        "session_factory": session_factory,
        "bot_token": bot_token,
        "admin_ids": [],
        "is_dev": False,
        "cache": cache,
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran", IRAN_PROXY=""),
    }
    init_data = generate_valid_init_data(bot_token, {"id": tid, "username": "ar_user", "first_name": "AR"})

    # Disable auto_renew_shortage_notify via settings API
    req_off = make_mocked_request("POST", "/api/user/settings", headers={"X-Telegram-Init-Data": init_data}, app=app)
    req_off.json = AsyncMock(return_value={"key": "auto_renew_shortage_notify", "value": False})
    resp_off = await post_user_settings(req_off)
    assert resp_off.status == 200
    assert json.loads(resp_off.text)["settings"]["auto_renew_shortage_notify"] is False

    exp_soon = (datetime.now(timezone.utc) + timedelta(hours=18)).isoformat()
    remna_mock = MagicMock()
    remna_mock.get_users_by_telegram_id = AsyncMock(return_value=[
        {"id": 701, "username": "ar_acc", "status": "ACTIVE", "expireAt": exp_soon, "trafficLimitBytes": 50 * (1024**3)}
    ])
    bot_mock = MagicMock(send_message=AsyncMock(return_value=SimpleNamespace(message_id=901)), delete_message=AsyncMock())

    # While disabled -> no shortage DM sent
    await process_auto_renewals(bot_mock, session_factory, remna_mock, cache=cache)
    assert bot_mock.send_message.await_count == 0

    # Re-enable and clear 1h attempt dedup -> DM sent with shortage & clean key clean:expiry:{tid}:701
    req_on = make_mocked_request("POST", "/api/user/settings", headers={"X-Telegram-Init-Data": init_data}, app=app)
    req_on.json = AsyncMock(return_value={"key": "auto_renew_shortage_notify", "value": True})
    resp_on = await post_user_settings(req_on)
    assert resp_on.status == 200
    assert json.loads(resp_on.text)["settings"]["auto_renew_shortage_notify"] is True
    await cache.delete(f"auto_renew_attempt:{tid}:701")

    await process_auto_renewals(bot_mock, session_factory, remna_mock, cache=cache)
    assert bot_mock.send_message.await_count == 1
    sent_text = bot_mock.send_message.await_args.kwargs.get("text") or ""
    assert "60,000 تومان کم دارید" in sent_text
    assert await cache.get(f"clean:expiry:{tid}:701") == 901


@pytest.mark.anyio
async def test_user_personalization_prefs_end_to_end(session_factory) -> None:
    from datetime import datetime, timedelta, timezone

    from bot.db.models import Order, OrderStatus, Service
    from bot.services.alerts import process_panel_account_alerts
    from bot.services.invoice_service import get_order_invoice_data
    from bot.services.menu import send_clean_user_notice
    from bot.services.user_preferences import get_user_prefs
    from bot.web.user_nodes import post_user_settings
    from bot.web.user_profile import _build_user_leaderboard_payload

    bot_token = "123456:ABCDEF-test-token"
    tid = 88991
    async with session_factory() as s:
        s.add(User(telegram_id=tid, username="pref_owner", full_name="Real Owner", language="fa"))
        await s.commit()

    cache = FastCache()
    app = {
        "session_factory": session_factory,
        "bot_token": bot_token,
        "admin_ids": [],
        "is_dev": False,
        "cache": cache,
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran", IRAN_PROXY=""),
    }
    init_data = generate_valid_init_data(bot_token, {"id": tid, "username": "pref_owner", "first_name": "Real"})

    req = make_mocked_request("POST", "/api/user/settings", headers={"X-Telegram-Init-Data": init_data}, app=app)
    req.json = AsyncMock(return_value={
        "accent_color": "emerald",
        "gauge_mode": "used",
        "gauge_style": "neon",
        "unit_format": "gb_only",
        "date_format": "date_first",
        "haptic_profile": "important",
        "silent_bot_alerts": True,
        "leaderboard_alias_mode": "alias",
        "leaderboard_alias_name": "TurboFox",
        "card_invoice_name": "شرکت آلفا",
        "account_alerts": {"901": {"traffic_percent": 50, "expire_days": 5}},
    })
    resp = await post_user_settings(req)
    assert resp.status == 200
    body = json.loads(resp.text)
    assert body["settings"]["accent_color"] == "emerald"
    assert body["settings"]["gauge_mode"] == "used"
    assert body["settings"]["gauge_style"] == "segmented"
    assert body["settings"]["silent_bot_alerts"] is True
    assert body["settings"]["card_invoice_name"] == "شرکت آلفا"

    # 1. Silent alert flag in cache causes disable_notification=True
    bot_mock = MagicMock(cache=cache, send_message=AsyncMock(return_value=SimpleNamespace(message_id=77)))
    await send_clean_user_notice(bot_mock, tid, "test silent", clean_enabled=False)
    assert bot_mock.send_message.await_args.kwargs.get("disable_notification") is True

    # 2. Custom invoice buyer name overrides Telegram full_name
    async with session_factory() as s:
        srv = Service(name="Pro", price=150_000, duration_days=30, traffic_gb=50, is_active=True)
        s.add(srv)
        await s.flush()
        o = Order(
            telegram_id=tid,
            service_id=srv.id,
            service_name="Pro",
            amount=150_000,
            duration_days=30,
            traffic_gb=50,
            status=OrderStatus.PAID,
        )
        s.add(o)
        await s.commit()
        inv = await get_order_invoice_data(s, o.id, tid)
        assert inv is not None
        assert inv["buyer"]["name"] == "شرکت آلفا"

    # 3. Leaderboard alias respected without exposing raw username
    pbw = {
        "daily": {"all_users": [{"id": 901, "telegram_id": tid, "username": "pref_owner", "daily_gb": 12.5}], "gb_key": "daily_gb"},
        "nightly": {"all_users": [], "gb_key": "yesterday_gb"},
        "weekly": {"all_users": [], "gb_key": "week_gb"},
        "monthly_30d": {"all_users": [], "gb_key": "month_30d_gb"},
        "available_months": [],
        "calendar_months": {},
        "gregorian_months": {},
        "gregorian_available_months": [],
        "monthly": {"all_users": []},
    }
    lb = _build_user_leaderboard_payload(
        pbw,
        [{"id": 901}],
        tid,
        "901",
        {"id": 901},
        "fa",
        alias_map={str(tid): {"leaderboard_alias_mode": "alias", "leaderboard_alias_name": "TurboFox"}},
    )
    assert lb["daily"]["top_20"][0]["username"] == "TurboFox (شما)"
    lb_anon = _build_user_leaderboard_payload(
        pbw,
        [{"id": 901}],
        tid,
        "901",
        {"id": 901},
        "en",
        alias_map={str(tid): {"leaderboard_alias_mode": "anonymous", "leaderboard_alias_name": ""}},
    )
    assert lb_anon["daily"]["top_20"][0]["username"] == "Anonymous (You)"

    # 4. Per-account alert threshold override (50% triggers even though global is 90%)
    async with session_factory() as s:
        loaded_prefs = await get_user_prefs(s, tid, cache=cache)
        alert_repo = MagicMock(
            get_state=AsyncMock(return_value=SimpleNamespace(traffic_alerted=False, expire_alerted=False)),
        )
        bot_alert = MagicMock(cache=cache, send_message=AsyncMock(return_value=SimpleNamespace(message_id=88)))
        acc = {
            "id": 901,
            "username": "acc901",
            "status": "ACTIVE",
            "usedTrafficBytes": 60 * (1024**3),
            "trafficLimitBytes": 100 * (1024**3),
            "expireAt": (datetime.now(timezone.utc) + timedelta(days=20)).isoformat(),
        }
        notified = await process_panel_account_alerts(
            bot_alert,
            tid,
            "fa",
            SimpleNamespace(traffic_percent=90, expire_days=3),
            acc,
            alert_repo,
            datetime.now(timezone.utc),
            clean_enabled=False,
            user_prefs=loaded_prefs,
        )
        assert notified is True
        assert alert_repo.get_state.return_value.traffic_alerted is True

    # 5. UI asset assertions
    tokens_css = Path("bot/web/static/css/tokens.css").read_text(encoding="utf-8")
    tab_profile = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    users_modals = Path("bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    assert 'html[data-accent="emerald"]' in tokens_css
    assert "userBoxIdentityPrefs" in tab_profile
    assert "appSubtabBtn-appearance" in tab_profile
    assert "gaugeStyleSegmentedBtn" in tab_profile
    assert tab_profile.index("settingToggleSilentBotAlerts") < tab_profile.index("cleanReportsScopesBox")
    assert tab_profile.index("settingToggleWheelNotify") < tab_profile.index("cleanReportsScopesBox")
    assert "perAccountAlertsBox" in tab_profile
    assert "per_traffic:" in app_js
    assert "_tabScrollMemory" in app_js
    assert "مطابق پیش‌فرض" not in app_js
    assert "s-warn-soft" not in app_js[app_js.index("dashboardQuickRenewBar"):app_js.index("gaugeProgress")]
    assert "badge-optional" in users_modals[users_modals.index("userProfEditResellerBrand"):users_modals.index("userProfEditResellerBrand") + 220]
    assert "expBadgeElem.classList.toggle('hidden'" in admin_users_js
