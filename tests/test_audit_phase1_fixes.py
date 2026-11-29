"""Regression tests for Phase 1 security and financial bug fixes."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import select

from bot.db.models import (
    GiftCard,
    Order,
    RedPacket,
    RedPacketClaim,
    Service,
    User,
    Wallet,
    WalletTransfer,
    WeeklyQuestProgress,
)
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.db.repositories.card_auto_repo import CardAutoRepository
from bot.db.repositories.coupon_repo import CouponRepository
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.referral_repo import ReferralRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import StoreSettings
from bot.services.backup import create_database_backup, restore_database_backup
from bot.services.gift_service import claim_gift, create_gift
from bot.services.purchases import execute_purchase, maybe_reward_referrer
from bot.services.reconcile import run_reconcile
from bot.web.cache import FastCache


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_service_gift_converted_to_balance_not_reverted_by_reconcile(session_factory):
    """P0: Converting an unavailable SERVICE gift to wallet credit is terminal and immune to reconcile."""
    async with session_factory() as s:
        s.add_all([
            User(telegram_id=11001, username="gift_sender", language="fa"),
            User(telegram_id=11002, username="gift_claimer", language="fa"),
            Wallet(telegram_id=11001, balance=100_000),
            Wallet(telegram_id=11002, balance=0),
        ])
        svc = Service(id=501, name="Temp Plan", price=60_000, duration_days=30, traffic_gb=30, is_active=True)
        s.add(svc)
        await s.commit()

        created = await create_gift(
            s, 11001, "Sender", delivery_type="LINK", gift_type="SERVICE", service_id=501
        )
        assert created["ok"] is True
        code = created["code"]

        # Disable service before claim -> triggers wallet credit conversion
        svc_row = await s.get(Service, 501)
        svc_row.is_active = False
        await s.commit()

    async with session_factory() as s_claim:
        res_claim = await claim_gift(s_claim, code, 11002, "gift_claimer", session_factory=session_factory)
        assert res_claim["ok"] is True
        assert await WalletRepository(s_claim).get_balance(11002) == 60_000

        gc = (await s_claim.execute(select(GiftCard).where(GiftCard.code == code))).scalar_one()
        assert gc.is_claimed is True
        assert gc.claim_resolution == "CONVERTED_BALANCE"
        # Age claimed_at past STALE_MINUTES
        gc.claimed_at = datetime.now(timezone.utc) - timedelta(minutes=60)
        await s_claim.commit()

    # Reconcile runs -> MUST NOT revert a CONVERTED_BALANCE gift card
    closed = await run_reconcile(AsyncMock(), session_factory)
    assert closed == 0

    async with session_factory() as s_chk:
        gc_after = (await s_chk.execute(select(GiftCard).where(GiftCard.code == code))).scalar_one()
        assert gc_after.is_claimed is True
        assert gc_after.receiver_telegram_id == 11002
        assert gc_after.claim_resolution == "CONVERTED_BALANCE"

        reclaim = await claim_gift(s_chk, code, 11002, "gift_claimer", session_factory=session_factory)
        assert reclaim["ok"] is False
        assert await WalletRepository(s_chk).get_balance(11002) == 60_000


@pytest.mark.anyio
async def test_auto_renew_does_not_cross_apply_another_accounts_plan(session_factory):
    """P1: Multi-account auto_renew must never apply Account A's order plan to Account B."""
    from bot.services.auto_renew import process_auto_renewals

    tid = 12001
    async with session_factory() as s:
        s.add(User(telegram_id=tid, username="multi_user", auto_renew=True, is_banned=False))
        s.add(Service(id=502, name="Expensive Plan", price=200_000, duration_days=30, traffic_gb=100, is_active=True))
        await s.flush()
        s.add(Wallet(telegram_id=tid, balance=500_000))
        # Order belongs strictly to panel_user_id=101, NOT 202
        s.add(Order(
            telegram_id=tid,
            service_id=502,
            service_name="Expensive Plan",
            amount=200_000,
            duration_days=30,
            traffic_gb=100,
            panel_user_id=101,
            status="paid",
        ))
        await s.commit()

    now_dt = datetime.now(timezone.utc)
    remna = AsyncMock()
    remna.get_users_by_telegram_id = AsyncMock(return_value=[
        {
            "id": 101,
            "status": "ACTIVE",
            "expireAt": (now_dt + timedelta(days=20)).isoformat(),
            "trafficLimitBytes": 100 * 1024**3,
            "usedTrafficBytes": 0,
        },
        {
            "id": 202,
            "status": "ACTIVE",
            "expireAt": (now_dt + timedelta(hours=2)).isoformat(),
            "trafficLimitBytes": 10 * 1024**3,
            "usedTrafficBytes": 0,
        },
    ])

    with patch("bot.services.auto_renew.execute_purchase") as mock_pur:
        renewed = await process_auto_renewals(AsyncMock(), session_factory, remna, cache=FastCache())
        assert renewed == 0
        mock_pur.assert_not_called()

    async with session_factory() as s_chk:
        assert await WalletRepository(s_chk).get_balance(tid) == 500_000


