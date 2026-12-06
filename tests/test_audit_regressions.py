from aiohttp import web

"""Regression tests for audit findings and critical fixes.

Covers:
1. Reconcile safety: NEVER disables existing renewal accounts, but disables new uncharged accounts.
2. Reconcile crash window closure: disables new account by looking up panel_username if panel_user_id is None.
3. Concurrent coupon overuse prevention: atomic reservation prevents overuse beyond max_uses.
4. TMA Coupon rollback/safety on purchase failure.
5. Purchase failure compensation (panel renewal state rollback & no premature traffic wipe).
6. TON verification replay attack, atomic tx_hash index, and clock skew protection.
7. Purchase concurrency locking (double-tap protection).
8. Database receipt_hash deduplication and unique index safety.
"""
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import text

from bot.db.models import Coupon, CryptoInvoice, Order, Service, User, Wallet
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.order_repo import OrderRepository
from bot.services.crypto.ton import verify_and_credit_ton_invoice
from bot.services.purchases import PurchaseResult, execute_purchase
from bot.services.reconcile import run_reconcile


@pytest.mark.anyio
async def test_purchase_concurrency_lock_rejects_concurrent_requests():
    """Verify concurrent purchase attempts on the same telegram_id are rejected with kind='conflict'."""
    remnawave = MagicMock()
    session = AsyncMock()
    service = MagicMock()
    service.id = 1
    service.name = "Plan A"
    service.price = 10000

    tid = 987654321

    # Simulate an acquired lock
    from bot.services.purchases import _get_purchase_lock
    lock = _get_purchase_lock(tid)
    await lock.acquire()
    try:
        res = await execute_purchase(remnawave, session, service, tid)
        assert res.ok is False
        assert res.kind == "conflict"
    finally:
        lock.release()


@pytest.mark.anyio
async def test_renewal_balance_race_triggers_compensation():
    """Verify that if balance deduction fails after renewal, compensation reverts panel changes and traffic is NOT prematurely reset."""
    remnawave = MagicMock()
    tid = 11223344

    existing_account = {
        "id": 55,
        "username": "user_55",
        "expireAt": "2026-11-01T00:00:00Z",
        "trafficLimitBytes": 10 * 1024**3,
        "status": "ACTIVE",
    }
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[existing_account])
    remnawave.update_user_subscription = AsyncMock(return_value={"id": 55, "username": "user_55"})
    remnawave.reset_user_traffic = AsyncMock()

    service = MagicMock()
    service.id = 2
    service.name = "30 Days Renewal"
    service.price = 50000
    service.duration_days = 30
    service.traffic_gb = 20
    service.traffic_strategy = "NO_RESET"
    service.hwid_limit = 2
    service.squad_uuid = None

    session = AsyncMock()
    # 1st call: SELECT wallet.balance -> 100000 (passes initial check)
    # 2nd call: UPDATE wallets SET balance = balance - price -> None (simulates race/double-spend)
    res_mock1 = MagicMock(scalar_one_or_none=MagicMock(return_value=100000))
    res_mock2 = MagicMock(scalar_one_or_none=MagicMock(return_value=None))
    session.execute = AsyncMock(side_effect=[res_mock1, res_mock2])
    session.commit = AsyncMock()

    with patch("bot.services.app_settings.is_maintenance", AsyncMock(return_value=False)), \
         patch("bot.services.purchases.get_store_settings", AsyncMock(return_value=MagicMock(default_squad_uuid=None))), \
         patch("bot.services.purchases.OrderRepository") as mock_order_repo:

        mock_repo_inst = MagicMock()
        mock_order_repo.return_value = mock_repo_inst
        mock_repo_inst.create = AsyncMock(return_value=MagicMock(id=1))
        mock_repo_inst.mark_failed = AsyncMock()

        res = await execute_purchase(remnawave, session, service, tid)
        assert res.ok is False
        assert res.kind == "failed"

        # Verify update_user_subscription was called twice:
        # 1. Renewal update
        # 2. Compensation revert back to old values
        assert remnawave.update_user_subscription.call_count == 2
        revert_call = remnawave.update_user_subscription.call_args_list[1]
        assert revert_call[0][0] == 55
        assert revert_call[0][1] == "2026-11-01T00:00:00Z"
        assert revert_call[0][2] == 10 * 1024**3
        mock_repo_inst.mark_failed.assert_awaited_once()

        # Traffic must NEVER have been reset because deduction failed
        remnawave.reset_user_traffic.assert_not_called()


@pytest.mark.anyio
async def test_reconcile_only_disables_new_accounts_not_renewals(session_factory):
    """Verify that run_reconcile disables new uncharged accounts, but NEVER touches existing renewal accounts."""
    tid = 55667788
    async with session_factory() as session:
        user = User(telegram_id=tid, username="stale_user", full_name="Stale")
        session.add(user)
        await session.flush()
        # Order 1: Brand new account that crashed mid-purchase
        new_stale_order = Order(
            telegram_id=tid,
            service_name="New Plan",
            amount=50000,
            status="pending",
            panel_user_id=999,
            is_renewal=False,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=25),
        )
        # Order 2: Existing paying customer renewal that crashed mid-purchase
        renewal_stale_order = Order(
            telegram_id=tid,
            service_name="Renewal Plan",
            amount=50000,
            status="pending",
            panel_user_id=888,
            is_renewal=True,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=25),
        )
        session.add_all([new_stale_order, renewal_stale_order])
        await session.commit()

    remnawave = MagicMock()
    remnawave.set_user_status = AsyncMock(return_value={"id": 999, "status": "DISABLED"})
    bot = MagicMock()
    bot.send_message = AsyncMock()

    closed = await run_reconcile(bot, session_factory, remnawave=remnawave)
    assert closed == 2

    # CRITICAL: set_user_status must be called ONLY once for 999 (new account), NOT for 888 (renewal)!
    remnawave.set_user_status.assert_called_once_with(999, "DISABLED")

    async with session_factory() as session:
        repo = OrderRepository(session)
        orders = await repo.list_for_user(tid)
        assert len(orders) == 2
        assert all(o.status == "failed" for o in orders)


