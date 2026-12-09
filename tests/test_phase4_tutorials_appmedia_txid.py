"""Phase 4 regression tests: Visual Tutorials CMS, App Media Showcase & Lightbox, and Admin Blockchain TxID Verifier."""
from __future__ import annotations

import base64
import io
import json
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp.test_utils import TestClient, TestServer
from PIL import Image

from bot.db.models import CryptoInvoice, User
from bot.services.crypto.tx_inspector import (
    _ton_hash_candidates,
    detect_tx_network,
    extract_tx_id_from_input,
    format_ton_friendly_address,
    inspect_blockchain_transaction,
    normalize_ton_address_canonical,
)
from bot.web.cache import FastCache
from bot.web.server import create_web_app
from tests.test_tma_web import generate_valid_init_data


def _make_remnawave_mock() -> MagicMock:
    rm = MagicMock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[])
    rm.get_all_panel_users = AsyncMock(return_value=[])
    rm.get_nodes = AsyncMock(return_value=[])
    return rm


def _make_sample_png_data_uri(color: tuple[int, int, int] = (14, 165, 233)) -> str:
    img = Image.new("RGB", (64, 64), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


@pytest.mark.anyio
async def test_admin_media_upload_webp_and_delete_safety(session_factory, tmp_path) -> None:
    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    admin_id, user_id = 910001, 910002

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(
            TIMEZONE="Asia/Tehran",
            WEB_TRUSTED_ORIGINS=[],
            ADMIN_IDS=[admin_id],
            BOT_TOKEN=bot_token,
        ),
        cache=FastCache(),
    )
    app["uploads_dir"] = str(tmp_path)

    admin_headers = {
        "X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": admin_id, "username": "adm"})
    }
    user_headers = {
        "X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": user_id, "username": "usr"})
    }

    async with TestClient(TestServer(app)) as client:
        png_uri = _make_sample_png_data_uri()

        # Non-admin denied
        r_denied = await client.post(
            "/api/admin/media/upload",
            headers=user_headers,
            json={"image": png_uri, "scope": "tutorials"},
        )
        assert r_denied.status == 403

        # Admin upload converts to WebP with single-segment filename
        r_up = await client.post(
            "/api/admin/media/upload",
            headers=admin_headers,
            json={"image": png_uri, "scope": "tutorials"},
        )
        assert r_up.status == 200
        up_data = await r_up.json()
        assert up_data["ok"] is True
        url = up_data["url"]
        assert re.fullmatch(r"/media/uploads/tut_[0-9a-f]+\.webp", url)

        filename = url.rsplit("/", 1)[-1]
        saved_file = tmp_path / filename
        assert saved_file.is_file()
        raw = saved_file.read_bytes()
        assert raw[:4] == b"RIFF" and b"WEBP" in raw[:16]

        # Traversal delete attempt is safely rejected/ignored
        r_trav = await client.post(
            "/api/admin/media/delete",
            headers=admin_headers,
            json={"url": "/media/uploads/../tut_outside.webp"},
        )
        assert r_trav.status == 400 or (await r_trav.json()).get("removed") is False

        # Valid delete removes uploaded WebP file
        r_del = await client.post(
            "/api/admin/media/delete",
            headers=admin_headers,
            json={"url": url},
        )
        assert r_del.status == 200
        del_data = await r_del.json()
        assert del_data["ok"] is True
        assert del_data["removed"] is True
        assert not saved_file.exists()

        # Multipart binary upload (primary browser upload path) also stores lightweight WebP
        from aiohttp import FormData

        png_raw = base64.b64decode(png_uri.split("base64,", 1)[1])
        form = FormData()
        form.add_field("scope", "apps")
        form.add_field("file", png_raw, filename="shot.png", content_type="image/png")
        r_mp = await client.post("/api/admin/media/upload", headers=admin_headers, data=form)
        assert r_mp.status == 200
        mp_data = await r_mp.json()
        assert mp_data["ok"] is True
        assert re.fullmatch(r"/media/uploads/app_[0-9a-f]+\.webp", mp_data["url"])

        # Client error logging endpoint works for admins and denies non-admins
        r_err_denied = await client.post("/api/admin/client-error", headers=user_headers, json={"scope": "media", "detail": "test"})
        assert r_err_denied.status == 403
        r_err_ok = await client.post("/api/admin/client-error", headers=admin_headers, json={"scope": "media", "detail": "sample read failure"})
        assert r_err_ok.status == 200 and (await r_err_ok.json())["ok"] is True


