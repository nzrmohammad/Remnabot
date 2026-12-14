"""Regression tests for built-in privacy/leak check, DNS leak responder, and UI polish batch."""
from __future__ import annotations

import struct
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.web.server import create_web_app
from bot.web.user_privacy import _match_our_node
from scripts import dns_leak_responder as dlr
from tests.test_tma_web import generate_valid_init_data

ROOT = Path(__file__).resolve().parent.parent
BOT_TOKEN = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"


def _build_dns_query(domain: str, qtype: int = 1, qclass: int = 1, tx_id: int = 0x1234) -> bytes:
    header = struct.pack("!HHHHHH", tx_id, 0x0100, 1, 0, 0, 0)
    labels = b"".join(bytes([len(p)]) + p.encode("ascii") for p in domain.split(".")) + b"\x00"
    question = labels + struct.pack("!HH", qtype, qclass)
    return header + question


def test_dns_leak_responder_matches_token_and_refuses_open_relay(monkeypatch: pytest.MonkeyPatch) -> None:
    """Responder answers A record only for configured LEAK_DOMAIN + token and NXDOMAINs everything else."""
    dlr._HITS.clear()
    monkeypatch.setattr(dlr, "LEAK_DOMAIN", "leak.example.com")
    monkeypatch.setattr(dlr, "ANSWER_IP", "203.0.113.10")

    token = "0123456789abcdef0123"
    valid_query = _build_dns_query(f"a1.{token}.leak.example.com")
    reply = dlr._build_dns_reply(valid_query, "1.1.1.1")
    _, flags, _, ancount, _, _ = struct.unpack("!HHHHHH", reply[:12])
    assert (flags & 0x000F) == 0  # NOERROR
    assert ancount == 1
    assert token in dlr._HITS
    assert "1.1.1.1" in dlr._HITS[token]

    other_query = _build_dns_query("google.com")
    other_reply = dlr._build_dns_reply(other_query, "8.8.8.8")
    _, other_flags, _, other_ancount, _, _ = struct.unpack("!HHHHHH", other_reply[:12])
    assert (other_flags & 0x000F) == 3  # NXDOMAIN
    assert other_ancount == 0
    dlr._HITS.clear()


@pytest.mark.anyio
async def test_match_our_node_identifies_active_remnawave_node() -> None:
    """_match_our_node matches client IP to active Remnawave node address."""
    fake_rw = SimpleNamespace(
        get_nodes=AsyncMock(
            return_value=[
                {"name": "NL-01", "address": "45.87.41.10", "countryCode": "NL", "isDisabled": False},
                {"name": "DE-Disabled", "address": "45.87.41.11", "countryCode": "DE", "isDisabled": True},
            ]
        )
    )
    hit = await _match_our_node("45.87.41.10", remnawave=fake_rw, cache=None)
    assert hit["is_our_node"] is True
    assert hit["matched_node_name"] == "NL-01"
    assert hit["matched_country_code"] == "NL"

    disabled_hit = await _match_our_node("45.87.41.11", remnawave=fake_rw, cache=None)
    assert disabled_hit["is_our_node"] is False