@pytest.mark.anyio
async def test_reconcile_looks_up_username_when_panel_user_id_is_none(session_factory):
    """Verify that if process crashed before panel_user_id commit, reconcile looks up panel_username to disable."""
    tid = 66778899
    username = f"u{tid}_abcd"
    async with session_factory() as session:
        user = User(telegram_id=tid, username="crash_user", full_name="Crash")
        session.add(user)
        await session.flush()
        stale_order = Order(
            telegram_id=tid,
            service_name="Crash Plan",
            amount=50000,
            status="pending",
            panel_user_id=None,  # Not saved yet before crash
            panel_username=username,  # Saved upfront
            is_renewal=False,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=25),
        )
        session.add(stale_order)
        await session.commit()

    remnawave = MagicMock()
    remnawave.get_user_by_username = AsyncMock(return_value={"id": 777, "username": username})
    remnawave.set_user_status = AsyncMock(return_value={"id": 777, "status": "DISABLED"})
    bot = MagicMock()
    bot.send_message = AsyncMock()

    closed = await run_reconcile(bot, session_factory, remnawave=remnawave)
    assert closed == 1

    remnawave.get_user_by_username.assert_awaited_once_with(username)
    remnawave.set_user_status.assert_awaited_once_with(777, "DISABLED")


@pytest.mark.anyio
async def test_concurrent_coupon_reservation_prevents_overuse(session_factory):
    """Verify that when two users attempt to use a single-use coupon concurrently, only one gets the discount."""
    async with session_factory() as session:
        u1 = User(telegram_id=111, username="u1", full_name="U1")
        u2 = User(telegram_id=222, username="u2", full_name="U2")
        w1 = Wallet(telegram_id=111, balance=50000)
        w2 = Wallet(telegram_id=222, balance=50000)
        svc = Service(id=10, name="Limited Svc", price=40000, duration_days=30, traffic_gb=10, is_active=True)
        # Coupon strictly limited to 1 total use
        cpn = Coupon(code="SINGLE_USE", discount_amount=10000, max_uses=1, is_active=True, used_count=0)
        session.add_all([u1, u2, w1, w2, svc, cpn])
        await session.commit()

    remnawave = MagicMock()
    remnawave.create_user = AsyncMock(return_value={"id": 1, "username": "u1", "subscriptionUrl": "http://sub"})
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[])

    with patch("bot.services.app_settings.is_maintenance", AsyncMock(return_value=False)), \
         patch("bot.services.purchases.get_store_settings", AsyncMock(return_value=MagicMock(default_squad_uuid=None))):

        # User 1 claims the coupon
        async with session_factory() as s1:
            res1 = await execute_purchase(
                remnawave, s1, svc, 111,
                discount_amount=10000,
                coupon_code="SINGLE_USE",
            )
            assert res1.ok is True

        # User 2 tries to claim the same coupon concurrently
        async with session_factory() as s2:
            res2 = await execute_purchase(
                remnawave, s2, svc, 222,
                discount_amount=10000,
                coupon_code="SINGLE_USE",
            )
            assert res2.ok is False
            assert res2.kind == "coupon_exhausted"


@pytest.mark.anyio
async def test_ton_verification_clock_skew_and_replay_protection(session_factory):
    """Verify TON verification rejects transactions older than invoice creation and duplicate hashes."""
    tid = 998877
    now = datetime.now(timezone.utc)

    async with session_factory() as session:
        user = User(telegram_id=tid, username="ton_user", full_name="Ton")
        wallet = Wallet(telegram_id=tid, balance=0)
        session.add_all([user, wallet])

        invoice = CryptoInvoice(
            id=101,
            telegram_id=tid,
            amount_toman=150000,
            amount_ton="1.5",
            nanotons=1500000000,
            comment="REMNA-TON-1",
            pay_address="EQB_test_address",
            status="pending",
            created_at=now,
            expires_at=now + timedelta(minutes=30),
        )
        session.add(invoice)
        await session.commit()

    # Case 1: Clock skew older than invoice creation - 60s
    old_tx = {
        "comment": "REMNA-TON-1",
        "nanotons": 1500000000,
        "tx_hash": "tx_skew_old_hash",
        "utime": int((now - timedelta(seconds=120)).timestamp()),
    }
    async with session_factory() as session:
        repo = CryptoRepository(session)
        inv = await repo.get_by_id(101)
        assert inv is not None
        is_paid, new_bal, tx = await verify_and_credit_ton_invoice(session, inv, [old_tx])
        assert is_paid is False
        assert new_bal == 0

    # Case 2: Valid transaction timestamp -> success
    valid_tx = {
        "comment": "REMNA-TON-1",
        "nanotons": 1500000000,
        "tx_hash": "tx_valid_first_time",
        "utime": int((now + timedelta(seconds=10)).timestamp()),
    }
    async with session_factory() as session:
        repo = CryptoRepository(session)
        inv = await repo.get_by_id(101)
        assert inv is not None
        is_paid, new_bal, tx = await verify_and_credit_ton_invoice(session, inv, [valid_tx])
        assert is_paid is True
        assert new_bal == 150000
        assert tx == "tx_valid_first_time"
        await session.commit()

    # Case 3: Replay attack (same tx_hash used again for another invoice)
    async with session_factory() as session:
        invoice2 = CryptoInvoice(
            id=102,
            telegram_id=tid,
            amount_toman=150000,
            amount_ton="1.5",
            nanotons=1500000000,
            comment="REMNA-TON-2",
            pay_address="EQB_test_address",
            status="pending",
            created_at=now,
            expires_at=now + timedelta(minutes=30),
        )
        session.add(invoice2)
        await session.commit()

    replay_tx = {
        "comment": "REMNA-TON-2",
        "nanotons": 1500000000,
        "tx_hash": "tx_valid_first_time",  # Same tx_hash already used in Case 2
        "utime": int((now + timedelta(seconds=15)).timestamp()),
    }
    async with session_factory() as session:
        repo = CryptoRepository(session)
        inv2 = await repo.get_by_id(102)
        assert inv2 is not None
        is_paid, new_bal, tx = await verify_and_credit_ton_invoice(session, inv2, [replay_tx])
        assert is_paid is False
        assert new_bal == 0