@pytest.mark.anyio
async def test_visual_tutorials_and_app_media_roundtrip_to_user_me(session_factory) -> None:
    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    admin_id, user_id = 910010, 910011

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=admin_id, username="adm_round", full_name="Admin"),
            User(telegram_id=user_id, username="usr_round", full_name="User"),
        ])
        await session.commit()

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(
            TIMEZONE="Asia/Tehran",
            WEB_TRUSTED_ORIGINS=[],
            ADMIN_IDS=[admin_id],
            BOT_TOKEN=bot_token,
        ),
        cache=FastCache(),
    )

    admin_headers = {
        "X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": admin_id, "username": "adm_round"})
    }
    user_headers = {
        "X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": user_id, "username": "usr_round"})
    }

    tutorials_payload = [
        {
            "id": "tut_ipv6",
            "title": "فعال‌سازی IPv6 در اندروید",
            "os": "android",
            "category": "IPv6",
            "active": True,
            "steps": [
                {
                    "title": "تنظیم APN",
                    "desc": "پروتکل را روی IPv4/IPv6 بگذارید.",
                    "image": "/media/uploads/tut_abc123.webp",
                }
            ],
        }
    ]
    client_apps_payload = {
        "app_media": {
            "happ": {
                "screenshots": [{"url": "/media/uploads/app_xyz789.webp", "caption": "نمای اصلی"}],
                "guide_steps": ["لینک اشتراک را کپی کنید", "گزینه Import را بزنید"],
            }
        }
    }

    async with TestClient(TestServer(app)) as client:
        r_save = await client.post(
            "/api/admin/settings",
            headers=admin_headers,
            json={
                "visual_tutorials_json": json.dumps(tutorials_payload, ensure_ascii=False),
                "client_apps_json": json.dumps(client_apps_payload, ensure_ascii=False),
            },
        )
        assert r_save.status == 200
        assert (await r_save.json())["ok"] is True

        r_admin_get = await client.get("/api/admin/settings", headers=admin_headers)
        assert r_admin_get.status == 200
        admin_data = await r_admin_get.json()
        assert "IPv6" in admin_data["settings"]["visual_tutorials_json"]

        r_user = await client.get("/api/user/me", headers=user_headers)
        assert r_user.status == 200
        user_payload = await r_user.json()
        me = user_payload["data"]
        assert len(me["visual_tutorials"]) == 1
        assert me["visual_tutorials"][0]["id"] == "tut_ipv6"
        assert me["visual_tutorials"][0]["steps"][0]["image"] == "/media/uploads/tut_abc123.webp"

        override = json.loads(me["client_apps_override"])
        assert override["app_media"]["happ"]["screenshots"][0]["url"] == "/media/uploads/app_xyz789.webp"
        assert len(override["app_media"]["happ"]["guide_steps"]) == 2


def test_detect_tx_network_and_ton_address_canonicalization() -> None:
    pol_hash = "0x" + ("a1" * 32)
    trx_hash = "b2" * 32
    ton_hash = "AbCdEf+1234567890abcdef+1234567890abcdef12="

    assert detect_tx_network(pol_hash) == "POL"
    assert detect_tx_network(trx_hash) == "TRX"
    assert detect_tx_network(ton_hash) == "TON"

    raw_body = bytes([0x11, 0x00]) + bytes(range(32))
    friendly = base64.urlsafe_b64encode(raw_body + b"\x00\x00").decode("ascii")
    assert normalize_ton_address_canonical(friendly) == f"0:{bytes(range(32)).hex()}"
    assert normalize_ton_address_canonical(f"0:{bytes(range(32)).hex().upper()}") == f"0:{bytes(range(32)).hex()}"


