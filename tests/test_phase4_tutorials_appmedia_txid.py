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
    detect_tx_network,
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
