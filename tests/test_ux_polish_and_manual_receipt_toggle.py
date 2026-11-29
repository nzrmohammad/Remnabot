"""Regression tests for card_manual_receipt_enabled, topup accordion/warning, and EN/FA UX polish."""
from __future__ import annotations

import base64
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import make_mocked_request

from bot.db.models import User


@pytest.mark.anyio
async def test_admin_manual_receipt_toggle_roundtrip_and_user_gates(session_factory):
    """Ensure card_manual_receipt_enabled persists in admin API and gates WebApp card topup."""
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.app_settings import get_store_settings
    from bot.web.admin_settings_api import get_admin_settings, post_admin_settings
    from bot.web.cache import FastCache
    from bot.web.user_topup import get_user_topup_info, post_user_topup_card

    async with session_factory() as session:
        repo = AppSettingRepository(session)
        await repo.set("card_enabled", "1")
        await repo.set("card_number", "6219861912345678")
        await repo.set("card_holder", "Ali Rezaei")
        await repo.set("card_auto_enabled", "1")
        await repo.set("card_require_phone_verification", "0")
        session.add(User(telegram_id=777111, username="test_card_user", full_name="Test Card", language="fa"))
        await session.commit()

        s_default = await get_store_settings(session)
        assert s_default.card_manual_receipt_enabled is True

    app = {
        "bot_token": "123:abc",
        "admin_ids": [999],
        "is_dev": True,
        "session_factory": session_factory,
        "cache": FastCache(redis_client=None),
        "settings": MagicMock(
            MIN_TOPUP=10000,
            MAX_TOPUP=50000000,
            TOPUP_MAX_AMOUNT=50000000,
            USDT_RATE_TOMAN=75000,
            TON_RATE_TOMAN=500000,
            TON_WALLET_ADDRESS="",
            TRX_ENABLED=False,
            TRX_WALLET_ADDRESS="",
            TRX_RATE_TOMAN=0,
            POL_ENABLED=False,
            POL_WALLET_ADDRESS="",
            POL_RATE_TOMAN=0,
            CRYPTO_ENABLED=False,
            TIMEZONE="Asia/Tehran",
            STARS_RATE_TOMAN=1500,
            CARD_AUTO_ENABLED=False,
            SMS_WEBHOOK_SECRET="",
            SMS_FORWARDER_APP="auto",
            BOT_USERNAME="test_bot",
        ),
        "bot": None,
    }

    # Disable manual card receipt via admin POST API
    req_post = make_mocked_request("POST", "/api/admin/settings?user_id=999", app=app)
    req_post.json = AsyncMock(return_value={"card_manual_receipt_enabled": False})
    resp_post = await post_admin_settings(req_post)
    assert resp_post.status == 200

    req_get_admin = make_mocked_request("GET", "/api/admin/settings?user_id=999", app=app)
    resp_get_admin = await get_admin_settings(req_get_admin)
    assert resp_get_admin.status == 200
    assert json.loads(resp_get_admin.text)["settings"]["card_manual_receipt_enabled"] is False

    # User topup info keeps card_enabled True while card_auto_enabled is True, and reports card_manual_receipt_enabled=False
    req_info = make_mocked_request("GET", "/api/user/topup-info?user_id=777111&refresh=1", app=app)
    resp_info = await get_user_topup_info(req_info)
    assert resp_info.status == 200
    info_data = json.loads(resp_info.text)
    assert info_data["card_manual_receipt_enabled"] is False
    assert info_data["card_auto_enabled"] is True
    assert info_data["card_enabled"] is True

    # Manual receipt POST must be rejected with 400
    tiny_png = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 32).decode()
    req_card = make_mocked_request("POST", "/api/user/topup/card?user_id=777111", app=app)
    req_card.json = AsyncMock(return_value={"amount": 50000, "receipt_text": "1234", "receipt_image": tiny_png})
    resp_card = await post_user_topup_card(req_card)
    assert resp_card.status == 400
    assert json.loads(resp_card.text)["error"] == "manual_receipt_disabled"

    # When both card_auto_enabled and card_manual_receipt_enabled are False, card_enabled becomes False
    req_post2 = make_mocked_request("POST", "/api/admin/settings?user_id=999", app=app)
    req_post2.json = AsyncMock(return_value={"card_auto_enabled": False, "card_manual_receipt_enabled": False})
    await post_admin_settings(req_post2)

    req_info2 = make_mocked_request("GET", "/api/user/topup-info?user_id=777111&refresh=1", app=app)
    resp_info2 = await get_user_topup_info(req_info2)
    info_data2 = json.loads(resp_info2.text)
    assert info_data2["card_auto_enabled"] is False
    assert info_data2["card_manual_receipt_enabled"] is False
    assert info_data2["card_enabled"] is False


