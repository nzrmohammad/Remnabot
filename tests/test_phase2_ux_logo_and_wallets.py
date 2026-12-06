"""Phase 2 regression tests: Red Packet UX & claims, Gift selector layout, Logo watermark/path, and TON/TRX/MetaMask wallets."""
from __future__ import annotations

import json
import urllib.parse
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiogram.types import FSInputFile
from aiohttp.test_utils import TestClient, TestServer

from bot.db.models import User, Wallet
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.services.invoice_service import send_invoice_to_telegram
from bot.web.cache import FastCache
from bot.web.server import create_web_app
from bot.web.user_topup_crypto import _encode_ton_comment_boc
from tests.test_tma_web import generate_valid_init_data


def _make_remnawave_mock() -> MagicMock:
    rm = MagicMock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[])
    rm.get_all_panel_users = AsyncMock(return_value=[])
    rm.get_nodes = AsyncMock(return_value=[])
    return rm


@pytest.mark.anyio
async def test_red_packet_history_includes_claimers_and_api_returns_claims(session_factory) -> None:
    from bot.services.engagement_service import (
        claim_red_packet,
        create_red_packet,
        get_user_red_packets,
    )

    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    sender_id, c1_id, c2_id = 780100, 780101, 780102
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=sender_id, username="rp_sender", full_name="RP Sender"),
            User(telegram_id=c1_id, username="claimer_one", full_name="Claimer One"),
            User(telegram_id=c2_id, username="claimer_two", full_name="Claimer Two"),
            Wallet(telegram_id=sender_id, balance=200_000),
            Wallet(telegram_id=c1_id, balance=0),
            Wallet(telegram_id=c2_id, balance=0),
        ])
        await session.commit()

        created = await create_red_packet(
            session,
            sender_telegram_id=sender_id,
            sender_name="RP Sender",
            total_amount=30_000,
            max_claims=3,
            split_mode="EQUAL",
        )
        assert created["ok"] is True
        code = created["code"]

        cache = FastCache()
        res1 = await claim_red_packet(session, code=code, claimer_telegram_id=c1_id, cache=cache)
        res2 = await claim_red_packet(session, code=code, claimer_telegram_id=c2_id, cache=cache)
        assert res1["ok"] and res2["ok"]

        history = await get_user_red_packets(session, sender_id)
        assert len(history["sent"]) == 1
        claims = history["sent"][0]["claims"]
        assert len(claims) == 2
        assert {c["telegram_id"] for c in claims} == {c1_id, c2_id}
        assert {c["username"] for c in claims} == {"claimer_one", "claimer_two"}
        assert sum(int(c["amount"]) for c in claims) == 20_000

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(TIMEZONE="Asia/Tehran", WEB_TRUSTED_ORIGINS=[], ADMIN_IDS=[], BOT_TOKEN=bot_token),
        cache=FastCache(),
    )
    headers = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": sender_id, "username": "rp_sender"})}
    async with TestClient(TestServer(app)) as client:
        resp = await client.get("/api/user/red-packets", headers=headers)
        assert resp.status == 200
        payload = await resp.json()
        assert len(payload["red_packets"]["sent"][0]["claims"]) == 2