@pytest.mark.anyio
async def test_expiry_skips_disable_when_live_panel_or_recent_order_renewed(session_factory):
    """P1: Expiry job must re-check live panel & recent orders before calling DISABLED."""
    from bot.services.expiry import run_expiry_check

    now_dt = datetime.now(timezone.utc)
    stale_expired = (now_dt - timedelta(days=5)).isoformat()
    fresh_future = (now_dt + timedelta(days=30)).isoformat()

    async with session_factory() as s:
        s.add_all([
            User(telegram_id=13001, username="race_live", language="fa"),
            User(telegram_id=13002, username="race_order", language="fa"),
        ])
        await s.flush()
        # Simulate recent paid order created around snapshot time for 13002's account 9002
        s.add(Order(
            telegram_id=13002,
            service_name="Renewed",
            amount=50_000,
            duration_days=30,
            traffic_gb=30,
            panel_user_id=9002,
            status="paid",
            created_at=now_dt,
        ))
        await s.commit()

    remna = AsyncMock()
    remna.get_all_panel_users = AsyncMock(return_value=[
        {"id": 9001, "telegramId": 13001, "username": "u9001", "status": "ACTIVE", "expireAt": stale_expired},
        {"id": 9002, "telegramId": 13002, "username": "u9002", "status": "ACTIVE", "expireAt": stale_expired},
    ])
    # Live check for 9001 returns renewed expiry
    remna.get_panel_user_by_id = AsyncMock(
        return_value={"id": 9001, "status": "ACTIVE", "expireAt": fresh_future}
    )
    remna.set_user_status = AsyncMock(return_value={"id": 9001, "status": "DISABLED"})

    await run_expiry_check(AsyncMock(), session_factory, remna, cache=FastCache())
    remna.set_user_status.assert_not_awaited()


@pytest.mark.anyio
async def test_card_auto_idempotency_replay_retry_and_suffix_cooldown(session_factory):
    """P1: Rotating idempotency_key cannot bypass sms_hash; transient error does not lock retry; suffix has cooldown."""
    from bot.services.payment.card_auto_service import process_incoming_sms

    store = StoreSettings(
        card_number="6219861012345678",
        card_holder="Test Holder",
        topup_min_amount=10_000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
        card_auto_enabled=True,
    )
    cache = FastCache()

    async with session_factory() as s:
        s.add_all([
            User(telegram_id=14001, username="c2c_u1"),
            User(telegram_id=14002, username="c2c_u2"),
            Wallet(telegram_id=14001, balance=0),
            Wallet(telegram_id=14002, balance=0),
        ])
        await s.flush()

        repo = CardAutoRepository(s)
        inv1 = await repo.create_invoice(14001, 50_000, 50_120, "6219861012345678", "Test")
        await repo.create_invoice(14002, 50_000, 50_240, "6219861012345678", "Test")
        # Mark inv1 expired recently -> suffix 50_120 must be in 6h cooldown
        inv1.status = "expired"
        inv1.expires_at = datetime.now(timezone.utc) - timedelta(minutes=10)
        await s.commit()

        cooldown_set = await repo.get_recently_used_amounts_in_range(50_000, 60_000, cooldown_hours=6)
        assert 50_120 in cooldown_set

        # Simulate transient DB failure on first attempt with idemp_key="k-retry"
        sms_msg = "بلوبانک\nواریز 502,400 ریال به کارت 5678\nموجودی 1,000,000 ریال"
        with patch.object(CardAutoRepository, "log_bank_sms", side_effect=RuntimeError("DB blip")):
            with pytest.raises(RuntimeError):
                await process_incoming_sms(
                    s, AsyncMock(), MagicMock(ADMIN_CHAT_ID=None), store,
                    "BLUBANK", sms_msg, cache=cache, idempotency_key="k-retry",
                )
        await s.rollback()

        # Retry with SAME idempotency_key="k-retry" MUST succeed instead of duplicate_ignored!
        res_ok = await process_incoming_sms(
            s, AsyncMock(), MagicMock(ADMIN_CHAT_ID=None), store,
            "BLUBANK", sms_msg, cache=cache, idempotency_key="k-retry",
        )
        await s.commit()
        assert res_ok["action"] == "credited"
        assert await WalletRepository(s).get_balance(14002) == 50_240

        # Replay SAME SMS with DIFFERENT idempotency_key MUST be blocked by sms_hash!
        res_replay = await process_incoming_sms(
            s, AsyncMock(), MagicMock(ADMIN_CHAT_ID=None), store,
            "BLUBANK", sms_msg, cache=cache, idempotency_key="k-rotated-attacker",
        )
        assert res_replay["action"] == "duplicate_ignored"


