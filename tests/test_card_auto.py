"""Integration tests for Automated Card-to-Card (SMS Forwarder) payment system."""
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.repositories.card_auto_repo import CardAutoRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import StoreSettings
from bot.services.payment.card_auto_service import (
    generate_card_auto_invoice,
    process_incoming_sms,
)


@pytest.fixture
async def async_session(session_factory):
    async with session_factory() as session:
        yield session


@pytest.mark.anyio
async def test_generate_card_auto_invoice_unique_suffix(async_session: AsyncSession):
    store = StoreSettings(
        card_number="6037991234567890",
        card_holder="مدیریت سیستم",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
        card_auto_enabled=True,
    )

    # User 1 creates invoice for 50,000 Tomans
    inv1 = await generate_card_auto_invoice(
        session=async_session,
        telegram_id=111,
        base_amount=50000,
        store=store,
    )
    assert inv1.base_amount == 50000
    assert inv1.exact_amount > 50000
    assert inv1.exact_rial == inv1.exact_amount * 10
    assert inv1.status == "pending"

    # User 2 creates invoice for same base amount (50,000 Tomans)
    inv2 = await generate_card_auto_invoice(
        session=async_session,
        telegram_id=222,
        base_amount=50000,
        store=store,
    )
    assert inv2.base_amount == 50000
    # Must have different exact amount to prevent collision!
    assert inv2.exact_amount != inv1.exact_amount


@pytest.mark.anyio
async def test_process_incoming_sms_and_credit_wallet(async_session: AsyncSession):
    tg_id = 777888
    user_repo = UserRepository(async_session)
    await user_repo.get_or_create(tg_id, username="c2c_user", full_name="C2C User")
    wallet_repo = WalletRepository(async_session)
    await wallet_repo.get_wallet(tg_id)

    store = StoreSettings(
        card_number="6280231574054762",
        card_holder="فاطمه شاکری",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
        card_auto_enabled=True,
        sms_webhook_secret="supersecret123",
    )

    # Create pending invoice for 55,937 Tomans (559,370 Rials)
    repo = CardAutoRepository(async_session)
    inv = await repo.create_invoice(
        telegram_id=tg_id,
        base_amount=55000,
        exact_amount=55937,
        card_number="6280231574054762",
        card_holder="فاطمه شاکری",
    )
    await async_session.commit()

    mock_bot = AsyncMock()
    mock_settings = MagicMock()
    mock_settings.ADMIN_CHAT_ID = None

    # Incoming SMS from Bank Masken
    sms_text = """بانک مسکن
واریز: 559,370 ریال
به کارت 6280***4762
ارجاع: 11223344"""

    res = await process_incoming_sms(
        session=async_session,
        bot=mock_bot,
        settings=mock_settings,
        store=store,
        sender="+98200033",
        raw_message=sms_text,
    )
    await async_session.commit()

    assert res["ok"] is True
    assert res["action"] == "credited"
    assert res["amount_toman"] == 55937
    assert res["invoice_uuid"] == inv.invoice_uuid

    # Check updated wallet balance
    bal = await wallet_repo.get_balance(tg_id)
    assert bal == 55937

    # Check invoice status is paid
    updated_inv = await repo.get_invoice_by_uuid(inv.invoice_uuid)
    assert updated_inv.status == "paid"
    assert updated_inv.paid_at is not None

    # Mock bot should have sent user notification
    assert mock_bot.send_message.called


@pytest.mark.anyio
async def test_process_incoming_sms_unmatched_alert(async_session: AsyncSession):
    store = StoreSettings(
        card_number="6280231574054762",
        card_holder="مدیریت",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
    )

    mock_bot = AsyncMock()
    mock_settings = MagicMock()
    mock_settings.ADMIN_CHAT_ID = -100123456789
    mock_settings.ADMIN_TOPIC_TOPUPS = None

    # Unmatched deposit SMS
    sms_text = "بانک ملت واریز مبلغ 999,990 ریال به حساب شما"
    res = await process_incoming_sms(
        session=async_session,
        bot=mock_bot,
        settings=mock_settings,
        store=store,
        sender="BankMellat",
        raw_message=sms_text,
    )

    assert res["ok"] is True
    assert res["action"] == "unmatched_deposit"
    assert res["amount_toman"] == 99999
    # Admin alert should be triggered
    assert mock_bot.send_message.called


