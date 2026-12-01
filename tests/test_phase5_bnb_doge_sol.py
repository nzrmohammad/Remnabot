"""Phase 5 regression tests: BNB (BSC), DOGE (Dogecoin), and SOL (Solana) gateways, rates, inspector, and UI."""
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
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.services.crypto.bnb import verify_and_credit_bnb_invoice, verify_bnb_transaction
from bot.services.crypto.crypto_fetcher import fetch_all_exchange_prices
from bot.services.crypto.crypto_rates import format_full_crypto_market_alert
from bot.services.crypto.doge import verify_and_credit_doge_invoice, verify_doge_transaction
from bot.services.crypto.sol import verify_and_credit_sol_invoice, verify_sol_transaction
from bot.services.crypto.tx_inspector import detect_tx_network, inspect_blockchain_transaction
from bot.web.cache import FastCache
from bot.web.server import create_web_app
from tests.test_tma_web import generate_valid_init_data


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
async def test_bnb_doge_sol_onchain_verifiers_and_credits(session_factory) -> None:
    bnb_wallet = "0x3333333333333333333333333333333333333333"
    doge_wallet = "DH5yaieqoZN36fDVciNyRueRGvGLR3mr7L"
    sol_wallet = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"

    bnb_hash = "0x" + ("1a" * 32)
    doge_hash = "2b" * 32
    sol_sig = "5" * 88

    # 1. BNB via EVM JSON-RPC
    bnb_wei = int(0.00251 * 1e18)
    now_sec = int(time.time())
    now_iso = datetime.fromtimestamp(now_sec, tz=timezone.utc).isoformat()

    class _BscSession:
        def post(self, _url, json=None, **_kwargs):
            method = (json or {}).get("method")
            if method == "eth_getTransactionByHash":
                return _FakeHttpResponse(200, {
                    "result": {"from": "0x9999", "to": bnb_wallet.upper(), "value": hex(bnb_wei)}
                })
            if method == "eth_getTransactionReceipt":
                return _FakeHttpResponse(200, {"result": {"status": "0x1", "blockNumber": "0x20"}})
            return _FakeHttpResponse(200, {"result": {"timestamp": hex(now_sec)}})

    @asynccontextmanager
    async def _bsc_ctx(*_args, **_kwargs):
        yield _BscSession()

    with patch("bot.services.crypto.evm.shared_http_session", _bsc_ctx):
        ok, msg, got_wei = await verify_bnb_transaction(bnb_hash, bnb_wallet, bnb_wei)
        assert ok is True, msg
        assert got_wei == bnb_wei

    # 2. DOGE via BlockCypher UTXO outputs (matches only destination output, skips change output)
    doge_koinu = 12_3456_0000

    class _DogeSession:
        def get(self, url, **_kwargs):
            if "blockcypher" in url:
                return _FakeHttpResponse(200, {
                    "hash": doge_hash,
                    "confirmations": 3,
                    "received": now_iso,
                    "inputs": [{"addresses": ["DChangeSender"]}],
                    "outputs": [
                        {"addresses": ["DChangeSender"], "value": 50_0000_0000},
                        {"addresses": [doge_wallet], "value": doge_koinu},
                    ],
                })
            return _FakeHttpResponse(404, {})

    @asynccontextmanager
    async def _doge_ctx(*_args, **_kwargs):
        yield _DogeSession()

    with patch("bot.services.crypto.doge.shared_http_session", _doge_ctx):
        ok, msg, got_koinu = await verify_doge_transaction(doge_hash, doge_wallet, doge_koinu)
        assert ok is True, msg
        assert got_koinu == doge_koinu

    # 3. SOL via Solana jsonParsed RPC
    sol_lamports = 25_001_000

    class _SolSession:
        def post(self, _url, **_kwargs):
            return _FakeHttpResponse(200, {
                "result": {
                    "blockTime": now_sec,
                    "meta": {"err": None, "preBalances": [100_000_000, 0], "postBalances": [74_994_000, sol_lamports]},
                    "transaction": {
                        "message": {
                            "accountKeys": [{"pubkey": "SenderPubkey111"}, {"pubkey": sol_wallet}],
                            "instructions": [
                                {
                                    "program": "system",
                                    "parsed": {
                                        "type": "transfer",
                                        "info": {
                                            "source": "SenderPubkey111",
                                            "destination": sol_wallet,
                                            "lamports": sol_lamports,
                                        },
                                    },
                                }
                            ],
                        }
                    },
                }
            })

    @asynccontextmanager
    async def _sol_ctx(*_args, **_kwargs):
        yield _SolSession()

    with patch("bot.services.crypto.sol.shared_http_session", _sol_ctx):
        ok, msg, got_lamp = await verify_sol_transaction(sol_sig, sol_wallet, sol_lamports)
        assert ok is True, msg
        assert got_lamp == sol_lamports

    # 4. Verify atomic invoice crediting & anti-replay across all 3 coins
    tg_id = 920001
    async with session_factory() as session:
        session.add_all([User(telegram_id=tg_id, username="c5", full_name="Crypto5"), Wallet(telegram_id=tg_id, balance=0)])
        await session.flush()
        repo = CryptoRepository(session)
        inv_bnb = await repo.create_invoice(tg_id, 100_000, "0.00251", bnb_wei, bnb_wallet, currency="BNB")
        inv_doge = await repo.create_invoice(tg_id, 200_000, "12.3456", doge_koinu, doge_wallet, currency="DOGE")
        inv_sol = await repo.create_invoice(tg_id, 300_000, "0.02500", sol_lamports, sol_wallet, currency="SOL")
        await session.commit()

        with patch("bot.services.crypto.evm.shared_http_session", _bsc_ctx), \
             patch("bot.services.crypto.doge.shared_http_session", _doge_ctx), \
             patch("bot.services.crypto.sol.shared_http_session", _sol_ctx):
            ok1, bal1, _ = await verify_and_credit_bnb_invoice(session, inv_bnb, bnb_hash, notify=False)
            assert ok1 and bal1 == 100_000
            ok2, bal2, _ = await verify_and_credit_doge_invoice(session, inv_doge, doge_hash, notify=False)
            assert ok2 and bal2 == 300_000
            ok3, bal3, _ = await verify_and_credit_sol_invoice(session, inv_sol, sol_sig, notify=False)
            assert ok3 and bal3 == 600_000
            # Replay prevention
            replay_inv = await repo.create_invoice(tg_id, 50_000, "0.00251", bnb_wei, bnb_wallet, currency="BNB")
            ok_replay, _, replay_msg = await verify_and_credit_bnb_invoice(session, replay_inv, bnb_hash, notify=False)
            assert ok_replay is False and "قبلاً" in replay_msg


