"""Comprehensive tests covering Wave 1 & Wave 2 features, API split, funnel, and modular UI."""
from __future__ import annotations

import json
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.config import get_settings
from bot.db.models import (
    AccountAutoRenew,
    CardAutoInvoice,
    Coupon,
    CryptoInvoice,
    GiftCard,
    KnownDevice,
    Order,
    OrderStatus,
    RedPacket,
    Service,
    User,
    Wallet,
)
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.db.repositories.coupon_repo import CouponRepository
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.web.cache import FastCache, invalidate_user_cache
from bot.web.server import create_web_app
from tests.test_tma_web import generate_valid_init_data


def _make_remnawave_mock() -> MagicMock:
    rm = MagicMock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[])
    rm.get_all_panel_users = AsyncMock(return_value=[])
    rm.get_nodes = AsyncMock(return_value=[])
    rm.get_internal_squads = AsyncMock(return_value=[])
    rm.get_hwid_devices = AsyncMock(return_value=[])
    rm.delete_hwid_device = AsyncMock(return_value=True)
    rm.revoke_user_subscription = AsyncMock(return_value={"subscriptionUrl": "https://sub.example.com/newtok"})
    return rm


def test_ui_wave_markup_scrollbar_and_modular_bundles() -> None:
    """Verify UI updates: right scrollbar on txid modal, QR containers, quick-renew, filters, & dist chunks."""
    admin_plans_modals = Path("bot/web/templates/partials/admin/plans_finance_modals.html").read_text(encoding="utf-8")
    assert 'id="txidNetworkPickerList"' in admin_plans_modals
    txid_block = admin_plans_modals[admin_plans_modals.find('id="txidNetworkPickerList"'):][:220]
    assert "scroll-right" in txid_block

    wallet_modals = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    for el_id in ("trxQrWrap", "trxQrImg", "polQrWrap", "polQrImg"):
        assert f'id="{el_id}"' in wallet_modals

    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    tab_wallet_html = Path("bot/web/templates/partials/app/tab_wallet.html").read_text(encoding="utf-8")
    acc_modals = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    assert 'id="dashboardQuickRenewBar"' in app_html
    assert 'id="userWalletCardTomanEquiv"' in tab_wallet_html
    assert 'id="classicWalletTomanEquiv"' in tab_wallet_html
    assert 'id="configsProtoFilterBar"' in acc_modals

    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    users_modals = Path("bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")
    assert 'id="adminFinanceDiagnosticsCard"' not in admin_html
    assert 'id="settingCryptoAutoRateSyncSwitch"' in admin_html
    assert 'id="settingPublicStatusChannel"' in admin_html
    assert 'id="settingSecondaryBackupChannel"' in admin_html
    assert 'id="settingBackupKeepCount"' in admin_html
    assert 'id="userProfModalResellerBadge"' in users_modals

    dist_dir = Path("bot/web/static/js/dist")
    assert (dist_dir / "app_account_tools.min.js.br").is_file()
    assert (dist_dir / "admin_tickets.min.js.br").is_file()
    assert (dist_dir / "admin_github_sync.min.js.br").is_file()
    user_bundle = (dist_dir / "user.bundle.min.js").read_text(encoding="utf-8")
    admin_bundle = (dist_dir / "admin.bundle.min.js").read_text(encoding="utf-8")
    assert "openConfigsModalTool" in user_bundle
    assert "function renderConfigsCards" not in user_bundle
    assert "fetchTicketThreads" in admin_bundle
    assert "fetchAllGithubReleasesInModal" in admin_bundle