@pytest.mark.anyio
async def test_coupon_rejected_when_deactivated_expired_or_deleted_after_fsm_save(session_factory):
    """P1: Deactivated, expired, or deleted coupons must be rejected at record_usage, execute_purchase, and bot confirm."""
    from bot.handlers.shop_purchase import confirm_new_account

    async with session_factory() as s:
        s.add(User(telegram_id=15001, username="cpn_u", is_verified=True, language="fa"))
        s.add(Wallet(telegram_id=15001, balance=100_000))
        svc = Service(id=503, name="Coupon Plan", price=50_000, duration_days=30, traffic_gb=20, is_active=True)
        s.add(svc)
        c_repo = CouponRepository(s)
        cpn_off = await c_repo.create("OFFNOW", discount_amount=20_000, max_uses=5)
        cpn_exp = await c_repo.create(
            "EXPNOW", discount_amount=20_000, expires_at=datetime.now(timezone.utc) + timedelta(hours=1)
        )
        cpn_del = await c_repo.create("DELNOW", discount_amount=20_000)
        await s.commit()

        # Deactivate OFFNOW, expire EXPNOW, delete DELNOW
        cpn_off.is_active = False
        cpn_exp.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        await s.delete(cpn_del)
        await s.commit()

        # 1. Direct record_usage rejects inactive & expired
        assert await c_repo.record_usage(cpn_off, 15001) is None
        assert await c_repo.record_usage(cpn_exp, 15001) is None

        # 2. execute_purchase rejects deleted/inactive/expired coupons (never grants free discount)
        remna = AsyncMock()
        for bad_code in ("OFFNOW", "EXPNOW", "DELNOW"):
            res = await execute_purchase(
                remna, s, svc, 15001, create_new=True, discount_amount=20_000, coupon_code=bad_code
            )
            assert res.ok is False
            assert res.kind == "coupon_exhausted"
        remna.create_user.assert_not_called()
        assert await WalletRepository(s).get_balance(15001) == 100_000

        # 3. Bot confirm handler re-validates FSM coupon and aborts purchase + clears FSM
        state = AsyncMock()
        state.get_data = AsyncMock(return_value={
            "coupon_code": "OFFNOW",
            "discount_amount": 20_000,
            "coupon_service_id": 503,
        })
        state.update_data = AsyncMock()
        call = AsyncMock()
        call.from_user = SimpleNamespace(id=15001, username="cpn_u", full_name="Test")
        call.data = "svc:confirmn:503"
        call.answer = AsyncMock()
        with patch("bot.handlers.shop_purchase._render_buy_confirm", AsyncMock()):
            await confirm_new_account(
                call, AsyncMock(), UserRepository(s), s, remna, state, cache=FastCache()
            )
        state.update_data.assert_awaited_with(coupon_code=None, discount_amount=0, coupon_service_id=None)
        remna.create_user.assert_not_called()
        assert await WalletRepository(s).get_balance(15001) == 100_000


