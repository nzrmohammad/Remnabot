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