@pytest.mark.anyio
async def test_multi_chain_watcher_auto_credits_unique_transfer(session_factory) -> None:
    """Multi-chain watcher polls pending chain invoices and delegates matched transfers to verifiers."""
    from bot.services.crypto.watcher import verify_and_process_multi_chain_payments

    async with session_factory() as session:
        session.add(User(telegram_id=8801, username="watcher_u", full_name="Watcher User"))
        session.add(Wallet(telegram_id=8801, balance=10_000))
        app_repo = AppSettingRepository(session)
        await app_repo.set("xrp_enabled", "1")
        await app_repo.set("xrp_wallet_address", "rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe")
        inv = CryptoInvoice(
            telegram_id=8801,
            amount_toman=120_000,
            amount_ton="1.5002",
            nanotons=1_500_200,
            currency="XRP",
            comment="watcher_xrp_8801",
            pay_address="rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe",
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        session.add(inv)
        await session.commit()
        inv_id = inv.id

    bot = MagicMock()
    bot.cache = FastCache()
    await bot.cache.set("tma:user:8801:dashboard:default:fast", {"stale": True})

    fake_transfers = [{"tx_hash": "AB" * 32, "units": 1_500_200, "timestamp_ms": int(time.time() * 1000)}]

    async def _fake_verify(*, session, invoice, tx_hash, **_kwargs):
        repo = CryptoRepository(session)
        await repo.mark_paid(invoice.id, tx_hash)
        new_bal = await WalletRepository(session).add_balance_atomic(invoice.telegram_id, invoice.amount_toman)
        await session.commit()
        return True, new_bal, "ok"

    with (
        patch("bot.services.crypto.watcher._discover_transfers_for_chain", AsyncMock(return_value=fake_transfers)),
        patch("bot.services.crypto.watcher._get_verifier", return_value=_fake_verify),
    ):
        processed = await verify_and_process_multi_chain_payments(bot, session_factory)

    assert processed == 1
    assert await bot.cache.get("tma:user:8801:dashboard:default:fast") is None
    async with session_factory() as check_s:
        saved_inv = await check_s.get(CryptoInvoice, inv_id)
        w = (await check_s.execute(Wallet.__table__.select().where(Wallet.telegram_id == 8801))).first()
        assert saved_inv is not None and saved_inv.status == "paid"
        assert w is not None and w.balance == 130_000


@pytest.mark.anyio
async def test_crypto_auto_rate_sync_and_anti_spike_guard(session_factory) -> None:
    """Auto-rate sync updates moderate shifts while rejecting spikes exceeding max delta %."""
    from bot.services.crypto.crypto_notifier import sync_crypto_rates_with_guard

    async with session_factory() as session:
        repo = AppSettingRepository(session)
        await repo.set("crypto_auto_rate_sync_enabled", "1")
        await repo.set("crypto_auto_rate_max_delta_pct", "15")
        await repo.set("ton_rate_toman", "300000")
        await repo.set("trx_rate_toman", "20000")
        await session.commit()

    bot = MagicMock()
    bot.send_message = AsyncMock()
    bot.cache = FastCache()

    market_data = {
        "best_usdt": (0, ""),
        "best_ton": (324000, "nobitex"),   # +8% -> allowed
        "best_trx": (30000, "nobitex"),    # +50% -> blocked by 15% guard
        "best_pol": (None, ""),
        "best_bnb": (None, ""),
        "best_doge": (None, ""),
        "best_sol": (None, ""),
        "best_xrp": (None, ""),
        "best_xlm": (None, ""),
    }
    mock_settings = SimpleNamespace(ADMIN_CHAT_ID=-100999, ADMIN_TOPIC_CRYPTO=None)
    with patch("bot.services.crypto.crypto_notifier.get_settings", return_value=mock_settings):
        res = await sync_crypto_rates_with_guard(bot, session_factory, market_data=market_data)

    assert len(res["updated"]) == 1 and "TON" in res["updated"][0]
    assert len(res["blocked"]) == 1 and "TRX" in res["blocked"][0]
    bot.send_message.assert_awaited_once()

    async with session_factory() as check_s:
        repo = AppSettingRepository(check_s)
        assert await repo.get("ton_rate_toman") == "324000"
        assert await repo.get("trx_rate_toman") == "20000"


@pytest.mark.anyio
async def test_xrp_reserve_check_and_admin_settings_rotate_expires_invoices(session_factory) -> None:
    """Saving rotated card/wallet in admin settings expires pending invoices and returns XRPL warning."""
    from bot.services.crypto.xrp import check_xrp_account_reserve

    class _FakeSess:
        def post(self, _url, **_kw):
            m = AsyncMock()
            m.__aenter__ = AsyncMock(return_value=SimpleNamespace(
                status=200,
                json=AsyncMock(return_value={"result": {"error": "actNotFound"}}),
            ))
            m.__aexit__ = AsyncMock(return_value=False)
            return m

    @asynccontextmanager
    async def _fake_shared(**_kw):
        yield _FakeSess()

    with patch("bot.services.crypto.xrp.shared_http_session", _fake_shared):
        res_warn = await check_xrp_account_reserve("rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe")
    assert res_warn["ok"] is False and res_warn["activated"] is False
    assert "1 XRP" in res_warn["warning"]

    async with session_factory() as session:
        repo = AppSettingRepository(session)
        await repo.set("card_number", "6037991100001111")
        await repo.set("trx_wallet_address", "TOLDWALLET111111111111111111111111")
        session.add(CardAutoInvoice(
            invoice_uuid="ca-old-1",
            telegram_id=501,
            base_amount=100_000,
            exact_amount=100_123,
            exact_rial=1_001_230,
            card_number="6037991100001111",
            card_holder="Test",
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        ))
        session.add(CryptoInvoice(
            telegram_id=501,
            amount_toman=100_000,
            amount_ton="5.0",
            nanotons=5_000_000,
            currency="TRX",
            comment="old_trx_501",
            pay_address="TOLDWALLET111111111111111111111111",
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        ))
        await session.commit()

    app = create_web_app(None, session_factory, _make_remnawave_mock(), get_settings(), cache=FastCache())
    app["admin_ids"] = [1]
    init_data = generate_valid_init_data(get_settings().BOT_TOKEN, {"id": 1, "first_name": "Admin"})
    async with TestClient(TestServer(app)) as client:
        with patch(
            "bot.services.crypto.xrp.check_xrp_account_reserve",
            AsyncMock(return_value=res_warn),
        ):
            resp = await client.post(
                "/api/admin/settings",
                headers={"X-Telegram-Init-Data": init_data},
                json={
                    "card_number": "6037999988887777",
                    "trx_wallet_address": "TNEWWALLET222222222222222222222222",
                    "xrp_enabled": True,
                    "xrp_wallet_address": "rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe",
                },
            )
            assert resp.status == 200
            payload = await resp.json()
            assert payload["ok"] is True
            assert payload["expired_stale_invoices"] >= 2
            assert any("1 XRP" in w for w in payload.get("warnings", []))

    async with session_factory() as chk:
        ca = (await chk.execute(CardAutoInvoice.__table__.select())).first()
        ci = (await chk.execute(CryptoInvoice.__table__.select())).first()
        assert ca.status == "expired"
        assert ci.status == "expired"


@pytest.mark.anyio
async def test_two_stage_retention_bound_coupon_and_active_skip(session_factory) -> None:
    """Retention skips users with another active sub and mints single-use user-bound coupons per stage."""
    from sqlalchemy import select

    from bot.services.retention import _check_retention

    now = datetime.now(timezone.utc)
    exp_stage1 = (now - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    exp_active_user = (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

    async with session_factory() as session:
        u_repo = UserRepository(session)
        await u_repo.get_or_create(4401, "ret_stage1")
        await u_repo.get_or_create(4402, "ret_has_active")
        await session.commit()

        remnawave = MagicMock()
        remnawave.get_all_panel_users = AsyncMock(return_value=[
            {"id": 1, "telegramId": 4401, "expireAt": exp_stage1, "username": "u4401_old"},
            {"id": 2, "telegramId": 4402, "expireAt": exp_active_user, "username": "u4402_old"},
            {"id": 3, "telegramId": 4402, "status": "ACTIVE", "expireAt": None, "username": "u4402_active"},
        ])
        bot = MagicMock()
        bot.send_message = AsyncMock()

        await _check_retention(bot, session, remnawave)
        assert bot.send_message.call_count == 1
        assert bot.send_message.call_args[0][0] == 4401
        text = bot.send_message.call_args[0][1]
        assert "RET1-" in text

        # Verify single-use user-bound coupon persisted in DB
        c_row = (await session.execute(select(Coupon).where(Coupon.bound_telegram_id == 4401))).scalar_one()
        assert c_row.discount_percent == 10
        assert c_row.max_uses == 1
        assert c_row.code.startswith("RET1-")

        c_repo = CouponRepository(session)
        ok_other, err_other, _ = await c_repo.validate_coupon(c_row.code, telegram_id=9999, price=100_000)
        assert not ok_other and err_other == "coupon_not_yours"
        ok_owner, err_owner, disc_owner = await c_repo.validate_coupon(c_row.code, telegram_id=4401, price=100_000)
        assert ok_owner is True and err_owner is None and disc_owner == 10_000


@pytest.mark.anyio
async def test_per_account_auto_renew_and_shortfall_quick_topup_kb(session_factory) -> None:
    """Auto-renew supports per-account overrides & shortfall alerts include discounted shortage button."""
    from bot.services.auto_renew import process_auto_renewals

    async with session_factory() as session:
        session.add(User(telegram_id=7701, username="ar_user", full_name="AR User", auto_renew=False))
        session.add(Wallet(telegram_id=7701, balance=20_000))
        srv = Service(name="AR-Plan", price=100_000, duration_days=30, traffic_gb=30, is_active=True)
        session.add(srv)
        await session.flush()
        session.add(Order(
            telegram_id=7701,
            service_id=srv.id,
            service_name=srv.name,
            amount=100_000,
            duration_days=30,
            traffic_gb=30,
            panel_user_id=7701,
            status=OrderStatus.PAID.value,
        ))
        session.add(AccountAutoRenew(telegram_id=7701, panel_account_id="7701", enabled=True))
        await session.commit()

    rm = _make_remnawave_mock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[{
        "id": 7701,
        "uuid": "uuid-7701",
        "telegramId": 7701,
        "username": "ar_7701",
        "status": "ACTIVE",
        "expireAt": (datetime.now(timezone.utc) + timedelta(hours=4)).isoformat(),
        "trafficLimitBytes": 30 * (1024**3),
        "usedTrafficBytes": 0,
    }])
    bot = MagicMock()
    bot.send_message = AsyncMock()

    await process_auto_renewals(bot, session_factory, rm, cache=FastCache())

    bot.send_message.assert_awaited_once()
    kwargs = bot.send_message.call_args.kwargs
    markup = kwargs.get("reply_markup")
    assert markup is not None
    cb_data = [btn.callback_data for row in markup.inline_keyboard for btn in row]
    assert "wallet:short:80000" in cb_data


@pytest.mark.anyio
async def test_device_panic_revoke_deletes_hwid_and_regenerates_sub(session_factory) -> None:
    """1-tap security panic action removes offending HWID device and rotates subscription link."""
    from bot.handlers.account import device_panic_revoke

    async with session_factory() as session:
        user_repo = UserRepository(session)
        await user_repo.get_or_create(5501, "dev_user")
        dev = KnownDevice(telegram_id=5501, account_id="uuid-5501", hwid="hwid-rogue-1", platform="Android")
        session.add(dev)
        await session.commit()
        dev_id = dev.id

    call = MagicMock()
    call.data = f"acc:devkill:{dev_id}"
    call.from_user = SimpleNamespace(id=5501, username="dev_user")
    call.answer = AsyncMock()
    call.message = MagicMock()
    call.message.answer = AsyncMock()

    rm = _make_remnawave_mock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[{"id": 55, "uuid": "uuid-5501", "username": "d_5501"}])
    bot = MagicMock()
    bot.cache = FastCache()

    async with session_factory() as session:
        u_repo = UserRepository(session)
        await device_panic_revoke(call, bot, u_repo, rm, session, cache=bot.cache)

    rm.delete_hwid_device.assert_awaited_once()
    rm.revoke_user_subscription.assert_awaited_once()
    assert "https://sub.example.com/newtok" in call.message.answer.call_args[0][0]


@pytest.mark.anyio
async def test_inline_privacy_in_groups_and_gift_plan_results(session_factory) -> None:
    """Inline queries redact sub_url in public groups, expose CopyTextButton in private, & list gifts/plans."""
    from bot.handlers.inline import inline_query_handler

    async with session_factory() as session:
        session.add(User(telegram_id=6601, username="inl_u", full_name="Inl User"))
        await session.flush()
        session.add(Service(name="Turbo-Pro", price=150_000, duration_days=30, traffic_gb=50, is_active=True))
        session.add(GiftCard(
            code="GFT-TEST1234",
            sender_telegram_id=6601,
            gift_type="BALANCE",
            delivery_type="LINK",
            amount=50_000,
            is_claimed=False,
        ))
        session.add(RedPacket(
            code="PKT-TEST1234",
            sender_telegram_id=6601,
            total_amount=40_000,
            remaining_amount=30_000,
            max_claims=4,
            claimed_count=1,
            is_refunded=False,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=5),
        ))
        await session.commit()

    rm = _make_remnawave_mock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[{
        "id": 1,
        "username": "vpn_6601",
        "status": "ACTIVE",
        "subscriptionUrl": "https://sub.secret.example/tok123",
        "trafficLimitBytes": 50 * (1024**3),
        "usedTrafficBytes": 0,
    }])

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="RemnaBot")

    # Group context -> must NOT leak sub_url
    q_group = MagicMock()
    q_group.id = "q_grp"
    q_group.chat_type = "supergroup"
    q_group.query = ""
    q_group.from_user = SimpleNamespace(id=6601, username="inl_u")
    q_group.answer = AsyncMock()
    async with session_factory() as session:
        await inline_query_handler(q_group, bot_mock, session, UserRepository(session), rm, cache=FastCache())

    grp_results = q_group.answer.call_args.kwargs["results"]
    grp_texts = "\n".join(r.input_message_content.message_text for r in grp_results)
    assert "https://sub.secret.example/tok123" not in grp_texts
    assert any(r.id.startswith("plan_") for r in grp_results)
    assert any(r.id.startswith("gift_") for r in grp_results)
    assert any(r.id.startswith("pkt_") for r in grp_results)

    # Sender context -> includes CopyTextButton & sub_url
    q_priv = MagicMock()
    q_priv.id = "q_priv"
    q_priv.chat_type = "sender"
    q_priv.query = ""
    q_priv.from_user = SimpleNamespace(id=6601, username="inl_u")
    q_priv.answer = AsyncMock()
    async with session_factory() as session:
        await inline_query_handler(q_priv, bot_mock, session, UserRepository(session), rm, cache=FastCache())

    priv_results = q_priv.answer.call_args.kwargs["results"]
    sub_art = next(r for r in priv_results if r.id.startswith("sub_"))
    copy_texts = [
        btn.copy_text.text
        for row in sub_art.reply_markup.inline_keyboard
        for btn in row
        if btn.copy_text is not None
    ]
    assert "https://sub.secret.example/tok123" in copy_texts


