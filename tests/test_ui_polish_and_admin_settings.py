import pytest
from aiohttp import web

from bot.services.app_settings import StoreSettings
from bot.services.loyalty import DEFAULT_LOYALTY_TIERS
from bot.web.admin_infra_api import get_admin_tools_check_host
from bot.web.user_shop import compute_custom_plan_price


def test_app_html_profile_card_order_and_arrow():
    from pathlib import Path

    html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )

    # 1. Identity box comes before profileLoyaltyCard
    idx_identity = html.find("userBoxIdentity")
    idx_loyalty = html.find("profileLoyaltyCard")
    assert idx_identity != -1, "userBoxIdentity not found"
    assert idx_loyalty != -1, "profileLoyaltyCard not found"
    assert idx_identity < idx_loyalty, "userBoxIdentity should be positioned before profileLoyaltyCard"

    # 2. Inward arrow ▶ in loyalty card CTA
    assert "▶</span>" in html

    # 3. Loyalty tiers list container padding & right scrollbar
    assert 'id="loyaltyModalTiersList" class="space-y-2 max-h-72 overflow-y-auto custom-scroll scroll-right px-1.5 py-1"' in html

    # 4. Diamond tier light theme contrast
    assert 'id="loyaltyTierCard_diamond"' in html
    assert 'text-amber-600 dark:text-amber-300' in html

    # 5. Graphical bank card component in app.html
    assert 'id="cardAutoGraphicBox"' in html
    assert 'class="card-graphic-box blu-card-perspective-box' in html


def test_loyalty_service_copy_and_english_pct():
    for tier in DEFAULT_LOYALTY_TIERS:
        if tier["id"] == "silver":
            assert tier["description"] == "3% تخفیف"
        elif tier["id"] == "gold":
            assert tier["description"] == "5% تخفیف"
        elif tier["id"] == "diamond":
            assert "15% تخفیف" in tier["description"]


def test_custom_plan_volume_discount_tiered_calculation():
    # Test tiered discounts with JSON configuration
    st = StoreSettings(
        card_number="",
        card_holder="",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
        custom_plan_price_per_gb=2000,
        custom_plan_price_per_day=500,
        custom_plan_base_price=10000,
        custom_plan_volume_tiers_json='[{"min_gb": 50, "max_gb": 99, "discount_percent": 15}, {"min_gb": 100, "max_gb": 999999, "discount_percent": 25}]',
    )

    # 40 GB: 0% discount
    raw, vol_pct, discounted = compute_custom_plan_price(40, 30, st)
    assert vol_pct == 0
    assert raw == discounted == (40 * 2000) + (30 * 500) + 10000

    # 60 GB: 15% discount on traffic
    raw, vol_pct, discounted = compute_custom_plan_price(60, 30, st)
    assert vol_pct == 15
    expected_traffic = int((60 * 2000) * 0.85)
    assert discounted == expected_traffic + (30 * 500) + 10000


@pytest.mark.anyio
async def test_admin_check_host_guarantees_iran_node():
    import asyncio
    import json
    from unittest.mock import AsyncMock, MagicMock

    app = web.Application()
    app["admin_id"] = 12345
    app["settings"] = None

    class _FakeResp:
        def __init__(self, payload):
            self.status = 200
            self._payload = payload

        async def json(self):
            return self._payload

    class _FakeCM:
        def __init__(self, payload):
            self._resp = _FakeResp(payload)

        async def __aenter__(self):
            return self._resp

        async def __aexit__(self, *args):
            return None

    class _FakeClientSession:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def get(self, url, **kwargs):
            if "check-result" in url:
                return _FakeCM({"de1.node.check-host.net": [[["OK", 0.012]]]})
            return _FakeCM({
                "request_id": "req-123",
                "nodes": {"de1.node.check-host.net": ["DE", "Germany", "Frankfurt"]},
            })

    fake_writer = MagicMock()
    fake_writer.close = MagicMock()
    fake_writer.wait_closed = AsyncMock()

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr("bot.web.routes_admin._check_admin", lambda r: {"id": 12345, "is_admin": True})
        mp.setattr("bot.web.admin_common._check_admin", lambda r: {"id": 12345, "is_admin": True})
        mp.setattr("aiohttp.ClientSession", _FakeClientSession)
        mp.setattr(asyncio, "sleep", AsyncMock())
        mp.setattr(asyncio, "open_connection", AsyncMock(return_value=(AsyncMock(), fake_writer)))

        req = MagicMock()
        req.method = "POST"
        req.app = app
        req.json = AsyncMock(return_value={"host": "1.1.1.1", "check_type": "ping", "max_nodes": 6})
        req.query = {}

        resp = await get_admin_tools_check_host(req)
        data = json.loads(resp.text)
        assert data["ok"] is True
        results = data.get("results", [])
        assert len(results) >= 2
        assert any(r.get("flag") == "🇮🇷" or "ایران" in r.get("node_name", "") for r in results)
        assert results[0].get("flag") == "🇮🇷"