@pytest.mark.anyio
async def test_bot_wallet_manual_receipt_toggle_and_gateway_warning(session_factory, monkeypatch):
    """Ensure bot wallet handlers enforce card_manual_receipt_enabled and display gateway check notice."""
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.db.repositories.user_repo import UserRepository
    from bot.handlers.wallet import c2c_manual_receipt_callback, topup_preset_amount, topup_start

    rendered_texts: list[str] = []
    rendered_markups = []

    async def _fake_render_menu(bot, user, user_repo, text, reply_markup=None, **kwargs):
        rendered_texts.append(text)
        rendered_markups.append(reply_markup)

    monkeypatch.setattr("bot.handlers.wallet.render_menu", _fake_render_menu)

    async with session_factory() as session:
        repo = AppSettingRepository(session)
        await repo.set("card_enabled", "1")
        await repo.set("card_number", "6219861912345678")
        await repo.set("card_auto_enabled", "0")
        await repo.set("card_manual_receipt_enabled", "0")
        await repo.set("crypto_enabled", "1")
        await repo.set("ton_wallet_address", "EQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAM9c")
        await repo.set("ton_rate_toman", "500000")
        await repo.set("card_require_phone_verification", "0")
        session.add(User(telegram_id=888222, username="bot_card_usr", full_name="Bot Card", language="fa"))
        await session.commit()

        user_repo = UserRepository(session)
        bot = AsyncMock()
        state = AsyncMock()
        call = SimpleNamespace(
            from_user=SimpleNamespace(id=888222, username="bot_card_usr"),
            data="wallet:topup",
            answer=AsyncMock(),
        )
        await topup_start(call, bot, user_repo, session, state)

        assert rendered_texts
        assert "پیش از واریز" in rendered_texts[-1]
        cb_data_list = [btn.callback_data for row in rendered_markups[-1].inline_keyboard for btn in row]
        assert "wallet:method:ton" in cb_data_list
        assert "wallet:method:card" not in cb_data_list

        # Direct preset/manual callbacks must reject cleanly
        state.get_data = AsyncMock(return_value={"topup_method": "card"})
        preset_call = SimpleNamespace(
            from_user=SimpleNamespace(id=888222, username="bot_card_usr"),
            data="wallet:amt:50000",
            answer=AsyncMock(),
        )
        await topup_preset_amount(preset_call, bot, user_repo, session, state)
        assert preset_call.answer.call_args.kwargs.get("show_alert") is True

        manual_call = SimpleNamespace(
            from_user=SimpleNamespace(id=888222, username="bot_card_usr"),
            data="wallet:manual_receipt:test-uuid",
            answer=AsyncMock(),
        )
        await c2c_manual_receipt_callback(manual_call, bot, user_repo, session, state)
        assert manual_call.answer.call_args.kwargs.get("show_alert") is True


def test_frontend_ux_polish_contracts():
    """Verify Transfer arrow, Gift layout, Red Packet height, Topup accordion & gateway warning, and Admin toggle."""
    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    i18n_js = Path("bot/web/static/js/i18n.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    engagement_js = Path("bot/web/static/js/engagement.js").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    components_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    # 1. Wallet Transfer arrow points right in LTR
    assert app_html.count("ltr:rotate-180") >= 3

    # 2. Short HWID label & non-wrapping Kill All button
    assert "active_devices_hint: 'Connected devices (HWID):'" in i18n_js
    assert 'id="killAllBtn"' in app_html and "shrink-0 whitespace-nowrap" in app_html

    # 3. Gift Type grid prevents clipping and shows all 3 labels clearly
    gift_section = app_html[app_html.find('id="giftModal"'):app_html.find('id="giftBalanceSection"')]
    assert "grid grid-cols-2 gap-1.5" in gift_section
    assert "col-span-2" in gift_section
    assert "truncate" not in gift_section

    # 4. Greeting message placeholder removes example / e.g.
    gift_msg_line = [ln for ln in app_html.splitlines() if 'id="giftMessageInput"' in ln][0]
    assert "مثال" not in gift_msg_line
    assert "e.g." not in [ln for ln in i18n_js.splitlines() if "gift_note_ph:" in ln][0]

    # 5. Selected gift service plan card does not truncate with ellipsis
    svc_card = app_html[app_html.find('id="giftSelectedServiceCard"'):app_html.find('id="giftServiceSelect"')]
    assert "truncate" not in svc_card
    assert "انتخاب بسته اشتراک..." not in svc_card

    # 6. Sent Gifts History code remains left, Copy button right regardless of RTL/LTR
    sent_fn = app_js[app_js.find("async function loadGiftsHistory"):app_js.find("window.openGiftModal = openGiftModal")]
    assert 'dir="ltr"' in sent_fn
    assert sent_fn.find("btn-copy-gift-code") < sent_fn.find("btn-copy-gift-link")

    # 7. Red Packet slots input and split buttons share matched height
    rp_grid = app_html[app_html.find('id="giftRedPacketSection"'):app_html.find('id="giftDeliveryModelSection"')]
    assert rp_grid.count("h-[38px]") == 3
    assert "h-[38px]" in engagement_js

    # 8. Manual Card Top-up toggle sits outside cardAutoTopupContainer & manualCardTopupSection starts collapsed
    auto_end = app_html.find("<!-- Manual Card Details & Receipt Accordion Toggle")
    assert auto_end != -1
    auto_block = app_html[app_html.find('id="cardAutoTopupContainer"'):auto_end]
    assert 'id="manualReceiptToggleWrapper"' not in auto_block
    assert 'id="manualCardTopupSection" class="hidden space-y-2.5"' in app_html
    assert "syncManualReceiptVisibility" in wallet_js

    # 9. Pre-payment gateway verification warning present in Top-up modal & Admin toggle wired
    assert 'id="topupGatewayCheckWarning"' in app_html
    assert "topup_gateway_warn_title:" in i18n_js and "topup_gateway_warn_desc:" in i18n_js
    assert 'id="settingCardManualReceiptSwitch"' in admin_html
    assert "card_manual_receipt_enabled" in admin_settings_js

    # 10. CSS LTR rules fix placeholder and input direction for English mode
    assert 'html[dir="ltr"] input:not([dir="rtl"])' in components_css
