"""Phase 6 regression tests: Ripple (XRP), Stellar (XLM), Receipt Canvas/Watermark & Modal UI polish."""
from __future__ import annotations

import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.db.models import User, Wallet
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.services.crypto.crypto_fetcher import fetch_all_exchange_prices
from bot.services.crypto.crypto_rates import format_full_crypto_market_alert
from bot.services.crypto.tx_inspector import inspect_blockchain_transaction
from bot.services.crypto.xlm import verify_and_credit_xlm_invoice, verify_xlm_transaction
from bot.services.crypto.xrp import verify_and_credit_xrp_invoice, verify_xrp_transaction
from bot.web.cache import FastCache
from bot.web.server import create_web_app
from tests.test_tma_web import generate_valid_init_data

_RIPPLE_EPOCH_OFFSET = 946_684_800


def _make_remnawave_mock() -> MagicMock:
    rm = MagicMock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[])
    rm.get_all_panel_users = AsyncMock(return_value=[])
    rm.get_nodes = AsyncMock(return_value=[])
    return rm


class _FakeHttpResponse:
    def __init__(self, status: int, payload: dict):
        self.status = status
        self._payload = payload

    async def json(self):
        return self._payload

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False


@pytest.mark.anyio
async def test_xrp_and_xlm_onchain_verifiers_and_credits(session_factory) -> None:
    xrp_wallet = "rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe"
    xlm_wallet = "GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7"

    xrp_hash = "A1" * 32
    xlm_hash = "b2" * 32

    now_sec = int(time.time())
    ripple_date = now_sec - _RIPPLE_EPOCH_OFFSET
    now_iso = datetime.fromtimestamp(now_sec, tz=timezone.utc).isoformat().replace("+00:00", "Z")

    xrp_drops = 1_500_200  # 1.5002 XRP
    xlm_stroops = 12_345_000  # 1.2345 XLM

    class _XrpSession:
        def post(self, _url, json=None, **_kwargs):
            tx_param = (((json or {}).get("params") or [{}])[0]).get("transaction", "")
            if tx_param == ("F9" * 32):
                # Partial payment attempt: Amount=10 XRP, meta.delivered_amount=10 drops
                return _FakeHttpResponse(200, {
                    "result": {
                        "status": "success",
                        "validated": True,
                        "hash": tx_param,
                        "Account": "rSender1111111111111111111111111",
                        "Destination": xrp_wallet,
                        "TransactionType": "Payment",
                        "Amount": "10000000",
                        "date": ripple_date,
                        "meta": {"TransactionResult": "tesSUCCESS", "delivered_amount": "10"},
                    }
                })
            return _FakeHttpResponse(200, {
                "result": {
                    "status": "success",
                    "validated": True,
                    "hash": xrp_hash,
                    "Account": "rSender1111111111111111111111111",
                    "Destination": xrp_wallet,
                    "DestinationTag": 9091,
                    "TransactionType": "Payment",
                    "Amount": str(xrp_drops),
                    "date": ripple_date,
                    "meta": {"TransactionResult": "tesSUCCESS", "delivered_amount": str(xrp_drops)},
                }
            })

    @asynccontextmanager
    async def _xrp_ctx(*_args, **_kwargs):
        yield _XrpSession()

    class _XlmSession:
        def get(self, url, **_kwargs):
            if url.endswith("/operations?limit=100"):
                return _FakeHttpResponse(200, {
                    "_embedded": {
                        "records": [
                            {
                                "type": "payment",
                                "asset_type": "native",
                                "from": "GBZXN7PIRZGNMHGA7MUUUF4GWPY5AYPV6LY4UV2GL6VJGIQRXFDNMADI",
                                "to": xlm_wallet,
                                "amount": "1.2345000",
                            }
                        ]
                    }
                })
            return _FakeHttpResponse(200, {
                "hash": xlm_hash,
                "successful": True,
                "source_account": "GBZXN7PIRZGNMHGA7MUUUF4GWPY5AYPV6LY4UV2GL6VJGIQRXFDNMADI",
                "created_at": now_iso,
                "memo_type": "text",
                "memo": "remna-topup",
            })

    @asynccontextmanager
    async def _xlm_ctx(*_args, **_kwargs):
        yield _XlmSession()

    with patch("bot.services.crypto.xrp.shared_http_session", _xrp_ctx):
        ok, msg, drops = await verify_xrp_transaction(xrp_hash, xrp_wallet, xrp_drops)
        assert ok is True, msg
        assert drops == xrp_drops

        # Partial payment trap MUST fail using delivered_amount
        ok_partial, _, _ = await verify_xrp_transaction("F9" * 32, xrp_wallet, xrp_drops)
        assert ok_partial is False

    with patch("bot.services.crypto.xlm.shared_http_session", _xlm_ctx):
        ok, msg, stroops = await verify_xlm_transaction(xlm_hash, xlm_wallet, xlm_stroops)
        assert ok is True, msg
        assert stroops == xlm_stroops

    # Credit & anti-replay check in DB
    tg_id = 960001
    async with session_factory() as session:
        session.add_all([User(telegram_id=tg_id, username="c6", full_name="Crypto6"), Wallet(telegram_id=tg_id, balance=0)])
        await session.flush()
        repo = CryptoRepository(session)
        inv_xrp = await repo.create_invoice(tg_id, 150_000, "1.5002", xrp_drops, xrp_wallet, currency="XRP")
        inv_xlm = await repo.create_invoice(tg_id, 100_000, "1.2345", xlm_stroops, xlm_wallet, currency="XLM")
        await session.commit()

        with patch("bot.services.crypto.xrp.shared_http_session", _xrp_ctx), \
             patch("bot.services.crypto.xlm.shared_http_session", _xlm_ctx):
            ok1, bal1, _ = await verify_and_credit_xrp_invoice(session, inv_xrp, xrp_hash.lower(), notify=False)
            assert ok1 is True and bal1 == 150_000
            ok2, bal2, _ = await verify_and_credit_xlm_invoice(session, inv_xlm, xlm_hash.upper(), notify=False)
            assert ok2 is True and bal2 == 250_000

            # Verify notify_xrp_credit / notify_xlm_credit execute cleanly with keyword args
            from bot.services.crypto.xlm import notify_xlm_credit
            from bot.services.crypto.xrp import notify_xrp_credit

            mock_bot = MagicMock()
            mock_bot.send_message = AsyncMock()
            await notify_xrp_credit(mock_bot, session, inv_xrp, bal1, xrp_hash, send_user=True)
            await notify_xlm_credit(mock_bot, session, inv_xlm, bal2, xlm_hash, send_user=True)
            assert mock_bot.send_message.await_count >= 2

            replay_inv = await repo.create_invoice(tg_id, 80_000, "1.5002", xrp_drops, xrp_wallet, currency="XRP")
            ok_rep, _, rep_msg = await verify_and_credit_xrp_invoice(session, replay_inv, xrp_hash, notify=False)
            assert ok_rep is False and "قبلاً" in rep_msg


