"""Tests for Scheduled Giveaways (#5), Transaction Filters & Accounting CSV (#6), and Reseller Hub (#7)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import make_mocked_request
from sqlalchemy import select

from bot.db.models import (
    CardAutoInvoice,
    CryptoInvoice,
    Order,
    OrderStatus,
    ScheduledGiveaway,
    Topup,
    User,
    Wallet,
)
from bot.services.accounting_export import build_accounting_csv
from bot.services.giveaway_service import (
    cancel_giveaway,
    create_giveaway,
    draw_giveaway_winners,
    join_giveaway,
    list_giveaways,
    process_due_giveaways,
)
from bot.web.cache import FastCache


@pytest.mark.anyio
async def test_scheduled_giveaway_lifecycle_atomic_draw_and_endpoints(session_factory):
    """Scheduled giveaways support create, idempotent join, atomic draw, wallet/ticket credit, and cancel."""
    from bot.web.admin_campaigns import post_admin_giveaway_create, post_admin_giveaway_draw
    from bot.web.user_engagement import get_user_giveaways, post_user_giveaway_join

    u1, u2 = 910001, 910002
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=u1, username="gw_user1", full_name="Alice"),
            User(telegram_id=u2, username="gw_user2", full_name="Bob"),
        ])
        await session.flush()
        session.add_all([Wallet(telegram_id=u1, balance=0), Wallet(telegram_id=u2, balance=0)])
        await session.commit()

        # 1. Create spin_ticket giveaway and join idempotently
        res_c = await create_giveaway(
            session, title="Nightly Spin Drop", prize_type="spin_ticket", prize_value=3,
            max_winners=1, duration_hours=2, created_by_id=1,
        )
        assert res_c["ok"] is True
        gw_id = res_c["giveaway"]["id"]
        gw_code = res_c["giveaway"]["code"]

        j1 = await join_giveaway(session, telegram_id=u1, display_name="Alice", code=gw_code)
        assert j1["ok"] is True and j1["already_joined"] is False
        j1_dup = await join_giveaway(session, telegram_id=u1, display_name="Alice", giveaway_id=gw_id)
        assert j1_dup["ok"] is True and j1_dup["already_joined"] is True
        j2 = await join_giveaway(session, telegram_id=u2, display_name="Bob", code=gw_code)
        assert j2["ok"] is True and j2["giveaway"]["entries_count"] == 2

        # 2. Force draw -> exactly 1 winner gets +3 spin_tickets, second draw rejected atomically
        mock_bot = MagicMock()
        mock_bot.send_message = AsyncMock()
        d1 = await draw_giveaway_winners(session, gw_id, force=True, bot=mock_bot)
        assert d1["ok"] is True and len(d1["winners"]) == 1
        d2 = await draw_giveaway_winners(session, gw_id, force=True, bot=mock_bot)
        assert d2["ok"] is False

        winner_id = d1["winners"][0]["telegram_id"]
        winner_row = (await session.execute(select(User).where(User.telegram_id == winner_id))).scalar_one()
        assert winner_row.spin_tickets == 3
        assert any(call.kwargs.get("chat_id") == winner_id for call in mock_bot.send_message.await_args_list)

        # 3. Wallet-credit due giveaway auto-drawn by process_due_giveaways
        gw_w = await create_giveaway(
            session, title="Cash Drop", prize_type="wallet_credit", prize_value=50_000,
            max_winners=1, duration_hours=1, created_by_id=1,
        )
        w_id = gw_w["giveaway"]["id"]
        await join_giveaway(session, telegram_id=u1, giveaway_id=w_id)
        row_w = await session.get(ScheduledGiveaway, w_id)
        row_w.ends_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        await session.commit()

    drawn_cnt = await process_due_giveaways(session_factory, bot=None, cache=FastCache())
    assert drawn_cnt == 1
    async with session_factory() as session:
        w1 = (await session.execute(select(Wallet).where(Wallet.telegram_id == u1))).scalar_one()
        assert w1.balance == 50_000

        # 4. Cancel workflow
        gw_c = await create_giveaway(session, title="To Cancel", prize_type="spin_ticket", prize_value=1, max_winners=1, duration_hours=5)
        assert (await cancel_giveaway(session, gw_c["giveaway"]["id"]))["ok"] is True
        assert len(await list_giveaways(session, active_only=True)) == 0

    # 5. Web endpoints sanity
    app = {"session_factory": session_factory, "cache": FastCache(), "bot": MagicMock(_me=MagicMock(username="remnabot")), "remnawave": None}
    req_admin = make_mocked_request("POST", "/api/admin/campaigns/giveaways/create", app=app)
    req_admin["user"] = {"id": 1, "is_admin": True}
    req_admin.json = AsyncMock(return_value={"title": "API Drop", "prize_type": "spin_ticket", "prize_value": 2, "max_winners": 2, "duration_hours": 12})
    resp_create = await post_admin_giveaway_create(req_admin)
    assert resp_create.status == 200
    created_gw_id = json.loads(resp_create.text)["giveaway"]["id"]

    req_list = make_mocked_request("GET", "/api/user/giveaways", app=app)
    req_list["user"] = {"id": u2, "username": "gw_user2"}
    resp_list = await get_user_giveaways(req_list)
    assert len(json.loads(resp_list.text)["giveaways"]) == 1

    req_join = make_mocked_request("POST", "/api/user/giveaways/join", app=app)
    req_join["user"] = {"id": u2, "username": "gw_user2", "first_name": "Bob"}
    req_join.json = AsyncMock(return_value={"giveaway_id": created_gw_id})
    resp_join = await post_user_giveaway_join(req_join)
    assert resp_join.status == 200 and json.loads(resp_join.text)["ok"] is True

    req_draw = make_mocked_request("POST", "/api/admin/campaigns/giveaways/draw", app=app)
    req_draw["user"] = {"id": 1, "is_admin": True}
    req_draw.json = AsyncMock(return_value={"id": created_gw_id})
    resp_draw = await post_admin_giveaway_draw(req_draw)
    assert resp_draw.status == 200 and json.loads(resp_draw.text)["winners"][0]["telegram_id"] == u2


@pytest.mark.anyio
async def test_accounting_csv_export_formula_protection_and_endpoint(session_factory):
    """CSV export includes UTF-8 BOM, sanitizes spreadsheet formulas, filters by kind, and respects admin endpoint."""
    from bot.services.rbac import required_scope_for_admin_path
    from bot.web.admin_topups import get_admin_accounting_export_csv

    assert required_scope_for_admin_path("/api/admin/accounting/export.csv", "GET") == "topups"

    tid = 920001
    now = datetime.now(timezone.utc)
    async with session_factory() as session:
        session.add(User(telegram_id=tid, username="=CMD|calc"))
        await session.flush()
        session.add_all([
            Order(telegram_id=tid, service_name="=HYPERLINK(\"http://evil\",\"Gold\")", amount=150_000, status=OrderStatus.PAID.value),
            Topup(telegram_id=tid, amount=200_000, status="approved", receipt_hash="+manual"),
            CardAutoInvoice(invoice_uuid="ca-csv-1", telegram_id=tid, base_amount=100_000, exact_amount=100_111, exact_rial=1_001_110, card_number="6219", card_holder="A", status="paid", expires_at=now, paid_at=now),
            CryptoInvoice(telegram_id=tid, amount_toman=300_000, amount_ton="1.5", nanotons=1_500_000_000, currency="TON", comment="csv1", pay_address="UQ", status="paid", expires_at=now, paid_at=now),
        ])
        await session.commit()

        raw_all, cnt_all = await build_accounting_csv(session, kind="all", days=30)
        assert cnt_all == 4
        text_all = raw_all.decode("utf-8-sig")
        assert "'=CMD|calc" in text_all
        assert "'=HYPERLINK" in text_all
        assert "'+manual" in text_all

        raw_orders, cnt_orders = await build_accounting_csv(session, kind="orders", days=30)
        assert cnt_orders == 1
        assert "ORD-" in raw_orders.decode("utf-8-sig")

    app = {"session_factory": session_factory}
    req = make_mocked_request("GET", "/api/admin/accounting/export.csv?kind=orders&days=30", app=app)
    req["user"] = {"id": 1, "is_admin": True}
    resp = await get_admin_accounting_export_csv(req)
    assert resp.status == 200
    assert resp.content_type == "text/csv"
    assert "remnabot_accounting_orders_30d.csv" in resp.headers.get("Content-Disposition", "")


@pytest.mark.anyio
async def test_reseller_brand_endpoint_stats_and_ui_wiring(session_factory):
    """Active resellers can customize brand name cleanly; non-resellers get 403; UI includes filters, giveaways & reseller hub."""
    from bot.web.user_profile import post_user_reseller_brand

    r_uid, norm_uid = 930001, 930002
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=r_uid, username="reseller1", is_reseller=True, reseller_discount_pct=20),
            User(telegram_id=norm_uid, username="normal1", is_reseller=False),
        ])
        await session.commit()

    app = {"session_factory": session_factory, "cache": FastCache()}

    req_forbid = make_mocked_request("POST", "/api/user/reseller/brand", app=app)
    req_forbid["user"] = {"id": norm_uid, "username": "normal1"}
    req_forbid.json = AsyncMock(return_value={"brand_name": "UnauthorizedBrand"})
    resp_forbid = await post_user_reseller_brand(req_forbid)
    assert resp_forbid.status == 403

    req_ok = make_mocked_request("POST", "/api/user/reseller/brand", app=app)
    req_ok["user"] = {"id": r_uid, "username": "reseller1"}
    req_ok.json = AsyncMock(return_value={"brand_name": "AriaVPN Pro"})
    resp_ok = await post_user_reseller_brand(req_ok)
    assert resp_ok.status == 200
    assert json.loads(resp_ok.text)["reseller_brand_name"] == "AriaVPN Pro"

    async with session_factory() as session:
        u_db = (await session.execute(select(User).where(User.telegram_id == r_uid))).scalar_one()
        assert u_db.reseller_brand_name == "AriaVPN Pro"

    # Frontend wiring assertions
    tab_wallet = Path("bot/web/templates/partials/app/tab_wallet.html").read_text(encoding="utf-8")
    tab_profile = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    tab_reports = Path("bot/web/templates/partials/app/tab_reports.html").read_text(encoding="utf-8")
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    eng_js = Path("bot/web/static/js/engagement.js").read_text(encoding="utf-8")

    assert 'id="walletTxSearchInput"' in tab_wallet and "setWalletTxFilter" in wallet_js
    assert 'id="profileResellerCard"' in tab_profile and "saveResellerBrand" in app_js
    assert 'id="userGiveawaysSection"' in tab_reports and "joinScheduledGiveaway" in eng_js
    assert 'id="adminExportCsvBtn"' in admin_html and 'id="adminGiveawaysList"' in admin_html