@pytest.mark.anyio
async def test_privacy_check_and_dns_lookup_endpoints(monkeypatch: pytest.MonkeyPatch, session_factory) -> None:
    """GET /api/user/privacy-check and /dns/{token} require auth and enrich resolver leaks."""
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    fake_rw = SimpleNamespace(
        get_nodes=AsyncMock(
            return_value=[
                {"name": "DE-VIP", "address": "45.87.41.10", "countryCode": "DE", "isDisabled": False}
            ]
        )
    )
    settings = SimpleNamespace(
        BOT_TOKEN=BOT_TOKEN,
        ADMIN_IDS=[],
        WEBAPP_URL="https://webapp.example.com",
        DNS_LEAK_DOMAIN="leak.example.com",
        DNS_LEAK_LOCAL_URL="http://127.0.0.1:8053",
    )
    app = create_web_app(
        bot=SimpleNamespace(),
        session_factory=session_factory,
        remnawave=fake_rw,
        settings=settings,
    )
    init_data = generate_valid_init_data(BOT_TOKEN, {"id": 777001, "username": "tester"})
    headers = {"X-Telegram-Init-Data": init_data, "X-Forwarded-For": "45.87.41.10"}

    async def _fake_intel(ip_str: str, **_kw):
        if ip_str == "2.176.10.5":
            return {
                "ip": ip_str,
                "is_private": False,
                "country": "Iran",
                "country_code": "IR",
                "city": "Tehran",
                "isp": "TCI",
                "org": "TCI",
                "asn": "AS12880",
                "timezone": "Asia/Tehran",
                "timezone_offset": "+03:30",
                "is_proxy_or_hosting": False,
                "is_iran": True,
            }
        return {
            "ip": ip_str,
            "is_private": False,
            "country": "Germany",
            "country_code": "DE",
            "city": "Frankfurt",
            "isp": "Hetzner",
            "org": "Hetzner",
            "asn": "AS24940",
            "timezone": "Europe/Berlin",
            "timezone_offset": "+01:00",
            "is_proxy_or_hosting": True,
            "is_iran": False,
        }

    class _FakeResp:
        status = 200

        async def json(self):
            return {"ok": True, "resolvers": [{"ip": "2.176.10.5", "last_seen": 1}]}

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    class _FakeSession:
        def get(self, *_args, **_kwargs):
            return _FakeResp()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

    async with TestClient(TestServer(app)) as client:
        unauth = await client.get("/api/user/privacy-check")
        assert unauth.status == 401

        with patch("bot.web.user_privacy._lookup_ip_intel", side_effect=_fake_intel):
            res = await client.get("/api/user/privacy-check", headers=headers)
            assert res.status == 200
            payload = await res.json()
            assert payload["ok"] is True
            assert payload["ip"] == "45.87.41.10"
            assert payload["is_our_node"] is True
            assert payload["matched_node_name"] == "DE-VIP"
            assert payload["dns_leak"]["enabled"] is True
            assert payload["dns_leak"]["domain"] == "leak.example.com"
            token = payload["dns_leak"]["token"]
            assert len(token) >= 16

            bad = await client.get("/api/user/privacy-check/dns/bad!", headers=headers)
            assert bad.status == 400

            with patch("bot.web.user_privacy.shared_http_session", return_value=_FakeSession()):
                dns_res = await client.get(f"/api/user/privacy-check/dns/{token}", headers=headers)
                assert dns_res.status == 200
                dns_data = await dns_res.json()
                assert dns_data["ok"] is True
                assert dns_data["has_iran_leak"] is True
                assert dns_data["resolvers"][0]["country_code"] == "IR"