@pytest.mark.anyio
async def test_backup_includes_engagement_tables_and_manual_backup_requires_password(session_factory, tmp_path):
    """P1: Backup/restore includes RedPacket, RedPacketClaim, WalletTransfer, WeeklyQuestProgress; manual backup fails closed without BACKUP_PASSWORD."""
    from bot.handlers.admin_ops import admin_database_backup

    now = datetime.now(timezone.utc)
    async with session_factory() as s:
        s.add_all([
            User(telegram_id=16001, username="bak_u1", card_theme="cyber"),
            User(telegram_id=16002, username="bak_u2"),
        ])
        await s.flush()
        s.add_all([
            GiftCard(
                code="GIFT-BAK1",
                sender_telegram_id=16001,
                receiver_telegram_id=16002,
                delivery_type="LINK",
                gift_type="SERVICE",
                amount=50_000,
                is_claimed=True,
                claimed_at=now,
                claim_resolution="CONVERTED_BALANCE",
            ),
            RedPacket(
                id=71,
                code="DROP-BAK1",
                sender_telegram_id=16001,
                total_amount=20_000,
                remaining_amount=10_000,
                max_claims=2,
                claimed_count=1,
                expires_at=now + timedelta(hours=24),
            ),
            WalletTransfer(
                id=81,
                sender_telegram_id=16001,
                receiver_telegram_id=16002,
                amount=15_000,
                note="P2P",
            ),
            WeeklyQuestProgress(
                id=91,
                telegram_id=16001,
                week_key="2026-W48",
                quest_id="speedtest",
                progress=1,
                target=1,
                is_claimed=True,
            ),
        ])
        await s.flush()
        s.add(RedPacketClaim(id=75, packet_id=71, telegram_id=16002, amount=10_000))
        await s.commit()

        bak_zip = await create_database_backup(s, out_dir=tmp_path, password="StrongPassword!123", require_password=True)
        assert bak_zip.suffix == ".zip"

    # Manual admin backup refuses when BACKUP_PASSWORD is empty
    async with session_factory() as s_adm:
        bot_mock = AsyncMock()
        call = AsyncMock()
        call.from_user = SimpleNamespace(id=1, username="admin")
        call.answer = AsyncMock()
        with (
            patch("bot.handlers.admin_ops._is_admin", return_value=True),
            patch("bot.config.get_settings", return_value=SimpleNamespace(BACKUP_PASSWORD="")),
            patch.dict("os.environ", {"BACKUP_PASSWORD": ""}, clear=False),
        ):
            await admin_database_backup(call, bot_mock, UserRepository(s_adm), s_adm)
        bot_mock.send_document.assert_not_called()

    # Wipe and restore all 4 tables + claim_resolution + card_theme
    async with session_factory() as s_wipe:
        for model in (RedPacketClaim, RedPacket, WalletTransfer, WeeklyQuestProgress, GiftCard, User):
            for row in (await s_wipe.execute(select(model))).scalars().all():
                await s_wipe.delete(row)
        await s_wipe.commit()

    async with session_factory() as s_res:
        stats = await restore_database_backup(s_res, bak_zip, password="StrongPassword!123")
        assert stats["red_packets"] == 1
        assert stats["red_packet_claims"] == 1
        assert stats["wallet_transfers"] == 1
        assert stats["weekly_quest_progress"] == 1

        u1 = await UserRepository(s_res).get_by_telegram_id(16001)
        assert u1.card_theme == "cyber"
        gc = (await s_res.execute(select(GiftCard).where(GiftCard.code == "GIFT-BAK1"))).scalar_one()
        assert gc.claim_resolution == "CONVERTED_BALANCE"


@pytest.mark.anyio
async def test_ton_watcher_binds_transactions_to_invoice_pay_address(session_factory):
    """P1: TON watcher polls each invoice's pay_address and rejects txs sent to a different address."""
    from bot.services.crypto.ton import verify_and_process_payments

    async with session_factory() as s:
        await AppSettingRepository(s).set("ton_wallet_address", "EQ_NEW_WALLET")
        s.add_all([
            User(telegram_id=17001, username="ton_u1"),
            Wallet(telegram_id=17001, balance=0),
        ])
        await s.flush()
        inv_old = await CryptoRepository(s).create_invoice(
            telegram_id=17001,
            amount_toman=100_000,
            amount_ton="0.5",
            nanotons=500_000_000,
            pay_address="EQ_OLD_WALLET",
        )
        await s.commit()

    now_ts = int(datetime.now(timezone.utc).timestamp()) + 5

    # Only EQ_NEW_WALLET receives a tx with inv_old.comment -> MUST NOT pay inv_old
    async def _fetch_wrong_addr(addr: str, **_kw):
        if addr == "EQ_NEW_WALLET":
            return [{"nanotons": 500_000_000, "comment": inv_old.comment, "tx_hash": "tx_wrong_addr", "utime": now_ts}]
        return []

    bot = MagicMock(send_message=AsyncMock(), cache=FastCache())
    with patch("bot.services.crypto.ton.fetch_ton_transactions", side_effect=_fetch_wrong_addr):
        assert await verify_and_process_payments(bot, session_factory) == 0

    # Payment arriving on EQ_OLD_WALLET DOES pay inv_old even though store wallet rotated to EQ_NEW_WALLET
    async def _fetch_old_addr(addr: str, **_kw):
        if addr == "EQ_OLD_WALLET":
            return [{"nanotons": 500_000_000, "comment": inv_old.comment, "tx_hash": "tx_right_addr", "utime": now_ts}]
        return []

    with patch("bot.services.crypto.ton.fetch_ton_transactions", side_effect=_fetch_old_addr):
        assert await verify_and_process_payments(bot, session_factory) == 1

    async with session_factory() as s_chk:
        assert await WalletRepository(s_chk).get_balance(17001) == 100_000