@pytest.mark.anyio
async def test_topups_receipt_hash_deduplication_migration():
    """Verify receipt_hash deduplication query works cleanly on tables with duplicates."""
    from sqlalchemy.ext.asyncio import create_async_engine
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.execute(text("CREATE TABLE test_topups (id INTEGER PRIMARY KEY, receipt_hash TEXT)"))
        await conn.execute(text("INSERT INTO test_topups (id, receipt_hash) VALUES (1, 'hash_abc'), (2, 'hash_abc'), (3, 'hash_xyz')"))
        dedup_sql = text("""
            UPDATE test_topups
            SET receipt_hash = receipt_hash || '_dup_' || id
            WHERE id NOT IN (
                SELECT min_id FROM (
                    SELECT MIN(id) AS min_id
                    FROM test_topups
                    WHERE receipt_hash IS NOT NULL
                    GROUP BY receipt_hash
                ) t
            )
            AND receipt_hash IS NOT NULL
        """)
        await conn.execute(dedup_sql)
        rows = (await conn.execute(text("SELECT id, receipt_hash FROM test_topups ORDER BY id"))).all()
        assert rows[0][1] == "hash_abc"
        assert rows[1][1] == "hash_abc_dup_2"
        assert rows[2][1] == "hash_xyz"
        assert len(set(r[1] for r in rows)) == 3
    await engine.dispose()


@pytest.mark.anyio
async def test_coupon_not_consumed_on_purchase_failure(session_factory):
    """Verify that in TMA shop, if purchase execution fails, coupon usage is NOT recorded."""
    from aiohttp.test_utils import make_mocked_request

    from bot.web.user_shop import post_user_purchase

    tid = 776655
    async with session_factory() as session:
        user = User(telegram_id=tid, username="coupon_buyer", full_name="Buyer")
        wallet = Wallet(telegram_id=tid, balance=50000)
        service = Service(id=99, name="Test Svc", price=40000, duration_days=30, traffic_gb=20, is_active=True)
        coupon = Coupon(code="FAIL_SAVE", discount_percent=20, max_uses=5, is_active=True)
        session.add_all([user, wallet, service, coupon])
        await session.commit()

    rem_mock = MagicMock()
    rem_mock.get_users_by_telegram_id = AsyncMock(return_value=[])
    app = {
        "session_factory": session_factory,
        "remnawave": rem_mock,
        "bot": MagicMock(),
        "settings": MagicMock(),
        "cache": MagicMock(get=AsyncMock(return_value=None), set=AsyncMock()),
    }

    # Simulate execute_purchase failing (e.g. panel unreachable)
    with patch("bot.web.user_shop.execute_purchase", AsyncMock(return_value=PurchaseResult(ok=False, kind="failed"))):
        req = make_mocked_request(
            "POST",
            "/api/user/purchase",
            headers={"Content-Type": "application/json"},
            app=app,
        )
        req.json = AsyncMock(return_value={"service_id": 99, "coupon_code": "FAIL_SAVE"})
        req["user"] = {"id": tid, "username": "coupon_buyer"}

        resp = await post_user_purchase(req)
        assert resp.status == 500

    # Verify coupon usage was NOT recorded and coupon remains valid
    async with session_factory() as session:
        from bot.db.repositories.coupon_repo import CouponRepository
        c_repo = CouponRepository(session)
        is_valid, _, _ = await c_repo.validate_coupon("FAIL_SAVE", tid, price=40000)
        assert is_valid is True