def test_ui_polish_and_privacy_fixes_present() -> None:
    """Verify UI consistency, bug fixes, and Admin skeleton/empty-state guards across templates and JS."""
    app_html = (ROOT / "bot/web/templates/app.html").read_text(encoding="utf-8")
    tab_reports = (ROOT / "bot/web/templates/partials/app/tab_reports.html").read_text(encoding="utf-8")
    commerce_modals = (ROOT / "bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    wallet_modals = (ROOT / "bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    tools_modals = (ROOT / "bot/web/templates/partials/app/tools_modals.html").read_text(encoding="utf-8")
    account_modals = (ROOT / "bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    admin_html = (ROOT / "bot/web/templates/admin.html").read_text(encoding="utf-8")
    app_js = (ROOT / "bot/web/static/js/app.js").read_text(encoding="utf-8")
    reports_js = (ROOT / "bot/web/static/js/reports_hub.js").read_text(encoding="utf-8")
    admin_charts_js = (ROOT / "bot/web/static/js/admin_charts.js").read_text(encoding="utf-8")
    wallet_js = (ROOT / "bot/web/static/js/wallet.js").read_text(encoding="utf-8")

    # 1. Shop header spacing fix
    assert 'class="text-sm font-bold t-main flex items-center gap-1.5"' in app_html

    # 2. Card/invoice name live wallet card update fix
    assert "window.renderUserWalletCard(window.lastUserData.user)" in app_js
    assert "window.updateWalletCard(" not in app_js

    # 3. Reports accent consistency + light-mode-safe text tokens
    assert 'id="userLbTabWeekly"' in tab_reports and 'bg-cyan-600' not in tab_reports
    for pid in ("periodDawnVal", "periodMorningVal", "periodAfternoonVal", "periodNightVal"):
        assert f'id="{pid}" class="t-main' in tab_reports
    assert "bg-cyan-600" not in reports_js

    # 4. Commerce modal buttons & compact grid
    assert 'id="confirmPurchaseBtn" class="btn btn-primary' in commerce_modals
    assert 'id="psvcCopyBtn" type="button" class="btn btn-primary' in commerce_modals
    assert 'id="psvcOpenBtn" type="button" class="btn btn-secondary' in commerce_modals
    assert 'class="grid grid-cols-[1.65fr_1fr] gap-2" id="checkoutActionsRow"' in commerce_modals

    # 5. Topup modal compact warning + visible horizontal scroll indicator
    assert 'id="topupGatewayCheckWarning"' in wallet_modals
    assert 'id="topupGatewayWarnDetails" class="hidden' in wallet_modals
    assert 'data-act="toggleTopupGatewayWarning"' in wallet_modals
    assert 'window.toggleTopupGatewayWarning = function' in wallet_js
    assert 'thin-x-scroll' in wallet_modals

    # 6. Admin KPI skeletons & 8 missing Empty State overlays
    for kpi_id in (
        "adminTotalUsers",
        "adminOnlineDevices",
        "adminMonthTraffic",
        "adminTodayRevenue",
        "adminMonthlyRevenue",
        "adminNetProfit",
        "adminAvgCostPerGb",
        "adminTotalInfraCost",
    ):
        assert f'id="{kpi_id}"' in admin_html
    assert 'class="skeleton-val' in admin_html
    assert "clearSkeletonValues?.('#tab-admin-overview')" in admin_charts_js

    for ov_id in (
        "adminPlanSalesEmptyOverlay",
        "adminPaymentEmptyOverlay",
        "adminHourlyEmptyOverlay",
        "adminPlatformEmptyOverlay",
        "adminChurnEmptyOverlay",
        "adminHwidEmptyOverlay",
        "adminTrafficEmptyOverlay",
        "adminLocationEmptyOverlay",
    ):
        assert ov_id in admin_html
        assert ov_id in admin_charts_js

    # 7. Built-in privacy check modal, referrer BiDi fix, tutorial Tools tab, and shop/checkout polish
    users_modals = (ROOT / "bot/web/templates/partials/admin/users_modals.html").read_text(encoding="utf-8")
    admin_users_js = (ROOT / "bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    shop_js = (ROOT / "bot/web/static/js/shop.js").read_text(encoding="utf-8")
    utils_js = (ROOT / "bot/web/static/js/utils.js").read_text(encoding="utf-8")
    assert 'id="privacyCheckModal"' in tools_modals
    assert 'id="speedToPrivacyCheckBtn"' not in tools_modals
    assert 'id="privacyToSpeedtestBtn"' not in tools_modals
    assert 'id="subHealthCheckBtn"' not in app_html
    assert 'id="subHealthCheckModal"' not in account_modals
    assert 'id="tutorialCopySubBtn"' not in account_modals
    assert 'id="openPrivacyCheckFromTutorialBtn"' in account_modals
    assert account_modals.index('data-os="dns"') < account_modals.index('data-os="tools"') < account_modals.index('data-os="prerequisites"')
    assert 'data-os="tools"' in account_modals
    assert "_renderConnectionToolsTab" in app_js
    assert 'dir="ltr" data-ext-tool-url=' in app_js
    assert 'toolsTabOpenPrivacyBtn' not in app_js
    assert 'id="userProfModalReferrerText"' in users_modals and 'max-w-[160px]' not in users_modals
    assert 'dir="ltr">@${escapeHtml(rb.username)}' in admin_users_js
    assert 'shadow-cyan-500/20' in shop_js and 'checkoutPlanFlagsRow' in commerce_modals
    assert '_replaceFlagEmojisHtml' in utils_js
    assert "privacyCheckModal" in app_js

    # 8. Privacy check loading/results gating, flag placement, deduplicated DNS, IP quality & OS/Browser checks
    privacy_js = (ROOT / "bot/web/static/js/privacy_check.js").read_text(encoding="utf-8")
    privacy_py = (ROOT / "bot/web/user_privacy.py").read_text(encoding="utf-8")
    assert 'id="privacyLoadingState"' in tools_modals
    assert 'id="privacyResultsBody" class="hidden' in tools_modals
    assert 'id="privacyScoreStatusBadge"' not in tools_modals
    assert 'id="privacyNodeBadge"' not in tools_modals
    assert 'id="copyPrivacyReportBtn"' in tools_modals
    assert 'id="privacyHistoryBanner"' in tools_modals
    assert 'اپراتور:' in tools_modals and 'اپراتور / ISP:' not in tools_modals
    assert "_dedupDnsResolvers" in privacy_js
    assert "_parseClientEnv" in privacy_js
    assert "_probeExternalTrace" in privacy_js
    assert "_probeLatency" in privacy_js
    assert "publicIpv6s" in privacy_js
    assert "copyPrivacyReport" in privacy_js
    assert "divide-y divide-card-border/50" not in privacy_js
    assert "(IP Quality)" not in privacy_js
    assert "(Hosting)" not in privacy_js
    assert "Virtual TUN" not in privacy_js
    assert "value: webrtc.virtualIps.join(', ')" in privacy_js
    assert "سرور اختصاصی ما:" not in privacy_js
    assert "icon: 'server'" not in privacy_js and "icon: 'device'" not in privacy_js
    assert "ناهماهنگی" in privacy_js
    assert "tool.badge" not in app_js
    assert "EXTERNAL_TOOL_GROUPS" in app_js
    assert "v2open" in app_js and "gozarbin" in app_js and "zirgozar" in app_js
    assert '"is_proxy"' in privacy_py and '"is_hosting"' in privacy_py and '"is_mobile"' in privacy_py
    assert "abuse_confidence_score" in privacy_py
    assert "دسترسی سرویس‌ها و هوش مصنوعی" not in privacy_js
    assert "پرچم Proxy خاموش است" not in privacy_js
    assert "_ipWithFlagHtml" in privacy_js
    assert "Gozarbin (گذربین)" not in app_js and "Zirgozar (زیرگذر)" not in app_js
    assert "ABUSEIPDB_API_KEY" in (ROOT / "README.md").read_text(encoding="utf-8")
    speedtest_js = (ROOT / "bot/web/static/js/speedtest.js").read_text(encoding="utf-8")
    assert "_randomSeed64k" in speedtest_js and "streamCtrl" in speedtest_js

    # 9. Speedtest CDN/Server selector, active server display, history, packet stability & Shop full-plan sub-filter
    assert 'id="speedSourceTabs"' in tools_modals
    assert 'id="speedRouteBadge"' not in tools_modals
    assert 'id="speedServerRow"' in tools_modals and 'id="speedServerName"' in tools_modals
    assert 'id="speedHistoryBox"' in tools_modals
    assert 'id="speedResultHistoryNote"' in tools_modals
    assert "from-emerald-500" not in tools_modals
    assert "setSpeedTestSource" in speedtest_js and "CF_COLO_MAP" in speedtest_js
    assert "stabilityPct" in privacy_js and "_lookupExternalIpIntel" in privacy_js
    assert 'id="shopFullSubFilterBar"' in app_html
    assert "setShopFullTypeFilter" in shop_js and "_getFullPlanTier" in shop_js

    # 10. Datacenter VPN detection fix, accent-synced tabs & Loyalty wallet skins (without badge/per-GB clutter)
    assert "_DATACENTER_ISP_RE" in privacy_py and "tma:privacy:ip:v2:" in privacy_py
    assert "_isDatacenterIsp" in privacy_js
    assert "perGbSubHtml" not in shop_js
    rep_html = (ROOT / "bot/web/templates/partials/app/tab_reports.html").read_text(encoding="utf-8")
    acc_modals = (ROOT / "bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    wallet_html = (ROOT / "bot/web/templates/partials/app/tab_wallet.html").read_text(encoding="utf-8")
    profile_html = (ROOT / "bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    wallet_js = (ROOT / "bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    comp_css = (ROOT / "bot/web/static/css/components.css").read_text(encoding="utf-8")
    assert ".tab-pill-active" in comp_css
    assert "tab-pill-active" in app_html and "tab-pill-active" in rep_html and "tab-pill-active" in acc_modals
    assert 'id="userWalletCardTierBadge"' not in wallet_html
    assert 'data-color="auto"' in profile_html
    assert '.wallet-card-color-swatch[data-color="auto"]' in comp_css
    assert "LOYALTY_WALLET_SKINS" in wallet_js and "_resolveAutoWalletSkin" in wallet_js
    skins_block = wallet_js.split("const LOYALTY_WALLET_SKINS = {")[1].split("};")[0]
    assert "bronze:" not in skins_block

    # 11. Shop filter chip icons, Custom Plan non-refund warning + flat layout, Checkout HWID BiDi, Reset defaults & Tutorial Guides tab sync
    assert "_shopIcon('layers'" in shop_js and "_shopIcon('globe'" in shop_js
    assert 'data-i18n="custom_no_refund_hint"' in app_html
    assert 'class="card-inset p-3.5 rounded-xl space-y-2 text-xs"' not in app_html
    commerce_modals = (ROOT / "bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    assert 'id="checkoutPlanHwid" class="text-sky-400 font-sans"><span dir="ltr" class="num-bidi">2</span> کاربر' in commerce_modals
    assert '<span dir="ltr" class="num-bidi">${hVal}</span> کاربر' in shop_js
    assert 'id="resetAppearanceBtn"' in profile_html
    assert "window.resetUserAppearanceDefaults" in app_js
    sync_tut_block = app_js.split("function _syncTutorialTabHighlight")[1].split("}\n")[0]
    assert "tab-pill-active" in sync_tut_block and "bg-cyan-600" not in sync_tut_block
    api_js = (ROOT / "bot/web/static/js/api.js").read_text(encoding="utf-8")
    assert "async saveSettings(payload)" in api_js

    # 12. Shared pay-links layout, reseller registered users management, profile username/name swap, clean-scopes unboxed & tunnel card style
    user_profile_py = (ROOT / "bot/web/user_profile.py").read_text(encoding="utf-8")
    assert '"registered_users_count"' in user_profile_py and '"registered_users"' in user_profile_py
    assert 'id="resellerStatUsers"' in profile_html and 'id="resellerManageList"' in profile_html
    assert "window.setResellerManageTab" in app_js and "window.selectResellerClient" in app_js
    assert "renderUserStatusBadge" in app_js
    assert profile_html.index('id="profileUsername"') < profile_html.index('id="profileFullName"')
    assert 'id="cleanReportsScopesBox" class="bg-transparent mt-1.5' in profile_html
    assert "justify-start gap-1.5 pt-1" in wallet_js and "formatDisplayMoneyParts(link.amount || 0)" in wallet_js
    assert "shop-plan-card-tunnel" in shop_js and "btn-plan-tunnel" in shop_js
    assert ".shop-plan-card.shop-plan-card-tunnel" in comp_css and ".btn-plan-tunnel" in comp_css
    assert '<span dir="ltr" class="num-bidi">${salesC}</span><span>ت</span>' in admin_users_js
    assert '<span dir="ltr" class="num-bidi">${commC}</span><span>ت</span>' in admin_users_js

    # 13. Reseller icon right of name & right-aligned buttons, Telegram<->Fluent swap, payer details in paylinks, tunnel shimmer & chart animations
    paylinks_py = (ROOT / "bot/services/traffic_and_paylinks.py").read_text(encoding="utf-8")
    charts_js = (ROOT / "bot/web/static/js/charts.js").read_text(encoding="utf-8")
    assert '"payer_name": payer_name' in paylinks_py and '"payer_username": payer_username' in paylinks_py
    assert "tunnelCardShimmer" in comp_css and "tunnelBorderGlow" in comp_css
    assert "پایدار روی همه اینترنت‌ها" in shop_js and "پینگ پایین" not in shop_js
    assert profile_html.index('id="iconPackTelegramBtn"') < profile_html.index('id="iconPackFluentBtn"')
    assert 'id="saveResellerBrandBtn"' in profile_html and 'data-act="openGiftModal"' not in profile_html.split('id="profileResellerCard"')[1].split('id="profileLoyaltyCard"')[0]
    assert "_buildChartMotion" in charts_js and "animateRotate: true" in charts_js

    # 14. Surface contrast tokens restored, VIP/Bestseller cards, ambient glow, avg line plugin, wallet shimmer/dots, OS icons & native UX polish
    tokens_css = (ROOT / "bot/web/static/css/tokens.css").read_text(encoding="utf-8")
    wheel_js = (ROOT / "bot/web/static/js/wheel.js").read_text(encoding="utf-8")
    gift_js = (ROOT / "bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8")
    assert "تانل اختصاصی - پایدار روی همه اینترنت‌ها" in shop_js
    assert "shop-plan-card-vip" in shop_js and "shop-plan-card-bestseller" in shop_js
    assert "#phoneFrame::before" in comp_css and "#phoneFrame > *" not in comp_css
    assert "walletCardSheen" in comp_css and "bottom-nav-indicator" in comp_css
    assert 'id="profileQuickPills"' not in profile_html and 'id="appearanceHeaderPreview"' not in profile_html
    assert 'id="bottomNavIndicator"' in app_html and "overflow-x-hidden" in app_html
    assert "osIconName" in utils_js and "triggerCelebrationBurst" in utils_js
    assert "triggerCelebrationBurst" in wheel_js and "triggerCelebrationBurst" in gift_js
    assert "--card-bg: rgba(26, 36, 56, 0.9);" in tokens_css and "--card-inner-bg: rgba(19, 28, 46, 0.78);" in tokens_css

    # 15. Optional iOS Liquid Glass surface theme (opt-in, defaults to classic)
    user_prefs_py = (ROOT / "bot/services/user_preferences.py").read_text(encoding="utf-8")
    bootstrap_js = (ROOT / "bot/web/static/js/bootstrap.js").read_text(encoding="utf-8")
    assert '"surface_style": "classic"' in user_prefs_py and 'VALID_SURFACE_STYLES = ("classic", "glass")' in user_prefs_py
    assert 'data-surface="glass"' in tokens_css and 'html[data-surface="glass"] #navBottom' in comp_css
    assert '--glass-modal-bg:' in tokens_css and 'html[data-surface="glass"] .modal-card' in comp_css
    assert "remna_user_surface" in bootstrap_js
    assert 'id="surfaceClassicBtn"' in profile_html and 'id="surfaceGlassBtn"' in profile_html
    assert "window.setUserSurfaceStyle" in app_js

    # 16. Profile tabbed layout with classic toggle, auto-connect icon fix, peak chart avg-line removal & fast reports
    from bot.services.user_preferences import default_user_prefs, sanitize_user_prefs
    icons_js = (ROOT / "bot/web/static/js/icons.js").read_text(encoding="utf-8")
    assert default_user_prefs()["profile_layout"] == "tabs"
    assert sanitize_user_prefs({"profile_layout": "classic"})["profile_layout"] == "classic"
    assert sanitize_user_prefs({"profile_layout": "invalid"})["profile_layout"] == "tabs"
    assert 'id="profileMainTabsBar"' in profile_html
    assert 'id="profileLayoutTabsBtn"' in profile_html and 'id="profileLayoutClassicBtn"' in profile_html
    assert "window.setUserProfileTab" in app_js and "window.setUserProfileLayout" in app_js
    assert "_scheduleReportsIdlePrefetch" in app_js and "_getActiveReportsSubKey" in app_js
    assert "chartAvgLine" not in charts_js
    assert ".btn-autoconnect-app" not in icons_js


@pytest.mark.anyio
async def test_report_cleanup_48h_fallback_and_error_sig_normalization() -> None:
    """Verify >48h report collapse fallback and error signature masking for anti-spam topic cleanup."""
    from bot.services.error_reporter import _normalize_error_sig
    from bot.services.reports.common import clean_prior_user_report

    bot = SimpleNamespace(
        delete_message=AsyncMock(side_effect=RuntimeError("Bad Request: message can't be deleted")),
        edit_message_text=AsyncMock(),
    )
    await clean_prior_user_report(bot, 123456, 789, lang="fa")
    bot.delete_message.assert_awaited_once_with(123456, 789)
    bot.edit_message_text.assert_awaited_once()
    edit_kw = bot.edit_message_text.call_args.kwargs
    assert edit_kw["chat_id"] == 123456 and edit_kw["message_id"] == 789
    assert edit_kw["reply_markup"] is None

    s1 = _normalize_error_sig(
        "Error",
        "CRITICAL: Remnawave panel is DOWN! failed 6 times consecutively: All attempts failed",
        "Logger: bot.services.remnawave_users (remnawave_users.py:209)",
    )
    s2 = _normalize_error_sig(
        "Error",
        "CRITICAL: Remnawave panel is DOWN! failed 12 times consecutively: All attempts failed",
        "Logger: bot.services.remnawave_users (remnawave_users.py:209)",
    )
    assert s1 == s2

    u1 = _normalize_error_sig("TimeoutError", "User 5680705469 at 10.0.0.1 failed after 5002ms", "Message: /start 123")
    u2 = _normalize_error_sig("TimeoutError", "User 103024055 at 172.18.0.2 failed after 4998ms", "Message: /start 456")
    assert u1 == u2


def test_ios_glass_default_and_manual_surface_override() -> None:
    """Verify iOS devices default to Glass surface while preserving manual Classic/Glass choices."""
    from bot.services.user_preferences import default_user_prefs, sanitize_user_prefs

    defaults = default_user_prefs()
    assert defaults["surface_style"] == "classic"
    assert defaults["surface_style_manual"] is False
    assert defaults["glass_opacity"] == "clear"

    manual_classic = sanitize_user_prefs({"surface_style": "classic", "surface_style_manual": True, "glass_opacity": "balanced"})
    assert manual_classic["surface_style"] == "classic" and manual_classic["surface_style_manual"] is True
    assert manual_classic["glass_opacity"] == "balanced"
    assert sanitize_user_prefs({"glass_opacity": "frosted"})["glass_opacity"] == "frosted"
    assert sanitize_user_prefs({"glass_opacity": "invalid"})["glass_opacity"] == "clear"

    bootstrap_js = (ROOT / "bot/web/static/js/bootstrap.js").read_text(encoding="utf-8")
    app_js = (ROOT / "bot/web/static/js/app.js").read_text(encoding="utf-8")
    comp_css = (ROOT / "bot/web/static/css/components.css").read_text(encoding="utf-8")
    tokens_css = (ROOT / "bot/web/static/css/tokens.css").read_text(encoding="utf-8")
    profile_html = (ROOT / "bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    assert "__remnaIsIosClient" in bootstrap_js and "remna_user_surface_manual" in bootstrap_js
    assert "remna_user_glass_opacity" in bootstrap_js and "data-glass-level" in bootstrap_js
    assert "_getDefaultSurfaceStyle" in app_js and "surface_style_manual" in app_js
    assert "window.setUserGlassOpacity" in app_js
    assert 'data-glass-level="clear"' in tokens_css and 'data-glass-level="frosted"' in tokens_css
    assert 'id="glassOpacitySettingRow"' in profile_html
    assert 'html[data-surface="glass"] .preset-chip.is-active' in comp_css