@pytest.mark.anyio
async def test_referral_gb_retries_after_panel_none_without_duplicate_commission(session_factory):
    """P2: Returning None from update_user_subscription marks applied=False and allows retry without double commission/tickets."""
    async with session_factory() as s:
        inviter = User(telegram_id=18001, username="ref_inv", language="fa", spin_tickets=0)
        referee = User(telegram_id=18002, username="ref_buyer", language="fa", referred_by_id=18001)
        s.add_all([inviter, referee, Wallet(telegram_id=18001, balance=0)])
        await s.commit()

        store = SimpleNamespace(
            referral_enabled=True,
            referral_reward_gb=5,
            referral_commission_percent=10,
            referral_renew_commission_enabled=False,
        )
        remna = AsyncMock()
        remna.get_users_by_telegram_id = AsyncMock(return_value=[{
            "id": 881,
            "expireAt": "2027-01-01T00:00:00Z",
            "trafficLimitBytes": 10 * 1024**3,
        }])
        remna.update_user_subscription = AsyncMock(return_value=None)
        bot = MagicMock(send_message=AsyncMock())
        cache = FastCache()

        with patch("bot.services.purchases.get_store_settings", AsyncMock(return_value=store)):
            await maybe_reward_referrer(bot, s, remna, referee, paid_amount=100_000, cache=cache)

        assert await ReferralRepository(s).has_rewarded(18002) is False
        assert await WalletRepository(s).get_balance(18001) == 10_000
        await s.refresh(inviter)
        assert inviter.spin_tickets == 1

        # Second purchase: panel succeeds -> GB applied, no duplicate ticket or commission
        remna.update_user_subscription = AsyncMock(return_value={"id": 881})
        with patch("bot.services.purchases.get_store_settings", AsyncMock(return_value=store)):
            await maybe_reward_referrer(bot, s, remna, referee, paid_amount=100_000, cache=cache)

        assert await ReferralRepository(s).has_rewarded(18002) is True
        assert await WalletRepository(s).get_balance(18001) == 10_000
        await s.refresh(inviter)
        assert inviter.spin_tickets == 1


@pytest.mark.anyio
async def test_purchase_snapshot_and_reconcile_revert_squads_hwid_strategy(session_factory):
    """P2: Renewal snapshot & reconcile revert squads, hwidDeviceLimit, and trafficLimitStrategy."""
    async with session_factory() as s:
        s.add(User(telegram_id=19001, username="snap_u"))
        s.add(Wallet(telegram_id=19001, balance=0))
        await s.flush()
        snap = json.dumps({
            "expireAt": "2026-06-01T00:00:00Z",
            "trafficLimitBytes": 20 * 1024**3,
            "status": "ACTIVE",
            "squads": ["sq-orig-1"],
            "hwidDeviceLimit": 2,
            "trafficLimitStrategy": "MONTH",
        })
        s.add(Order(
            id=19010,
            telegram_id=19001,
            service_name="Squad Upgrade",
            amount=50_000,
            duration_days=30,
            traffic_gb=50,
            panel_user_id=9501,
            status="pending",
            is_renewal=True,
            snapshot_data=snap,
            created_at=datetime.now(timezone.utc) - timedelta(minutes=30),
        ))
        await s.commit()

    remna = AsyncMock()
    remna.get_panel_user_by_id = AsyncMock(return_value={
        "id": 9501,
        "expireAt": "2026-07-01T00:00:00Z",
        "trafficLimitBytes": 50 * 1024**3,
        "status": "ACTIVE",
        "activeInternalSquads": [{"uuid": "sq-new-vip"}],
        "hwidDeviceLimit": 5,
        "trafficLimitStrategy": "NO_RESET",
    })
    remna.update_user_subscription = AsyncMock(return_value={"id": 9501})
    remna.set_user_squads = AsyncMock(return_value={"ok": True})
    remna.update_user_fields = AsyncMock(return_value={"ok": True})

    closed = await run_reconcile(AsyncMock(), session_factory, remnawave=remna)
    assert closed == 1
    remna.update_user_subscription.assert_awaited_once_with(
        9501, "2026-06-01T00:00:00Z", 20 * 1024**3, status="ACTIVE", traffic_limit_strategy="MONTH"
    )
    remna.set_user_squads.assert_awaited_once_with(9501, ["sq-orig-1"])
    remna.update_user_fields.assert_awaited_once_with(9501, hwidDeviceLimit=2)


