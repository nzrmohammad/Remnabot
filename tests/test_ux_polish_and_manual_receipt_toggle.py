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
    app_html = "\n".join([
        Path("bot/web/templates/app.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))),
    ])
    admin_html = "\n".join([
        Path("bot/web/templates/admin.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))),
    ])
    i18n_js = Path("bot/web/static/js/i18n.js").read_text(encoding="utf-8")
    app_js = "\n".join([
        Path("bot/web/static/js/app.js").read_text(encoding="utf-8"),
        Path("bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8"),
    ])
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

    # 11. Custom plan sliders adapt dir='ltr' in EN, unauthorized notice exists & shop.js checks squad_authorized
    assert "'customPlanGbSlider', 'customPlanDaysSlider', 'customPlanHwidSlider'" in i18n_js
    assert 'id="customPlanUnauthorizedNotice"' in app_html
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    assert "customSettings.squad_authorized === false" in shop_js
    assert "const sliderDir = _shopIsEn() ? 'ltr' : 'rtl'" in shop_js

    # 12. Admin settings general box holds Default Squad & Allowed Custom Plan Squad without separate header button
    general_box = admin_html[admin_html.find('id="settingsBoxSwitches"'):admin_html.find('id="settingsBoxCard"')]
    assert 'id="settingDefaultSquadUuid"' in general_box
    assert 'id="settingCustomPlanAllowedSquads"' in general_box
    assert "انتخاب از پنل" not in general_box
    assert "selectCustomPlanAllowedSquad" in admin_settings_js

    # 13. Admin Plans resolves real squad name cleanly instead of raw squad uuid prefix
    admin_plans_js = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")
    assert "اسکواد ${p.squad_uuid.slice(0, 8)}" not in admin_plans_js
    assert "renderAdminPlansList" in admin_plans_js and "p.squad_name" in admin_plans_js

    # 14. Direct Money Transfer Note has Optional badge on end side; Choose Gift Subscription puts Plan left / Price right in EN
    wallet_modals_html = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    transfer_modal = wallet_modals_html[wallet_modals_html.find('id="walletTransferModal"'):]
    assert 'data-i18n="transfer_note_lbl"' in transfer_modal and 'data-i18n="optional_badge"' in transfer_modal
    assert "transfer_note_lbl: 'Note:'" in i18n_js
    assert "${isEn ? `${infoHtml}${priceHtml}` : `${priceHtml}${infoHtml}`}" in app_js

    # 15. Select Active Account uses logical text-start container without leading whitespace or right-shifted num-bidi
    acc_section = app_js[app_js.find("switchAccountList.innerHTML"):app_js.find("document.querySelectorAll('.select-acc-item')")]
    assert "text-right flex" not in acc_section
    assert '<div class="text-[11px] t-muted mt-0.5 text-start"><span class="font-sans num-bidi" dir="ltr">${usedStr} / ${totalStr}</span></div>' in acc_section


@pytest.mark.anyio
async def test_custom_plan_squad_access_restriction_across_me_shop_bot_and_admin_plans(session_factory):
    """Custom Plan restricts access to users belonging to allowed squad, and admin plans API includes squad_name."""
    from bot.db.models import AppSetting, Service, Wallet
    from bot.handlers.custom_plan import custom_plan_entry
    from bot.services.app_settings import is_account_authorized_for_custom_plan
    from bot.web.admin_plans import get_admin_plans
    from bot.web.cache import FastCache
    from bot.web.routes_user import get_user_me
    from bot.web.user_shop import post_user_custom_plan_purchase

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=91001, username="vip_sq_user", full_name="VIP User", language="en"),
            User(telegram_id=91002, username="other_sq_user", full_name="Other User", language="fa"),
            Wallet(telegram_id=91001, balance=500_000),
            Wallet(telegram_id=91002, balance=500_000),
            AppSetting(key="custom_plan_enabled", value="1"),
            AppSetting(key="custom_plan_price_per_gb", value="2000"),
            AppSetting(key="custom_plan_price_per_day", value="500"),
            AppSetting(key="custom_plan_base_price", value="0"),
            AppSetting(key="custom_plan_allowed_squads", value="sq-vip-only"),
            Service(name="Plan Alpha", price=50000, traffic_gb=20, duration_days=30, squad_uuid="sq-vip-only", is_active=True),
        ])
        await session.commit()

    assert is_account_authorized_for_custom_plan(
        {"activeInternalSquads": [{"uuid": "sq-vip-only", "name": "VIP"}]},
        SimpleNamespace(custom_plan_allowed_squads="sq-vip-only"),
    ) is True
    assert is_account_authorized_for_custom_plan(
        {"activeInternalSquads": [{"uuid": "sq-basic", "name": "Basic"}]},
        SimpleNamespace(custom_plan_allowed_squads="sq-vip-only"),
    ) is False

    vip_acc = [{"id": 11, "uuid": "u-vip", "username": "vip_u", "status": "ACTIVE", "activeInternalSquads": [{"uuid": "sq-vip-only", "name": "VIP Only"}]}]
    other_acc = [{"id": 12, "uuid": "u-other", "username": "oth_u", "status": "ACTIVE", "activeInternalSquads": [{"uuid": "sq-basic", "name": "Basic"}]}]

    remna = MagicMock()
    remna.get_nodes = AsyncMock(return_value=[])
    remna.get_internal_squads = AsyncMock(return_value=[{"uuid": "sq-vip-only", "name": "VIP Only"}])
    remna.get_user_hwid_devices = AsyncMock(return_value=[])
    remna.get_user_usage_by_range = AsyncMock(return_value=[])

    async def _get_users(tg_id: int):
        return vip_acc if int(tg_id) == 91001 else other_acc

    remna.get_users_by_telegram_id = AsyncMock(side_effect=_get_users)

    app = {
        "bot_token": "123:abc",
        "admin_ids": [999],
        "is_dev": True,
        "session_factory": session_factory,
        "cache": FastCache(redis_client=None),
        "remnawave": remna,
        "settings": MagicMock(
            TIMEZONE="Asia/Tehran",
            ADMIN_TOPIC_ERRORS=None,
            ADMIN_TOPIC_ORDERS=None,
            ADMIN_TOPIC_ALERTS=None,
            ADMIN_TOPIC_TOPUPS=None,
            ADMIN_TOPIC_CRYPTO=None,
            ADMIN_TOPIC_BACKUPS=None,
            ADMIN_TOPIC_REPORTS=None,
            ADMIN_TOPIC_NODES=None,
            ADMIN_TOPIC_SUPPORT=None,
            ADMIN_TOPIC_SMS_MANUAL=None,
            ADMIN_TOPIC_SMS_LOGS=None,
        ),
        "bot": None,
    }

    # 1. /api/me grants squad_authorized=True to VIP user and False to Basic user
    req_vip = make_mocked_request("GET", "/api/me?user_id=91001&refresh=1", app=app)
    resp_vip = await get_user_me(req_vip)
    assert json.loads(resp_vip.text)["data"]["custom_plan_settings"]["squad_authorized"] is True

    req_oth = make_mocked_request("GET", "/api/me?user_id=91002&refresh=1", app=app)
    resp_oth = await get_user_me(req_oth)
    assert json.loads(resp_oth.text)["data"]["custom_plan_settings"]["squad_authorized"] is False

    # 2. Unauthorized user blocked from custom plan purchase (403)
    req_buy = make_mocked_request("POST", "/api/user/custom-plan/purchase?user_id=91002", app=app)
    req_buy.json = AsyncMock(return_value={"traffic_gb": 10, "duration_days": 30, "hwid_limit": 1, "create_new": True})
    resp_buy = await post_user_custom_plan_purchase(req_buy)
    assert resp_buy.status == 403
    assert json.loads(resp_buy.text)["error"] == "custom_plan_unauthorized"

    # 3. Bot handler blocks unauthorized user cleanly
    from bot.db.repositories.user_repo import UserRepository
    async with session_factory() as session:
        user_repo = UserRepository(session)
        bot = AsyncMock()
        state = AsyncMock()
        call_unauth = SimpleNamespace(
            from_user=SimpleNamespace(id=91002, username="other_sq_user"),
            data="shop:custom_plan",
            answer=AsyncMock(),
        )
        await custom_plan_entry(call_unauth, bot, user_repo, session, state, remnawave=remna)
        assert call_unauth.answer.call_args.kwargs.get("show_alert") is True
        assert "مجاز" in call_unauth.answer.call_args.args[0]

    # 4. get_admin_plans includes resolved squad_name
    req_admin_plans = make_mocked_request("GET", "/api/admin/plans?user_id=999", app=app)
    resp_admin_plans = await get_admin_plans(req_admin_plans)
    assert resp_admin_plans.status == 200
    plans = json.loads(resp_admin_plans.text)["plans"]
    assert plans[0]["squad_name"] == "VIP Only"