@pytest.mark.anyio
async def test_node_monitor_ssl_expiry_and_public_status_channel(session_factory) -> None:
    """SSL alerts inspect modern expires_at keys and public status channel posts IP-free status card."""
    from bot.services.node_monitor import (
        check_ssl_certificates_due_dates,
        update_public_status_channel,
    )

    async with session_factory() as session:
        await AppSettingRepository(session).set("public_status_channel", "-1001234567890")
        await session.commit()

    cache = FastCache()
    rm = _make_remnawave_mock()
    soon_iso = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    ssl_domains = [{"domain": "de1.example.com", "label": "DE-Node-1"}]
    ssl_results = [{
        "valid": True,
        "domain": "de1.example.com",
        "days_left": 2,
        "issuer": "Let's Encrypt",
        "expires_at": soon_iso,
        "expires_at_jalali": "1405/09/20",
    }]

    bot = MagicMock()
    bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=9001))
    bot.edit_message_text = AsyncMock()

    with (
        patch("bot.services.ssl_checker.get_system_ssl_domains", AsyncMock(return_value=ssl_domains)),
        patch("bot.services.ssl_checker.check_domains_ssl", AsyncMock(return_value=ssl_results)),
        patch(
            "bot.services.node_monitor.get_settings",
            return_value=SimpleNamespace(ADMIN_CHAT_ID=-1001, ADMIN_TOPIC_NODES=None),
        ),
    ):
        await check_ssl_certificates_due_dates(bot, session_factory=session_factory, remnawave=rm, cache=cache)
    assert bot.send_message.await_count >= 1
    sent_ssl_msg = bot.send_message.call_args.kwargs.get("text") or (
        bot.send_message.call_args[0][1] if len(bot.send_message.call_args[0]) > 1 else ""
    )
    assert "1405/09/20" in sent_ssl_msg

    bot.send_message.reset_mock()
    nodes = [{
        "uuid": "n1",
        "name": "Germany-Alpha",
        "address": "1.2.3.4",
        "countryCode": "DE",
        "isConnected": True,
        "isDisabled": False,
    }]
    ok_pub = await update_public_status_channel(bot, nodes, session_factory, cache=cache)
    assert ok_pub is True
    bot.send_message.assert_awaited_once()
    sent_status = bot.send_message.call_args.kwargs.get("text") or (
        bot.send_message.call_args[0][1] if len(bot.send_message.call_args[0]) > 1 else ""
    )
    assert "1.2.3.4" not in sent_status  # IP-free privacy
    assert "Germany-Alpha" not in sent_status
    assert "🇩🇪" in sent_status and "آلمان" in sent_status and "1 / 1" in sent_status