def test_red_packet_and_gift_selector_ui_contracts() -> None:
    engagement_js = Path("bot/web/static/js/engagement.js").read_text(encoding="utf-8")
    commerce_modals = Path("bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    gift_invoice_js = Path("bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8")

    # Red packet history unit order, copy icon on left, claimers expandable drawer, instant share flow
    assert "function _renderMoneyInlineParts(" in engagement_js
    assert "rp-claims-toggle-btn" in engagement_js
    assert "rpClaimsDrawer_" in engagement_js
    assert "giftCreatedShareTgBtn" in engagement_js
    assert "scrollIntoView" in engagement_js

    # Gift selector card: English name left (dir=ltr text-left) + Price right, preserving no truncate rule
    card_idx = commerce_modals.find('id="giftSelectedServiceCard"')
    assert card_idx != -1
    card_block = commerce_modals[card_idx:card_idx + 1400]
    assert 'id="giftSelectedServicePriceWrap"' in card_block
    assert 'dir="ltr"' in card_block
    assert '<div class="min-w-0 flex-1 text-left">' in card_block
    assert "truncate" not in card_block
    assert "انتخاب بسته اشتراک..." not in card_block
    assert "$('giftSelectedServicePriceUnit')" in gift_invoice_js
    assert "titleEl.removeAttribute('data-i18n')" in gift_invoice_js


@pytest.mark.anyio
async def test_store_logo_resolution_watermark_and_user_me(session_factory, tmp_path, monkeypatch) -> None:
    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    uid = 780200
    monkeypatch.chdir(tmp_path)
    upload_dir = tmp_path / "data" / "uploads"
    upload_dir.mkdir(parents=True)
    logo_file = upload_dir / "store_logo.png"
    logo_file.write_bytes(b"\x89PNG\r\n\x1a\n")

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    bot_mock.send_photo = AsyncMock()
    bot_mock.send_message = AsyncMock()

    inv_data = {
        "invoice_number": "INV-2026-1",
        "date_jalali": "1405/09/10",
        "time_jalali": "12:00",
        "buyer": {"name": "Alice", "telegram_id": uid},
        "item": {"title": "VIP 50GB", "traffic_text": "50 GB", "duration_text": "30 روز", "is_renewal": False},
        "payment": {
            "amount_toman_formatted": "150,000 تومان",
            "amount_rial_formatted": "1,500,000 ریال",
            "status": "پرداخت شده",
            "is_paid": True,
            "tracking_code": "TRK-1",
        },
        "seller": {"logo_url": "/media/uploads/store_logo.png?v=1"},
    }
    ok = await send_invoice_to_telegram(bot_mock, uid, inv_data)
    assert ok is True
    bot_mock.send_photo.assert_awaited_once()
    sent_photo = bot_mock.send_photo.call_args.kwargs["photo"]
    assert isinstance(sent_photo, FSInputFile)
    assert Path(sent_photo.path).resolve() == logo_file.resolve()

    async with session_factory() as s:
        s.add(User(telegram_id=uid, username="logo_user", full_name="Logo User"))
        s.add(Wallet(telegram_id=uid, balance=50_000))
        repo = AppSettingRepository(s)
        await repo.set("store_logo_url", "/media/uploads/store_logo.png")
        await repo.set("invoice_company_name", "LogoTest Shop")
        await s.commit()

    # Check UI watermark markup & canvas renderer hooks from project root
    proj_root = Path(__file__).resolve().parent.parent
    commerce_modals = (proj_root / "bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    gift_invoice_js = (proj_root / "bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8")
    assert 'id="invWatermarkLogo"' not in commerce_modals
    assert 'id="invSellerLogoImg"' in commerce_modals
    assert "_loadCanvasLogoImage" in gift_invoice_js
    assert "_prepareWatermarkCanvas" in gift_invoice_js
    assert "ctx.globalAlpha = wmCanvas ? 0.30 : 0.18;" in gift_invoice_js

    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(TIMEZONE="Asia/Tehran", WEB_TRUSTED_ORIGINS=[], ADMIN_IDS=[], BOT_TOKEN=bot_token),
        cache=FastCache(),
    )
    headers = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": uid, "username": "logo_user"})}
    async with TestClient(TestServer(app)) as client:
        me_resp = await client.get("/api/user/me", headers=headers)
        assert me_resp.status == 200
        me_json = await me_resp.json()
        assert me_json["data"]["store_logo_url"] == "/media/uploads/store_logo.png"
        assert me_json["data"]["store_name"] == "LogoTest Shop"

        manifest_resp = await client.get("/tonconnect-manifest.json")
        assert manifest_resp.status == 200
        assert manifest_resp.headers.get("Access-Control-Allow-Origin") == "*"
        manifest_json = await manifest_resp.json()
        assert manifest_json["name"] == "LogoTest Shop"
        assert manifest_json["iconUrl"].endswith("/media/uploads/store_logo.png")


@pytest.mark.anyio
async def test_ton_comment_boc_and_tonconnect_wallets_and_metamask(session_factory) -> None:
    # Known standard TL-B vector for UTF-8 comment cell BoC
    assert _encode_ton_comment_boc("Hello, TON!") == "te6cckEBAQEAEQAAHgAAAABIZWxsbywgVE9OIb7WCx4="
    assert _encode_ton_comment_boc("") == ""

    vendor_sdk = Path("bot/web/static/js/vendor/tonconnect-sdk.min.js")
    assert vendor_sdk.is_file() and vendor_sdk.stat().st_size > 100_000

    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    assert "function ensureTonConnectSdk()" in wallet_js
    assert "/tonconnect-manifest.json" in wallet_js
    assert "/api/user/topup/ton/wallets" in wallet_js
    assert "window.api.submitTonConnectInvoice" in wallet_js
    assert "payload: inv.comment_boc" in wallet_js
    assert "https://metamask.app.link/send/${toAddress}@137?value=${encodeURIComponent(safeWeiDec)}" in wallet_js

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(TIMEZONE="Asia/Tehran", WEB_TRUSTED_ORIGINS=[], ADMIN_IDS=[], BOT_TOKEN="123456789:ABCdef"),
        cache=FastCache(),
    )
    with patch("bot.services.http_client.shared_http_session", side_effect=RuntimeError("offline")):
        async with TestClient(TestServer(app)) as client:
            resp = await client.get("/api/user/topup/ton/wallets")
            assert resp.status == 200
            wallets = await resp.json()
            assert isinstance(wallets, list) and len(wallets) >= 1
            tg_money = next(w for w in wallets if w["app_name"] == "telegram")
            assert tg_money["universal_url"] == "https://t.me/sendgrams"
            assert tg_money["deepLink"] == "tg://sendgrams"
            assert any(b.get("type") == "js" and b.get("key") == "telegram" for b in tg_money["bridge"])
            assert any(b.get("type") == "sse" and b.get("url") == "https://tonbridge.telegram.org" for b in tg_money["bridge"])

            tg_wallet = next(w for w in wallets if w["app_name"] == "telegram-wallet")
            assert tg_wallet["universal_url"] == "https://t.me/walt?attach=wallet"
            assert tg_wallet["bridge"][0]["url"] == "https://walletbot.me/tonconnect-bridge/bridge"

            # SVG store logos must fall back to tonconnect-icon.png for wallet manifest compatibility
            async with session_factory() as sess:
                srepo = AppSettingRepository(sess)
                await srepo.set("store_logo_url", "/static/img/custom.svg")
                await sess.commit()
            try:
                from bot.services.app_settings import invalidate_store_settings_cache
                invalidate_store_settings_cache()
            except Exception:
                pass
            svg_manifest = await client.get(
                "/tonconnect-manifest.json",
                headers={"X-Forwarded-Host": "panel.example.com"},
            )
            assert svg_manifest.status == 200
            svg_json = await svg_manifest.json()
            assert svg_json["url"] == "https://panel.example.com"
            assert svg_json["iconUrl"] == "https://panel.example.com/static/img/tonconnect-icon.png"