@pytest.mark.anyio
async def test_inspect_pol_tx_and_admin_verify_crypto_tx_with_replay_check(session_factory) -> None:
    pol_hash = "0x" + ("cd" * 32)
    store_pol_wallet = "0x1111111111111111111111111111111111111111"

    class _FakeResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._payload = payload

        async def json(self):
            return self._payload

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    class _FakeSession:
        def post(self, _url, json=None, **_kwargs):
            method = (json or {}).get("method")
            if method == "eth_getTransactionByHash":
                return _FakeResp({
                    "result": {
                        "from": "0x2222222222222222222222222222222222222222",
                        "to": store_pol_wallet.upper(),
                        "value": hex(int(2.5 * 1e18)),
                    }
                })
            if method == "eth_getTransactionReceipt":
                return _FakeResp({"result": {"status": "0x1", "blockNumber": "0x10"}})
            return _FakeResp({"result": {"timestamp": "0x674b0000"}})

    @asynccontextmanager
    async def _fake_shared_session(*_args, **_kwargs):
        yield _FakeSession()

    with patch("bot.services.crypto.tx_inspector.shared_http_session", _fake_shared_session):
        inspected = await inspect_blockchain_transaction(
            pol_hash,
            network="auto",
            store_wallets={"POL": store_pol_wallet},
            rates_toman={"POL": 40_000},
        )

    assert inspected["found"] is True
    assert inspected["confirmed"] is True
    assert inspected["network"] == "POL"
    assert inspected["amount"] == pytest.approx(2.5)
    assert inspected["matched_store_wallet"] is True
    assert inspected["approx_toman"] == 100_000
    assert inspected["timestamp_iso"] is not None

    # Seed DB invoice to verify replay detection via /api/admin/crypto/verify-tx
    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    admin_id, payer_id = 910020, 910021
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=admin_id, username="adm_tx", full_name="Admin"),
            User(telegram_id=payer_id, username="payer_pol", full_name="Payer POL"),
            CryptoInvoice(
                telegram_id=payer_id,
                currency="POL",
                amount_ton="2.5",
                nanotons=int(2.5 * 1e18),
                amount_toman=100_000,
                pay_address=store_pol_wallet,
                comment="POL-1",
                status="paid",
                tx_hash=pol_hash,
                expires_at=datetime.now(timezone.utc),
            ),
        ])
        await session.commit()

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(
            TIMEZONE="Asia/Tehran",
            WEB_TRUSTED_ORIGINS=[],
            ADMIN_IDS=[admin_id],
            BOT_TOKEN=bot_token,
        ),
        cache=FastCache(),
    )

    admin_headers = {
        "X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": admin_id, "username": "adm_tx"})
    }
    user_headers = {
        "X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": payer_id, "username": "payer_pol"})
    }

    async with TestClient(TestServer(app)) as client:
        r_denied = await client.post(
            "/api/admin/crypto/verify-tx",
            headers=user_headers,
            json={"tx_id": pol_hash, "network": "auto"},
        )
        assert r_denied.status == 403

        with patch("bot.services.crypto.tx_inspector.inspect_blockchain_transaction", AsyncMock(return_value=inspected)):
            r_ok = await client.post(
                "/api/admin/crypto/verify-tx",
                headers=admin_headers,
                json={"tx_id": pol_hash, "network": "auto"},
            )
            assert r_ok.status == 200
            data = await r_ok.json()
            assert data["ok"] is True
            assert data["found"] is True
            assert data["already_used"] is True
            assert data["used_invoice"]["telegram_id"] == payer_id
            assert data["used_invoice"]["username"] == "payer_pol"
            assert data["used_invoice"]["amount_toman"] == 100_000
            assert data["used_invoice"]["status"] == "paid"