@pytest.mark.anyio
async def test_webhook_sms_authorization(session_factory):
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.web.user_topup import post_webhook_sms

    # Configure secret token in db
    async with session_factory() as s:
        repo = AppSettingRepository(s)
        await repo.set("sms_webhook_secret", "my_token_xyz")
        await s.commit()

    # Mock request without token
    req_unauth = MagicMock()
    req_unauth.headers = {}
    req_unauth.query = {}
    req_unauth.json = AsyncMock(return_value={})
    req_unauth.post = AsyncMock(return_value={})
    req_unauth.text = AsyncMock(return_value="")
    req_unauth.app = {"session_factory": session_factory}

    resp = await post_webhook_sms(req_unauth)
    assert resp.status == 401

    # Mock request with valid header
    req_auth = MagicMock()
    req_auth.headers = {"X-SMS-Token": "my_token_xyz"}
    req_auth.query = {}
    req_auth.json = AsyncMock(return_value={"from": "Melli", "text": "برداشت 50,000 ریال"})
    req_auth.app = {"session_factory": session_factory, "bot": None, "settings": None, "cache": None}

    resp_auth = await post_webhook_sms(req_auth)
    assert resp_auth.status == 200


@pytest.mark.anyio
async def test_card_auto_destination_mismatch(async_session: AsyncSession):
    store = StoreSettings(
        card_number="6037991234567890",  # last 4 = 7890
        card_holder="مدیریت سیستم",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
        card_auto_enabled=True,
    )

    # SMS is for a different card (e.g. 1111)
    sms_other_card = """بانک ملی
واریز به ۶۰۳۷۹۹******۱۱۱۱
مبلغ: ۵۵۹,۳۷۰ ریال
مانده: ۱,۴۲۰,۰۰۰ ریال"""

    res = await process_incoming_sms(
        session=async_session,
        bot=None,
        settings=None,
        store=store,
        sender="Melli",
        raw_message=sms_other_card,
    )

    assert res["ok"] is True
    assert res["action"] == "card_mismatch"


@pytest.mark.anyio
async def test_topic_sms_logs_notifications(async_session: AsyncSession):
    """Verify topic_sms_logs receives notifications with bot decisions for all SMS actions."""
    store = StoreSettings(
        card_number="6037991234567890",
        card_holder="مدیریت",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=101,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        topic_sms_logs=999,
        support_contact="",
        card_auto_enabled=True,
    )

    mock_bot = AsyncMock()
    mock_settings = MagicMock(ADMIN_CHAT_ID=-100123456789)

    # 1. Ignored non-deposit SMS
    sms_non_deposit = "برداشت از کارت ۶۰۳۷... مبلغ ۵۰,۰۰۰ ریال"
    res1 = await process_incoming_sms(
        session=async_session,
        bot=mock_bot,
        settings=mock_settings,
        store=store,
        sender="BankMelli",
        raw_message=sms_non_deposit,
    )
    assert res1["action"] == "ignored_non_deposit"
    assert "Not recognized" not in res1["reason"]
    assert mock_bot.send_message.called
    call_args1 = mock_bot.send_message.call_args
    assert call_args1.kwargs.get("message_thread_id") == 999
    msg_text1 = call_args1.kwargs.get("text", "")
    assert "پیامک غیرواریزی" in msg_text1
    assert "Not recognized as deposit" not in msg_text1
    assert "تراکنش برداشت، خرید یا انتقال خروجی از حساب است" in msg_text1

    # 2. Card mismatch SMS
    mock_bot.reset_mock()
    sms_mismatch = "بانک مسکن واریز: ۵۰,۰۰۰ ریال به کارت ۶۲۸۰...۱۱۱۱"
    res2 = await process_incoming_sms(
        session=async_session,
        bot=mock_bot,
        settings=mock_settings,
        store=store,
        sender="Masken",
        raw_message=sms_mismatch,
    )
    assert res2["action"] == "card_mismatch"
    assert mock_bot.send_message.called
    call_args2 = mock_bot.send_message.call_args
    assert call_args2.kwargs.get("message_thread_id") == 999
    assert "عدم تطابق شماره کارت مقصد" in call_args2.kwargs.get("text", "")