@pytest.mark.anyio
async def test_xrp_xlm_inspector_and_rates() -> None:
    xrp_wallet = "rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe"
    xlm_wallet = "GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7"
    xrp_hash = "C3" * 32
    xlm_hash = "d4" * 32
    now_sec = int(time.time())
    ripple_date = now_sec - _RIPPLE_EPOCH_OFFSET
    now_iso = datetime.fromtimestamp(now_sec, tz=timezone.utc).isoformat().replace("+00:00", "Z")

    class _XrpSess:
        def post(self, *_args, **_kwargs):
            return _FakeHttpResponse(200, {
                "result": {
                    "status": "success",
                    "validated": True,
                    "hash": xrp_hash,
                    "Account": "rSenderX",
                    "Destination": xrp_wallet,
                    "DestinationTag": 777,
                    "TransactionType": "Payment",
                    "date": ripple_date,
                    "meta": {"TransactionResult": "tesSUCCESS", "delivered_amount": "5000000"},
                }
            })

    class _XlmSess:
        def get(self, url, **_kwargs):
            if "operations" in url:
                return _FakeHttpResponse(200, {
                    "_embedded": {
                        "records": [
                            {"type": "create_account", "funder": "GFunder", "account": xlm_wallet, "starting_balance": "25.0000000"}
                        ]
                    }
                })
            return _FakeHttpResponse(200, {
                "hash": xlm_hash,
                "successful": True,
                "source_account": "GFunder",
                "created_at": now_iso,
                "memo_type": "text",
                "memo": "lumens-note",
            })

    @asynccontextmanager
    async def _xrp_ctx(*_a, **_kw):
        yield _XrpSess()

    @asynccontextmanager
    async def _xlm_ctx(*_a, **_kw):
        yield _XlmSess()

    with patch("bot.services.crypto.xrp.shared_http_session", _xrp_ctx):
        res = await inspect_blockchain_transaction(
            xrp_hash, network="XRP", store_wallets={"XRP": xrp_wallet}, rates_toman={"XRP": 200_000}
        )
        assert res["ok"] is True and res["found"] is True and res["confirmed"] is True
        assert res["network"] == "XRP"
        assert res["amount"] == pytest.approx(5.0)
        assert res["matched_store_wallet"] is True
        assert res["approx_toman"] == 1_000_000
        assert res["comment"] == "Tag: 777"

    with patch("bot.services.crypto.xlm.shared_http_session", _xlm_ctx):
        res_xlm = await inspect_blockchain_transaction(
            xlm_hash, network="XLM", store_wallets={"XLM": xlm_wallet}, rates_toman={"XLM": 20_000}
        )
        assert res_xlm["ok"] is True and res_xlm["found"] is True and res_xlm["confirmed"] is True
        assert res_xlm["network"] == "XLM"
        assert res_xlm["amount"] == pytest.approx(25.0)
        assert res_xlm["matched_store_wallet"] is True
        assert res_xlm["approx_toman"] == 500_000
        assert res_xlm["comment"] == "lumens-note"

    class _RateSession:
        def get(self, url, **_kwargs):
            if "nobitex" in url:
                return _FakeHttpResponse(200, {
                    "stats": {
                        "ton-rls": {"latest": "5000000"},
                        "usdt-rls": {"latest": "900000"},
                        "xrp-rls": {"latest": "2100000"},
                        "xlm-rls": {"latest": "280000"},
                    }
                })
            if "binance" in url:
                if "XRPUSDT" in url:
                    return _FakeHttpResponse(200, {"price": "2.35"})
                if "XLMUSDT" in url:
                    return _FakeHttpResponse(200, {"price": "0.31"})
            return _FakeHttpResponse(404, {})

    @asynccontextmanager
    async def _rate_ctx(*_a, **_kw):
        yield _RateSession()

    with patch("bot.services.crypto.crypto_fetcher.shared_http_session", _rate_ctx):
        data = await fetch_all_exchange_prices(usdt_rate=90_000)
        assert data["xrp"]["نوبیتکس"] == 210_000
        assert data["xlm"]["نوبیتکس"] == 28_000
        assert data["binance_xrp_usd"] == pytest.approx(2.35)
        assert data["binance_xlm_usd"] == pytest.approx(0.31)
        alert_txt, _ = format_full_crypto_market_alert(
            data,
            SimpleNamespace(ton_rate_toman=500_000, usdt_rate_toman=90_000, xrp_rate_toman=200_000, xlm_rate_toman=25_000),
            hour_str="14:00",
        )
        assert "XRP" in alert_txt and "XLM" in alert_txt