@pytest.mark.anyio
async def test_tma_ban_middleware_blocks_banned_users(session_factory):
    """Verify that api_ban_check_middleware returns 403 for banned users and exempts admins."""
    from aiohttp.test_utils import make_mocked_request

    from bot.web.server import api_ban_check_middleware

    banned_tid = 998877
    admin_tid = 111111

    async with session_factory() as session:
        session.add(User(telegram_id=banned_tid, is_banned=True, username="banned_guy"))
        session.add(User(telegram_id=admin_tid, is_banned=True, username="admin_guy"))
        await session.commit()

    handler = AsyncMock(return_value=web.json_response({"ok": True}))

    # 1. Banned user is blocked with 403
    app = {
        "session_factory": session_factory,
        "admin_ids": [admin_tid],
        "cache": MagicMock(get=AsyncMock(return_value=None), set=AsyncMock()),
    }
    req = make_mocked_request("GET", "/api/user/me", app=app)
    req["user"] = {"id": banned_tid, "username": "banned_guy"}

    resp = await api_ban_check_middleware(req, handler)
    assert resp.status == 403
    import json
    data = json.loads(resp.body)
    assert data["ok"] is False
    assert data["error"] == "banned"

    # 2. Admin is exempt even if is_banned flag was set
    req_admin = make_mocked_request("GET", "/api/user/me", app=app)
    req_admin["user"] = {"id": admin_tid, "username": "admin_guy"}
    resp_admin = await api_ban_check_middleware(req_admin, handler)
    assert resp_admin.status == 200


@pytest.mark.anyio
async def test_distributed_purchase_lock_uses_set_nx_and_release(session_factory):
    """Verify execute_purchase uses cache.set_nx and release_lock properly."""
    from bot.services.purchases import execute_purchase

    tid = 554433
    cache_mock = MagicMock()
    cache_mock.set_nx = AsyncMock(return_value=True)
    cache_mock.release_lock = AsyncMock(return_value=True)

    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[])
    remnawave.create_user = AsyncMock(return_value={"id": 12, "username": "u12", "subscriptionUrl": "http://sub"})

    async with session_factory() as session:
        session.add(User(telegram_id=tid))
        session.add(Wallet(telegram_id=tid, balance=100000))
        srv = Service(id=81, name="Lock Srv", price=10000, duration_days=30, traffic_gb=10)
        session.add(srv)
        await session.commit()

        res = await execute_purchase(
            remnawave=remnawave,
            session=session,
            service=srv,
            telegram_id=tid,
            cache=cache_mock,
        )
        assert res.ok is True
        assert cache_mock.set_nx.called
        assert cache_mock.release_lock.called


@pytest.mark.anyio
async def test_reconcile_reverts_renewal_to_snapshot(session_factory):
    """Verify reconcile reverts uncharged renewal accounts back to their pre-purchase snapshot."""
    import json

    from bot.services.reconcile import run_reconcile

    tid = 665544
    acc_id = 99
    orig_expire = "2026-11-01T12:00:00Z"
    orig_traffic = 20 * 1024**3
    orig_status = "ACTIVE"

    snapshot_json = json.dumps({
        "expireAt": orig_expire,
        "trafficLimitBytes": orig_traffic,
        "status": orig_status,
    })

    async with session_factory() as session:
        session.add(User(telegram_id=tid))
        await session.flush()
        old_time = datetime.now(timezone.utc) - timedelta(minutes=25)
        # Create stuck pending renewal order
        order = Order(
            telegram_id=tid,
            service_name="Renewal Plan",
            amount=50000,
            duration_days=30,
            traffic_gb=20,
            panel_user_id=acc_id,
            status="pending",
            is_renewal=True,
            snapshot_data=snapshot_json,
            created_at=old_time,
        )
        session.add(order)
        await session.commit()

    remnawave = MagicMock()
    remnawave.get_panel_user_by_id = AsyncMock(
        return_value={"expireAt": "2026-12-01T12:00:00Z", "trafficLimitBytes": 0}
    )
    remnawave.update_user_subscription = AsyncMock(return_value={"id": acc_id})
    remnawave.set_user_status = AsyncMock()

    mock_bot = MagicMock()
    mock_bot.send_message = AsyncMock()

    closed = await run_reconcile(mock_bot, session_factory, remnawave=remnawave)
    assert closed == 1

    # Verify update_user_subscription was called with the snapshot data to revert renewal
    remnawave.update_user_subscription.assert_called_once_with(
        acc_id,
        orig_expire,
        orig_traffic,
        status=orig_status,
    )
    # set_user_status("DISABLED") must NOT be called for renewals
    remnawave.set_user_status.assert_not_called()


@pytest.mark.anyio
async def test_auto_renew_skips_addons(session_factory):
    """Verify auto_renew only picks base plan orders (duration_days > 0), skipping add-on orders."""
    from bot.services.auto_renew import process_auto_renewals

    tid = 771122
    acc_id = 101

    async with session_factory() as session:
        session.add(User(telegram_id=tid, auto_renew=True))
        session.add(Wallet(telegram_id=tid, balance=500000))
        # Base plan (duration_days=30)
        base_srv = Service(id=301, name="Base Monthly", price=50000, duration_days=30, traffic_gb=50)
        session.add(base_srv)
        # Addon (duration_days=0)
        addon_srv = Service(id=302, name="Extra 10GB", price=15000, duration_days=0, traffic_gb=10)
        session.add(addon_srv)
        await session.flush()

        # Order 1: Base plan
        session.add(Order(telegram_id=tid, service_id=base_srv.id, service_name=base_srv.name, amount=50000, duration_days=30, traffic_gb=50, status="paid"))
        # Order 2: Add-on purchased later
        session.add(Order(telegram_id=tid, service_id=addon_srv.id, service_name=addon_srv.name, amount=15000, duration_days=0, traffic_gb=10, status="paid"))
        await session.commit()

    remnawave = MagicMock()
    # Expiring account
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[{
        "id": acc_id,
        "username": "u_exp",
        "expireAt": (datetime.now(timezone.utc) + timedelta(hours=5)).isoformat(),
        "trafficLimitBytes": 50 * 1024**3,
        "usedTrafficBytes": 10 * 1024**3,
        "status": "ACTIVE",
    }])

    executed_services = []

    async def mock_exec_purchase(*args, **kwargs):
        executed_services.append(kwargs.get("service"))
        return PurchaseResult(ok=True, kind="success", new_balance=450000)

    cache = MagicMock(get=AsyncMock(return_value=None), set=AsyncMock())
    bot = MagicMock(send_message=AsyncMock())

    with patch("bot.services.auto_renew.execute_purchase", mock_exec_purchase):
        await process_auto_renewals(bot, session_factory, remnawave, cache=cache)

    assert len(executed_services) == 1
    # Must have renewed the BASE plan (301), NOT the addon (302)!
    assert executed_services[0].id == 301
    assert executed_services[0].duration_days == 30