@pytest.mark.anyio
async def test_card_auto_messages_history_and_duplicate_guards(async_session: AsyncSession):
    """Verify user/admin card-auto message polish, wallet transaction history inclusion, and topup_info duplicate guards."""
    import json
    from types import SimpleNamespace

    from bot.db.models import CryptoInvoice
    from bot.web.user_profile import _fetch_transaction_history
    from bot.web.user_topup import get_user_topup_info

    tg_id = 991122
    user_repo = UserRepository(async_session)
    await user_repo.get_or_create(tg_id, username="ali_dev", full_name="Ali Dev")
    wallet_repo = WalletRepository(async_session)
    await wallet_repo.get_wallet(tg_id)

    repo = CardAutoRepository(async_session)
    inv = await repo.create_invoice(
        telegram_id=tg_id,
        base_amount=300000,
        exact_amount=300710,
        card_number="6219861012345678",
        card_holder="مدیر سیستم",
    )
    await async_session.commit()

    store = StoreSettings(
        card_number="6219861012345678",
        card_holder="مدیر سیستم",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        topic_sms_logs=888,
        support_contact="",
        card_auto_enabled=True,
    )
    mock_bot = AsyncMock()
    mock_settings = MagicMock(ADMIN_CHAT_ID=-100123456789)

    # 1. Unmatched SMS alert has no italic tags
    await process_incoming_sms(
        session=async_session,
        bot=mock_bot,
        settings=mock_settings,
        store=store,
        sender="SMS_Forwarder",
        raw_message="بلو\nواریز پول\nمحمدجواد عزیز، 9,111,000 ریال به حساب شما نشست.",
    )
    for call in mock_bot.send_message.call_args_list:
        assert "<i>" not in call.kwargs.get("text", "")

    mock_bot.reset_mock()

    # 2. Matched SMS credits wallet and formats user & admin messages accurately
    res = await process_incoming_sms(
        session=async_session,
        bot=mock_bot,
        settings=mock_settings,
        store=store,
        sender="SMS_Forwarder",
        raw_message="بلو\nواریز پول\nمحمدجواد عزیز،3,007,100 ریال به حساب شما نشست.\nموجودی: 818,342,497 ریال",
    )
    await async_session.commit()
    assert res["ok"] is True
    assert res["action"] == "credited"
    assert res["telegram_id"] == tg_id

    sent_texts = [call.kwargs.get("text", "") for call in mock_bot.send_message.call_args_list]
    user_msgs = [t for t in sent_texts if "شارژ خودکار کارت‌به‌کارت با موفقیت تأیید شد" in t]
    admin_logs = [t for t in sent_texts if "تأیید و شارژ خودکار کیف پول" in t]
    assert len(user_msgs) == 1
    assert "🏦 بانک:" not in user_msgs[0]
    assert len(admin_logs) == 1
    assert "@ali_dev" in admin_logs[0]
    assert f"\u2066<code>#{inv.invoice_uuid}</code>\u2069" in admin_logs[0]
    assert "<i>" not in admin_logs[0]

    # 3. Also add a paid CryptoInvoice and verify both appear in transaction history
    async_session.add(CryptoInvoice(
        telegram_id=tg_id,
        amount_toman=250000,
        amount_ton="1.5",
        nanotons=1500000000,
        currency="TON",
        comment=f"c_{tg_id}",
        pay_address="UQTest",
        status="paid",
        expires_at=datetime.now(timezone.utc),
        paid_at=datetime.now(timezone.utc),
    ))
    await async_session.commit()

    txs = await _fetch_transaction_history(async_session, tg_id, "Asia/Tehran")
    tx_types = {item["type"]: item for item in txs}
    assert "card_auto" in tx_types
    assert tx_types["card_auto"]["amount"] == 300710
    assert tx_types["card_auto"]["status"] == "تایید خودکار"
    assert "crypto" in tx_types
    assert tx_types["crypto"]["amount"] == 250000

    # 4. get_user_topup_info includes recent_paid_auto_amounts and recent_receipt_hashes
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _fake_db_session(_req):
        yield async_session

    fake_req = SimpleNamespace(app={"cache": None}, query={}, headers={})
    with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False}, None)), \
         patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
         patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
         patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
        resp = await get_user_topup_info(fake_req)
        payload = json.loads(resp.text)
        assert payload["ok"] is True
        assert 300710 in payload["recent_paid_auto_amounts"]
        assert isinstance(payload["recent_receipt_hashes"], list)