@pytest.mark.anyio
async def test_xrp_xlm_tma_endpoints_and_ui_guards(session_factory) -> None:
    uid = 960099
    bot_token = "960099:TEST_TOKEN"
    xrp_wallet = "rPT1Sjq2YGrBMTttX4GZHjKu9dyfzbpAYe"
    xlm_wallet = "GAAZI4TCR3TY5OJHCTJC2A4QSY6CJWJH5IAJTGKIN2ER7LBNVKOCCWN7"

    async with session_factory() as s:
        s.add_all([User(telegram_id=uid, username="xrpxlm", full_name="XRP XLM"), Wallet(telegram_id=uid, balance=0)])
        repo = AppSettingRepository(s)
        await repo.set("xrp_enabled", "1")
        await repo.set("xrp_wallet_address", xrp_wallet)
        await repo.set("xrp_rate_toman", "200000")
        await repo.set("xlm_enabled", "1")
        await repo.set("xlm_wallet_address", xlm_wallet)
        await repo.set("xlm_rate_toman", "25000")
        await s.commit()

    bot_mock = MagicMock()
    bot_mock.send_message = AsyncMock()
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(TIMEZONE="Asia/Tehran", WEB_TRUSTED_ORIGINS=[], ADMIN_IDS=[], BOT_TOKEN=bot_token),
        cache=FastCache(),
    )
    headers = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": uid, "username": "xrpxlm"})}

    async with TestClient(TestServer(app)) as client:
        info_resp = await client.get("/api/user/topup_info", headers=headers)
        assert info_resp.status == 200
        info = await info_resp.json()
        assert info["xrp_enabled"] is True and info["xrp_wallet_address"] == xrp_wallet
        assert info["xlm_enabled"] is True and info["xlm_wallet_address"] == xlm_wallet

        inv_resp = await client.post("/api/user/topup/xrp", headers=headers, json={"amount": 200_000})
        assert inv_resp.status == 200
        inv_payload = (await inv_resp.json())["invoice"]
        assert inv_payload["currency"] == "XRP"
        assert "amount_xrp" in inv_payload and "drops" in inv_payload

        cancel_resp = await client.post("/api/user/topup/crypto/cancel", headers=headers, json={"invoice_id": inv_payload["id"]})
        assert cancel_resp.status == 200

        inv2_resp = await client.post("/api/user/topup/xlm", headers=headers, json={"amount": 100_000})
        assert inv2_resp.status == 200
        inv2_payload = (await inv2_resp.json())["invoice"]
        assert inv2_payload["currency"] == "XLM"
        assert "amount_xlm" in inv2_payload and "stroops" in inv2_payload

    root = Path(__file__).resolve().parent.parent
    assert (root / "bot/web/static/img/icons/xrp.svg").is_file()
    assert (root / "bot/web/static/img/icons/xlm.svg").is_file()

    wallet_modals = (root / "bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    assert 'id="topupMethodXrpBtn"' in wallet_modals
    assert 'id="topupMethodXlmBtn"' in wallet_modals
    assert 'id="topupXrpView"' in wallet_modals
    assert 'id="topupXlmView"' in wallet_modals
    assert 'id="topupCardCurrencyLockNotice"' in wallet_modals
    assert 'id="topupAmountEquivHint"' in wallet_modals
    assert 'id="walletCurrencyOptionsList"' in wallet_modals and "scroll-right" in wallet_modals

    commerce_modals = (root / "bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    assert 'id="giftNewView"' in commerce_modals and 'scroll-right' in commerce_modals and 'pr-2.5' in commerce_modals
    assert 'data-i18n="select_btn"' not in commerce_modals

    app_html = (root / "bot/web/templates/app.html").read_text(encoding="utf-8")
    gauge_block = app_html[app_html.find('id="dashboardUsagePill"'):app_html.find('openExpiryCountdownModal')]
    assert 'id="dashboardExpireDate"' in gauge_block
    assert 'href="/static/fonts/vazirmatn-arabic.woff2"' in app_html
    assert 'rel="preconnect" href="https://telegram.org"' in app_html

    admin_finance_js = (root / "bot/web/static/js/admin_finance.js").read_text(encoding="utf-8")
    assert "نرخ پیشنهادی استارز تلگرام" not in admin_finance_js
    assert "نرخ پیشنهادی استارز:" in admin_finance_js

    crypto_rates_py = (root / "bot/services/crypto/crypto_rates.py").read_text(encoding="utf-8")
    assert "نرخ پیشنهادی استارز تلگرام" not in crypto_rates_py

    tab_reports = (root / "bot/web/templates/partials/app/tab_reports.html").read_text(encoding="utf-8")
    assert "تداوم چرخش:" in tab_reports
    assert "حجم هدیه<" in tab_reports

    gift_invoice_js = (root / "bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8")
    assert "_resolveReceiptCanvasFont" in gift_invoice_js
    assert "font-dastkhat" in gift_invoice_js
    assert "حجم بسته" in gift_invoice_js and "مدت اعتبار" in gift_invoice_js
    assert "_drawReceiptIcon(ctx, 'bolt'" not in gift_invoice_js
    assert "_prepareWatermarkCanvas" in gift_invoice_js
    assert "ctx.globalAlpha = wmCanvas ? 0.26 : 0.16;" in gift_invoice_js

    crypto_doc = (root / "docs/site/src/content/docs/en/payments/crypto.md").read_text(encoding="utf-8")
    assert "Xaman" in crypto_doc and "LOBSTR" in crypto_doc and "XRP" in crypto_doc and "XLM" in crypto_doc