@pytest.mark.anyio
async def test_admin_users_search_pagination_offset_and_total(session_factory):
    """P2: Admin users search supports page/offset and returns true matching total."""
    from bot.web.admin_users_list import get_admin_users

    async with session_factory() as s:
        for i in range(1, 6):
            s.add(User(telegram_id=20000 + i, username=f"alpha_search_{i}"))
        s.add(User(telegram_id=20099, username="unrelated_user"))
        await s.commit()

    remna = AsyncMock()
    remna.get_all_panel_users = AsyncMock(return_value=[])
    remna.get_active_sessions = AsyncMock(return_value=[])
    remna.get_all_hwid_devices = AsyncMock(return_value=[])
    remna.get_users_by_telegram_id = AsyncMock(return_value=[])

    req = make_mocked_request(
        "GET",
        "/api/admin/users?q=alpha_search&page=2&limit=5",
        app={"session_factory": session_factory, "remnawave": remna},
    )
    # limit clamped min is 5, so seed more or test with limit=5 on 7 items
    async with session_factory() as s2:
        for i in range(6, 8):
            s2.add(User(telegram_id=20000 + i, username=f"alpha_search_{i}"))
        await s2.commit()

    with patch("bot.web.admin_users_list._check_admin", return_value={"id": 1}):
        resp = await get_admin_users(req)
    data = json.loads(resp.text)
    assert data["total"] == 7
    assert [u["telegram_id"] for u in data["users"]] == [20006, 20007]


@pytest.mark.anyio
async def test_proxy_credentials_masked_in_logs_and_api_no_store_headers(session_factory):
    """Hardening: Proxy credentials are masked in _mask_url and /api/admin+/api/user include no-store."""
    from bot.services.configs import _mask_url
    from bot.web.server import create_web_app

    masked = _mask_url("http://proxyuser:SuperSecretPass@iran-proxy.com:8080/sub/token1234567890")
    assert "SuperSecretPass" not in masked
    assert "proxyuser" not in masked
    assert "iran-proxy.com:8080" in masked

    app = create_web_app(
        bot=AsyncMock(),
        session_factory=session_factory,
        remnawave=AsyncMock(),
        settings=SimpleNamespace(BOT_TOKEN="123:abc", ADMIN_IDS=[1], WEB_APP_URL=""),
        cache=FastCache(),
    )
    from aiohttp.test_utils import TestClient, TestServer
    async with TestClient(TestServer(app)) as client:
        resp_admin = await client.get("/api/admin/settings")
        assert "no-store" in resp_admin.headers.get("Cache-Control", "")
        resp_user = await client.get("/api/user/me")
        assert "no-store" in resp_user.headers.get("Cache-Control", "")


@pytest.mark.anyio
async def test_orphaned_pending_service_gift_is_still_reverted_by_reconcile(session_factory):
    """P0 regression guard: genuinely orphaned PENDING_SERVICE gifts without a paid order still revert."""
    stale_at = datetime.now(timezone.utc) - timedelta(minutes=30)
    async with session_factory() as s:
        s.add_all([
            User(telegram_id=21001, username="orphan_sender"),
            User(telegram_id=21002, username="orphan_receiver"),
            Service(id=504, name="Active Plan", price=40_000, duration_days=30, traffic_gb=20, is_active=True),
        ])
        await s.flush()
        s.add(GiftCard(
            code="GIFT-ORPH1",
            sender_telegram_id=21001,
            receiver_telegram_id=21002,
            delivery_type="LINK",
            gift_type="SERVICE",
            service_id=504,
            amount=40_000,
            is_claimed=True,
            claimed_at=stale_at,
            claim_resolution="PENDING_SERVICE",
        ))
        await s.commit()

    closed = await run_reconcile(AsyncMock(), session_factory)
    assert closed == 1

    async with session_factory() as s_chk:
        gc = (await s_chk.execute(select(GiftCard).where(GiftCard.code == "GIFT-ORPH1"))).scalar_one()
        assert gc.is_claimed is False
        assert gc.claimed_at is None
        assert gc.claim_resolution is None
        assert gc.receiver_telegram_id is None