def test_custom_plan_extra_device_settings_and_layout():
    """Verify custom plan extra device percent setting, 2x2 rate grid, and bank card side-by-side layout."""
    from pathlib import Path

    from bot.services.app_settings import StoreSettings
    from bot.web.user_shop import compute_custom_plan_price

    settings = StoreSettings(
        card_number="",
        card_holder="",
        topup_min_amount=10000,
        default_squad_uuid="",
        expiry_grace_days=3,
        expiry_remind_days="3",
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
        support_contact="",
        custom_plan_price_per_gb=2000,
        custom_plan_price_per_day=500,
        custom_plan_base_price=10000,
        custom_plan_extra_device_percent=20,
    )
    assert settings.custom_plan_extra_device_percent == 20

    # 1 user: no extra user cost
    raw1, vol1, base1 = compute_custom_plan_price(10, 30, settings, hwid_limit=1)
    # 2 users: +20%
    raw2, vol2, base2 = compute_custom_plan_price(10, 30, settings, hwid_limit=2)
    assert base2 > base1
    assert base2 == int(base1 * 1.20)

    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )

    # 2x2 grid in admin
    assert 'id="settingCustomPlanExtraDevicePercent"' in admin_html
    assert '3 Tiers' not in admin_html
    assert 'id="settingCustomPlanPricePerGb"' in admin_html
    assert 'id="settingCustomPlanPricePerDay"' in admin_html
    assert 'id="settingCustomPlanBasePrice"' in admin_html

    # Bank card template and color in grid
    assert 'قالب کارت بانکی:' in admin_html
    assert 'رنگ کارت بلوبانک:' in admin_html

    # app.html custom plan slider & breakdown
    assert 'تعداد کاربر:' in app_html
    assert 'id="customPlanHwidCostRow"' in app_html
    assert 'id="customPlanHwidCostDisplay"' in app_html

    # No hardcoded ?v=64.0
    assert '?v=64.0' not in admin_html
    assert '?v=64.0' not in app_html

    # High-Risk users modal padding & right scrollbar
    assert 'id="highRiskUsersModalList" class="space-y-2.5 flex-1 overflow-y-auto custom-scroll scroll-right max-h-[55vh] text-xs p-1.5"' in admin_html