def test_phase4_ui_and_asset_wiring_contracts() -> None:
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    admin_ops_modals = Path("bot/web/templates/partials/admin/settings_ops_modals.html").read_text(encoding="utf-8")
    app_acc_modals = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    admin_finance_js = Path("bot/web/static/js/admin_finance.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    api_js = Path("bot/web/static/js/api.js").read_text(encoding="utf-8")

    admin_plans_modals = Path("bot/web/templates/partials/admin/plans_finance_modals.html").read_text(encoding="utf-8")
    commerce_modals = Path("bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    eng_js = Path("bot/web/static/js/engagement.js").read_text(encoding="utf-8")
    gift_js = Path("bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8")

    # Admin templates & JS
    for needle in ('id="settingsBoxVisualTutorials"', 'id="subtabBtnTxidVerifier"', 'id="subtabContentTxidVerifier"', 'id="txidVerifyNetworkBtn"'):
        assert needle in admin_html
    assert '<select id="txidVerifyNetwork"' not in admin_html
    assert 'id="txidNetworkPickerModal"' in admin_plans_modals
    for needle in ('id="adminAppMediaModal"', 'id="adminAppMediaFileInput"', 'id="adminAppMediaScreenshotsList"', 'id="adminAppMediaGuideInput"', 'id="adminTutorialOsModal"'):
        assert needle in admin_ops_modals

    # User templates & styles
    for needle in (
        'data-os="guides"',
        'id="appShowcaseModal"',
        'id="mediaLightboxModal"',
        'id="appShowcaseTab_screenshots"',
        'id="appShowcaseTab_guide"',
        'id="appShowcaseTab_download"',
        'mediaLightboxViewport',
        'setMediaLightboxZoom',
    ):
        assert needle in app_acc_modals
    assert "min-h-[380px]" not in commerce_modals

    for cls in (
        ".app-icon-has-media",
        ".app-media-badge",
        ".tutorial-step-thumb",
        ".app-showcase-thumb",
        ".step-num-badge",
        ".media-lightbox-backdrop",
        ".media-lightbox-img",
    ):
        assert cls in comp_css

    assert "uploadAdminMedia(" in api_js and "verifyAdminCryptoTx(" in api_js
    assert "verifyCryptoTx(" in admin_finance_js and "openTxidNetworkModal(" in admin_finance_js
    assert "openAppMediaModal(" in admin_settings_js and "addVisualTutorial(" in admin_settings_js
    assert "openVisualTutorialOsModal(" in admin_settings_js and "selectVisualTutorialCategory(" in admin_settings_js
    assert "<select class=\"tut-os-inp" not in admin_settings_js
    assert "trash.svg" in admin_settings_js
    assert "openAppShowcaseModal(" in app_js and "openMediaLightbox(" in app_js and "renderVisualGuidesTab(" in app_js
    assert "!compact && tIdx === 0" not in app_js
    assert "step-num-badge" in app_js
    assert "fmtTraffic(recGb, { html: false })" in eng_js
    assert "rp-claimer-row" in eng_js
    assert "_formatGiftPlanSpecsHtml(" in gift_js


@pytest.mark.anyio
async def test_ton_highload_event_resolution_url_extract_and_base64_candidates() -> None:
    root_hash = "e169363bb080b57693cddee896dc0a791378d68d0a2666e5f81fbe8ef03d372c"
    leaf_hash = "ffb0a3ce4e6e13e94dfc4ecf7f6100f1f64a782badfcc98bd96c68ee891820a6"
    cex_raw = "0:61b26c333345fdff5023ddd0965175983488e3d0900fa01ddeda25e256b3932a"
    dst_raw = "0:d15bc060430c214efa3f562f66de3d019afd8502657a52abb37502d23a96d672"

    extracted, hint = extract_tx_id_from_input(f"https://tonviewer.com/transaction/{root_hash}")
    assert extracted == root_hash and hint == "TON"
    assert detect_tx_network(f"https://tonviewer.com/transaction/{root_hash}") == "TON"

    leaf_b64 = base64.b64encode(bytes.fromhex(leaf_hash)).decode("ascii")
    assert leaf_hash in _ton_hash_candidates(leaf_b64)
    assert leaf_b64 in _ton_hash_candidates(leaf_hash)

    class _FakeResp:
        def __init__(self, status: int, payload: dict):
            self.status = status
            self._payload = payload

        async def json(self):
            return self._payload

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    class _FakeSession:
        def get(self, url, **_kwargs):
            if "/v2/events/" in url:
                return _FakeResp(
                    200,
                    {
                        "event_id": "e858c0a9293d63f07b40a78108f1620f75124fbd57333a9313fe401d536c0b98",
                        "timestamp": 1796810128,
                        "in_progress": False,
                        "actions": [
                            {
                                "type": "TonTransfer",
                                "status": "ok",
                                "TonTransfer": {
                                    "sender": {"address": cex_raw},
                                    "recipient": {"address": cex_raw},
                                    "amount": 21642507500,
                                },
                                "base_transactions": ["dd599576" * 8],
                            },
                            {
                                "type": "TonTransfer",
                                "status": "ok",
                                "TonTransfer": {
                                    "sender": {"address": cex_raw},
                                    "recipient": {"address": dst_raw},
                                    "amount": 21642507500,
                                    "comment": "PAY123",
                                },
                                "base_transactions": [leaf_hash],
                            },
                        ],
                    },
                )
            return _FakeResp(404, {})

    @asynccontextmanager
    async def _fake_shared(*_args, **_kwargs):
        yield _FakeSession()

    dst_uq = "UQDRW8BgQwwhTvo_Vi9m3j0Bmv2FAmV6UquzdQLSOpbWcg55"
    assert format_ton_friendly_address(dst_raw) == dst_uq
    assert normalize_ton_address_canonical(dst_uq) == dst_raw

    with patch("bot.services.crypto.tx_inspector.shared_http_session", _fake_shared):
        res = await inspect_blockchain_transaction(
            f"https://tonviewer.com/transaction/{root_hash}",
            network="auto",
            store_wallets={"TON": dst_uq},
            rates_toman={"TON": 400_000},
        )

    assert res["found"] is True and res["confirmed"] is True
    assert res["network"] == "TON"
    assert res["from_address"].startswith(("UQ", "EQ"))
    assert res["to_address"] == dst_uq
    assert res["matched_store_wallet"] is True
    assert res["tx_hash"] == leaf_hash
    assert res["comment"] == "PAY123"
    assert res["amount"] == pytest.approx(21.642508)


@pytest.mark.anyio
async def test_cross_chain_forensic_non_self_and_non_store_fallbacks() -> None:
    doge_hash = "d1" * 32
    trx_hash = "a2" * 32
    sol_sig = "5" * 88
    xlm_hash = "e3" * 32

    doge_summary = {
        "tx_hash": doge_hash,
        "confirmations": 3,
        "timestamp_ms": 1730000000000,
        "inputs": ["DChangeSender"],
        "outputs": [
            {"addresses": ["DChangeSender"], "koinu": 900_000_000},
            {"addresses": ["DActualReceiver"], "koinu": 250_000_000},
        ],
    }
    sol_tx = {
        "blockTime": 1730000000,
        "meta": {"err": None, "preBalances": [5_000_000_000, 0], "postBalances": [2_000_000_000, 3_000_000_000]},
        "transaction": {
            "message": {
                "accountKeys": ["SolSender", "SolOtherDst"],
                "instructions": [
                    {
                        "program": "system",
                        "parsed": {
                            "type": "transfer",
                            "info": {"source": "SolSender", "destination": "SolOtherDst", "lamports": 3_000_000_000},
                        },
                    }
                ],
            }
        },
    }
    xlm_bundle = {
        "tx": {"hash": xlm_hash, "successful": True, "source_account": "GXLM_SRC", "memo_type": "text", "memo": "M1"},
        "operations": [
            {"type": "payment", "asset_type": "native", "from": "GXLM_SRC", "to": "GXLM_OTHER", "amount": "12.5000000"}
        ],
    }

    class _FakeTrxResp:
        def __init__(self, payload: dict):
            self.status = 200
            self._payload = payload

        async def json(self):
            return self._payload

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return False

    class _FakeTrxSession:
        def post(self, *_args, **_kwargs):
            return _FakeTrxResp(
                {
                    "txID": trx_hash,
                    "ret": [{"contractRet": "SUCCESS"}],
                    "raw_data": {
                        "timestamp": 1730000000000,
                        "contract": [
                            {
                                "type": "TriggerSmartContract",
                                "parameter": {"value": {"owner_address": "41" + "11" * 20, "contract_address": "41" + "22" * 20}},
                            }
                        ],
                    },
                }
            )

        def get(self, *_args, **_kwargs):
            return _FakeTrxResp(
                {
                    "hash": trx_hash,
                    "contractRet": "SUCCESS",
                    "confirmed": True,
                    "timestamp": 1730000000000,
                    "ownerAddress": "TBatchSender",
                    "toAddress": "TBatchContract",
                    "amount": 0,
                    "internal_transactions": {
                        "k1": [{"from": "TBatchContract", "to": "TStoreWallet", "call_value": 15_000_000, "token_id": "_"}]
                    },
                }
            )

    @asynccontextmanager
    async def _fake_trx_ctx(*_args, **_kwargs):
        yield _FakeTrxSession()

    with patch("bot.services.crypto.tx_inspector._fetch_doge_tx_summary", AsyncMock(return_value=doge_summary)):
        res_doge = await inspect_blockchain_transaction(doge_hash, network="DOGE", store_wallets={"DOGE": "DOtherStore"})
    assert res_doge["to_address"] == "DActualReceiver"
    assert res_doge["amount"] == pytest.approx(2.5)
    assert res_doge["matched_store_wallet"] is False

    with patch("bot.services.crypto.tx_inspector.fetch_sol_tx_details", AsyncMock(return_value=sol_tx)):
        res_sol = await inspect_blockchain_transaction(sol_sig, network="SOL", store_wallets={"SOL": "SolStore"})
    assert res_sol["to_address"] == "SolOtherDst"
    assert res_sol["amount"] == pytest.approx(3.0)
    assert res_sol["matched_store_wallet"] is False

    with patch("bot.services.crypto.tx_inspector.fetch_xlm_tx_details", AsyncMock(return_value=xlm_bundle)):
        res_xlm = await inspect_blockchain_transaction(xlm_hash, network="XLM", store_wallets={"XLM": "GXLM_STORE"})
    assert res_xlm["to_address"] == "GXLM_OTHER"
    assert res_xlm["amount"] == pytest.approx(12.5)
    assert res_xlm["matched_store_wallet"] is False

    with patch("bot.services.crypto.tx_inspector.shared_http_session", _fake_trx_ctx):
        res_trx = await inspect_blockchain_transaction(trx_hash, network="TRX", store_wallets={"TRX": "TStoreWallet"})
    assert res_trx["amount"] == pytest.approx(15.0)
    assert res_trx["to_address"] == "TStoreWallet"
    assert res_trx["matched_store_wallet"] is True