@pytest.mark.anyio
async def test_tma_purchase_requires_account_when_multiple(session_factory):
    """Verify post_user_purchase returns needs_account when user has multiple panel accounts and no account_id."""
    import json

    from aiohttp.test_utils import make_mocked_request

    from bot.web.user_shop import post_user_purchase

    tid = 882211
    async with session_factory() as session:
        session.add(User(telegram_id=tid))
        session.add(Wallet(telegram_id=tid, balance=100000))
        srv = Service(id=401, name="Test Srv", price=20000, duration_days=30, traffic_gb=20)
        session.add(srv)
        await session.commit()

    panel_users = [
        {"id": 10, "username": "acc1", "status": "ACTIVE", "expireAt": "2026-11-01T00:00:00Z"},
        {"id": 20, "username": "acc2", "status": "ACTIVE", "expireAt": "2026-11-05T00:00:00Z"},
    ]

    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=panel_users)

    app = {
        "session_factory": session_factory,
        "remnawave": remnawave,
        "bot": MagicMock(),
        "settings": MagicMock(),
        "cache": MagicMock(get=AsyncMock(return_value=None), set=AsyncMock()),
    }

    req = make_mocked_request("POST", "/api/user/purchase", app=app)
    req.json = AsyncMock(return_value={"service_id": 401})  # NO account_id provided
    req["user"] = {"id": tid, "username": "multi_user"}

    resp = await post_user_purchase(req)
    assert resp.status == 400
    data = json.loads(resp.body)
    assert data["ok"] is False
    assert data["error"] == "needs_account"
    assert len(data["accounts"]) == 2


@pytest.mark.anyio
async def test_tma_topup_card_disabled_and_max_amount_guards(session_factory):
    """Verify card topup checks store.card_enabled and topup_max_amount."""
    import json

    from aiohttp.test_utils import make_mocked_request

    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.web.user_topup import post_user_topup_card

    tid = 334455
    async with session_factory() as session:
        session.add(User(telegram_id=tid, phone_number="+989121111111"))
        app_repo = AppSettingRepository(session)
        # Disable card payments
        await app_repo.set("card_enabled", "0")
        await app_repo.set("card_number", "6037991122334455")
        await app_repo.set("topup_min_amount", "10000")
        await app_repo.set("topup_max_amount", "500000")
        await session.commit()

    app = {
        "session_factory": session_factory,
        "bot": MagicMock(),
        "settings": MagicMock(ADMIN_CHAT_ID=123),
    }

    # 1. Reject when card_enabled is 0
    req = make_mocked_request("POST", "/api/user/topup/card", app=app)
    req.json = AsyncMock(return_value={
        "amount": 20000,
        "receipt_image": "data:image/jpeg;base64," + "a" * 100,
    })
    req["user"] = {"id": tid, "username": "card_user"}

    resp = await post_user_topup_card(req)
    assert resp.status == 400
    data = json.loads(resp.body)
    assert data["ok"] is False
    assert data["error"] == "card_disabled"

    # 2. Reject when exceeding topup_max_amount
    async with session_factory() as session:
        app_repo = AppSettingRepository(session)
        await app_repo.set("card_enabled", "1")
        await session.commit()

    req_max = make_mocked_request("POST", "/api/user/topup/card", app=app)
    req_max.json = AsyncMock(return_value={
        "amount": 600000,  # exceeds 500,000 max
        "receipt_image": "data:image/jpeg;base64," + "a" * 100,
    })
    req_max["user"] = {"id": tid, "username": "card_user"}

    resp_max = await post_user_topup_card(req_max)
    assert resp_max.status == 400
    data_max = json.loads(resp_max.body)
    assert data_max["ok"] is False
    assert "حداکثر مبلغ شارژ" in data_max["message"]