@pytest.mark.anyio
async def test_rolling_backup_rotation_and_pre_restore_snapshot(session_factory, tmp_path) -> None:
    """Rolling backup trims >keep_count messages; restore creates pre-restore snapshot first."""
    from bot.services.backup import _send_and_rotate_backup
    from bot.services.backup_restore import restore_database_backup

    b_file = tmp_path / "snap.json"
    b_file.write_text('{"export_date": "2026-12-02T00:00:00Z", "users": []}', encoding="utf-8")

    sent_ids = iter([101, 102, 103])
    bot = MagicMock()
    bot.send_document = AsyncMock(side_effect=lambda **_kw: SimpleNamespace(message_id=next(sent_ids)))
    bot.delete_message = AsyncMock()

    async with session_factory() as session:
        repo = AppSettingRepository(session)
        for _ in range(3):
            await _send_and_rotate_backup(
                bot,
                repo,
                b_file,
                chat_id=-10055,
                caption="cap",
                history_key="admin_backup_msg_history",
                keep_count=2,
            )
        await session.commit()

    # Message 101 must be deleted when 3rd backup is pushed with keep_count=2
    bot.delete_message.assert_awaited_once_with(chat_id=-10055, message_id=101)

    pre_dir = tmp_path / "pre_restore"
    async with session_factory() as session:
        session.add(User(telegram_id=9191, username="pre_res", full_name="Pre Restore"))
        await session.commit()

    restore_payload = {
        "export_date": datetime.now(timezone.utc).isoformat(),
        "users": [{
            "telegram_id": 9292,
            "username": "restored_u",
            "full_name": "Restored",
            "is_reseller": True,
            "reseller_discount_pct": 12,
            "reseller_brand_name": "BrandX",
        }],
        "wallets": [{"telegram_id": 9292, "balance": 75000}],
        "account_auto_renews": [{"telegram_id": 9292, "panel_account_id": "acc_r1", "enabled": True}],
    }
    restore_src = tmp_path / "restore_input.json"
    restore_src.write_text(json.dumps(restore_payload), encoding="utf-8")

    async with session_factory() as restore_s:
        stats = await restore_database_backup(
            restore_s,
            restore_src,
            replace_existing=True,
            create_pre_restore_snapshot=True,
            pre_restore_dir=pre_dir,
        )
    assert stats["users"] == 1
    pre_files = list(pre_dir.glob("remnabot_backup_*.json"))
    assert len(pre_files) == 1

    async with session_factory() as chk:
        u = await UserRepository(chk).get_by_telegram_id(9292)
        assert u is not None and u.is_reseller is True and u.reseller_discount_pct == 12
        assert u.reseller_brand_name == "BrandX"
        ar = (await chk.execute(AccountAutoRenew.__table__.select())).first()
        assert ar is not None and ar.panel_account_id == "acc_r1" and ar.enabled is True