@pytest.mark.anyio
async def test_tx_inspector_supports_bnb_doge_sol() -> None:
    sol_sig = "4" * 88
    assert detect_tx_network(sol_sig) == "SOL"
    assert detect_tx_network("0x" + ("ff" * 32)) == "POL"
    assert detect_tx_network("ee" * 32) == "TRX"

    bnb_hash = "0x" + ("7e" * 32)
    bnb_wallet = "0x4444444444444444444444444444444444444444"

    class _InspectorSession:
        def post(self, url, json=None, **_kwargs):
            # Return missing on polygon RPCs so auto mode falls back cleanly to BSC/BNB
            if "polygon" in url or "matic" in url:
                return _FakeHttpResponse(200, {"result": None})
            method = (json or {}).get("method")
            if method == "eth_getTransactionByHash":
                return _FakeHttpResponse(200, {"result": {"from": "0x888", "to": bnb_wallet, "value": hex(int(0.5 * 1e18))}})
            if method == "eth_getTransactionReceipt":
                return _FakeHttpResponse(200, {"result": {"status": "0x1", "blockNumber": "0x10"}})
            return _FakeHttpResponse(200, {"result": {"timestamp": "0x674b0000"}})

    @asynccontextmanager
    async def _insp_ctx(*_args, **_kwargs):
        yield _InspectorSession()

    with patch("bot.services.crypto.tx_inspector.shared_http_session", _insp_ctx):
        res_bnb = await inspect_blockchain_transaction(
            bnb_hash,
            network="auto",
            store_wallets={"POL": "0x9999", "BNB": bnb_wallet},
            rates_toman={"POL": 40_000, "BNB": 40_000_000},
        )
    assert res_bnb["found"] is True
    assert res_bnb["network"] == "BNB"
    assert res_bnb["matched_store_wallet"] is True
    assert res_bnb["approx_toman"] == 20_000_000
    assert "bscscan.com" in res_bnb["explorer_url"]