@pytest.mark.anyio
async def test_backup_restore_full_roundtrip_user_and_order_enums(session_factory):
    """Verify backup and restore preserves phone_number, is_renewal, and maps invalid OrderStatus gracefully."""
    import tempfile
    from datetime import datetime, timezone
    from pathlib import Path

    from sqlalchemy import select

    from bot.services.backup import create_database_backup, restore_database_backup
    tid = 998811
    now_dt = datetime.now(timezone.utc)
    async with session_factory() as session:
        session.add(User(
            telegram_id=tid,
            username="backup_tester",
            phone_number="+989120000000",
            birth_date="1995-04-20",
            wheel_last_spin_at=now_dt,
            auto_renew=True,
            wheel_streak=5,
        ))
        await session.flush()
        session.add(Order(
            id=5050,
            telegram_id=tid,
            service_name="Permanent Plan",
            amount=80000,
            duration_days=60,
            traffic_gb=100,
            status="paid",
            is_renewal=True,
            refunded_at=now_dt,
        ))
        await session.commit()

    # 1. Export backup into tempdir
    with tempfile.TemporaryDirectory() as tmp_dir:
        async with session_factory() as session:
            backup_file = await create_database_backup(session, out_dir=Path(tmp_dir))

        assert backup_file.is_file()

        # 2. Clear database to test full restoration
        async with session_factory() as session:
            await session.execute(text("DELETE FROM orders"))
            await session.execute(text("DELETE FROM users"))
            await session.commit()

        # 3. Restore backup
        async with session_factory() as session:
            stats = await restore_database_backup(session, backup_file)
            await session.commit()
            assert stats["users"] >= 1
            assert stats["orders"] >= 1

        # 4. Verify restored user and order fields
        async with session_factory() as session:
            stmt_u = select(User).where(User.telegram_id == tid)
            restored_u = (await session.execute(stmt_u)).scalar_one()
            assert restored_u.phone_number == "+989120000000"
            assert restored_u.birth_date == "1995-04-20"
            assert restored_u.wheel_last_spin_at is not None
            assert restored_u.auto_renew is True
            assert restored_u.wheel_streak == 5

            stmt_o = select(Order).where(Order.telegram_id == tid)
            restored_o = (await session.execute(stmt_o)).scalar_one()
            assert restored_o.status == "paid"
            assert restored_o.is_renewal is True
            assert restored_o.refunded_at is not None
            assert restored_o.created_at is not None



@pytest.mark.anyio
async def test_reconcile_skips_revert_when_newer_paid_order_exists(session_factory):
    """Verify reconcile does not overwrite panel state when a newer paid order exists."""
    import json

    from bot.services.reconcile import run_reconcile

    tid = 665545
    panel_uid = 778899

    async with session_factory() as session:
        session.add(User(telegram_id=tid, username="u665545"))
        await session.flush()

        # 1. Stale pending order with snapshot
        snap = json.dumps({"expireAt": "2026-05-01T00:00:00Z", "trafficLimitBytes": 10000000000, "status": "ACTIVE"})
        old_order = Order(
            id=7100,
            telegram_id=tid,
            service_name="Old Stale Plan",
            amount=50000,
            duration_days=30,
            traffic_gb=10,
            panel_user_id=panel_uid,
            status="pending",
            is_renewal=True,
            snapshot_data=snap,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=25),
        )
        # 2. Newer paid order that updated the account
        newer_order = Order(
            id=7101,
            telegram_id=tid,
            service_name="Newer Paid Plan",
            amount=80000,
            duration_days=60,
            traffic_gb=50,
            panel_user_id=panel_uid,
            status="paid",
            is_renewal=True,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=5),
        )
        session.add_all([old_order, newer_order])
        await session.commit()

    bot = AsyncMock()
    remnawave = AsyncMock()

    closed = await run_reconcile(bot, session_factory, remnawave=remnawave)

    # Reconcile marks the stale pending order failed
    assert closed == 1
    # But because newer_order exists, it NEVER calls update_user_subscription!
    remnawave.update_user_subscription.assert_not_called()


@pytest.mark.anyio
async def test_reconcile_retries_when_panel_revert_fails(session_factory):
    """Verify reconcile leaves order pending to retry if panel revert throws an exception."""
    import json

    from bot.services.reconcile import run_reconcile

    tid = 665546
    panel_uid = 778898

    async with session_factory() as session:
        session.add(User(telegram_id=tid, username="u665546"))
        await session.flush()
        snap = json.dumps({"expireAt": "2026-05-01T00:00:00Z", "trafficLimitBytes": 10000000000, "status": "ACTIVE"})
        order = Order(
            id=7200,
            telegram_id=tid,
            service_name="Stale Plan",
            amount=50000,
            duration_days=30,
            traffic_gb=10,
            panel_user_id=panel_uid,
            status="pending",
            is_renewal=True,
            snapshot_data=snap,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=25),
        )
        session.add(order)
        await session.commit()

    bot = AsyncMock()
    remnawave = AsyncMock()
    # Panel revert fails (e.g. network timeout or 500)
    remnawave.update_user_subscription.side_effect = Exception("Panel Connection Refused")
    remnawave.get_panel_user_by_id.return_value = {"expireAt": "2026-06-01T00:00:00Z", "trafficLimitBytes": 20000000000}

    closed = await run_reconcile(bot, session_factory, remnawave=remnawave)

    # Because revert failed, closed count is 0 and order remains pending for next retry
    assert closed == 0
    async with session_factory() as session:
        from sqlalchemy import select
        stmt = select(Order).where(Order.id == 7200)
        curr = (await session.execute(stmt)).scalar_one()
        assert curr.status == "pending"


@pytest.mark.anyio
async def test_redis_release_lock_safe_on_error():
    """Verify release_lock does not delete key when Lua eval throws."""
    from bot.web.cache import FastCache

    mock_redis = AsyncMock()
    mock_redis.eval.side_effect = Exception("Redis connection reset")

    cache = FastCache(redis_client=mock_redis)
    res = await cache.release_lock("test_lock", "token_123")

    assert res is False
    # delete must NOT be called on Redis to avoid releasing other workers locks
    mock_redis.delete.assert_not_called()


