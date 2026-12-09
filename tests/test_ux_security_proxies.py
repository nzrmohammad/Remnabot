"""Tests for Lucide default icons, profile alignment, 0-usage bars, Telegram Proxies, infra, and initData nonce exchange."""
import hashlib
import hmac
import json
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock
from urllib.parse import urlencode

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from bot.services.app_settings import (
    normalize_telegram_proxy_url,
    parse_telegram_proxies,
    sanitize_telegram_proxies_json,
)
from bot.web.auth import (
    get_authenticated_user,
    post_auth_session,
    sign_session_token,
    verify_session_token,
)
from bot.web.cache import FastCache


def _build_signed_init_data(bot_token: str, user_id: int = 123456, auth_date: int | None = None) -> str:
    ts = int(auth_date if auth_date is not None else time.time())
    user_json = json.dumps({"id": user_id, "first_name": "Ali", "username": "ali_vpn"}, separators=(",", ":"))
    fields = {"auth_date": str(ts), "query_id": "AAHdF6IQAAAAAN0XohDhrOrc", "user": user_json}
    data_check = "\n".join(f"{k}={v}" for k, v in sorted(fields.items()))
    secret = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()
    sig = hmac.new(secret, data_check.encode("utf-8"), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": sig})


def test_header_theme_before_support_and_lucide_default():
    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    assert app_html.index('id="themeToggle"') < app_html.index('id="openSupportBtn"')

    bootstrap_js = Path("bot/web/static/js/bootstrap.js").read_text(encoding="utf-8")
    icons_js = Path("bot/web/static/js/icons.js").read_text(encoding="utf-8")
    profile_html = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")

    assert "? savedPack : 'telegram'" in bootstrap_js
    assert ": 'telegram';" in icons_js
    assert 'id="iconPackTelegramBtn"' in profile_html
    tg_line = [ln for ln in profile_html.splitlines() if 'id="iconPackTelegramBtn"' in ln][0]
    assert "bg-blue-600 text-white" in tg_line


def test_share_and_all_ui_icons_exist_in_solar_and_lucide():
    icons_dir = Path("bot/web/static/img/icons")
    assert (icons_dir / "share.svg").exists()
    for pack in ("solar", "lucide", "telegram"):
        for name in (
            "share.svg",
            "play-btn.svg",
            "medal-gold.svg",
            "medal-silver.svg",
            "medal-bronze.svg",
            "android.svg",
            "ios.svg",
            "macos.svg",
            "windows.svg",
            "linux.svg",
            "github.svg",
        ):
            assert (icons_dir / pack / name).exists(), f"Missing {pack}/{name}"

    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    assert ':not([src*="medal-"])' in comp_css

    icons_js = Path("bot/web/static/js/icons.js").read_text(encoding="utf-8")
    assert "'medal-gold'" not in icons_js.split("const ICON_ALIASES", 1)[0]
    assert "'github'" not in icons_js.split("const ICON_ALIASES", 1)[0]


def test_profile_accordion_icons_aligned_and_zero_bars_visible():
    profile_html = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    for box_id in ("profileLoyaltyCard", "profileReferralCard"):
        assert f'id="{box_id}"' in profile_html
    assert 'w-8 h-8 flex items-center justify-center' not in profile_html

    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")
    assert "minBarLength: 4" in charts_js
    assert "zeroFill" in charts_js


def test_telegram_proxy_normalization_and_parsing():
    norm_tg = normalize_telegram_proxy_url("tg://proxy?server=1.2.3.4&port=443&secret=dd0001")
    assert norm_tg is not None
    assert norm_tg["url"] == "https://t.me/proxy?server=1.2.3.4&port=443&secret=dd0001"
    assert norm_tg["tg_url"] == "tg://proxy?server=1.2.3.4&port=443&secret=dd0001"
    assert norm_tg["server"] == "1.2.3.4"
    assert norm_tg["port"] == 443

    assert normalize_telegram_proxy_url("https://evil.example/proxy?server=1.2.3.4&port=443&secret=abc") is None
    assert normalize_telegram_proxy_url("https://t.me/proxy?server=1.2.3.4&port=99999&secret=abc") is None
    assert normalize_telegram_proxy_url("https://t.me/proxy?server=1.2.3.4&port=443") is None

    raw_json = json.dumps([
        {"title": "Germany 1", "url": "tg://proxy?server=de.example.com&port=443&secret=ee1122", "enabled": True},
        {"title": "Disabled", "url": "https://t.me/proxy?server=nl.example.com&port=8443&secret=ee3344", "enabled": False},
        {"title": "Bad", "url": "javascript:alert(1)", "enabled": True},
    ])
    active = parse_telegram_proxies(raw_json, active_only=True)
    assert len(active) == 1
    assert active[0]["title"] == "Germany 1"

    sanitized = json.loads(sanitize_telegram_proxies_json(raw_json))
    assert len(sanitized) == 2
    assert sanitized[1]["enabled"] is False


@pytest.mark.anyio
async def test_bot_guide_telegram_proxy_callback():
    from bot.handlers.guide import guide_entry, guide_telegram_proxies

    call = MagicMock()
    call.from_user = MagicMock(id=555, username="tester")
    call.data = "guide:proxies"
    call.answer = AsyncMock()
    bot = MagicMock()
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=MagicMock(telegram_id=555, language="fa"))

    session = MagicMock()
    captured = {}

    async def _fake_render(_bot, _user, _repo, text, markup):
        captured["text"] = text
        captured["markup"] = markup

    from unittest.mock import patch

    fake_settings = MagicMock(
        telegram_proxies_json=json.dumps([{"title": "DE Proxy", "url": "tg://proxy?server=1.2.3.4&port=443&secret=dd1122", "enabled": True}])
    )
    with patch("bot.handlers.guide.get_store_settings", AsyncMock(return_value=fake_settings)), \
         patch("bot.handlers.guide.render_menu", _fake_render):
        await guide_entry(call, bot, user_repo, session=session)
        flat_cbs = [btn.callback_data for row in captured["markup"].inline_keyboard for btn in row if btn.callback_data]
        assert "guide:proxies" in flat_cbs

        await guide_telegram_proxies(call, bot, user_repo, session=session)
        flat_urls = [btn.url for row in captured["markup"].inline_keyboard for btn in row if btn.url]
        assert "https://t.me/proxy?server=1.2.3.4&port=443&secret=dd1122" in flat_urls