@pytest.mark.anyio
async def test_live_exchange_rates_and_market_alert_include_bnb_doge_sol() -> None:
    nobitex_payload = {
        "stats": {
            "usdt-rls": {"latest": "700000"},
            "gram-rls": {"latest": "3500000"},
            "trx-rls": {"latest": "180000"},
            "pol-rls": {"latest": "350000"},
            "bnb-rls": {"latest": "420000000"},
            "doge-rls": {"latest": "245000"},
            "sol-rls": {"latest": "140000000"},
        }
    }

    class _RateSession:
        def get(self, url, **_kwargs):
            if "nobitex.ir/market/stats" in url:
                return _FakeHttpResponse(200, nobitex_payload)
            if "api.binance.com" in url:
                if "BNBUSDT" in url:
                    return _FakeHttpResponse(200, {"price": "600.0"})
                if "DOGEUSDT" in url:
                    return _FakeHttpResponse(200, {"price": "0.35"})
                if "SOLUSDT" in url:
                    return _FakeHttpResponse(200, {"price": "200.0"})
            return _FakeHttpResponse(404, {})

    @asynccontextmanager
    async def _rate_ctx(*_args, **_kwargs):
        yield _RateSession()

    with patch("bot.services.crypto.crypto_fetcher.shared_http_session", _rate_ctx):
        prices = await fetch_all_exchange_prices(usdt_rate=70_000)

    assert prices["bnb"]["نوبیتکس"] == 42_000_000
    assert prices["doge"]["نوبیتکس"] == 24_500
    assert prices["sol"]["نوبیتکس"] == 14_000_000
    assert prices["best_bnb"][0] == 42_000_000
    assert prices["best_doge"][0] == 24_500
    assert prices["best_sol"][0] == 14_000_000

    store_stub = SimpleNamespace(
        ton_rate_toman=350_000,
        usdt_rate_toman=70_000,
        stars_rate_toman=1_000,
        eur_rate_toman=75_000,
        trx_rate_toman=18_000,
        pol_rate_toman=35_000,
        bnb_rate_toman=42_000_000,
        doge_rate_toman=24_500,
        sol_rate_toman=14_000_000,
    )
    msg_text, _ = format_full_crypto_market_alert(prices, store_stub, hour_str="14:00")
    assert "BNB" in msg_text and "DOGE" in msg_text and "SOL" in msg_text