@pytest.mark.anyio
async def test_vip_perks_reseller_whitelabel_receipt_and_wheel_i18n(session_factory) -> None:
    """VIP monthly tickets are idempotent, reseller branding overrides receipt seller, and wheel prizes localize."""
    from bot.services.invoice_service import get_order_invoice_data
    from bot.services.loyalty import (
        ensure_monthly_vip_wheel_tickets,
        get_user_loyalty,
        get_vip_perks_for_tier,
    )
    from bot.services.wheel_service import get_localized_prizes
    from bot.web.user_subscription import _classify_config_entry, _is_ipv6_config

    perks = get_vip_perks_for_tier("diamond")
    assert perks["extra_grace_days"] == 3 and perks["monthly_wheel_tickets"] == 2 and perks["vip_support"] is True

    async with session_factory() as session:
        await AppSettingRepository(session).set("loyalty_enabled", "1")
        user = User(
            telegram_id=9501,
            username="reseller_vip",
            full_name="Reseller VIP",
            is_reseller=True,
            reseller_discount_pct=25,
            reseller_brand_name="AlphaNet Cloud",
            spin_tickets=0,
        )
        session.add(user)
        svc = Service(name="Gold", price=200_000, duration_days=30, traffic_gb=50, is_active=True)
        session.add(svc)
        await session.flush()
        ord_row = Order(
            telegram_id=9501,
            service_id=svc.id,
            service_name=svc.name,
            amount=150_000,
            status=OrderStatus.PAID.value,
        )
        session.add(ord_row)
        await session.commit()
        oid = ord_row.id

        loyalty = await get_user_loyalty(session, 9501, lang="en")
        assert loyalty["discount_percent"] == 25
        assert loyalty["reseller"]["brand_name"] == "AlphaNet Cloud"

        granted1 = await ensure_monthly_vip_wheel_tickets(session, 9501, {"monthly_wheel_tickets": 2})
        granted2 = await ensure_monthly_vip_wheel_tickets(session, 9501, {"monthly_wheel_tickets": 2})
        assert granted1 == 2 and granted2 == 0

        inv_data = await get_order_invoice_data(session, oid, 9501)
        assert inv_data is not None and inv_data["seller"]["name"] == "AlphaNet Cloud"

    en_prizes = get_localized_prizes("en")
    fa_prizes = get_localized_prizes("fa")
    assert len(en_prizes) == len(fa_prizes) == 6
    assert all(p["name"] != fp["name"] for p, fp in zip(en_prizes, fa_prizes, strict=True))

    cat_r, badge_r, hint_r = _classify_config_entry(
        "vless", "vless://uuid@example.com:443?security=reality#DE", "DE Reality", is_en=True
    )
    cat_ws, badge_ws, hint_ws = _classify_config_entry(
        "vless", "vless://uuid@example.com:443?type=ws#DE", "DE WS CDN", is_en=True
    )
    cat_v, badge_v, _ = _classify_config_entry("vless", "vless://uuid@example.com:443#DE", "DE Direct", is_en=True)
    cat_h, badge_h, _ = _classify_config_entry("hysteria2", "hy2://pw@host:443", "Hy2 Direct", is_en=True)
    assert cat_r == "reality" and badge_r == "VLESS Reality" and hint_r == ""
    assert cat_ws == "vless" and badge_ws == "WS/CDN" and hint_ws == ""
    assert cat_v == "vless" and badge_v == "WS"
    assert cat_h == "hysteria2" and badge_h == "Hysteria2"
    assert _is_ipv6_config("vless://u@[2001:db8::1]:443", "DE Server") is True
    assert _is_ipv6_config("vless://u@1.2.3.4:443", "DE IPv6 Node") is True
    assert _is_ipv6_config("vless://u@1.2.3.4:443", "DE IPv4 Node") is False