@pytest.mark.anyio
async def test_manual_receipt_placeholder_and_rejected_reupload(async_session: AsyncSession, tmp_path, monkeypatch):
    """Ensure placeholder receipt_text does not poison duplicate checks and rejected receipts release their hash."""
    import base64
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from aiohttp.test_utils import make_mocked_request

    from bot.db.repositories.wallet_repo import WalletRepository
    from bot.web.user_topup import _collect_user_topup_guards, post_user_topup_card

    monkeypatch.chdir(tmp_path)
    tg_id = 987654321
    store = SimpleNamespace(
        card_require_phone_verification=False,
        card_number="6219861912345678",
        card_enabled=True,
        topup_min_amount=10000,
        topup_max_amount=50000000,
    )

    @asynccontextmanager
    async def _fake_db_session(_req):
        yield async_session

    def _make_req(img_payload: bytes, text_val: str = ""):
        b64 = "data:image/jpeg;base64," + base64.b64encode(img_payload).decode()
        body = {"amount": 50000, "receipt_text": text_val, "receipt_image": b64}
        req = make_mocked_request("POST", "/api/user/topup/card")
        fake_app = {
            "cache": None,
            "bot": None,
            "settings": SimpleNamespace(ADMIN_CHAT_ID=0),
        }
        return SimpleNamespace(app=fake_app, headers=req.headers, query={}, json=AsyncMock(return_value=body))

    with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False, "first_name": "T"}, None)), \
         patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
         patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
        # First receipt submitted with legacy fallback string 'تصویر فیش پیوست شد'
        r1 = await post_user_topup_card(_make_req(b"\xff\xd8\xff\xe0" + b"receipt-bytes-1" * 10, "تصویر فیش پیوست شد"))
        assert r1.status == 200
        # Second distinct receipt with empty tracking code MUST NOT collide on placeholder text_hash
        r2 = await post_user_topup_card(_make_req(b"\xff\xd8\xff\xe0" + b"receipt-bytes-2" * 10, ""))
        assert r2.status == 200

    # Rejecting the first top-up releases its image hash so it can be re-submitted cleanly
    repo = WalletRepository(async_session)
    from sqlalchemy import select

    from bot.db.models import Topup
    first_tp = (await async_session.execute(select(Topup).order_by(Topup.id.asc()).limit(1))).scalar_one()
    raw_img_hash = first_tp.receipt_hash
    assert await repo.receipt_exists(raw_img_hash) is True
    await repo.claim_topup(first_tp.id, approved=False)
    await async_session.commit()
    assert await repo.receipt_exists(raw_img_hash) is False

    _, guard_hashes = await _collect_user_topup_guards(async_session, tg_id)
    assert raw_img_hash not in guard_hashes