@pytest.mark.anyio
async def test_singleton_lock_monitor_stops_polling_on_redis_loss_or_replacement():
    """P2: Redis lock loss or repeated Redis failure must invoke on_lock_lost instead of running split-brain."""
    from bot.main import _monitor_instance_lock

    # 1. Replaced by another instance
    redis_replaced = AsyncMock()
    redis_replaced.get = AsyncMock(return_value=b"other_instance_val")
    on_lost_1 = AsyncMock()
    lost_1 = await _monitor_instance_lock(
        redis_replaced, "lock:k", "my_val", on_lost_1, interval_seconds=0.001, max_errors=2
    )
    assert lost_1 is True
    on_lost_1.assert_awaited_once()

    # 2. Redis unreachable past consecutive error budget
    redis_down = AsyncMock()
    redis_down.get = AsyncMock(side_effect=ConnectionError("Redis down"))
    on_lost_2 = AsyncMock()
    lost_2 = await _monitor_instance_lock(
        redis_down, "lock:k", "my_val", on_lost_2, interval_seconds=0.001, max_errors=2
    )
    assert lost_2 is True
    on_lost_2.assert_awaited_once()


@pytest.mark.anyio
async def test_custom_plan_allowed_squads_setting_enforcement_and_hint(session_factory):
    """Custom plan squad_uuid is restricted to admin-configured allowlist and UI shows advisory hint."""
    from pathlib import Path

    from bot.db.models import AppSetting
    from bot.web.admin_settings_api import get_admin_settings, post_admin_settings
    from bot.web.user_shop import post_user_custom_plan_purchase

    async with session_factory() as s:
        s.add_all([
            User(telegram_id=22001, username="squad_user"),
            Wallet(telegram_id=22001, balance=500_000),
            AppSetting(key="custom_plan_enabled", value="1"),
            AppSetting(key="custom_plan_price_per_gb", value="2000"),
            AppSetting(key="custom_plan_price_per_day", value="500"),
            AppSetting(key="custom_plan_base_price", value="0"),
            AppSetting(key="default_squad_uuid", value="sq-default"),
        ])
        await s.commit()

    # Admin saves custom_plan_allowed_squads via settings API
    req_save = make_mocked_request("POST", "/api/admin/settings", app={"session_factory": session_factory})
    req_save.json = AsyncMock(return_value={"custom_plan_allowed_squads": "sq-allowed-1, sq-allowed-2"})
    with patch("bot.web.admin_settings_api._check_admin", return_value={"id": 1}):
        resp_save = await post_admin_settings(req_save)
        assert resp_save.status == 200
        req_get = make_mocked_request("GET", "/api/admin/settings", app={"session_factory": session_factory})
        resp_get = await get_admin_settings(req_get)
        assert resp_get.status == 200
        assert json.loads(resp_get.text)["settings"]["custom_plan_allowed_squads"] == "sq-allowed-1, sq-allowed-2"

    remna = AsyncMock()
    remna.get_users_by_telegram_id = AsyncMock(return_value=[])
    remna.get_internal_squads = AsyncMock(return_value=[
        {"uuid": "sq-allowed-1", "name": "Allowed 1"},
        {"uuid": "sq-vip-hidden", "name": "VIP Restricted"},
    ])
    app = {
        "session_factory": session_factory,
        "remnawave": remna,
        "cache": FastCache(),
        "bot": AsyncMock(),
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran"),
    }

    # 1. Requesting disallowed squad returns 403 even if it exists in Remnawave panel
    req_bad = make_mocked_request("POST", "/api/user/custom-plan/purchase", app=app)
    req_bad.json = AsyncMock(return_value={
        "traffic_gb": 10,
        "duration_days": 30,
        "hwid_limit": 1,
        "create_new": True,
        "squad_uuid": "sq-vip-hidden",
    })
    with patch("bot.web.user_shop.require_user", return_value=({"id": 22001}, None)), \
         patch("bot.web.user_shop.enforce_invite_only", AsyncMock(return_value=None)):
        resp_bad = await post_user_custom_plan_purchase(req_bad)
    assert resp_bad.status == 403
    assert json.loads(resp_bad.text)["error"] == "squad_not_allowed"

    # 2. Requesting allowed squad succeeds cleanly
    exec_result = SimpleNamespace(
        ok=True,
        order_id=1,
        order=SimpleNamespace(id=1, final_price=35_000, new_balance=465_000),
        subscription_url="https://sub.example/ok",
        account={"username": "u"},
        new_balance=465_000,
    )
    req_ok = make_mocked_request("POST", "/api/user/custom-plan/purchase", app=app)
    req_ok.json = AsyncMock(return_value={
        "traffic_gb": 10,
        "duration_days": 30,
        "hwid_limit": 1,
        "create_new": True,
        "squad_uuid": "sq-allowed-1",
    })
    with patch("bot.web.user_shop.require_user", return_value=({"id": 22001}, None)), \
         patch("bot.web.user_shop.enforce_invite_only", AsyncMock(return_value=None)), \
         patch("bot.web.user_shop.execute_purchase", AsyncMock(return_value=exec_result)) as mock_exec:
        resp_ok = await post_user_custom_plan_purchase(req_ok)
    assert resp_ok.status == 200
    assert mock_exec.call_args.kwargs["service"].squad_uuid == "sq-allowed-1"

    # 3. Verify Admin setting field and User consultation hint exist in templates + i18n
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    i18n_js = Path("bot/web/static/js/i18n.js").read_text(encoding="utf-8")
    assert "settingCustomPlanAllowedSquads" in admin_html
    assert "custom_squad_admin_hint" in app_html and "مشورت" in app_html
    assert "custom_squad_admin_hint" in i18n_js