def test_admin_settings_ux_upgrades_subtabs_search_sticky_and_validation():
    """Verify System Settings subtabs, search, sticky save bar, logical grouping, wallet checks & topic test."""
    from pathlib import Path

    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    api_js = Path("bot/web/static/js/api.js").read_text(encoding="utf-8")

    # 1. Subtabs & search bar
    for btn_id in (
        "subtabBtnSettingsGeneral",
        "subtabBtnSettingsFinance",
        "subtabBtnSettingsGrowth",
        "subtabBtnSettingsApps",
        "adminSettingsSearchInput",
        "adminSettingsSearchClearBtn",
        "adminSettingsSearchEmpty",
        "settingsStickySaveBar",
        "saveAllSettingsTopBtn",
        "settingsHeaderDirtyPill",
    ):
        assert f'id="{btn_id}"' in admin_html

    # 2. Logical separation: Support & Join Gate moved from Trial box to General switches box
    switches_box = admin_html[admin_html.find('id="settingsBoxSwitches"'):admin_html.find('id="settingsBoxCard"')]
    trial_box = admin_html[admin_html.find('id="settingsBoxTrial"'):admin_html.find('id="settingsBoxTopics"')]
    assert 'id="settingSupportDirectSwitch"' in switches_box
    assert 'id="settingJoinGateSwitch"' in switches_box
    assert 'id="settingSupportDirectSwitch"' not in trial_box
    assert 'id="settingJoinGateSwitch"' not in trial_box

    # 3. Live wallet validation slots & topic test buttons
    for w_id in ("Ton", "Trx", "Pol", "Bnb", "Doge", "Sol"):
        assert f'id="walletStatus_setting{w_id}Wallet"' in admin_html
    assert 'data-act="adminActions.testAdminTopic"' in admin_html

    # 4. JS wiring & API method
    for needle in ("switchSettingsSubtab", "filterAdminSettings", "testAdminTopic", "_WALLET_RULES", "_setSettingsDirty"):
        assert needle in admin_settings_js
    assert "testAdminTopic(" in api_js

    # 5. Follow-up UX polish: search padding, topic button right-of-input, no IPv6 sample / step count,
    # multi-image tutorial steps, scroll-right on modals, 1-line plan mode, baseline alignment, wheel & app showcase
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    users_modals = Path("bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")
    plans_modals = Path("bot/web/templates/partials/admin/plans_finance_modals.html").read_text(encoding="utf-8")
    account_modals = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    wheel_js = Path("bot/web/static/js/wheel.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")

    assert ".input-base.input-search-padded" in comp_css and "input-search-padded" in admin_html
    assert admin_html.find('data-args="[&quot;topups&quot;, &quot;settingTopicTopups&quot;]"') < admin_html.find('id="settingTopicTopups"')
    assert "نمونه IPv6" not in admin_html and "نمونه IPv6" not in admin_settings_js
    assert "مرحله)" not in admin_settings_js
    assert "_normalizeStepImages(" in admin_settings_js and "tut-step-images" in admin_settings_js
    for pane_id in ("hwidTabPane", "sessionsTabPane", "srhTabPane"):
        assert f'id="{pane_id}" class="flex-1 overflow-y-auto overflow-x-hidden min-w-0 max-h-[50vh] custom-scroll scroll-right' in users_modals
    assert 'id="planBadgePickerList" class="space-y-2.5 flex-1 overflow-y-auto custom-scroll scroll-right' in plans_modals
    assert "مقادیر اصلی بسته" not in plans_modals
    assert "whitespace-nowrap" in plans_modals[plans_modals.find('id="planTypeBtn-traffic"'):plans_modals.find('id="planTypeNotice"')]
    assert "شانس ${currentWheelMultiplier" not in wheel_js
    assert '<span data-i18n="showcase_tab_download">دانلود</span>' in account_modals
    assert "نسخه پیشنهادی:" not in app_js
    showcase_hdr = account_modals[account_modals.find('id="appShowcaseTitle"') - 120:account_modals.find('id="appShowcaseBadge"')]
    assert 'id="appShowcaseVersion"' in showcase_hdr

    # 6. Wheel spacing, short streak label, card-auto short badges, warning justify,
    # referral 2-line label, squad modals cleanup, speedtest continuous upload, Gregorian EN dates
    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    wheel_modals = Path("bot/web/templates/partials/app/wheel_modals.html").read_text(encoding="utf-8")
    wallet_modals = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    nodes_modals = Path("bot/web/templates/partials/admin/nodes_infra_modals.html").read_text(encoding="utf-8")
    tab_nodes = Path("bot/web/templates/partials/admin/tab_nodes.html").read_text(encoding="utf-8")
    admin_panel_js = Path("bot/web/static/js/admin_panel.js").read_text(encoding="utf-8")
    speedtest_js = Path("bot/web/static/js/speedtest.js").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")

    wheel_btn_block = app_html[app_html.find('id="openLuckyWheelBtn"'):app_html.find('id="openTutorialModalBtn"')]
    assert "text-start" in wheel_btn_block and "gap-2" in wheel_btn_block
    assert "text-right" not in wheel_btn_block
    assert "پیاپی:" in wheel_js and "زنجیره روزانه:" not in wheel_js
    assert "پیاپی: 1 روز" in wheel_modals
    assert 'leading-relaxed text-justify" data-i18n="topup_gateway_warn_desc"' in wallet_modals
    assert "کارت‌به‌کارت آنی و خودکار" not in wallet_modals and "تایید هوشمند پیامکی" not in wallet_modals
    tab_profile_html = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    assert "تعداد دعوت‌های موفق" not in tab_profile_html and "دعوت‌های موفق" in tab_profile_html
    assert "همه تعرفه‌های ربات" not in nodes_modals and "panelExtSquadUserUuids" not in nodes_modals
    assert "panelSquadPlanFilterSelect" not in admin_panel_js and "panelExtSquadUserUuids" not in admin_panel_js
    assert "(Subscription Settings)" not in tab_nodes and "تنظیمات سابسکریپشن پنل</b>" in tab_nodes
    assert "runContinuousWorker" in speedtest_js and "ackWindow" in speedtest_js
    assert "function formatLocalizedDate(" in utils_js