@pytest.mark.anyio
async def test_card_auto_admin_topic_tracker_cancel_manual_approve_and_late_sms(async_session: AsyncSession):
    """Verify Topups topic creation card, delete on cancel, manual approval of expired invoice, and 6h late-SMS recovery."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from bot.db.models import CardAutoInvoice, User
    from bot.db.repositories.wallet_repo import WalletRepository
    from bot.services.payment.card_auto_service import (
        admin_decide_card_auto_invoice,
        delete_admin_card_auto_message,
        notify_admin_card_auto_created,
        process_incoming_sms,
    )

    store = StoreSettings(
        card_auto_enabled=True,
        card_number="6219861912345678",
        card_holder="Test Admin",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=77,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
    )
    settings = SimpleNamespace(ADMIN_CHAT_ID=-100123456, TIMEZONE="Asia/Tehran")
    bot = AsyncMock()
    bot.send_message = AsyncMock(side_effect=[SimpleNamespace(message_id=501), SimpleNamespace(message_id=502), SimpleNamespace(message_id=503), SimpleNamespace(message_id=504), SimpleNamespace(message_id=505)])
    bot.delete_message = AsyncMock(return_value=True)

    # 1. Creation tracker is idempotent and deletes cleanly on cancel
    async_session.add(User(telegram_id=70101, username="user_one"))
    inv1 = await generate_card_auto_invoice(async_session, 70101, 100000, store)
    msg_id1 = await notify_admin_card_auto_created(async_session, bot, settings, store, inv1, user_name="Ali", username="user_one")
    msg_id1_dup = await notify_admin_card_auto_created(async_session, bot, settings, store, inv1, user_name="Ali", username="user_one")
    assert msg_id1 == 501 and msg_id1_dup == 501
    assert bot.send_message.await_count == 1
    assert await delete_admin_card_auto_message(async_session, bot, inv1.invoice_uuid) is True
    bot.delete_message.assert_awaited_once_with(chat_id=-100123456, message_id=501)

    # 2. Expired invoice can be manually approved once by admin (double-approve rejected)
    now = datetime.now(timezone.utc)
    async_session.add(User(telegram_id=70102, username="user_two"))
    inv2 = CardAutoInvoice(
        invoice_uuid="c2c_expired_manual",
        telegram_id=70102,
        base_amount=200000,
        exact_amount=200430,
        exact_rial=2004300,
        card_number="6219861912345678",
        card_holder="Test Admin",
        status="expired",
        expires_at=now - timedelta(hours=2),
    )
    async_session.add(inv2)
    await async_session.flush()

    ok, _note, meta = await admin_decide_card_auto_invoice(
        async_session, bot, settings, store, "c2c_expired_manual", approve=True, admin_id=999
    )
    assert ok is True and meta["amount_toman"] == 200430
    assert await WalletRepository(async_session).get_balance(70102) == 200430

    ok_again, _, _ = await admin_decide_card_auto_invoice(
        async_session, bot, settings, store, "c2c_expired_manual", approve=True, admin_id=999
    )
    assert ok_again is False
    assert await WalletRepository(async_session).get_balance(70102) == 200430

    # 3. Late bank SMS arriving 3 hours after expiry still auto-matches within 6h grace window
    async_session.add(User(telegram_id=70103, username="user_three"))
    inv3 = CardAutoInvoice(
        invoice_uuid="c2c_late_sms_3h",
        telegram_id=70103,
        base_amount=150000,
        exact_amount=150670,
        exact_rial=1506700,
        card_number="6219861912345678",
        card_holder="Test Admin",
        status="expired",
        expires_at=now - timedelta(hours=3),
    )
    async_session.add(inv3)
    await async_session.flush()

    sms_res = await process_incoming_sms(
        session=async_session,
        bot=bot,
        settings=settings,
        store=store,
        sender="BluBank",
        raw_message="واریز به حساب 1,506,700 ریال کارت 5678 مانده 5,000,000 ریال",
    )
    assert sms_res["ok"] is True and sms_res["action"] == "credited"
    assert sms_res["invoice_uuid"] == "c2c_late_sms_3h"
    assert await WalletRepository(async_session).get_balance(70103) == 150670


@pytest.mark.anyio
async def test_expiry_lifecycle_does_not_send_duplicate_pre_expiry_reminder(async_session: AsyncSession):
    """Pre-expiry reminders are owned solely by alerts.py; expiry.py only handles post-expiry grace & disable."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from bot.db.models import User
    from bot.services.expiry import process_panel_account_expiry

    bot = AsyncMock()
    remnawave = AsyncMock()
    user = User(telegram_id=88101, language="fa")
    store = SimpleNamespace(loyalty_enabled=False)
    now = datetime.now(timezone.utc)
    acc = {
        "id": 9001,
        "username": "Outbound",
        "status": "ACTIVE",
        "expireAt": (now + timedelta(days=3, hours=2)).isoformat(),
    }
    sent = await process_panel_account_expiry(
        bot=bot,
        session=async_session,
        remnawave=remnawave,
        user=user,
        account=acc,
        store=store,
        grace=3,
        remind_days={3, 1, 0},
        now=now,
        snapshot_started_at=now,
        tz="Asia/Tehran",
    )
    assert sent is False
    bot.send_message.assert_not_awaited()


