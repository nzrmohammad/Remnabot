"""Tests for Traffic Transfer, Shared Pay-for-Me Links, Wallet Happy Hour Bonus, and Squad Maintenance Notice."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import select

_GB = 1024**3


@pytest.mark.anyio
async def test_transfer_user_traffic_success_and_insufficient_quota(session_factory):
    from bot.db.models import TrafficTransfer, User
    from bot.services.traffic_and_paylinks import transfer_user_traffic
    from bot.web.cache import FastCache

    accounts = [
        {"id": 101, "username": "alice_1", "status": "ACTIVE", "trafficLimitBytes": 30 * _GB, "usedTrafficBytes": 5 * _GB},
        {"id": 102, "username": "alice_2", "status": "ACTIVE", "trafficLimitBytes": 10 * _GB, "usedTrafficBytes": 2 * _GB},
        {"id": 103, "username": "alice_unlim", "status": "ACTIVE", "trafficLimitBytes": 0, "usedTrafficBytes": 0},
    ]
    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=accounts)
    remnawave.update_user_subscription = AsyncMock(return_value={"ok": True})
    cache = FastCache(redis_client=None)

    async with session_factory() as session:
        session.add(User(telegram_id=50101, username="alice_tg", language="fa"))
        await session.commit()
        # Exceeds transferable limit (remaining=25 GB, must keep 1 GB => max 24 GB)
        bad = await transfer_user_traffic(
            session,
            remnawave,
            telegram_id=50101,
            from_account_id=101,
            to_account_id=102,
            transfer_gb=25,
            cache=cache,
        )
        assert not bad["ok"]
        assert bad["status_code"] == 400
        remnawave.update_user_subscription.assert_not_called()

        # Unlimited account rejected
        unlim = await transfer_user_traffic(
            session,
            remnawave,
            telegram_id=50101,
            from_account_id=103,
            to_account_id=102,
            transfer_gb=5,
            cache=cache,
        )
        assert not unlim["ok"]

        # Valid transfer 10 GB
        ok = await transfer_user_traffic(
            session,
            remnawave,
            telegram_id=50101,
            from_account_id=101,
            to_account_id=102,
            transfer_gb=10,
            cache=cache,
        )
        assert ok["ok"]
        assert ok["transfer_gb"] == 10
        assert remnawave.update_user_subscription.await_count == 2
        src_call = remnawave.update_user_subscription.await_args_list[0]
        dst_call = remnawave.update_user_subscription.await_args_list[1]
        assert src_call.args == (101,)
        assert src_call.kwargs["traffic_limit_bytes"] == 20 * _GB
        assert dst_call.args == (102,)
        assert dst_call.kwargs["traffic_limit_bytes"] == 20 * _GB

        rows = (await session.execute(select(TrafficTransfer))).scalars().all()
        assert len(rows) == 1
        assert rows[0].transfer_gb == 10


@pytest.mark.anyio
async def test_transfer_user_traffic_compensates_source_on_dest_failure(session_factory):
    from bot.db.models import TrafficTransfer
    from bot.services.traffic_and_paylinks import transfer_user_traffic

    accounts = [
        {"id": 201, "username": "bob_1", "status": "ACTIVE", "trafficLimitBytes": 20 * _GB, "usedTrafficBytes": 0},
        {"id": 202, "username": "bob_2", "status": "ACTIVE", "trafficLimitBytes": 10 * _GB, "usedTrafficBytes": 0},
    ]
    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=accounts)
    # 1st call (debit src) succeeds, 2nd (credit dst) fails, 3rd (rollback src) succeeds
    remnawave.update_user_subscription = AsyncMock(side_effect=[{"ok": True}, None, {"ok": True}])

    async with session_factory() as session:
        res = await transfer_user_traffic(
            session,
            remnawave,
            telegram_id=50202,
            from_account_id=201,
            to_account_id=202,
            transfer_gb=5,
        )
        assert not res["ok"]
        assert res["status_code"] == 502
        assert remnawave.update_user_subscription.await_count == 3
        rollback_call = remnawave.update_user_subscription.await_args_list[2]
        assert rollback_call.args == (201,)
        assert rollback_call.kwargs["traffic_limit_bytes"] == 20 * _GB
        rows = (await session.execute(select(TrafficTransfer))).scalars().all()
        assert rows == []


@pytest.mark.anyio
async def test_shared_payment_link_lifecycle_and_refund_on_panel_error(session_factory):
    from bot.db.models import Order, Service, SharedPaymentLink, User, Wallet
    from bot.services.traffic_and_paylinks import (
        create_shared_payment_link,
        pay_shared_payment_link,
    )
    from bot.web.cache import FastCache

    async with session_factory() as session:
        creator = User(telegram_id=60101, username="creator_u", full_name="Creator", language="fa")
        payer = User(telegram_id=60102, username="payer_u", full_name="Payer", language="fa")
        svc = Service(
            name="Pro 50GB",
            traffic_gb=50,
            duration_days=30,
            price=120_000,
            hwid_limit=2,
            is_active=True,
        )
        session.add_all([
            creator,
            payer,
            Wallet(telegram_id=60101, balance=0),
            Wallet(telegram_id=60102, balance=200_000),
            svc,
        ])
        await session.commit()
        await session.refresh(svc)

        created = await create_shared_payment_link(
            session,
            creator_telegram_id=60101,
            service_id=svc.id,
            bot_username="remnabot_test",
        )
        assert created["ok"]
        code = created["link"]["code"]
        assert created["link"]["amount"] == 120_000
        assert created["link"]["share_url"] == f"https://t.me/remnabot_test?start=pay_{code}"

        # Panel failure refunds payer atomically and resets link to pending
        remna_fail = MagicMock()
        remna_fail.create_user = AsyncMock(return_value=None)
        failed_res = await pay_shared_payment_link(
            session,
            remna_fail,
            code=code,
            payer_telegram_id=60102,
            cache=FastCache(redis_client=None),
        )
        assert not failed_res["ok"]
        payer_wallet = (await session.execute(select(Wallet).where(Wallet.telegram_id == 60102))).scalar_one()
        assert payer_wallet.balance == 200_000

        # Panel success credits order to creator and debits payer
        remna_ok = MagicMock()
        remna_ok.create_user = AsyncMock(return_value={"id": 888, "username": "u60101_abcd"})
        bot = MagicMock()
        bot.send_message = AsyncMock()
        ok_res = await pay_shared_payment_link(
            session,
            remna_ok,
            code=code,
            payer_telegram_id=60102,
            bot=bot,
            cache=FastCache(redis_client=None),
        )
        assert ok_res["ok"]
        assert ok_res["new_balance"] == 80_000

    async with session_factory() as verify_session:
        payer_wallet = (await verify_session.execute(select(Wallet).where(Wallet.telegram_id == 60102))).scalar_one()
        assert payer_wallet.balance == 80_000

        orders = (await verify_session.execute(select(Order).where(Order.telegram_id == 60101))).scalars().all()
        assert len(orders) == 1
        assert orders[0].amount == 120_000

        link_row = (await verify_session.execute(select(SharedPaymentLink).where(SharedPaymentLink.code == code))).scalar_one()
        assert link_row.status == "paid"
        assert link_row.payer_telegram_id == 60102

        # Duplicate settlement is rejected
        dup_res = await pay_shared_payment_link(
            verify_session,
            remna_ok,
            code=code,
            payer_telegram_id=60102,
        )
        assert not dup_res["ok"]


@pytest.mark.anyio
async def test_shared_payment_link_list_and_cancel(session_factory):
    from bot.db.models import Service, User
    from bot.services.traffic_and_paylinks import (
        cancel_shared_payment_link,
        create_shared_payment_link,
        list_user_shared_payment_links,
    )

    async with session_factory() as session:
        session.add(User(telegram_id=60201, username="lister", full_name="Lister", language="fa"))
        svc = Service(name="Starter 20GB", traffic_gb=20, duration_days=30, price=80_000, hwid_limit=2, is_active=True)
        session.add(svc)
        await session.commit()
        await session.refresh(svc)

        created = await create_shared_payment_link(
            session,
            creator_telegram_id=60201,
            service_id=svc.id,
            bot_username="remnabot_test",
        )
        assert created["ok"]
        code = created["link"]["code"]

        links = await list_user_shared_payment_links(session, creator_telegram_id=60201, bot_username="remnabot_test")
        assert len(links) == 1
        assert links[0]["code"] == code
        assert links[0]["status"] == "pending"

        # Another user cannot cancel someone else's link
        other_cancel = await cancel_shared_payment_link(session, creator_telegram_id=60299, code=code, lang="en")
        assert not other_cancel["ok"]

        # Creator cancels successfully
        cancelled = await cancel_shared_payment_link(session, creator_telegram_id=60201, code=code, lang="fa")
        assert cancelled["ok"]
        links_after = await list_user_shared_payment_links(session, creator_telegram_id=60201, bot_username="remnabot_test")
        assert links_after[0]["status"] == "cancelled"


@pytest.mark.anyio
async def test_wallet_happy_hour_bonus_calculation_and_credit(session_factory):
    from bot.db.models import User, Wallet
    from bot.db.repositories.wallet_repo import WalletRepository
    from bot.services.promotions import (
        compute_wallet_happy_hour_bonus,
        credit_topup_with_happy_hour,
    )

    future_end = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    past_end = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()

    active_settings = SimpleNamespace(
        wallet_bonus_enabled=True,
        wallet_bonus_percent=20,
        wallet_bonus_min_amount=100_000,
        wallet_bonus_ends_at=future_end,
    )
    expired_settings = SimpleNamespace(
        wallet_bonus_enabled=True,
        wallet_bonus_percent=20,
        wallet_bonus_min_amount=100_000,
        wallet_bonus_ends_at=past_end,
    )

    assert compute_wallet_happy_hour_bonus(50_000, active_settings)[:2] == (0, 50_000)
    b_act, eff_act, info_act = compute_wallet_happy_hour_bonus(200_000, active_settings)
    assert (b_act, eff_act, info_act["percent"]) == (40_000, 240_000, 20)
    assert compute_wallet_happy_hour_bonus(200_000, expired_settings)[:2] == (0, 200_000)

    async with session_factory() as session:
        session.add_all([User(telegram_id=70101, username="hh_user", language="fa"), Wallet(telegram_id=70101, balance=10_000)])
        await session.commit()

        new_bal, bonus_amt = await credit_topup_with_happy_hour(
            session,
            WalletRepository(session),
            70101,
            200_000,
            store_settings=active_settings,
        )
        await session.commit()
        assert bonus_amt == 40_000
        assert new_bal == 250_000


def test_squad_maintenance_notice_filtering():
    from bot.services.promotions import resolve_squad_maintenance_notice

    cfg_specific = json.dumps({
        "enabled": True,
        "squad_uuids": ["sq-de-1"],
        "message": "German nodes updating",
    })
    s_specific = SimpleNamespace(squad_maintenance_json=cfg_specific)
    sq_map = {"sq-de-1": "Germany VIP", "sq-nl-1": "Netherlands"}

    de_accounts = [{"id": 1, "activeInternalSquads": [{"uuid": "sq-de-1"}]}]
    nl_accounts = [{"id": 2, "activeInternalSquads": [{"uuid": "sq-nl-1"}]}]

    notice_de = resolve_squad_maintenance_notice(de_accounts, s_specific, squads_map=sq_map)
    assert notice_de is not None
    assert notice_de["squad_names"] == ["Germany VIP"]
    assert notice_de["message"] == "German nodes updating"

    assert resolve_squad_maintenance_notice(nl_accounts, s_specific, squads_map=sq_map) is None

    s_global = SimpleNamespace(
        squad_maintenance_json=json.dumps({"enabled": True, "squad_uuids": ["*"], "message": "Global maintenance"})
    )
    notice_global = resolve_squad_maintenance_notice(nl_accounts, s_global, squads_map=sq_map)
    assert notice_global is not None
    assert notice_global["is_global"] is True


@pytest.mark.anyio
async def test_user_engagement_http_endpoints_for_traffic_and_pay_link(session_factory):
    from bot.db.models import Service, User, Wallet
    from bot.web.user_engagement import (
        get_user_pay_link_info,
        post_user_pay_link_create,
        post_user_pay_link_pay,
        post_user_traffic_transfer,
    )

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=80101, username="u_creator", full_name="Alice", language="fa"),
            User(telegram_id=80102, username="u_friend", full_name="Bob", language="fa"),
            Wallet(telegram_id=80101, balance=0),
            Wallet(telegram_id=80102, balance=150_000),
            Service(name="Gold 30GB", traffic_gb=30, duration_days=30, price=90_000, hwid_limit=2, is_active=True),
        ])
        await session.commit()
        svc = (await session.execute(select(Service))).scalar_one()

        remnawave = MagicMock()
        remnawave.get_users_by_telegram_id = AsyncMock(return_value=[
            {"id": 301, "username": "u_a", "status": "ACTIVE", "trafficLimitBytes": 20 * _GB, "usedTrafficBytes": 0},
            {"id": 302, "username": "u_b", "status": "ACTIVE", "trafficLimitBytes": 10 * _GB, "usedTrafficBytes": 0},
        ])
        remnawave.update_user_subscription = AsyncMock(return_value={"ok": True})
        remnawave.create_user = AsyncMock(return_value={"id": 401, "username": "u80101_99"})

        bot = MagicMock()
        bot.send_message = AsyncMock()
        bot.get_me = AsyncMock(return_value=SimpleNamespace(username="test_vpnbot"))

        from aiohttp import web

        app = web.Application()
        app.update({
            "session_factory": session_factory,
            "remnawave": remnawave,
            "bot": bot,
            "cache": None,
            "redis": None,
        })

        async def _json_req(method: str, path: str, tg_id: int, payload: dict | None = None, match_info: dict | None = None):
            req = make_mocked_request(method, path, match_info=match_info or {}, app=app)
            req["user"] = {"id": tg_id}
            if payload is not None:
                req.json = AsyncMock(return_value=payload)
            return req

        # Traffic transfer HTTP handler
        tr_req = await _json_req("POST", "/api/user/traffic/transfer", 80101, {"from_account_id": 301, "to_account_id": 302, "transfer_gb": 5})
        tr_resp = await post_user_traffic_transfer(tr_req)
        assert tr_resp.status == 200
        assert json.loads(tr_resp.body)["transfer_gb"] == 5

        # Pay-link create -> get -> pay HTTP handlers
        cr_req = await _json_req("POST", "/api/user/pay-link/create", 80101, {"service_id": svc.id})
        cr_resp = await post_user_pay_link_create(cr_req)
        assert cr_resp.status == 200
        code = json.loads(cr_resp.body)["link"]["code"]

        info_req = await _json_req("GET", f"/api/user/pay-link/{code}", 80102, match_info={"code": code})
        info_resp = await get_user_pay_link_info(info_req)
        assert info_resp.status == 200
        assert json.loads(info_resp.body)["link"]["amount"] == 90_000

        pay_req = await _json_req("POST", "/api/user/pay-link/pay", 80102, {"code": code})
        pay_resp = await post_user_pay_link_pay(pay_req)
        assert pay_resp.status == 200
        assert json.loads(pay_resp.body)["new_balance"] == 60_000


def test_wave5_ui_wiring_present():
    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    acc_modals = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    com_modals = Path("bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    wal_partial = Path("bot/web/templates/partials/app/tab_wallet.html").read_text(encoding="utf-8")
    wal_modals = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")

    assert 'id="squadMaintenanceBanner"' in app_html
    assert 'id="switchAccTransferTrafficBox"' in acc_modals
    assert 'id="checkoutSharePayLinkBtn"' in com_modals
    assert 'id="sharedPayLinkModal"' in com_modals
    assert 'id="walletHappyHourBanner"' in wal_partial
    assert 'id="topupHappyHourBanner"' in wal_modals
    assert 'id="settingWalletBonusEnabled"' in admin_html
    assert 'id="settingSquadMaintEnabled"' in admin_html


@pytest.mark.anyio
async def test_manual_admin_backup_sends_only_to_topic_never_dm(session_factory, tmp_path):
    from unittest.mock import patch

    from bot.db.models import User
    from bot.db.repositories.user_repo import UserRepository
    from bot.handlers.admin_ops import admin_database_backup

    async with session_factory() as session:
        session.add(User(telegram_id=91001, username="adm_bak", language="fa"))
        await session.commit()

        call = AsyncMock()
        call.from_user = SimpleNamespace(id=91001, username="adm_bak")
        call.answer = AsyncMock()
        bot = MagicMock()
        bot.send_document = AsyncMock(return_value=SimpleNamespace(message_id=777))
        bot.delete_message = AsyncMock()

        fake_zip = tmp_path / "remnabot_backup_test.zip"
        fake_zip.write_bytes(b"PK\x03\x04test")

        # 1. With ADMIN_CHAT_ID + ADMIN_TOPIC_BACKUPS -> sends ONLY to group topic, NOT private chat
        with (
            patch("bot.handlers.admin_ops.authorize_callback", AsyncMock(return_value=True)),
            patch("bot.handlers.admin_ops.create_database_backup", AsyncMock(return_value=fake_zip)),
            patch(
                "bot.config.get_settings",
                return_value=SimpleNamespace(
                    BACKUP_PASSWORD="pw",
                    ADMIN_CHAT_ID=-100999888,
                    ADMIN_TOPIC_BACKUPS=42,
                    ADMIN_TOPIC_ALERTS=None,
                    ADMIN_TOPIC_TOPUPS=None,
                    ADMIN_TOPIC_ORDERS=None,
                    ADMIN_TOPIC_SUPPORT=None,
                    ADMIN_TOPIC_REPORTS=None,
                    ADMIN_TOPIC_NODES=None,
                    ADMIN_TOPIC_CRYPTO=None,
                    ADMIN_TOPIC_ERRORS=None,
                    ADMIN_TOPIC_SMS_MANUAL=None,
                    ADMIN_TOPIC_SMS_LOGS=None,
                    SUPPORT_CONTACT="",
                    TRIAL_ENABLED=False,
                    TRIAL_DURATION_DAYS=1,
                    TRIAL_TRAFFIC_GB=1,
                    REFERRAL_REWARD_GB=0,
                    DEFAULT_SQUAD_UUID="",
                    TOPUP_MIN_AMOUNT=10000,
                    EXPIRY_GRACE_DAYS=3,
                    EXPIRY_REMIND_DAYS="3,1",
                    CARD_NUMBER="",
                    CARD_HOLDER="",
                    NOBITEX_TOKEN="",
                    BOT_TOKEN="tok",
                    TIMEZONE="Asia/Tehran",
                    WEB_APP_URL="",
                ),
            ),
        ):
            await admin_database_backup(call, bot, UserRepository(session), session)
        bot.send_document.assert_awaited_once()
        kw = bot.send_document.await_args.kwargs
        assert kw["chat_id"] == -100999888
        assert kw["message_thread_id"] == 42

        # 2. Without topic configured -> refuses to send to DM
        bot.send_document.reset_mock()
        no_topic_cfg = SimpleNamespace(
            BACKUP_PASSWORD="pw",
            ADMIN_CHAT_ID=-100999888,
            ADMIN_TOPIC_BACKUPS=None,
            ADMIN_TOPIC_ALERTS=None,
            ADMIN_TOPIC_TOPUPS=None,
            ADMIN_TOPIC_ORDERS=None,
            ADMIN_TOPIC_SUPPORT=None,
            ADMIN_TOPIC_REPORTS=None,
            ADMIN_TOPIC_NODES=None,
            ADMIN_TOPIC_CRYPTO=None,
            ADMIN_TOPIC_ERRORS=None,
            ADMIN_TOPIC_SMS_MANUAL=None,
            ADMIN_TOPIC_SMS_LOGS=None,
            SUPPORT_CONTACT="",
            TRIAL_ENABLED=False,
            TRIAL_DURATION_DAYS=1,
            TRIAL_TRAFFIC_GB=1,
            REFERRAL_REWARD_GB=0,
            DEFAULT_SQUAD_UUID="",
            TOPUP_MIN_AMOUNT=10000,
            EXPIRY_GRACE_DAYS=3,
            EXPIRY_REMIND_DAYS="3,1",
            CARD_NUMBER="",
            CARD_HOLDER="",
            NOBITEX_TOKEN="",
            BOT_TOKEN="tok",
            TIMEZONE="Asia/Tehran",
            WEB_APP_URL="",
        )
        with (
            patch("bot.handlers.admin_ops.authorize_callback", AsyncMock(return_value=True)),
            patch("bot.handlers.admin_ops.create_database_backup", AsyncMock(return_value=fake_zip)),
            patch("bot.config.get_settings", return_value=no_topic_cfg),
            patch("bot.services.app_settings.get_settings", return_value=no_topic_cfg),
        ):
            await admin_database_backup(call, bot, UserRepository(session), session)
        bot.send_document.assert_not_awaited()


@pytest.mark.anyio
async def test_bot_server_status_includes_country_name(session_factory):
    from unittest.mock import patch

    from bot.db.models import User
    from bot.db.repositories.user_repo import UserRepository
    from bot.handlers.admin_nodes import admin_nodes_monitor
    from bot.services.formatting import resolve_node_country_label

    flag, cname = resolve_node_country_label({"name": "Node-1", "countryCode": "DE"}, lang="fa")
    assert flag == "🇩🇪"
    assert cname == "آلمان"

    rendered_texts: list[str] = []

    async def _fake_render(_bot, _user, _repo, text, _markup=None):
        rendered_texts.append(text)

    async with session_factory() as session:
        session.add(User(telegram_id=91002, username="adm_nodes", language="fa"))
        await session.commit()

        call = AsyncMock()
        call.from_user = SimpleNamespace(id=91002, username="adm_nodes")
        call.answer = AsyncMock()
        remna = MagicMock()
        remna.get_nodes = AsyncMock(return_value=[
            {"name": "DE", "address": "1.2.3.4", "port": 2222, "countryCode": "DE", "isConnected": True}
        ])

        with (
            patch("bot.handlers.admin_nodes._is_admin", return_value=True),
            patch("bot.handlers.admin_nodes.render_menu", side_effect=_fake_render),
        ):
            await admin_nodes_monitor(call, MagicMock(), UserRepository(session), remna)

        assert len(rendered_texts) == 1
        assert "آلمان" in rendered_texts[0]
        assert "🇩🇪" in rendered_texts[0]


def test_solar_and_lucide_icon_packs_present_and_wired():
    icons_dir = Path("bot/web/static/img/icons")
    for pack_dir_name in ("solar", "lucide", "phosphor", "mingcute", "telegram"):
        pdir = icons_dir / pack_dir_name
        assert pdir.is_dir(), f"Missing {pack_dir_name} icon dir"
        for core_icon in (
            "dashboard.svg",
            "wallet.svg",
            "shop.svg",
            "profile.svg",
            "reports.svg",
            "shield.svg",
            "medal-gold.svg",
            "medal-silver.svg",
            "medal-bronze.svg",
            "github.svg",
            "email.svg",
            "tv.svg",
            "cloud.svg",
            "gauge.svg",
            "cpu.svg",
            "power.svg",
            "verified.svg",
            "send.svg",
            "trend.svg",
        ):
            assert (pdir / core_icon).is_file(), f"Missing {pack_dir_name}/{core_icon}"
            assert (icons_dir / core_icon).is_file(), f"Missing root {core_icon}"

    assert "<circle cx=\"16\" cy=\"18.2\"" in (icons_dir / "telegram" / "medal-gold.svg").read_text(encoding="utf-8")
    assert "<circle cx=\"16\" cy=\"18.2\"" in (icons_dir / "telegram" / "medal-silver.svg").read_text(encoding="utf-8")
    assert "<circle cx=\"16\" cy=\"18.2\"" in (icons_dir / "telegram" / "medal-bronze.svg").read_text(encoding="utf-8")
    assert "<rect" not in (icons_dir / "telegram" / "chevron-down.svg").read_text(encoding="utf-8")
    assert "<rect" not in (icons_dir / "telegram" / "arrow-left.svg").read_text(encoding="utf-8")
    assert (icons_dir / "telegram" / "mono" / "zap.svg").is_file()

    profile_html = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    for btn_id in (
        "iconPackFluentBtn",
        "iconPackSolarBtn",
        "iconPackLucideBtn",
        "iconPackPhosphorBtn",
        "iconPackMingcuteBtn",
        "iconPackTelegramBtn",
    ):
        assert f'id="{btn_id}"' in profile_html
    assert "setUserIconPack" in Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    icons_js = Path("bot/web/static/js/icons.js").read_text(encoding="utf-8")
    assert "'phosphor'" in icons_js and "'mingcute'" in icons_js and "'telegram'" in icons_js


@pytest.mark.anyio
async def test_bot_admin_extended_panels_and_live_node_actions(session_factory):
    from unittest.mock import patch

    from bot.db.models import User
    from bot.db.repositories.user_repo import UserRepository
    from bot.handlers.admin import admin_panel
    from bot.handlers.admin_extended import (
        admin_growth_menu,
        admin_reconcile_trigger,
        admin_system_health_view,
        admin_toggle_flash_sale,
    )
    from bot.handlers.admin_nodes import admin_node_execute_action

    async with session_factory() as session:
        session.add(User(telegram_id=95001, username="super_adm", language="fa"))
        await session.commit()
        u_repo = UserRepository(session)

        bot = MagicMock(cache=None, session_factory=session_factory)
        state = AsyncMock()
        captured_kbs: list[list[str]] = []

        async def _capture(_bot, _u, _repo, _txt, markup=None, **_kw):
            if markup and getattr(markup, "inline_keyboard", None):
                captured_kbs.append([b.callback_data for row in markup.inline_keyboard for b in row if b.callback_data])

        def _call(data: str):
            c = MagicMock()
            c.from_user = SimpleNamespace(id=95001, username="super_adm", language_code="fa")
            c.data = data
            c.answer = AsyncMock()
            return c

        with (
            patch("bot.handlers.admin.get_effective_admin_role", AsyncMock(return_value="superadmin")),
            patch("bot.handlers.admin.render_menu", side_effect=_capture),
        ):
            await admin_panel(_call("menu:admin"), bot, u_repo, state, session=session)

        assert captured_kbs
        cbs = set(captured_kbs[0])
        assert {"adm:coupons", "adm:orders", "adm:growth", "adm:tickets", "adm:health", "adm:ext_tools"} <= cbs

        # Live node restart via bot
        remna = MagicMock()
        remna.restart_node = AsyncMock(return_value=(True, "Restart OK"))
        remna.get_nodes = AsyncMock(return_value=[])
        with (
            patch("bot.handlers.admin_nodes.authorize_callback", AsyncMock(return_value=True)),
            patch("bot.handlers.admin_nodes.render_menu", AsyncMock()),
        ):
            await admin_node_execute_action(_call("adm:nd:rst:node-uuid-1234"), bot, u_repo, remna, session)
        remna.restart_node.assert_awaited_once_with("node-uuid-1234")

        # System health + manual reconcile
        fake_health = {
            "db": {"ok": True, "latency_ms": 2},
            "redis": {"status": "disabled"},
            "remnawave": {"healthy": True, "nodes_online": 1, "nodes_total": 1},
            "reconciliation": {"stale_pending_orders": 0, "stalled_crypto_invoices": 0, "stalled_card_invoices": 0},
            "watchers": {"auto_backup": {"status": "ok"}},
        }
        with (
            patch("bot.handlers.admin_extended.authorize_callback", AsyncMock(return_value=True)),
            patch("bot.services.system_health.collect_system_health", AsyncMock(return_value=fake_health)),
            patch("bot.services.reconcile.run_reconcile", AsyncMock(return_value=2)),
            patch("bot.handlers.admin_extended.render_menu", AsyncMock()),
        ):
            await admin_system_health_view(_call("adm:health"), bot, u_repo, session, remna)
            c_rec = _call("adm:reconcile")
            await admin_reconcile_trigger(c_rec, bot, u_repo, session, remna, session_factory=session_factory)
            c_rec.answer.assert_awaited()

        # Growth toggle flash sale
        with (
            patch("bot.handlers.admin_extended.authorize_callback", AsyncMock(return_value=True)),
            patch("bot.handlers.admin_extended.render_menu", AsyncMock()),
        ):
            await admin_toggle_flash_sale(_call("adm:gr:tgl_flash"), bot, u_repo, session)
            await admin_growth_menu(_call("adm:growth"), bot, u_repo, session)


@pytest.mark.anyio
async def test_audit_p0_p1_p2_hardening_fixes(session_factory):
    from unittest.mock import patch

    from bot.db.models import Order, OrderStatus, Service, User, Wallet
    from bot.db.repositories.user_repo import UserRepository
    from bot.db.repositories.wallet_repo import WalletRepository
    from bot.handlers.admin_orders_detail import order_view_or_refund
    from bot.handlers.admin_user_wallet import balance_change_save
    from bot.services.remnawave_users import RemnawaveUsersMixin
    from bot.services.traffic_and_paylinks import (
        create_shared_payment_link,
        pay_shared_payment_link,
    )
    from bot.web.admin_common import _check_admin

    # 1. P0 create_user receives traffic_gb + expire_at_iso (NOT swallowed traffic_limit_gb/expire_at)
    captured_payloads: list[dict] = []

    class _FakeClient(RemnawaveUsersMixin):
        async def _request(self, method, url, json_data=None):
            captured_payloads.append(json_data or {})
            return {"response": {"id": 9901, "username": (json_data or {}).get("username")}}

        def _extract_panel_error(self, _resp):
            return "err"

        @property
        def _client(self):
            class _Resp:
                status_code = 201

                def raise_for_status(self):
                    return None

                def json(self):
                    return {"response": {"id": 9901, "username": captured_payloads[-1]["username"]}}
            class _Http:
                async def post(self, _u, json=None):
                    captured_payloads.append(json or {})
                    return _Resp()
            return _Http()

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=97001, username="p0_cr", language="fa"),
            User(telegram_id=97002, username="p0_pay", language="fa"),
            Wallet(telegram_id=97001, balance=0),
            Wallet(telegram_id=97002, balance=100_000),
            Service(name="P0 40GB", traffic_gb=40, duration_days=30, price=50_000, hwid_limit=2, is_active=True),
        ])
        await session.commit()
        svc = (await session.execute(select(Service).where(Service.name == "P0 40GB"))).scalar_one()

        created = await create_shared_payment_link(session, creator_telegram_id=97001, service_id=svc.id)
        assert created["ok"]
        paid = await pay_shared_payment_link(
            session, _FakeClient(), code=created["link"]["code"], payer_telegram_id=97002
        )
        assert paid["ok"]
        assert captured_payloads
        assert captured_payloads[0]["trafficLimitBytes"] == 40 * _GB

        # 2. P1 Refund aborts wallet credit if _revert_panel_subscription fails
        ord_row = Order(
            telegram_id=97001,
            service_id=svc.id,
            service_name="P0 40GB",
            amount=50_000,
            duration_days=30,
            traffic_gb=40,
            panel_user_id=9901,
            status=OrderStatus.PAID.value,
        )
        session.add(ord_row)
        await session.commit()
        await session.refresh(ord_row)

        call_ref = AsyncMock()
        call_ref.from_user = SimpleNamespace(id=1, username="adm")
        call_ref.data = f"adm:ord:refyes:{ord_row.id}:all:0"
        call_ref.answer = AsyncMock()
        remna_fail = MagicMock()
        with (
            patch("bot.handlers.admin_orders_detail._is_admin", return_value=True),
            patch("bot.handlers.admin_orders_detail._revert_panel_subscription", AsyncMock(side_effect=RuntimeError("panel down"))),
        ):
            await order_view_or_refund(
                call_ref, MagicMock(), UserRepository(session), session, AsyncMock(), remnawave=remna_fail
            )
        assert await WalletRepository(session).get_balance(97001) == 0

        # 3. P1 Admin subtraction refuses overdraft cleanly without clamping to 0
        msg_sub = MagicMock()
        msg_sub.from_user = SimpleNamespace(id=1, username="adm")
        msg_sub.chat = SimpleNamespace(id=1)
        msg_sub.message_id = 55
        msg_sub.text = "200000"
        state_sub = AsyncMock()
        state_sub.get_data = AsyncMock(return_value={"balance_tid": 97002, "balance_action": "sub"})
        with (
            patch("bot.handlers.admin_user_wallet._is_admin", return_value=True),
            patch("bot.handlers.admin_user_wallet.delete_message_silently", AsyncMock()),
            patch("bot.handlers.admin_user_wallet.render_menu", AsyncMock()) as m_render,
        ):
            await balance_change_save(msg_sub, MagicMock(), UserRepository(session), session, state_sub)
            m_render.assert_awaited()
        assert await WalletRepository(session).get_balance(97002) == 50_000

    # 4. Security: _check_admin rejects invalid admin_role
    req_bad = MagicMock()
    req_bad.get = lambda k, d=None: {"id": 97001, "is_admin": True, "admin_role": "bogus"} if k == "user" else d
    assert _check_admin(req_bad) is None