@pytest.mark.anyio
async def test_auto_renew_targets_expiring_account_multi_account(session_factory):
    """Verify auto_renew identifies the expiring account among multiple accounts and targets it."""
    from bot.services.auto_renew import process_auto_renewals

    tid = 998833
    async with session_factory() as session:
        session.add(User(telegram_id=tid, auto_renew=True, is_banned=False))
        session.add(Service(id=10, name="Base Plan 30D", price=50000, duration_days=30, traffic_gb=50, is_active=True))
        await session.flush()
        session.add(Wallet(telegram_id=tid, balance=100000))
        # Last paid order for account 2
        session.add(Order(
            id=8001,
            telegram_id=tid,
            service_id=10,
            service_name="Base Plan 30D",
            amount=50000,
            duration_days=30,
            traffic_gb=50,
            panel_user_id=222,
            status="paid",
        ))
        await session.commit()

    bot = AsyncMock()
    remnawave = AsyncMock()
    # User has 2 accounts: Acc 1 expires in 25 days, Acc 2 expires in 0.2 days (expiring soon)
    now_dt = datetime.now(timezone.utc)
    remnawave.get_users_by_telegram_id.return_value = [
        {
            "id": 111,
            "status": "ACTIVE",
            "expireAt": (now_dt + timedelta(days=25)).isoformat(),
            "usedTrafficBytes": 1000,
            "trafficLimitBytes": 50000000000,
        },
        {
            "id": 222,
            "status": "ACTIVE",
            "expireAt": (now_dt + timedelta(hours=4)).isoformat(),
            "usedTrafficBytes": 49000000000,
            "trafficLimitBytes": 50000000000,
        },
    ]

    with patch("bot.services.auto_renew.execute_purchase") as mock_purchase:
        mock_purchase.return_value = MagicMock(ok=True, new_balance=50000)
        renewed = await process_auto_renewals(bot, session_factory, remnawave)

        assert renewed == 1
        assert mock_purchase.call_count == 1
        # Acc 222 must be chosen, NOT 111!
        chosen_acc = mock_purchase.call_args.kwargs["chosen_account"]
        assert chosen_acc["id"] == 222


@pytest.mark.anyio
async def test_stars_payment_from_user_mismatch_rejected(session_factory):
    """Verify on_successful_payment ignores payment if message.from_user != payload user."""
    from bot.handlers.payment_stars import stars_successful_payment_handler as on_successful_payment

    msg = AsyncMock()
    msg.successful_payment.invoice_payload = "stars_topup:12345:50000:30"
    msg.successful_payment.currency = "XTR"
    msg.successful_payment.total_amount = 30
    msg.successful_payment.telegram_payment_charge_id = "test_charge_stars_1"
    # from_user is 99999, but payload user is 12345
    msg.from_user.id = 99999

    from sqlalchemy import select
    async with session_factory() as session:
        await on_successful_payment(msg, session=session, bot=AsyncMock())
        # Topup should NOT be created
        from bot.db.models import Topup
        stmt = select(Topup).where(Topup.receipt_hash == "stars:test_charge_stars_1")
        topup = (await session.execute(stmt)).scalar_one_or_none()
        assert topup is None


@pytest.mark.anyio
async def test_sms_webhook_urlencoded_token_and_message_parsed(session_factory):
    """Verify post_webhook_sms parses application/x-www-form-urlencoded payloads."""
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.web.user_topup import post_webhook_sms

    async with session_factory() as s:
        repo = AppSettingRepository(s)
        await repo.set("sms_webhook_secret", "secret_url_encoded_123")
        await s.commit()

    req = MagicMock()
    req.headers = {}
    req.query = {}
    req.read = AsyncMock(return_value=b"from=09123456789&message=variz+100000+rial&token=secret_url_encoded_123")
    req.text = AsyncMock(return_value="from=09123456789&message=variz+100000+rial&token=secret_url_encoded_123")
    req.app = {"session_factory": session_factory, "bot": None, "settings": None, "cache": None}

    resp = await post_webhook_sms(req)
    assert resp.status == 200


@pytest.mark.anyio
async def test_spin_wheel_db_cooldown_without_redis_cache(session_factory):
    """Verify spin wheel rejects spins if user spun <24h ago in DB, even on Redis cache miss."""
    import json

    from bot.web.user_shop import _do_user_spin

    tid = 987654
    recent_spin = datetime.now(timezone.utc) - timedelta(hours=2)

    async with session_factory() as s:
        s.add(User(telegram_id=tid, wheel_last_spin_at=recent_spin, wheel_streak=2))
        await s.commit()

    cache = MagicMock()
    cache.get = AsyncMock(return_value=None)  # Redis cache miss / restart

    req = MagicMock()
    req.headers = {}
    req.query = {}
    req.json = AsyncMock(return_value={})
    req.app = {
        "session_factory": session_factory,
        "cache": cache,
        "bot": None,
        "remnawave": MagicMock(get_users_by_telegram_id=AsyncMock(return_value=[{"status": "ACTIVE"}])),
        "settings": MagicMock(TIMEZONE="Asia/Tehran"),
    }

    resp = await _do_user_spin(req, tid, cache)
    assert resp.status == 400
    body = json.loads(resp.text)
    assert body.get("code") == "cooldown"
    assert "ساعت" in body.get("error", "")


