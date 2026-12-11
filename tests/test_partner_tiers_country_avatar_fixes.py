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
    assert "settingRefPartnerTiersEnabled" in admin_html
    assert "settingPartnerTier4Pct" in admin_html
    assert "profilePartnerProgramBox" in tab_profile
    assert "تمدید سریع همین سرویس" not in app_js
    assert '.nav-btn[data-tab="tab-shop"]' in app_js
    assert "<span>${escapeHtml(code)}</span>" not in admin_users_js
