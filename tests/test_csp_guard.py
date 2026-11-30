"""Strict Content-Security-Policy and lazy-bundle architecture guard tests."""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request

from bot.web.cache import FastCache
from bot.web.server import create_web_app, serve_open_client
from bot.web.user_topup import get_user_topup_trx_redirect

TEMPLATES = [
    Path("bot/web/templates/app.html"),
    Path("bot/web/templates/admin.html"),
    *sorted(Path("bot/web/templates/partials").rglob("*.html")),
]
JS_FILES = [
    p for p in sorted(Path("bot/web/static/js").glob("*.js"))
    if p.name != "chart.umd.min.js"
]

INLINE_EVENT_RE = re.compile(
    r'(?<!\w)on(?:click|change|input|keydown|keyup|submit|error|load|focus|blur)\s*=\s*["\']',
    re.I,
)
INLINE_STYLE_RE = re.compile(r'\bstyle\s*=\s*["\']', re.I)
INLINE_SCRIPT_TAG_RE = re.compile(r"<script(?![^>]*\bsrc=)[^>]*>", re.I)
INLINE_STYLE_TAG_RE = re.compile(r"<style\b", re.I)


def test_zero_inline_scripts_styles_and_handlers_in_templates_and_js():
    """Ensure templates and JS templates contain zero inline <script>, <style>, style=, or on*= attrs."""
    for tpl in TEMPLATES:
        txt = tpl.read_text(encoding="utf-8")
        assert not INLINE_SCRIPT_TAG_RE.findall(txt), f"Inline <script> tag found in {tpl.name}"
        assert not INLINE_STYLE_TAG_RE.findall(txt), f"Inline <style> tag found in {tpl.name}"
        assert not INLINE_STYLE_RE.findall(txt), f"Inline style= attr found in {tpl.name}"
        assert not INLINE_EVENT_RE.findall(txt), f"Inline on*= handler found in {tpl.name}"

        # Validate every static JSON data-args attribute parses cleanly
        for m in re.finditer(r'\bdata-args=(["\'])(.*?)\1', txt):
            raw = m.group(2).replace("&quot;", '"').replace("&#39;", "'").replace("&amp;", "&")
            parsed = json.loads(raw)
            assert isinstance(parsed, list), f"Malformed data-args in {tpl.name}: {raw}"

    for js_file in JS_FILES:
        txt = js_file.read_text(encoding="utf-8")
        assert not INLINE_EVENT_RE.findall(txt), f"Inline on*= attr found in {js_file.name}"
        assert not INLINE_STYLE_RE.findall(txt), f"Inline style= attr found in {js_file.name}"


@pytest.mark.anyio
async def test_strict_csp_header_and_bridge_html_have_no_unsafe_inline():
    """Verify server CSP forbids unsafe-inline/unsafe-eval and bridge endpoints avoid inline script/style."""
    app = create_web_app(
        bot=AsyncMock(),
        session_factory=MagicMock(),
        remnawave=AsyncMock(),
        settings=SimpleNamespace(BOT_TOKEN="123:abc", ADMIN_IDS=[], WEB_TRUSTED_ORIGINS=[]),
        cache=FastCache(),
    )
    async with TestClient(TestServer(app)) as client:
        resp_health = await client.get("/health")
        csp = resp_health.headers.get("Content-Security-Policy", "")
        assert "script-src 'self' https://telegram.org" in csp
        assert "style-src 'self'" in csp
        assert "'unsafe-inline'" not in csp
        assert "'unsafe-eval'" not in csp

        resp_app = await client.get("/app")
        assert resp_app.status == 200
        app_text = await resp_app.text()
        assert "/static/js/dist/bootstrap.min.js?v=" in app_text
        assert not INLINE_SCRIPT_TAG_RE.findall(app_text)

    req_oc = make_mocked_request("GET", "/open-client?scheme=v2rayng%3A%2F%2Finstall&name=v2rayNG&url=https%3A%2F%2Fsub.example.com")
    resp_oc = await serve_open_client(req_oc)
    assert resp_oc.status == 200
    assert not INLINE_SCRIPT_TAG_RE.findall(resp_oc.text)
    assert not INLINE_STYLE_TAG_RE.findall(resp_oc.text)
    assert not INLINE_STYLE_RE.findall(resp_oc.text)
    assert "/static/css/bridge.css?v=" in resp_oc.text

    valid_addr = "T" + "B" * 33
    req_trx = make_mocked_request("GET", f"/api/user/topup/trx/redirect?address={valid_addr}&amount=25")
    resp_trx = await get_user_topup_trx_redirect(req_trx)
    assert resp_trx.status == 200
    assert not INLINE_SCRIPT_TAG_RE.findall(resp_trx.text)
    assert not INLINE_STYLE_TAG_RE.findall(resp_trx.text)
    assert not INLINE_STYLE_RE.findall(resp_trx.text)
    assert 'data-auto-open-url="tronlinkoutside://' in resp_trx.text


def test_deeper_bundle_splitting_and_deferred_hidden_rendering():
    """Verify secondary user and admin modules are split into precompressed lazy chunks and offscreen charts defer."""
    dist_dir = Path("bot/web/static/js/dist")
    user_bundle = (dist_dir / "user.bundle.min.js").read_text(encoding="utf-8")
    admin_bundle = (dist_dir / "admin.bundle.min.js").read_text(encoding="utf-8")
    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    admin_html = Path("bot/web/templates/admin.html").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")

    # Secondary user modules excluded from initial core bundle & template
    for mod in ("charts", "shop", "wheel", "speedtest", "story", "wallet", "gift_invoice", "reports_hub", "profile_modals"):
        assert f"/static/js/{mod}.js" not in app_html
        assert (dist_dir / f"{mod}.min.js.br").is_file()
    for sym, chunk in (
        ("function renderShopPlans", "shop.min.js"),
        ("function setupLuckyWheel", "wheel.min.js"),
        ("function renderBarChart", "charts.min.js"),
        ("function openTopupModal", "wallet.min.js"),
        ("function openGiftModal", "gift_invoice.min.js"),
        ("function renderReportsHubData", "reports_hub.min.js"),
        ("function openBirthdayModal", "profile_modals.min.js"),
    ):
        assert sym not in user_bundle
        assert sym in (dist_dir / chunk).read_text(encoding="utf-8")

    # Initial HTML shells offload heavy tabs/modals to lazy partials
    assert 'id="appModalsMount"' in app_html
    assert 'id="adminModalsMount"' in admin_html
    assert 'data-partial-replace="1"' in app_html
    assert 'data-partial-replace="1"' in admin_html

    # Secondary admin tab modules excluded from initial core bundle & template
    for mod in ("admin_panel", "admin_plans", "admin_finance", "admin_users"):
        assert f"/static/js/{mod}.js" not in admin_html
        assert (dist_dir / f"{mod}.min.js.br").is_file()
    for sym, chunk in (
        ("panelCtrl=", "admin_panel.min.js"),
        ("switchServicesSubtab=", "admin_plans.min.js"),
        ("switchFinanceSubtab=", "admin_finance.min.js"),
        ("currentAdminUsersList=", "admin_users.min.js"),
    ):
        assert sym not in admin_bundle
        assert sym in (dist_dir / chunk).read_text(encoding="utf-8")

    # Offscreen Reports / Charts defer until tab-reports is visible
    assert "isTabVisible('tab-reports')" in app_js
    assert "_dirtyTabs" in app_js