@pytest.mark.anyio
async def test_ssl_checker_and_endpoints_block_internal_ips_and_internal_dns(session_factory):
    """Internal IPs and internal DNS resolutions are blocked across ssl_checker and infra API."""
    from bot.services.ssl_checker import check_domain_ssl
    from bot.web.admin_infra_api import post_admin_add_ssl_domain, post_admin_ssl_check

    for internal in ("127.0.0.1", "localhost", "::1", "[::1]:443", "169.254.169.254", "10.0.0.8", "remnawave"):
        res = await check_domain_ssl(internal)
        assert res["valid"] is False
        assert res["status"] == "blocked_internal"

    # DNS resolving a domain to an internal IP is also blocked before socket connect
    with patch("bot.services.configs.socket.getaddrinfo", return_value=[(2, 1, 6, "", ("127.0.0.1", 443))]):
        dns_res = await check_domain_ssl("rebind.example.com")
    assert dns_res["valid"] is False
    assert dns_res["status"] == "blocked_internal"

    # Admin API endpoints reject internal IP / host with HTTP 400
    with patch("bot.web.admin_infra_api._check_admin", return_value={"id": 1}):
        req_chk = make_mocked_request("POST", "/api/admin/infra/ssl-check", app={})
        req_chk.json = AsyncMock(return_value={"domain": "127.0.0.1"})
        resp_chk = await post_admin_ssl_check(req_chk)
        assert resp_chk.status == 400

        req_add = make_mocked_request("POST", "/api/admin/infra/ssl-domains/add", app={"session_factory": session_factory})
        req_add.json = AsyncMock(return_value={"domain": "169.254.169.254"})
        resp_add = await post_admin_add_ssl_domain(req_add)
        assert resp_add.status == 400


@pytest.mark.anyio
async def test_backup_restore_validates_payload_and_respects_replace_existing_flag(session_factory, tmp_path):
    """Backup restore rejects malformed schemas and supports explicit replace_existing mode."""
    from bot.services.backup import restore_database_backup

    bad_path = tmp_path / "bad_backup.json"
    bad_path.write_text('{"users": "not-a-list"}', encoding="utf-8")
    async with session_factory() as s:
        with pytest.raises(ValueError, match="Invalid backup payload"):
            await restore_database_backup(s, bad_path)

    valid_path = tmp_path / "snap.json"
    valid_path.write_text(json.dumps({
        "export_date": "2026-01-01T00:00:00Z",
        "users": [{"telegram_id": 23001, "username": "snap_u"}],
    }), encoding="utf-8")

    async with session_factory() as s:
        s.add(User(telegram_id=23999, username="live_only_u"))
        await s.commit()

        # Default merge keeps existing row
        await restore_database_backup(s, valid_path)
        ids_merge = {u.telegram_id for u in (await s.execute(select(User))).scalars().all()}
        assert {23001, 23999} <= ids_merge

        # Explicit replace_existing=True clears stale live rows before restore
        await restore_database_backup(s, valid_path, replace_existing=True)
        ids_replace = {u.telegram_id for u in (await s.execute(select(User))).scalars().all()}
        assert ids_replace == {23001}


def test_local_storage_user_cache_strips_sensitive_fields_and_limits_ttl():
    """Mini App localStorage cache must strip tokens/PII/transactions and enforce 24h TTL."""
    from pathlib import Path

    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    assert "const USER_CACHE_VERSION = 5;" in app_js
    assert "const USER_CACHE_TTL_MS = 24 * 3600 * 1000;" in app_js
    assert "function sanitizeUserCacheData(data)" in app_js
    for stripped in ("delete clone.transactions", "delete clone.subscription_url", "delete u.phone_number", "delete u.birth_date"):
        assert stripped in app_js