@pytest.mark.anyio
async def test_user_me_fast_split_and_lazy_endpoints_plus_financial_funnel(session_factory) -> None:
    """Fast /api/user/me defers heavy ledger/leaderboard, lazy endpoints serve them, & funnel diagnostics work."""
    async with session_factory() as session:
        session.add(User(telegram_id=3131, username="fast_u", full_name="Fast User"))
        session.add(Wallet(telegram_id=3131, balance=55_000))
        session.add(CardAutoInvoice(
            invoice_uuid="fn-ca-paid",
            telegram_id=3131,
            base_amount=100_000,
            exact_amount=100_111,
            exact_rial=1_001_110,
            card_number="6037991100001111",
            card_holder="Test",
            status="paid",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        ))
        session.add(CryptoInvoice(
            telegram_id=3131,
            amount_toman=200_000,
            amount_ton="1.0",
            nanotons=1_000_000,
            currency="TON",
            comment="fn_ton_1",
            pay_address="UQTest",
            status="expired",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        ))
        await session.commit()

    cache = FastCache()
    app = create_web_app(None, session_factory, _make_remnawave_mock(), get_settings(), cache=cache)
    app["admin_ids"] = [3131]
    init_data = generate_valid_init_data(get_settings().BOT_TOKEN, {"id": 3131, "first_name": "Fast User"})

    async with TestClient(TestServer(app)) as client:
        r_fast = await client.get("/api/user/me?mode=fast", headers={"X-Telegram-Init-Data": init_data})
        assert r_fast.status == 200
        d_fast = (await r_fast.json())["data"]
        assert d_fast["transactions_loaded"] is False
        assert d_fast["transactions"] == []
        assert d_fast["leaderboard_loaded"] is False

        r_tx = await client.get("/api/user/transactions", headers={"X-Telegram-Init-Data": init_data})
        assert r_tx.status == 200 and (await r_tx.json())["ok"] is True

        r_lb = await client.get("/api/user/leaderboard", headers={"X-Telegram-Init-Data": init_data})
        assert r_lb.status == 200 and (await r_lb.json())["ok"] is True

        r_topups = await client.get("/api/admin/topups", headers={"X-Telegram-Init-Data": init_data})
        assert r_topups.status == 200
        t_payload = await r_topups.json()
        funnel = t_payload["diagnostics"]["funnel"]
        assert funnel["card_auto"]["paid"] == 1 and funnel["card_auto"]["conversion_rate"] == 100.0
        assert funnel["crypto"]["expired"] == 1 and funnel["crypto"]["conversion_rate"] == 0.0
        assert funnel["overall"]["total"] == 2 and funnel["overall"]["conversion_rate"] == 50.0

    assert await cache.get("tma:user:3131:dashboard:default:fast") is not None
    await invalidate_user_cache(cache, 3131)
    assert await cache.get("tma:user:3131:dashboard:default:fast") is None