@pytest.mark.anyio
async def test_birthday_sweep_loop_db_dedup_without_redis(session_factory):
    """Verify birthday_sweep_loop does not grant rewards twice if Coupon already exists in DB."""
    import asyncio
    from zoneinfo import ZoneInfo

    import jdatetime

    from bot.services.birthday import birthday_sweep_loop

    tid = 112233
    now_tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    today_j = jdatetime.date.fromgregorian(date=now_tehran.date())
    m_str = f"{today_j.month:02d}"
    d_str = f"{today_j.day:02d}"

    async with session_factory() as s:
        s.add(User(
            telegram_id=tid,
            birth_date=f"1380/{m_str}/{d_str}",
        ))
        # Existing coupon created 10 days ago (within 300 days)
        s.add(Coupon(
            code=f"BDAY_{tid}_TEST",
            discount_percent=20,
            discount_amount=0,
            max_uses=1,
            created_at=datetime.now(timezone.utc) - timedelta(days=10),
            expires_at=datetime.now(timezone.utc) + timedelta(days=5),
            is_active=True,
        ))
        await s.commit()

    bot = MagicMock()
    bot.send_message = AsyncMock()
    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[])
    cache = MagicMock()
    cache.get = AsyncMock(return_value=None)  # Redis cache cleared
    cache.set = AsyncMock()

    # Run one pass of birthday sweep
    with patch("asyncio.sleep", side_effect=[None, asyncio.CancelledError]):
        try:
            await birthday_sweep_loop(bot, session_factory, remnawave, cache=cache)
        except asyncio.CancelledError:
            pass

    # Bot should NOT send any message since user already received birthday gift in DB
    assert bot.send_message.call_count == 0


@pytest.mark.anyio
async def test_run_expiry_check_skips_when_panel_unreachable(session_factory):
    """Verify run_expiry_check skips execution when get_all_panel_users returns None."""
    from bot.services.expiry import run_expiry_check

    tid = 445566
    async with session_factory() as s:
        s.add(User(telegram_id=tid))
        await s.commit()

    bot = MagicMock()
    remnawave = MagicMock()
    remnawave.get_all_panel_users = AsyncMock(return_value=None)
    remnawave.get_users_by_telegram_id = AsyncMock()

    await run_expiry_check(bot, session_factory, remnawave)

    # Must NOT hammer panel with individual requests
    assert remnawave.get_users_by_telegram_id.call_count == 0


@pytest.mark.anyio
async def test_user_leaderboard_zero_traffic_unranked(session_factory):
    """Verify user with 0 GB traffic is never ranked or marked in_top_20 in empty weeks."""
    import json

    from bot.web.user_profile import get_user_me

    tid = 887766
    async with session_factory() as s:
        s.add(User(telegram_id=tid, username="test_u"))
        s.add(Wallet(telegram_id=tid, balance=10000))
        await s.commit()

    req = MagicMock()
    req.headers = {}
    req.query = {}
    req.match_info = {}
    cache = MagicMock()
    cache.get = AsyncMock(return_value=None)
    cache.set = AsyncMock()

    remnawave = AsyncMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[{"id": 999, "status": "ACTIVE"}])
    remnawave.get_all_panel_users = AsyncMock(return_value=[{"id": 999, "status": "ACTIVE", "telegramId": tid}])
    remnawave.get_user_hwid_devices = AsyncMock(return_value=[])
    remnawave.get_user_bandwidth_stats = AsyncMock(return_value={})
    remnawave.get_user_today_usage = AsyncMock(return_value=0)

    req.app = {
        "session_factory": session_factory,
        "cache": cache,
        "bot": None,
        "remnawave": remnawave,
        "bot_token": "dummy:token",
        "settings": MagicMock(TIMEZONE="Asia/Tehran"),
    }

    with patch("bot.web.user_profile.require_user", return_value=({"id": tid, "username": "test_u"}, None)), \
         patch("bot.web.user_profile.get_periodic_users_bandwidth", new_callable=AsyncMock) as mock_bw:
        mock_bw.return_value = {
            "daily": {"all_users": [{"id": 999, "telegram_id": tid, "daily_gb": 0.0}], "gb_key": "daily_gb"},
            "weekly": {"all_users": [{"id": 999, "telegram_id": tid, "week_gb": 0.0}], "gb_key": "week_gb"},
            "monthly": {"all_users": [{"id": 999, "telegram_id": tid, "used_gb": 0.0}], "gb_key": "used_gb"},
        }
        resp = await get_user_me(req)
        assert resp.status == 200
        res_json = json.loads(resp.text)
        data = res_json.get("data", {})
        lb = data.get("leaderboard", {})
        daily = lb.get("daily", {})
        assert daily.get("my_rank") is None
        assert daily.get("in_top_20") is False
        assert daily.get("top_20") == []


@pytest.mark.anyio
async def test_check_channel_membership_handles_participant_status_and_errors():
    from bot.common.helpers import check_channel_membership

    bot = AsyncMock()

    # Case 1: Active member
    bot.get_chat_member.return_value = MagicMock(status="member")
    assert await check_channel_membership(bot, "@my_channel", 12345) is True

    # Case 2: Left or kicked
    bot.get_chat_member.return_value = MagicMock(status="left")
    assert await check_channel_membership(bot, "@my_channel", 12345) is False

    # Case 3: User not participant exception from Telegram
    bot.get_chat_member.side_effect = Exception("Bad Request: USER_NOT_PARTICIPANT")
    assert await check_channel_membership(bot, "@my_channel", 12345) is False

    # Case 4: User not found exception
    bot.get_chat_member.side_effect = Exception("Bad Request: user not found")
    assert await check_channel_membership(bot, "@my_channel", 12345) is False

    # Case 5: Network / connection failure fallback
    bot.get_chat_member.side_effect = Exception("Connection timeout to api.telegram.org")
    assert await check_channel_membership(bot, "@my_channel", 12345) is True