def test_english_gregorian_dates_helper_and_monthly_history():
    """Verify Gregorian months & expiry/invoice date fields are populated cleanly for English mode."""
    from datetime import datetime, timezone

    from bot.web.user_subscription_detail import _build_monthly_history

    now_dt = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)
    hist_en = _build_monthly_history([], now_dt, lang="en")
    assert hist_en[0]["full_name"] == "December 2026"
    assert hist_en[1]["full_name"] == "November 2026"
    hist_fa = _build_monthly_history([], now_dt, lang="fa")
    assert "آذر" in hist_fa[0]["full_name"]


@pytest.mark.anyio
async def test_admin_test_topic_endpoint(session_factory):
    """Verify /api/admin/settings/test-topic enforces admin auth and dispatches with explicit thread ID."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, MagicMock

    from aiohttp.test_utils import TestClient, TestServer

    from bot.web.cache import FastCache
    from bot.web.server import create_web_app
    from tests.test_tma_web import generate_valid_init_data

    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    admin_id, user_id = 920001, 920002

    bot_mock = MagicMock()
    bot_mock._me = SimpleNamespace(username="remnabot")
    bot_mock.send_message = AsyncMock(return_value=MagicMock(message_id=777))

    rm = MagicMock()
    rm.get_users_by_telegram_id = AsyncMock(return_value=[])
    rm.get_all_panel_users = AsyncMock(return_value=[])
    rm.get_nodes = AsyncMock(return_value=[])

    app = create_web_app(
        bot=bot_mock,
        session_factory=session_factory,
        remnawave=rm,
        settings=SimpleNamespace(
            TIMEZONE="Asia/Tehran",
            WEB_TRUSTED_ORIGINS=[],
            ADMIN_IDS=[admin_id],
            ADMIN_CHAT_ID=-1001234567890,
            BOT_TOKEN=bot_token,
        ),
        cache=FastCache(),
    )

    async with TestClient(TestServer(app)) as client:
        # Non-admin denied
        r_forbid = await client.post(
            "/api/admin/settings/test-topic",
            json={"kind": "topups", "topic_id": 42},
            headers={"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": user_id, "first_name": "User"})},
        )
        assert r_forbid.status == 403

        # Invalid kind rejected
        admin_hdr = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": admin_id, "first_name": "Admin"})}
        r_bad = await client.post(
            "/api/admin/settings/test-topic",
            json={"kind": "invalid_topic", "topic_id": 42},
            headers=admin_hdr,
        )
        assert r_bad.status == 400

        # Valid topic dispatches Telegram message to ADMIN_CHAT_ID with message_thread_id=42
        r_ok = await client.post(
            "/api/admin/settings/test-topic",
            json={"kind": "topups", "topic_id": "#42"},
            headers=admin_hdr,
        )
        assert r_ok.status == 200
        body = await r_ok.json()
        assert body["ok"] is True
        assert body["topic_id"] == 42
        bot_mock.send_message.assert_awaited_once()
        _, kwargs = bot_mock.send_message.await_args
        assert kwargs.get("message_thread_id") == 42