@pytest.mark.anyio
async def test_node_monitor_recovery_summary_and_24h_auto_prune(async_session: AsyncSession):
    """Verify node recovery merges outage time + downtime duration and auto-prunes after 24h."""
    import json
    from datetime import datetime, timezone
    from unittest.mock import AsyncMock

    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.node_monitor import (
        _NODE_HEALTH_ALERTS_KEY,
        _format_downtime_duration,
        _format_node_recovered_msg,
        _prune_expired_recovered_alerts,
    )

    assert _format_downtime_duration(420) == "7 دقیقه"
    assert _format_downtime_duration(4500) == "1 ساعت و 15 دقیقه"
    summary = _format_node_recovered_msg(
        "🇮🇷", "Iran", "ir2.cloudvibe.ir", "1405/09/23 - 20:22",
        offline_since="1405/09/23 - 20:15", downtime_str="7 دقیقه",
    )
    assert "زمان قطعی" in summary and "زمان بازیابی" in summary and "مدت قطعی" in summary

    now_ts = int(datetime.now(timezone.utc).timestamp())
    await AppSettingRepository(async_session).set(
        _NODE_HEALTH_ALERTS_KEY,
        json.dumps({
            "node_old": {"chat_id": -1001, "message_id": 77, "delete_after": now_ts - 60},
            "node_fresh": {"chat_id": -1001, "message_id": 88, "delete_after": now_ts + 3600},
        }),
    )
    await async_session.commit()

    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def _sf():
        yield async_session

    bot = AsyncMock()
    bot.delete_message = AsyncMock(return_value=True)
    deleted = await _prune_expired_recovered_alerts(bot, session_factory=_sf)
    assert deleted == 1
    bot.delete_message.assert_awaited_once_with(chat_id=-1001, message_id=77)
    remaining = json.loads(await AppSettingRepository(async_session).get(_NODE_HEALTH_ALERTS_KEY))
    assert "node_old" not in remaining and "node_fresh" in remaining


@pytest.mark.anyio
async def test_admin_user_wallet_history_endpoint(async_session: AsyncSession):
    """Admin User Profile wallet-history returns card-auto invoices, topups, and non-duplicate ledger entries."""
    import json
    from contextlib import asynccontextmanager
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from unittest.mock import patch

    from bot.db.models import CardAutoInvoice, User, Wallet, WalletLedger
    from bot.web.admin_users_detail import get_admin_user_wallet_history

    tid = 772201
    async_session.add(User(telegram_id=tid, username="adm_hist_u"))
    async_session.add(Wallet(telegram_id=tid, balance=50000))
    async_session.add(
        CardAutoInvoice(
            invoice_uuid="c2c_hist_1",
            telegram_id=tid,
            base_amount=100000,
            exact_amount=100340,
            exact_rial=1003400,
            card_number="6219",
            card_holder="Test",
            status="paid",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
            paid_at=datetime.now(timezone.utc),
        )
    )
    async_session.add(
        WalletLedger(
            telegram_id=tid,
            amount=100340,
            balance_after=100340,
            reason="topup_card_auto",
            reference="card_auto:1",
        )
    )
    async_session.add(
        WalletLedger(
            telegram_id=tid,
            amount=-50340,
            balance_after=50000,
            reason="purchase",
            note="خرید اشتراک Bronze",
            reference="order:1",
        )
    )
    await async_session.commit()

    @asynccontextmanager
    async def _fake_db(_req):
        yield async_session

    req = SimpleNamespace(query={"telegram_id": str(tid)}, app={})
    with patch("bot.web.admin_users_detail._check_admin", return_value={"id": 1}), \
         patch("bot.web.admin_users_detail.db_session", side_effect=_fake_db):
        resp = await get_admin_user_wallet_history(req)
        data = json.loads(resp.text)
        assert data["ok"] is True
        assert data["balance"] == 50000
        kinds = [it["kind"] for it in data["items"]]
        assert "card_auto" in kinds and "ledger" in kinds
        # Duplicate topup_card_auto ledger row must be filtered out
        assert len(data["items"]) == 2