def test_infra_nginx_gitattributes_requirements_and_ci():
    nginx_conf = Path("deploy/nginx.conf.example").read_text(encoding="utf-8")
    assert "Strict-Transport-Security" in nginx_conf
    assert "Referrer-Policy" in nginx_conf

    gitattributes = Path(".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in gitattributes

    reqs = Path("requirements.txt").read_text(encoding="utf-8")
    reqs_dev = Path("requirements-dev.txt").read_text(encoding="utf-8")
    assert "pytest" not in reqs.lower()
    assert "pytest==" in reqs_dev
    assert "ruff" in reqs_dev

    ci = Path(".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "requirements-dev.txt" in ci
    assert "gitleaks/gitleaks-action@v2" in ci


@pytest.mark.anyio
async def test_session_exchange_single_use_nonce_and_token_auth():
    bot_token = "123456:ABC-DEF-test-token"
    cache = FastCache()
    init_data = _build_signed_init_data(bot_token, user_id=777888)

    app = web.Application()
    app["bot_token"] = bot_token
    app["admin_ids"] = []
    app["is_dev"] = False
    app["cache"] = cache

    # 1. First exchange succeeds and returns ephemeral HMAC token
    req1 = make_mocked_request("POST", "/api/auth/session", headers={"X-Telegram-Init-Data": init_data}, app=app)
    resp1 = await post_auth_session(req1)
    assert resp1.status == 200
    body1 = json.loads(resp1.text)
    assert body1["ok"] is True
    token = body1["session_token"]
    assert verify_session_token(token, bot_token)["id"] == 777888

    # 2. Replay of the same initData is rejected via Redis/L1 SET NX nonce
    req2 = make_mocked_request("POST", "/api/auth/session", headers={"X-Telegram-Init-Data": init_data}, app=app)
    resp2 = await post_auth_session(req2)
    assert resp2.status == 401

    # 3. Authenticated API requests accept X-Session-Token and reject forged tokens
    auth_req = make_mocked_request("GET", "/api/user/me", headers={"X-Session-Token": token}, app=app)
    assert get_authenticated_user(auth_req)["id"] == 777888

    bad_tok, _ = sign_session_token({"id": 777888}, "wrong-bot-token")
    bad_req = make_mocked_request("GET", "/api/user/me", headers={"X-Session-Token": bad_tok}, app=app)
    assert get_authenticated_user(bad_req) is None