@pytest.mark.anyio
async def test_phase5_web_settings_topup_and_verify_endpoints(session_factory) -> None:
    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    admin_id, user_id = 920010, 920011

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=admin_id, username="adm_p5", full_name="Admin"),
            User(telegram_id=user_id, username="usr_p5", full_name="User"),
            Wallet(telegram_id=user_id, balance=0),
        ])
        await session.commit()

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(TIMEZONE="Asia/Tehran", WEB_TRUSTED_ORIGINS=[], ADMIN_IDS=[admin_id], BOT_TOKEN=bot_token),
        cache=FastCache(),
    )
    admin_headers = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": admin_id, "username": "adm_p5"})}
    user_headers = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": user_id, "username": "usr_p5"})}

    sol_wallet = "7xKXtg2CW87d97TXJSDpbD5jBkheTqA83TZRuJosgAsU"
    bnb_wallet = "0x3333333333333333333333333333333333333333"
    doge_wallet = "DH5yaieqoZN36fDVciNyRueRGvGLR3mr7L"

    async with TestClient(TestServer(app)) as client:
        r_save = await client.post(
            "/api/admin/settings",
            headers=admin_headers,
            json={
                "bnb_enabled": True,
                "bnb_wallet_address": bnb_wallet,
                "bnb_rate_toman": 42_000_000,
                "doge_enabled": True,
                "doge_wallet_address": doge_wallet,
                "doge_rate_toman": 25_000,
                "sol_enabled": True,
                "sol_wallet_address": sol_wallet,
                "sol_rate_toman": 14_000_000,
            },
        )
        assert r_save.status == 200

        r_info = await client.get("/api/user/topup_info", headers=user_headers)
        assert r_info.status == 200
        info = await r_info.json()
        assert info["bnb_enabled"] is True and info["bnb_wallet_address"] == bnb_wallet
        assert info["doge_enabled"] is True and info["doge_wallet_address"] == doge_wallet
        assert info["sol_enabled"] is True and info["sol_wallet_address"] == sol_wallet

        # Create SOL invoice -> verify deep_link & verify endpoint
        r_sol = await client.post("/api/user/topup/sol", headers=user_headers, json={"amount": 140_000})
        assert r_sol.status == 200
        sol_data = await r_sol.json()
        assert sol_data["ok"] is True
        inv = sol_data["invoice"]
        assert inv["currency"] == "SOL"
        assert inv["deep_link"].startswith(f"solana:{sol_wallet}?amount=")

        # Active invoice returns SOL metadata cleanly
        r_act = await client.get("/api/user/topup/crypto/active", headers=user_headers)
        act_data = await r_act.json()
        assert act_data["has_active"] is True
        assert act_data["invoice"]["currency"] == "SOL"
        assert act_data["invoice"]["amount_sol"] == inv["amount_sol"]

        with patch(
            "bot.services.crypto.sol.verify_sol_transaction",
            AsyncMock(return_value=(True, "SUCCESS", int(inv["lamports"]))),
        ), patch("bot.services.crypto.sol.notify_sol_credit", AsyncMock()):
            r_ver = await client.post(
                "/api/user/topup/sol/verify",
                headers=user_headers,
                json={"invoice_id": inv["id"], "tx_hash": "5" * 88},
            )
            assert r_ver.status == 200
            ver_data = await r_ver.json()
            assert ver_data["ok"] is True and ver_data["paid"] is True and ver_data["new_balance"] == 140_000


def test_phase5_ui_icons_and_contracts() -> None:
    for icon_name in ("bnb.svg", "doge.svg", "sol.svg"):
        p = Path(f"bot/web/static/img/icons/{icon_name}")
        assert p.is_file() and "<svg" in p.read_text(encoding="utf-8")

    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    for el_id in ("settingBnbRate", "settingDogeRate", "settingSolRate", "settingBnbWallet", "settingDogeWallet", "settingSolWallet", "settingBnbSwitch", "settingDogeSwitch", "settingSolSwitch"):
        assert f'id="{el_id}"' in admin_html
    admin_finance_js = Path("bot/web/static/js/admin_finance.js").read_text(encoding="utf-8")
    admin_finance_modals = Path("bot/web/templates/partials/admin/plans_finance_modals.html").read_text(encoding="utf-8")
    assert 'id="txidNetworkPickerModal"' in admin_finance_modals
    for opt in ("id: 'BNB'", "id: 'DOGE'", "id: 'SOL'"):
        assert opt in admin_finance_js

    wallet_html = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    for el_id in ("topupMethodBnbBtn", "topupMethodDogeBtn", "topupMethodSolBtn", "topupBnbView", "topupDogeView", "topupSolView"):
        assert f'id="{el_id}"' in wallet_html

    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    assert "_EXTRA_CHAIN_CONFIGS" in wallet_js and "_payWithEvmMetaMask" in wallet_js
    assert "window.api.cancelCryptoInvoice(invId)" in wallet_js