@pytest.mark.anyio
async def test_web_card_auto_create_and_cancel_posts_and_deletes_topups_topic_msg(async_session: AsyncSession):
    """End-to-end web handler test: creating card-auto invoice posts to Topups topic and cancelling deletes it."""
    import json
    from contextlib import asynccontextmanager
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from bot.db.models import User
    from bot.web.user_topup_card import (
        post_user_topup_card_auto_cancel,
        post_user_topup_card_auto_create,
    )

    tid = 882244
    async_session.add(User(telegram_id=tid, username="e2e_c2c", phone_number="09123456789"))
    await async_session.commit()

    store = StoreSettings(
        card_auto_enabled=True,
        card_number="6219861912345678",
        card_holder="Test Admin",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=91,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
    )
    bot = AsyncMock()
    bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=901))
    bot.delete_message = AsyncMock(return_value=True)
    cfg = SimpleNamespace(ADMIN_CHAT_ID=-100555, TIMEZONE="Asia/Tehran")

    @asynccontextmanager
    async def _fake_db(_req):
        yield async_session

    app_dict = {"bot": bot, "settings": cfg, "cache": None, "remnawave": None}
    req_create = SimpleNamespace(
        app=app_dict,
        json=AsyncMock(return_value={"amount": 100000}),
    )
    user_auth = {"id": tid, "first_name": "Mohammad", "username": "e2e_c2c"}

    with patch("bot.web.user_topup.require_user", return_value=(user_auth, None)), \
         patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
         patch("bot.web.user_topup.db_session", side_effect=_fake_db), \
         patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
        resp_c = await post_user_topup_card_auto_create(req_create)
        assert resp_c.status == 200
        created = json.loads(resp_c.text)
        assert created["ok"] is True
        inv_uuid = created["invoice_uuid"]
        bot.send_message.assert_awaited_once()
        send_kwargs = bot.send_message.await_args.kwargs
        assert send_kwargs["chat_id"] == -100555
        assert send_kwargs.get("message_thread_id") == 91
        assert inv_uuid in send_kwargs["text"]

        req_cancel = SimpleNamespace(
            app=app_dict,
            json=AsyncMock(return_value={"uuid": inv_uuid}),
        )
        resp_x = await post_user_topup_card_auto_cancel(req_cancel)
        assert resp_x.status == 200
        bot.delete_message.assert_awaited_once_with(chat_id=-100555, message_id=901)


@pytest.mark.anyio
async def test_sync_expired_admin_card_auto_messages_edits_once_and_cleans_paid(async_session: AsyncSession):
    """Expired card-auto Topups topic cards edit once with manual-approve buttons; already-paid keys clean up."""
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from bot.db.models import CardAutoInvoice, User
    from bot.services.payment.card_auto_service import (
        notify_admin_card_auto_created,
        sync_expired_admin_card_auto_messages,
    )

    store = StoreSettings(
        card_auto_enabled=True,
        card_number="6219861912345678",
        card_holder="Test Admin",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        topic_topups=95,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
    )
    settings = SimpleNamespace(ADMIN_CHAT_ID=-100777, TIMEZONE="Asia/Tehran")
    bot = AsyncMock()
    bot.send_message = AsyncMock(side_effect=[SimpleNamespace(message_id=701), SimpleNamespace(message_id=702)])
    bot.edit_message_text = AsyncMock(return_value=True)

    now = datetime.now(timezone.utc)
    async_session.add(User(telegram_id=90101, username="exp_user"))
    inv_exp = CardAutoInvoice(
        invoice_uuid="c2c_sync_exp_1",
        telegram_id=90101,
        base_amount=120000,
        exact_amount=120310,
        exact_rial=1203100,
        card_number="6219861912345678",
        card_holder="Test Admin",
        status="pending",
        expires_at=now - timedelta(minutes=10),
    )
    inv_paid = CardAutoInvoice(
        invoice_uuid="c2c_sync_paid_2",
        telegram_id=90101,
        base_amount=80000,
        exact_amount=80420,
        exact_rial=804200,
        card_number="6219861912345678",
        card_holder="Test Admin",
        status="paid",
        expires_at=now - timedelta(minutes=20),
    )
    async_session.add_all([inv_exp, inv_paid])
    await async_session.flush()

    await notify_admin_card_auto_created(async_session, bot, settings, store, inv_exp, user_name="Sara", username="exp_user")
    await notify_admin_card_auto_created(async_session, bot, settings, store, inv_paid, user_name="Sara", username="exp_user")

    updated1 = await sync_expired_admin_card_auto_messages(async_session, bot)
    assert updated1 == 1
    assert bot.edit_message_text.await_count == 1
    edit_kwargs = bot.edit_message_text.await_args.kwargs
    assert edit_kwargs["chat_id"] == -100777
    assert edit_kwargs["message_id"] == 701
    assert "c2c_sync_exp_1" in edit_kwargs["text"]
    assert "مهلت" in edit_kwargs["text"]
    assert edit_kwargs["reply_markup"] is not None

    # Second run is a no-op (does not spam Telegram edit API)
    updated2 = await sync_expired_admin_card_auto_messages(async_session, bot)
    assert updated2 == 0
    assert bot.edit_message_text.await_count == 1