@pytest.mark.anyio
async def test_tronlink_redirect_chain_id_and_bridge_js(session_factory) -> None:
    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=_make_remnawave_mock(),
        settings=SimpleNamespace(TIMEZONE="Asia/Tehran", WEB_TRUSTED_ORIGINS=[], ADMIN_IDS=[], BOT_TOKEN="123456789:ABCdef"),
        cache=FastCache(),
    )
    trx_addr = "T9yD14Nj9j7xAB4dbGeiX9h8unkKHxuWwb"
    async with TestClient(TestServer(app)) as client:
        resp = await client.get(f"/api/user/topup/trx/redirect?address={trx_addr}&amount=12.5")
        assert resp.status == 200
        body = await resp.text()
        assert "btn-copy-bridge" in body
        assert f'data-fallback="tron:{trx_addr}?amount=12.5"' in body
        assert "<script>" not in body

        encoded = body.split("tronlinkoutside://pull.activity?param=", 1)[1].split('"', 1)[0]
        param_obj = json.loads(urllib.parse.unquote(encoded))
        assert param_obj["chainId"] == "0x2b6653dc"
        assert param_obj["to"] == trx_addr
        assert param_obj["amount"] == "12.5"

    bridge_js = Path("bot/web/static/js/bridge.js").read_text(encoding="utf-8")
    assert ".btn-copy-bridge" in bridge_js
    assert "a[data-fallback]" in bridge_js
