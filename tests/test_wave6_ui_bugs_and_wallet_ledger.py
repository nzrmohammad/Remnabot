"""Regression tests for Wave 6 UI updates, P1/P2/P3 fixes, CheckConstraints, and unified wallet_ledger."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp.test_utils import make_mocked_request
from sqlalchemy.exc import IntegrityError

from bot.db.models import (
    CryptoInvoice,
    Order,
    OrderStatus,
    ScheduledGiveaway,
    ScheduledGiveawayEntry,
    Service,
    Topup,
    TopupStatus,
    User,
    Wallet,
    WalletLedger,
)
from bot.db.repositories.coupon_repo import CouponRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.web.cache import FastCache

_ROOT = Path(__file__).resolve().parents[1]


def test_part_a_ui_nimb_proxy_relocation_csv_and_giveaway_modals():
    # 1. Nimb iOS app & downloaded icons exist everywhere
    assert (_ROOT / "bot/web/static/img/apps/nimb.png").exists()
    assert (_ROOT / "bot/web/static/img/apps/nimb.webp").exists()
    assert "6835415042" in (_ROOT / "bot/web/static/js/app.js").read_text(encoding="utf-8")
    assert "'nimb'" in (_ROOT / "bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    assert "nimb:" in (_ROOT / "bot/web/static/js/admin_github_sync.js").read_text(encoding="utf-8")
    assert '"nimb": "6835415042"' in (_ROOT / "bot/web/admin_infra_ssl_releases.py").read_text(encoding="utf-8")
    assert '"nimb": "Nimb"' in (_ROOT / "bot/handlers/guide.py").read_text(encoding="utf-8")

    # 2. Admin UI: pending topups above CSV strip, custom modals instead of selects, clean giveaway copy
    admin_html = (_ROOT / "bot/web/templates/admin.html").read_text(encoding="utf-8")
    pos_pending = admin_html.index('id="adminPendingTopupsList"')
    pos_csv = admin_html.index('id="adminExportCsvBtn"')
    assert pos_pending < pos_csv
    assert '<select id="adminCsvExportKind"' not in admin_html
    assert '<select id="adminCsvExportDays"' not in admin_html
    assert "adminActions.openCsvKindModal" in admin_html
    assert "adminActions.openCsvDaysModal" in admin_html
    assert "(Giveaway Drop)" not in admin_html
    assert "عضویت یک‌کلیک" not in admin_html

    pf_modals = (_ROOT / "bot/web/templates/partials/admin/plans_finance_modals.html").read_text(encoding="utf-8")
    assert '<select id="gwModalPrizeType"' not in pf_modals
    assert 'id="giveawayPrizeTypeModal"' in pf_modals
    assert 'id="adminCsvKindModal"' in pf_modals
    assert 'id="adminCsvDaysModal"' in pf_modals

    # 3. Telegram Proxies moved out of Dashboard -> into Connection Guide modal
    app_html = (_ROOT / "bot/web/templates/app.html").read_text(encoding="utf-8")
    assert 'id="userTelegramProxiesCard"' not in app_html
    acc_modals = (_ROOT / "bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    assert 'id="tutorialProxiesTabBtn"' in acc_modals
    assert 'id="tutorialProxiesQuickBanner"' not in acc_modals


@pytest.mark.anyio
async def test_squad_maintenance_bot_alert_and_giveaway_winner_usernames(session_factory):
    from bot.services.giveaway_service import draw_giveaway_winners
    from bot.services.promotions import notify_squad_maintenance_to_users

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=88001, username="alice_gw", full_name="آلیس کریمی", language="fa"),
            User(telegram_id=88002, username="bob_user", full_name="بابک رضایی", language="en"),
            User(telegram_id=88003, username="banned_u", is_banned=True, language="fa"),
            Wallet(telegram_id=88001, balance=0),
            Wallet(telegram_id=88002, balance=0),
        ])
        await session.commit()

        gw = ScheduledGiveaway(
            code="GWTEST1",
            title="قرعه‌کشی تست",
            prize_type="wallet_credit",
            prize_value=25_000,
            max_winners=1,
            entries_count=1,
            status="active",
            ends_at=datetime.now(timezone.utc) + timedelta(hours=1),
        )
        session.add(gw)
        await session.flush()
        session.add(ScheduledGiveawayEntry(giveaway_id=gw.id, telegram_id=88001, display_name="آلیس"))
        await session.commit()

        bot_mock = AsyncMock()
        bot_mock.send_message = AsyncMock()
        with patch("bot.services.admin_notifier.send_admin_topic_notification", AsyncMock()) as m_adm:
            res = await draw_giveaway_winners(session, gw.id, force=True, bot=bot_mock)

        assert res["ok"] is True
        winners = res["winners"]
        assert len(winners) == 1
        assert winners[0]["telegram_id"] == 88001
        assert winners[0]["username"] == "alice_gw"
        assert winners[0]["name"] == "آلیس کریمی"
        m_adm.assert_awaited_once()
        adm_txt = m_adm.call_args.args[1]
        assert "@alice_gw" in adm_txt
        assert "88001" in adm_txt

        # Verify ledger & balance updated atomically
        w_repo = WalletRepository(session)
        assert await w_repo.get_balance(88001) == 25_000
        recon = await w_repo.reconcile_user_wallet(88001)
        assert recon == {"wallet_balance": 25_000, "ledger_sum": 25_000, "delta": 0}

    # Squad maintenance targeted notification
    bot_sm = AsyncMock()
    bot_sm.send_message = AsyncMock()
    remna_sm = AsyncMock()
    remna_sm.get_internal_squads = AsyncMock(return_value=[{"uuid": "sq-de", "name": "Germany"}])
    remna_sm.get_all_panel_users = AsyncMock(return_value=[
        {"telegramId": 88001, "status": "ACTIVE", "activeInternalSquads": [{"uuid": "sq-de"}]},
        {"telegramId": 88002, "status": "ACTIVE", "activeInternalSquads": [{"uuid": "sq-tr"}]},
        {"telegramId": 88003, "status": "ACTIVE", "activeInternalSquads": [{"uuid": "sq-de"}]},
    ])
    sm_stats = await notify_squad_maintenance_to_users(
        bot_sm,
        session_factory,
        {"enabled": True, "squad_uuids": ["sq-de"], "message": "Germany server maintenance"},
        remnawave=remna_sm,
    )
    assert sm_stats["sent"] == 1
    assert bot_sm.send_message.await_args.args[0] == 88001
    assert "Germany" in bot_sm.send_message.await_args.args[1]


@pytest.mark.anyio
async def test_p1_and_p2_bug_fixes(session_factory):
    from bot.handlers.admin_orders_detail import _revert_panel_subscription, order_view_or_refund
    from bot.handlers.shop_purchase_views import finalize_purchase
    from bot.services.promotions import credit_topup_with_happy_hour
    from bot.web.admin_settings_api import post_admin_settings
    from bot.web.admin_users_actions import post_admin_user_wallet

    # P1 #1: _revert_panel_subscription raises on panel outage or missing account
    rem_none = AsyncMock()
    rem_none.get_users_by_telegram_id = AsyncMock(return_value=None)
    with pytest.raises(RuntimeError, match="panel_unavailable"):
        await _revert_panel_subscription(rem_none, SimpleNamespace(telegram_id=1, panel_user_id=2))

    rem_empty = AsyncMock()
    rem_empty.get_users_by_telegram_id = AsyncMock(return_value=[])
    with pytest.raises(RuntimeError, match="panel_account_missing"):
        await _revert_panel_subscription(rem_empty, SimpleNamespace(telegram_id=1, panel_user_id=2))

    # P1 #2: DB commit failure during refund triggers compensating restore on Remnawave
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=88101, username="p1_u", language="fa"),
            Wallet(telegram_id=88101, balance=0),
        ])
        svc = Service(name="Test Plan", price=50_000, duration_days=30, traffic_gb=20)
        session.add(svc)
        await session.flush()
        ord_row = Order(
            telegram_id=88101,
            service_id=svc.id,
            service_name="Test Plan",
            amount=50_000,
            duration_days=30,
            traffic_gb=20,
            panel_user_id=9001,
            status=OrderStatus.PAID.value,
        )
        session.add(ord_row)
        await session.commit()
        await session.refresh(ord_row)

        orig_exp = (datetime.now(timezone.utc) + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
        rem_comp = AsyncMock()
        rem_comp.get_users_by_telegram_id = AsyncMock(return_value=[
            {"id": 9001, "trafficLimitBytes": 40 * (1024**3), "expireAt": orig_exp, "status": "ACTIVE"}
        ])
        rem_comp.update_user_subscription = AsyncMock(return_value={"id": 9001})

        call_ref = AsyncMock()
        call_ref.from_user = SimpleNamespace(id=1, username="adm")
        call_ref.data = f"adm:ord:refyes:{ord_row.id}:all:0"
        call_ref.answer = AsyncMock()

        with (
            patch("bot.handlers.admin_orders_detail._is_admin", return_value=True),
            patch.object(WalletRepository, "add_balance_atomic", AsyncMock(side_effect=RuntimeError("db_boom"))),
        ):
            await order_view_or_refund(
                call_ref, MagicMock(), UserRepository(session), session, AsyncMock(), remnawave=rem_comp
            )
        # First call reverted; second call compensated back to original limits
        assert rem_comp.update_user_subscription.await_count == 2
        restore_call = rem_comp.update_user_subscription.await_args_list[1]
        assert restore_call.args[1] == orig_exp
        assert restore_call.args[2] == 40 * (1024**3)

        # P2 #3: Overdraft rejected atomically without clamping
        w_repo = WalletRepository(session)
        await w_repo.add_balance_atomic(88101, 20_000)
        await session.commit()
        with pytest.raises(ValueError):
            await w_repo.adjust_balance_atomic(88101, -50_000)

    req_od = make_mocked_request("POST", "/api/admin/users/wallet", app={"session_factory": session_factory, "cache": FastCache(None)})
    req_od.json = AsyncMock(return_value={"telegram_id": 88101, "amount": -50_000, "reason": "test"})
    with patch("bot.web.admin_users_actions._check_admin", return_value={"id": 1}):
        resp_od = await post_admin_user_wallet(req_od)
    assert resp_od.status == 400

    # P2 #4: Post-commit failure in finalize_purchase still renders success UI
    async with session_factory() as session:
        u_res = await UserRepository(session).get_by_telegram_id(88101)
        svc_res = SimpleNamespace(id=1, name="P2 Plan", price=30_000)
        res_ok = SimpleNamespace(kind="success", order_id=1)
        with (
            patch("bot.handlers.shop_purchase_views._maybe_reward_referrer", AsyncMock(side_effect=RuntimeError("ref_err"))),
            patch("bot.handlers.shop_purchase_views._notify_admin", AsyncMock(side_effect=RuntimeError("notif_err"))),
            patch("bot.handlers.shop_purchase_views._render_purchase_result", AsyncMock()) as m_render,
        ):
            await finalize_purchase(
                MagicMock(), session, AsyncMock(), u_res, UserRepository(session), svc_res, res_ok, AsyncMock()
            )
        m_render.assert_awaited_once()

    # P2 #5: Invalid numeric bounds / min > max rejected with HTTP 400
    req_bad_cfg = make_mocked_request("POST", "/api/admin/settings", app={"session_factory": session_factory, "cache": FastCache(None)})
    req_bad_cfg.json = AsyncMock(return_value={"topup_min_amount": 500_000, "topup_max_amount": 100_000})
    with patch("bot.web.admin_settings_api._check_admin", return_value={"id": 1}):
        resp_bad = await post_admin_settings(req_bad_cfg)
    assert resp_bad.status == 400

    # P2 #6: Happy Hour bonus records separate ledger entry
    future_end = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
    hh_cfg = SimpleNamespace(wallet_bonus_enabled=True, wallet_bonus_percent=20, wallet_bonus_min_amount=10_000, wallet_bonus_ends_at=future_end)
    async with session_factory() as session:
        await credit_topup_with_happy_hour(
            session,
            WalletRepository(session),
            88101,
            100_000,
            store_settings=hh_cfg,
            reason="topup_card",
            reference="topup:999",
        )
        await session.commit()
        rows = (
            await session.execute(WalletLedger.__table__.select().where(WalletLedger.telegram_id == 88101))
        ).all()
        reasons = {r.reason for r in rows}
        assert "happy_hour_bonus" in reasons
        assert (await WalletRepository(session).reconcile_user_wallet(88101))["delta"] == 0


@pytest.mark.anyio
async def test_p3_fixes_and_unified_wallet_ledger(session_factory):
    from bot.services.accounting_export import build_accounting_csv
    from bot.services.gift_service import claim_gift, create_gift
    from bot.services.wallet_history import fetch_user_transactions
    from bot.web.admin_topups import post_admin_topup_action
    from bot.web.user_topup_chain import _verify_chain_invoice
    from bot.web.user_topup_crypto import _verify_ton_submission

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=88201, username="p3_sender", language="fa"),
            User(telegram_id=88202, username="p3_receiver", language="fa"),
            Wallet(telegram_id=88201, balance=200_000),
            Wallet(telegram_id=88202, balance=0),
        ])
        await session.commit()

        # P3 #9: Direct self-gift blocked before balance deduction
        self_gift = await create_gift(
            session,
            sender_telegram_id=88201,
            sender_name="Sender",
            gift_type="BALANCE",
            amount=50_000,
            delivery_type="DIRECT",
            receiver_target="@p3_sender",
        )
        assert self_gift["ok"] is False
        assert await WalletRepository(session).get_balance(88201) == 200_000

        # Valid gift send + claim updates wallet_ledger and shows in user history
        ok_gift = await create_gift(
            session,
            sender_telegram_id=88201,
            sender_name="Sender",
            gift_type="BALANCE",
            amount=50_000,
            delivery_type="DIRECT",
            receiver_target="88202",
        )
        assert ok_gift["ok"] is True
        claim_res = await claim_gift(
            session,
            code=ok_gift["code"],
            claimer_telegram_id=88202,
            claimer_username="p3_receiver",
        )
        assert claim_res["ok"] is True
        assert await WalletRepository(session).get_balance(88202) == 50_000

        # Voucher redeem records voucher_redeem in ledger and surfaces in history
        c_repo = CouponRepository(session)
        await c_repo.create(code="VOUCH20K", discount_percent=0, kind="voucher", discount_amount=20_000, max_uses=5)
        ok_vouch, amt_vouch, _ = await c_repo.redeem_credit_voucher("VOUCH20K", 88202)
        assert ok_vouch is True and amt_vouch == 20_000
        await session.commit()

        hist = await fetch_user_transactions(session, 88202, limit=20)
        hist_types = {h["type"] for h in hist}
        assert {"gift_claim", "voucher_redeem"} <= hist_types

        csv_ledger, cnt_ledger = await build_accounting_csv(session, kind="ledger", days=30)
        assert cnt_ledger >= 3
        assert "WLG-" in csv_ledger.decode("utf-8-sig")

        # P3 #14 CheckConstraint rejects negative wallet balance
        with pytest.raises(IntegrityError):
            session.add(Wallet(telegram_id=88299, balance=-1))
            await session.flush()
        await session.rollback()

        # P3 #8: Manual TON verification queries inv.pay_address instead of rotated store wallet
        inv_ton = CryptoInvoice(
            telegram_id=88202,
            amount_toman=50_000,
            amount_ton="1.0",
            nanotons=1_000_000_000,
            currency="TON",
            comment="inv8",
            pay_address="UQ_ORIGINAL_INVOICE_ADDR",
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
        inv_chain = CryptoInvoice(
            telegram_id=88202,
            amount_toman=50_000,
            amount_ton="5.0",
            nanotons=5_000_000,
            currency="TRX",
            comment="inv11",
            pay_address="T_TRX_ADDR",
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=20),
        )
        session.add_all([inv_ton, inv_chain])
        await session.commit()
        await session.refresh(inv_ton)
        await session.refresh(inv_chain)

    req_ton = make_mocked_request("POST", "/api/user/topup/crypto/check", app={"session_factory": session_factory, "cache": FastCache(None)})
    req_ton["user"] = {"id": 88202}
    req_ton.json = AsyncMock(return_value={"invoice_id": inv_ton.id})
    with (
        patch("bot.web.user_topup_crypto.fetch_ton_transactions", AsyncMock(return_value=[])) as m_fetch_ton,
        patch("bot.web.user_topup_crypto._topup") as m_tp_fn,
    ):
        m_tp = m_tp_fn.return_value
        m_tp.db_session = lambda req: session_factory()
        m_tp.require_user = lambda req: (req["user"], None)
        m_tp.CryptoRepository = __import__("bot.db.repositories.crypto_repo", fromlist=["CryptoRepository"]).CryptoRepository
        m_tp.WalletRepository = WalletRepository
        m_tp.resolve_tma_lang = lambda req: "fa"
        m_tp.get_store_settings = AsyncMock(return_value=SimpleNamespace(ton_wallet_address="UQ_NEW_ROTATED_ADDR"))
        await _verify_ton_submission(req_ton, already_paid_key="balance", already_paid_msg=None, success_msg="ok", pending_msg="pend")
    m_fetch_ton.assert_awaited_once_with("UQ_ORIGINAL_INVOICE_ADDR")

    # P3 #11: Already-settled chain verification does NOT re-send payment notifications
    req_trx = make_mocked_request("POST", "/api/user/topup/trx/verify", app={"session_factory": session_factory, "cache": FastCache(None), "bot": AsyncMock()})
    req_trx["user"] = {"id": 88202}
    req_trx.json = AsyncMock(return_value={"invoice_id": inv_chain.id, "tx_hash": "a" * 64})
    notify_spy = AsyncMock()
    verify_already_paid = AsyncMock(return_value=(True, 70_000, "این فاکتور قبلاً پرداخت و تسویه شده است."))
    with patch("bot.web.user_topup_chain._get_chain_handlers", return_value=(None, verify_already_paid, notify_spy)):
        resp_trx = await _verify_chain_invoice(req_trx, "TRX")
    assert resp_trx.status == 200
    notify_spy.assert_not_awaited()

    # P3 #10: wheel_service compensates panel subscription if DB commit fails
    from bot.services.wheel_service import execute_lucky_wheel_spin

    fake_remna_w = AsyncMock()
    fake_remna_w.get_users_by_telegram_id = AsyncMock(return_value=[
        {"id": 9902, "status": "ACTIVE", "expireAt": "2027-01-01T00:00:00Z", "trafficLimitBytes": 10 * (1024**3)}
    ])
    fake_remna_w.update_user_subscription = AsyncMock(return_value={"id": 9902})
    async with session_factory() as w_sess:
        w_sess.commit = AsyncMock(side_effect=RuntimeError("db_commit_fail"))  # type: ignore[method-assign]
        with patch("bot.services.wheel_service.random.choices", return_value=[{"id": "1gb", "name": "1 GB", "type": "traffic", "value": 1}]):
            w_res = await execute_lucky_wheel_spin(w_sess, fake_remna_w, FastCache(None), AsyncMock(), 88202)
    assert w_res["ok"] is False
    assert fake_remna_w.update_user_subscription.await_count == 2
    assert fake_remna_w.update_user_subscription.await_args_list[1].args[2] == 10 * (1024**3)

    # P3 #13: Admin topup notification runs strictly AFTER commit succeeds
    async with session_factory() as session:
        tp_row = Topup(telegram_id=88202, amount=30_000, status=TopupStatus.PENDING.value, admin_message_id=777)
        session.add(tp_row)
        await session.commit()
        await session.refresh(tp_row)

    events: list[str] = []
    bot_tp = AsyncMock()
    bot_tp.edit_message_reply_markup = AsyncMock(side_effect=lambda **kw: events.append("edit_markup"))
    bot_tp.send_message = AsyncMock(side_effect=lambda **kw: events.append("send_msg"))
    req_adm_tp = make_mocked_request(
        "POST",
        "/api/admin/topup/action",
        app={"session_factory": session_factory, "cache": FastCache(None), "bot": bot_tp, "settings": SimpleNamespace(ADMIN_CHAT_ID=-100123)},
    )
    req_adm_tp.json = AsyncMock(return_value={"topup_id": tp_row.id, "approved": False})

    async def _fake_decide(*args, **kwargs):
        sess = kwargs.get("session") or args[0]
        orig_commit = sess.commit
        async def _spy_commit():
            events.append("commit")
            return await orig_commit()
        sess.commit = _spy_commit  # type: ignore[method-assign]
        return True, "ok"

    with (
        patch("bot.web.admin_topups._check_admin", return_value={"id": 1, "first_name": "Adm"}),
        patch("bot.web.admin_topups.decide_topup", side_effect=_fake_decide),
    ):
        resp_adm_tp = await post_admin_topup_action(req_adm_tp)
    assert resp_adm_tp.status == 200
    assert events.index("commit") < events.index("edit_markup")
    assert events.index("commit") < events.index("send_msg")


def test_wave7_ui_fixes_rates_winners_csv_receipts_squad_modal():
    from types import SimpleNamespace

    from bot.services.giveaway_service import format_giveaway_winners_text
    from bot.services.wallet_history import _LEDGER_LABELS
    from bot.web.admin_settings_api import _validate_admin_settings_payload

    # 1. BNB rate 169,200,000 accepted without validation error
    prev = SimpleNamespace(
        topup_min_amount=0,
        topup_max_amount=0,
        custom_plan_min_gb=1,
        custom_plan_max_gb=300,
        custom_plan_min_days=1,
        custom_plan_max_days=180,
    )
    assert _validate_admin_settings_payload({"bnb_rate_toman": 169_200_000}, prev) is None

    # 2. Happy Hour ledger label removes (Happy Hour) & bonus anglicism
    hh_fa, _ = _LEDGER_LABELS["happy_hour_bonus"]
    assert "Happy Hour" not in hh_fa
    assert "بونوس" not in hh_fa

    # 3. Winners text formatting in bot & admin UI (LTR left-aligned)
    txt_no_u = format_giveaway_winners_text(
        [{"name": "Mohammad", "telegram_id": 292997086, "username": ""}],
        lang="fa",
        html_mode=False,
    )
    assert txt_no_u == "\u2066🥇 Mohammad - 292997086 - بدون یوزرنیم\u2069"

    txt_with_u = format_giveaway_winners_text(
        [{"name": "Mohammad", "telegram_id": 292997086, "username": "mmd_v"}],
        lang="fa",
        html_mode=True,
    )
    assert txt_with_u == "\u2066🥇 <b>Mohammad</b> - <code>292997086</code> - @mmd_v\u2069"

    # 4. CSV modals: 7-day option, no check icons, fixed RTL order
    pf_modals = (_ROOT / "bot/web/templates/partials/admin/plans_finance_modals.html").read_text(encoding="utf-8")
    assert 'data-csv-days="7"' in pf_modals
    assert "7 روز اخیر" in pf_modals
    assert 'class="t-main font-sans num-bidi">30 روز اخیر' not in pf_modals
    assert "csv-kind-check" not in pf_modals
    assert "csv-days-check" not in pf_modals

    # 5. Telegram proxy & Happy Hour & Squad maintenance modal & Icon/Button CSS
    app_js = (_ROOT / "bot/web/static/js/app.js").read_text(encoding="utf-8")
    assert "پروکسی اختصاصی تلگرام (MTProto)" not in app_js

    wallet_js = (_ROOT / "bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    assert "⚡ ساعت طلایی:" not in wallet_js
    assert "هدیه شارژ!" in wallet_js

    admin_html = (_ROOT / "bot/web/templates/admin.html").read_text(encoding="utf-8")
    ops_modals = (_ROOT / "bot/web/templates/partials/admin/settings_ops_modals.html").read_text(encoding="utf-8")
    admin_settings_js = (_ROOT / "bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    assert 'id="squadMaintenanceModal"' in ops_modals
    assert "adminActions.openSquadMaintModal" in admin_html
    assert "data-proxy-toggle" not in admin_settings_js
    assert "بخش راهنمای اتصال مینی‌اپ" in admin_html

    tab_wallet = (_ROOT / "bot/web/templates/partials/app/tab_wallet.html").read_text(encoding="utf-8")
    assert 'src="/static/img/icons/diamond.svg?v=fl2" data-stop="1" data-act="triggerLogoEasterEgg" class="ui-icon-img' in tab_wallet

    components_css = (_ROOT / "bot/web/static/css/components.css").read_text(encoding="utf-8")
    assert "from-blue-600" in components_css
    assert ".btn-danger" in components_css

    # 6. Receipt MIME sniffing, session token in getBlob, squad modal & settings layout polish
    from bot.services.promotions import format_squad_maintenance_telegram_notification
    from bot.web.admin_topups import _sniff_image_mime

    assert _sniff_image_mime(b"\x89PNG\r\n\x1a\nxxxx") == "image/png"
    assert _sniff_image_mime(b"RIFF\x00\x00\x00\x00WEBP") == "image/webp"
    assert _sniff_image_mime(b"<html>error</html>") is None

    api_js = (_ROOT / "bot/web/static/js/api.js").read_text(encoding="utf-8")
    blob_slice = api_js[api_js.find("async getBlob("):api_js.find("async get(")]
    assert "ensureSessionToken" in blob_slice and "X-Session-Token" in blob_slice

    maint_block = ops_modals[ops_modals.find('id="squadMaintenanceModal"'):]
    assert "(Squad)" not in maint_block
    assert "(*)" not in maint_block
    assert 'id="squadMaintSquadsPicker" dir="ltr"' in maint_block
    assert "انصراف" not in maint_block

    msg_fa = format_squad_maintenance_telegram_notification(
        "موقتاً در حال بروزرسانی هستیم.", squad_names=["Germany"], is_global=False, lang="fa"
    )
    assert "Germany" not in msg_fa and "سرورهای مشمول" not in msg_fa

    assert 'data-settings-group="apps" data-settings-keywords="پروکسی' in admin_html
    assert "ساعت طلایی شارژ کیف پول (Happy Hour)" not in admin_html
    assert "فروش ویژه (Flash Sale)" not in admin_html
    assert "بونوس" not in admin_html[admin_html.find('id="settingsBoxWalletBonus"'):admin_html.find('id="settingsBoxSquadMaintenance"')]
    assert admin_html.index('id="settingSmsWebhookUrlDisplay"') < admin_html.index('id="settingSmsWebhookSecret"')
    assert "justify-end" in admin_settings_js
    assert "adminActions.deleteGiveaway" in admin_settings_js


@pytest.mark.anyio
async def test_wave8_happy_hour_auto_disable_chat_layout_theme_and_clean_reports(session_factory):
    """Verify Happy Hour auto-disable, settings spacing, receipt timeout, chat layout, tutorial tab order, and clean_reports notice cleanup."""
    import json

    from aiohttp.test_utils import make_mocked_request

    from bot.db.models import ReportSettings, Topup, User
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.app_settings import get_store_settings
    from bot.services.promotions import (
        auto_disable_expired_promotions,
        notify_squad_maintenance_to_users,
    )
    from bot.web.admin_settings_api import get_admin_settings
    from bot.web.admin_topups import get_admin_topup_photo

    # 1. Expired Happy Hour & Flash Sale auto-disable via helper & get_admin_settings
    past_iso = (datetime.now(timezone.utc) - timedelta(minutes=10)).isoformat()
    async with session_factory() as session:
        await AppSettingRepository(session).set_many({
            "wallet_bonus_enabled": "1",
            "wallet_bonus_percent": "25",
            "wallet_bonus_ends_at": past_iso,
            "flash_sale_enabled": "1",
            "flash_sale_discount_pct": "15",
            "flash_sale_ends_at": past_iso,
        })
        await session.commit()

    req_adm = make_mocked_request("GET", "/api/admin/settings", app={"session_factory": session_factory})
    with patch("bot.web.admin_settings_api._check_admin", return_value={"id": 1, "first_name": "Admin"}):
        resp_adm = await get_admin_settings(req_adm)
    assert resp_adm.status == 200
    adm_data = json.loads(resp_adm.text)["settings"]
    assert adm_data["wallet_bonus_enabled"] is False
    assert adm_data["flash_sale_enabled"] is False
    async with session_factory() as session:
        store_after = await get_store_settings(session)
        assert store_after.wallet_bonus_enabled is False
        assert await auto_disable_expired_promotions(session) == {"wallet_bonus_disabled": False, "flash_sale_disabled": False}

    # 2. Clean-reports deletion on repeated Server Maintenance notices
    mem_cache: dict[str, object] = {}

    class _MemCache:
        async def get(self, key):
            return mem_cache.get(key)

        async def set(self, key, val, ttl_seconds=60):
            mem_cache[key] = val

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=88911, username="clean_on", language="fa"),
            User(telegram_id=88912, username="clean_off", language="fa"),
            ReportSettings(telegram_id=88911, clean_reports=True),
            ReportSettings(telegram_id=88912, clean_reports=False),
        ])
        await session.commit()

    bot_clean = AsyncMock()
    sent_counter = iter([101, 102, 201, 202])
    bot_clean.send_message = AsyncMock(side_effect=lambda *a, **kw: type("M", (), {"message_id": next(sent_counter)})())
    bot_clean.delete_message = AsyncMock()
    cache_obj = _MemCache()

    await notify_squad_maintenance_to_users(
        bot_clean,
        session_factory,
        {"enabled": True, "squad_uuids": ["all"], "message": "Notice 1"},
        cache=cache_obj,
    )
    await notify_squad_maintenance_to_users(
        bot_clean,
        session_factory,
        {"enabled": True, "squad_uuids": ["all"], "message": "Notice 2"},
        cache=cache_obj,
    )
    # Only user 88911 (clean_reports=True) should have previous notice #101 deleted before sending second notice
    bot_clean.delete_message.assert_awaited_once_with(chat_id=88911, message_id=101)

    # 3. Receipt photo download timeout guard returns 504 cleanly
    async with session_factory() as session:
        t = Topup(telegram_id=88911, amount=50_000, receipt_photo_id="tg_slow_file_id", status="pending")
        session.add(t)
        await session.commit()
        tid = t.id

    bot_slow = AsyncMock()
    bot_slow.get_file = AsyncMock(side_effect=TimeoutError())
    stale_disk = Path("data/receipts") / f"receipt_{tid}.jpg"
    if stale_disk.exists():
        stale_disk.unlink()
    req_photo = make_mocked_request(
        "GET",
        f"/api/admin/topup/photo?id={tid}",
        app={"session_factory": session_factory, "bot": bot_slow},
    )
    with patch("bot.web.admin_topups._check_admin", return_value={"id": 1, "first_name": "Admin"}):
        resp_photo = await get_admin_topup_photo(req_photo)
    assert resp_photo.status == 504

    # 4. Template, CSS & JS structural checks
    admin_html = (_ROOT / "bot/web/templates/admin.html").read_text(encoding="utf-8")
    for box_id, hidden_id in (
        ("settingsBoxTelegramProxies", "settingTelegramProxiesJson"),
        ("settingsBoxSquadMaintenance", "settingSquadMaintUuids"),
        ("settingsBoxRbacOps", "settingAdminRolesJson"),
    ):
        box_start = admin_html.index(f'id="{box_id}"')
        hidden_pos = admin_html.index(f'id="{hidden_id}"', box_start)
        first_card_pos = admin_html.index("<div", box_start + 10)
        assert hidden_pos > first_card_pos, f"{hidden_id} must appear after first child inside {box_id} to avoid top gap"

    chat_start = admin_html.index('id="adminChatContainer"')
    chat_block = admin_html[chat_start:chat_start + 3500]
    assert "scroll-right" in chat_block
    assert chat_block.index('id="activeChatUserId"') < chat_block.index('id="activeChatUserAvatar"')

    acct_modals = (_ROOT / "bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    assert acct_modals.index('data-os="openwrt"') < acct_modals.index('id="tutorialProxiesTabBtn"') < acct_modals.index('data-os="dns"')

    charts_js = (_ROOT / "bot/web/static/js/charts.js").read_text(encoding="utf-8")
    assert "_formatHourRangeLabel" in charts_js

    comp_css = (_ROOT / "bot/web/static/css/components.css").read_text(encoding="utf-8")
    assert "#adminChatContainer.card" in comp_css
    # User panel light-mode pastel CTA override was reverted per user request
    assert 'html.theme-light[data-theme-key="remna_user_theme"]' not in comp_css

    pf_modals = (_ROOT / "bot/web/templates/partials/admin/plans_finance_modals.html").read_text(encoding="utf-8")
    assert 'id="receiptModalImage"' in pf_modals and 'loading="lazy"' not in pf_modals[pf_modals.index('id="receiptModalImage"'):pf_modals.index('id="receiptModalImage"') + 200]
    assert 'id="deleteGiveawayModal"' in pf_modals

    admin_finance_js = (_ROOT / "bot/web/static/js/admin_finance.js").read_text(encoding="utf-8")
    assert "img.loading = 'eager'" in admin_finance_js
    assert "img.decode" in admin_finance_js

    admin_charts_js = (_ROOT / "bot/web/static/js/admin_charts.js").read_text(encoding="utf-8")
    assert "_hourlyBarPalette" in admin_charts_js

    admin_settings_js = (_ROOT / "bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    assert "executeDeleteGiveaway" in admin_settings_js
    assert 'dir="ltr"' in admin_settings_js[admin_settings_js.index("لیست برندگان قرعه‌کشی"):admin_settings_js.index("لیست برندگان قرعه‌کشی") + 1000]

    api_js = (_ROOT / "bot/web/static/js/api.js").read_text(encoding="utf-8")
    assert "AbortController" in api_js[api_js.find("async getBlob("):api_js.find("async get(")]


@pytest.mark.anyio
async def test_wave9_clean_report_scopes_and_invoice_cleanup(session_factory):
    """Verify full 6-category clean_reports scopes (including invoices) in DB, API, services, and Mini App UI."""
    import json

    from aiohttp.test_utils import make_mocked_request

    from bot.db.models import User
    from bot.db.repositories.report_repo import ReportRepository
    from bot.services.invoice_service import send_invoice_to_telegram
    from bot.services.menu import CLEAN_REPORT_SCOPES, is_clean_scope_enabled
    from bot.web.user_nodes import post_user_settings

    mem_cache: dict[str, object] = {}

    class _MemCache:
        async def get(self, key):
            return mem_cache.get(key)

        async def set(self, key, val, ttl_seconds=60):
            mem_cache[key] = val

        async def delete(self, _key):
            return None

    async with session_factory() as session:
        session.add(User(telegram_id=88955, username="scope_user", language="fa"))
        await session.commit()
        repo = ReportRepository(session)
        prefs = await repo.get_settings(88955)
        for scope_name in CLEAN_REPORT_SCOPES:
            assert is_clean_scope_enabled(prefs, scope_name) is True
        await session.commit()

    # Disable invoices cleanup via post_user_settings endpoint outside prior DB transaction
    req = make_mocked_request(
        "POST",
        "/api/user/settings",
        app={"session_factory": session_factory, "cache": _MemCache()},
    )
    req.json = AsyncMock(return_value={"key": "clean_scope_invoices", "value": False})
    with patch("bot.web.user_nodes.require_user", return_value=({"id": 88955, "username": "scope_user"}, None)):
        resp = await post_user_settings(req)
    assert resp.status == 200
    payload = json.loads(resp.text)
    assert payload["settings"]["clean_scopes"]["invoices"] is False
    assert payload["settings"]["clean_scopes"]["reports"] is True

    # Verify invoice auto-clean deletes prior message when enabled and keeps when disabled
    bot_inv = AsyncMock()
    msg_ids = iter([301, 302, 303])
    bot_inv.send_message = AsyncMock(side_effect=lambda *a, **kw: type("M", (), {"message_id": next(msg_ids)})())
    bot_inv.delete_message = AsyncMock()
    cache_inv = _MemCache()
    inv_stub = {
        "invoice_number": "INV-1",
        "date_jalali": "1405/09/17",
        "time_jalali": "10:00",
        "buyer": {"name": "Ali", "telegram_id": 88955},
        "item": {"title": "VIP", "traffic_text": "50 GB", "duration_text": "30d", "is_renewal": False},
        "payment": {"tracking_code": "T1", "amount_toman_formatted": "100,000", "amount_rial_formatted": "1,000,000", "status": "Paid", "is_paid": True},
        "seller": {},
    }
    await send_invoice_to_telegram(bot_inv, 88955, inv_stub, cache=cache_inv, clean_enabled=True)
    await send_invoice_to_telegram(bot_inv, 88955, inv_stub, cache=cache_inv, clean_enabled=True)
    bot_inv.delete_message.assert_awaited_once_with(chat_id=88955, message_id=301)

    bot_inv.delete_message.reset_mock()
    await send_invoice_to_telegram(bot_inv, 88955, inv_stub, cache=cache_inv, clean_enabled=False)
    bot_inv.delete_message.assert_not_awaited()

    tab_prof = (_ROOT / "bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    for s in CLEAN_REPORT_SCOPES:
        assert f'data-clean-scope="{s}"' in tab_prof

    # Clean-scopes sub-list has a transparent outer frame (border + border-card-border, no card-inset bg) without row dividers
    scopes_block = tab_prof[tab_prof.index('id="cleanReportsScopesBox"'):tab_prof.index('<!-- 3. Box:')]
    assert "bg-transparent" in scopes_block and "card-inset" not in scopes_block
    assert "border-card-border" in scopes_block
    assert "border-t" not in scopes_block

    # Full crypto market alert omits diff/percentage suffix e.g. (222- ت (%0.6-)) for all symbols
    from bot.services.crypto.crypto_rates import format_full_crypto_market_alert

    alert_store = SimpleNamespace(
        ton_rate_toman=380_000,
        usdt_rate_toman=95_000,
        trx_rate_toman=12_000,
        pol_rate_toman=35_000,
        bnb_rate_toman=169_200_000,
        doge_rate_toman=25_000,
        sol_rate_toman=14_000_000,
        xrp_rate_toman=200_000,
        xlm_rate_toman=25_000,
        stars_rate_toman=1_500,
        eur_rate_toman=105_000,
    )
    alert_mkt = {
        "ton": {"نوبیتکس": 390_000},
        "usdt": {"نوبیتکس": 96_000},
        "trx": {"نوبیتکس": 12_500},
        "pol": {"نوبیتکس": 36_000},
        "bnb": {"نوبیتکس": 169_000_000},
        "doge": {"نوبیتکس": 24_500},
        "sol": {"نوبیتکس": 13_800_000},
        "xrp": {"نوبیتکس": 205_000},
        "xlm": {"نوبیتکس": 25_500},
        "best_ton": (390_000, "نوبیتکس"),
        "best_usdt": (96_000, "نوبیتکس"),
        "best_trx": (12_500, "نوبیتکس"),
        "best_pol": (36_000, "نوبیتکس"),
        "best_bnb": (169_000_000, "نوبیتکس"),
        "best_doge": (24_500, "نوبیتکس"),
        "best_sol": (13_800_000, "نوبیتکس"),
        "best_xrp": (205_000, "نوبیتکس"),
        "best_xlm": (25_500, "نوبیتکس"),
    }
    full_txt, _ = format_full_crypto_market_alert(alert_mkt, alert_store, hour_str="10:00")
    assert "(%" not in full_txt
    assert "بدون تغییر" not in full_txt
    assert "<b>169,200,000 ت</b>" in full_txt


@pytest.mark.anyio
async def test_giveaway_delete_endpoint_and_cleanup(session_factory):
    import json
    from unittest.mock import patch

    from aiohttp.test_utils import make_mocked_request

    from bot.db.models import ScheduledGiveaway, ScheduledGiveawayEntry, User
    from bot.web.admin_campaigns import post_admin_giveaway_delete

    async with session_factory() as session:
        session.add(User(telegram_id=88901, username="gw_del_u", language="fa"))
        gw = ScheduledGiveaway(
            code="GWDEL1",
            title="حذف تست",
            prize_type="spin_ticket",
            prize_value=1,
            max_winners=1,
            entries_count=1,
            status="completed",
            ends_at=datetime.now(timezone.utc),
        )
        session.add(gw)
        await session.flush()
        session.add(ScheduledGiveawayEntry(giveaway_id=gw.id, telegram_id=88901, display_name="User"))
        await session.commit()
        gid = gw.id

    req = make_mocked_request("POST", "/api/admin/campaigns/giveaways/delete", app={"session_factory": session_factory})
    req.json = AsyncMock(return_value={"id": gid})
    with patch("bot.web.admin_campaigns._check_admin", return_value={"id": 1, "first_name": "Admin"}):
        resp = await post_admin_giveaway_delete(req)
    assert resp.status == 200
    assert json.loads(resp.text)["ok"] is True

    async with session_factory() as session:
        assert await session.get(ScheduledGiveaway, gid) is None
        entries = (await session.execute(ScheduledGiveawayEntry.__table__.select().where(ScheduledGiveawayEntry.giveaway_id == gid))).all()
        assert entries == []


@pytest.mark.anyio
async def test_wave10_webhook_bot_username_snapshots_cleanup_and_nightly_retention(session_factory):
    import json
    from datetime import timedelta
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch
    from zoneinfo import ZoneInfo

    from aiohttp.test_utils import make_mocked_request

    from bot.common.links import resolve_bot_username
    from bot.db.models import Service, User
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.db.repositories.traffic_snapshot_repo import UserHourlyTrafficSnapshotRepository
    from bot.db.repositories.user_repo import UserRepository
    from bot.handlers.start import handle_user_contact
    from bot.services.menu import send_verify_phone_prompt
    from bot.services.reports.delivery import _deliver_admin_report
    from bot.services.traffic_monitor import record_hourly_traffic_snapshot_once
    from bot.web.cache import FastCache
    from bot.web.user_engagement import post_user_pay_link_create
    from bot.web.user_subscription_detail import calc_usage_curves

    # 1. resolve_bot_username works even in webhook mode where bot._me is None
    webhook_bot = MagicMock()
    webhook_bot._me = None
    webhook_bot.me = AsyncMock(return_value=SimpleNamespace(username="RemnaHubBot"))
    assert await resolve_bot_username(webhook_bot) == "RemnaHubBot"
    assert getattr(webhook_bot._me, "username", None) == "RemnaHubBot"

    # 2. Pay-for-Me link creation uses resolved bot_username when bot._me was initially None
    async with session_factory() as session:
        session.add(User(telegram_id=99001, username="pay_creator", full_name="Pay Creator", language="fa"))
        svc = Service(name="Gold 60 GB", traffic_gb=60, duration_days=30, price=360_000, is_active=True)
        session.add(svc)
        await session.commit()
        svc_id = svc.id

    pay_bot = MagicMock()
    pay_bot._me = None
    pay_bot.me = AsyncMock(return_value=SimpleNamespace(username="RemnaHubBot"))
    pay_req = make_mocked_request(
        "POST",
        "/api/user/pay-link/create",
        app={"session_factory": session_factory, "bot": pay_bot, "settings": SimpleNamespace()},
    )
    pay_req["user"] = {"id": 99001, "username": "pay_creator"}
    pay_req.json = AsyncMock(return_value={"service_id": svc_id})
    pay_resp = await post_user_pay_link_create(pay_req)
    assert pay_resp.status == 200
    pay_body = json.loads(pay_resp.text)
    assert pay_body["ok"] is True
    assert pay_body["link"]["share_url"].startswith("https://t.me/RemnaHubBot?start=pay_")

    # 3. Brand-new user created today: initial traffic snapshot records delta=tot and calc_usage_curves shows no flat bar
    tz = ZoneInfo("Asia/Tehran")
    now_utc = datetime(2026, 12, 8, 15, 0, tzinfo=timezone.utc)
    now_local = now_utc.astimezone(tz)
    brand_new_created = (now_utc - timedelta(minutes=20)).isoformat()
    remna_stub = MagicMock()
    remna_stub.get_nodes = AsyncMock(return_value=[{"isDisabled": False, "countryCode": "DE", "trafficUsedBytes": 200}])
    remna_stub.get_all_panel_users = AsyncMock(return_value=[
        {"id": 501, "createdAt": brand_new_created, "userTraffic": {"usedTrafficBytes": 500 * 1024**2}},
    ])
    await record_hourly_traffic_snapshot_once(session_factory, remna_stub, now_utc=now_utc)
    async with session_factory() as session:
        snaps = await UserHourlyTrafficSnapshotRepository(session).get_last_hours(501, 24, now_utc)
        assert len(snaps) == 1
        assert snaps[0].delta_bytes == 500 * 1024**2

    curves = calc_usage_curves(
        primary={"createdAt": brand_new_created, "usedTrafficBytes": 500 * 1024**2},
        devices=[],
        traffic={},
        used_bytes=500 * 1024**2,
        today_used_gb=0.5,
        week_used_gb=0.5,
        panel_user_id=501,
        source_breakdown=[],
        snapshots_24h=[SimpleNamespace(timestamp=now_utc - timedelta(hours=4), delta_bytes=999_999_999, top_country_code="NL")],
        now_dt=now_local,
        tz_name="Asia/Tehran",
    )
    assert curves["hourly_usage"]["hourly_data_24"][now_local.hour] == 0.5
    assert sum(curves["hourly_usage"]["hourly_data_24"][: now_local.hour]) == 0.0

    # 4. Nightly admin report rolling 2-day retention (Day 1 & Day 2 kept; Day 3 deletes Day 1)
    async with session_factory() as session:
        await AppSettingRepository(session).set("auto_clean_reports", "1")
        await session.commit()

    rep_bot = MagicMock()
    msg_ids = iter([101, 102, 103])
    rep_bot.send_message = AsyncMock(side_effect=lambda *a, **kw: MagicMock(message_id=next(msg_ids)))
    rep_bot.delete_message = AsyncMock()
    with patch("bot.services.reports.delivery.get_settings") as mock_cfg:
        mock_cfg.return_value = SimpleNamespace(ADMIN_CHAT_ID=-100888, ADMIN_TOPIC_REPORTS=7, ADMIN_TOPIC_ALERTS=None, ADMIN_IDS=[1])
        async with session_factory() as session:
            await _deliver_admin_report(rep_bot, session, "Day 1", kind="nightly", keep_batches=2)
            await _deliver_admin_report(rep_bot, session, "Day 2", kind="nightly", keep_batches=2)
            assert rep_bot.delete_message.await_count == 0
            await _deliver_admin_report(rep_bot, session, "Day 3", kind="nightly", keep_batches=2)
            rep_bot.delete_message.assert_awaited_once_with(chat_id=-100888, message_id=101)
            saved_batches = json.loads(await AppSettingRepository(session).get("last_admin_report_msg_ids_nightly"))
            assert saved_batches == [[[-100888, 102]], [[-100888, 103]]]

    # 5. Phone verification prompt tracked & deleted along with user's contact message + confirm auto-delete
    import asyncio

    from bot.services.menu import schedule_auto_delete_message

    phone_cache = FastCache(redis_client=None)
    p_bot = MagicMock()
    p_bot.cache = phone_cache
    p_bot.send_message = AsyncMock(return_value=MagicMock(message_id=771))
    p_bot.delete_message = AsyncMock()
    await send_verify_phone_prompt(p_bot, 99001, cache=phone_cache)
    contact_msg = MagicMock()
    contact_msg.message_id = 772
    contact_msg.from_user = SimpleNamespace(id=99001, username="pay_creator", full_name="Pay Creator")
    contact_msg.contact = SimpleNamespace(user_id=99001, phone_number="+989123456780")
    confirm_stub = MagicMock(message_id=773)
    contact_msg.answer = AsyncMock(return_value=confirm_stub)
    with patch("bot.handlers.start.schedule_auto_delete_message") as mock_sched:
        async with session_factory() as session:
            await handle_user_contact(contact_msg, p_bot, UserRepository(session), session)
    mock_sched.assert_called_once_with(p_bot, 99001, confirm_stub, delay=3.5)
    schedule_auto_delete_message(p_bot, 99001, confirm_stub, delay=0.0)
    await asyncio.sleep(0.05)
    deleted_ids = [c.kwargs.get("message_id") or c.args[1] for c in p_bot.delete_message.await_args_list]
    assert 771 in deleted_ids and 772 in deleted_ids and 773 in deleted_ids

    # 6. UI, FlClash icons, weekly badge BiDi, clean scopes icons, and birthday modal right scrollbar
    assert (_ROOT / "bot/web/static/img/apps/flclash.png").is_file()
    assert (_ROOT / "bot/web/static/img/apps/flclash.webp").is_file()
    rep_html = (_ROOT / "bot/web/templates/partials/app/tab_reports.html").read_text(encoding="utf-8")
    assert 'data-i18n="rep_weekly_badge">7 روز اخیر</span>' in rep_html
    tab_prof = (_ROOT / "bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    scopes_block = tab_prof[tab_prof.index('id="cleanReportsScopesBox"'):tab_prof.index('<!-- 3. Box:')]
    assert "/static/img/icons/" in scopes_block
    assert "switch-sm" in scopes_block
    comp_css = (_ROOT / "bot/web/static/css/components.css").read_text(encoding="utf-8")
    assert "#birthdayModal" in comp_css and "#birthdayModal .bday-pane" in comp_css

    # 7. Checkout pay link result: transparent icon-only buttons on header left, full-width input, icon-left service title in share text
    com_html = (_ROOT / "bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    pay_res_block = com_html[com_html.index('id="checkoutSharePayLinkResult"'):com_html.index('id="cancelCheckoutBtn"')]
    assert "checkoutSharePayLinkCode" not in pay_res_block
    assert pay_res_block.index('id="checkoutCopyPayLinkBtn"') < pay_res_block.index('id="checkoutSharePayLinkInput"')
    assert 'id="checkoutCopyPayLinkBtn"' in pay_res_block and 'id="checkoutTgForwardPayLinkBtn"' in pay_res_block
    assert "bg-transparent border-0" in pay_res_block
    assert "/static/img/icons/copy.svg" in pay_res_block
    shop_js = (_ROOT / "bot/web/static/js/shop.js").read_text(encoding="utf-8")
    assert "iconPosition: isEn ? 'right' : 'left'" in shop_js
    assert ">${toEnglishDigits(needGb)}</b> گیگ" in shop_js
    charts_js = (_ROOT / "bot/web/static/js/charts.js").read_text(encoding="utf-8")
    assert "CHART_BAR_PALETTES" in charts_js
    assert "getUserChartBarPalette" in charts_js
    assert "getUserLeaderboardColors" in charts_js
    assert "Math.min(Number(m[1]), Number(m[2]))" in charts_js
    reports_hub_js = (_ROOT / "bot/web/static/js/reports_hub.js").read_text(encoding="utf-8")
    assert "getUserLeaderboardColors" in reports_hub_js
    prof_html = (_ROOT / "bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    assert 'id="userChartBarColorRow"' in prof_html and 'data-act="setUserChartBarColor"' in prof_html
    assert 'id="userChartTop1ColorRow"' in prof_html and 'data-act="setUserChartTop1Color"' in prof_html
    assert 'id="userChartMeColorRow"' in prof_html and 'data-act="setUserChartMeColor"' in prof_html
    appearance_box = prof_html[prof_html.index('id="userBoxWalletSettings"'):prof_html.index('id="userBoxReports"')]
    for pane_id in ('id="appSubpane-appearance"', 'id="appSubpane-display"', 'id="appSubpane-wallet"', 'id="appSubpane-charts"'):
        assert pane_id in appearance_box
    assert 'data-i18n="app_look_section_t"' not in appearance_box
    app_js = (_ROOT / "bot/web/static/js/app.js").read_text(encoding="utf-8")
    assert app_js.index("const _CHART_COLOR_GROUPS = [") < app_js.index("function _syncUserAppearanceControls(")


@pytest.mark.anyio
async def test_infra_billing_alert_deletes_previous_message_for_same_server(session_factory):
    """Before sending a fresh Infra Billing alert for the same server, delete prior alert message in topic."""
    import json
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.node_monitor import _PANEL_BILLING_ALERTED, check_nodes_billing_due_dates

    _PANEL_BILLING_ALERTED.clear()
    async with session_factory() as s:
        await AppSettingRepository(s).set(
            "node_billing_alert_messages",
            json.dumps({"infra-srv-1": {"chat_id": -100555, "message_id": 8841}}),
        )
        await s.commit()

    soon_iso = (datetime.now(timezone.utc) + timedelta(days=2)).strftime("%Y-%m-%dT00:00:00Z")
    rw = AsyncMock()
    rw.get_infra_billing_nodes = AsyncMock(
        return_value=[{"uuid": "bn-1", "nodeUuid": "infra-srv-1", "nextBillingAt": soon_iso, "provider": {"name": "Hetzner"}}]
    )
    rw.get_nodes = AsyncMock(return_value=[{"uuid": "infra-srv-1", "name": "DE-Infra"}])

    bot = AsyncMock()
    bot.delete_message = AsyncMock()
    bot.send_message = AsyncMock(return_value=SimpleNamespace(chat=SimpleNamespace(id=-100555), message_id=9102))

    with patch("bot.services.node_monitor.get_settings") as mock_cfg:
        mock_cfg.return_value.ADMIN_CHAT_ID = -100555
        mock_cfg.return_value.ADMIN_TOPIC_NODES = 12
        mock_cfg.return_value.ADMIN_TOPIC_ALERTS = 12
        mock_cfg.return_value.ADMIN_IDS = [123]
        mock_cfg.return_value.TIMEZONE = "Asia/Tehran"
        await check_nodes_billing_due_dates(bot, session_factory, remnawave=rw)

    bot.delete_message.assert_awaited_once_with(chat_id=-100555, message_id=8841)
    assert bot.send_message.called
    async with session_factory() as s:
        stored = json.loads(await AppSettingRepository(s).get("node_billing_alert_messages"))
        assert stored["infra-srv-1"] == {"chat_id": -100555, "message_id": 9102}
