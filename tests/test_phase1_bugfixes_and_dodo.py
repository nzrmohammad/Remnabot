"""Phase 1 regression tests: wheel bugs, purchase timeout/toast, FloodWait retry, HWID alert, RTL fixes, and DoDo APP."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


class _MockHttpResp:
    def __init__(self, status: int, payload: object) -> None:
        self.status = status
        self._payload = payload

    async def __aenter__(self) -> _MockHttpResp:
        return self

    async def __aexit__(self, *_exc: object) -> bool:
        return False

    async def json(self, **_kwargs: object) -> object:
        return self._payload


def test_wheel_result_title_and_cooldown_sync_guards() -> None:
    wheel_modals = Path("bot/web/templates/partials/app/wheel_modals.html").read_text(encoding="utf-8")
    wheel_js = Path("bot/web/static/js/wheel.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")

    assert 'id="wheelResultModalTitle"' in wheel_modals
    title_line = next(ln for ln in wheel_modals.splitlines() if 'id="wheelResultModalTitle"' in ln)
    assert "data-i18n=" not in title_line
    assert "titleEl.removeAttribute('data-i18n')" in wheel_js
    assert "function _syncWheelStateFromCache()" in wheel_js
    assert "_syncWheelStateFromCache()" in wheel_js
    assert "ws._syncedAt = Date.now()" in app_js


def test_shop_purchase_timeout_inflight_lock_and_celebration_toast() -> None:
    api_js = Path("bot/web/static/js/api.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    utils_js = Path("bot/web/static/js/utils.js").read_text(encoding="utf-8")

    assert "return this.post('/api/user/purchase', payload, { timeout: 45000 });" in api_js
    assert "return this.post('/api/user/custom-plan/purchase', payload, { timeout: 45000 });" in api_js
    assert "if (!currentPendingPlan || _purchaseInFlight) return;" in shop_js
    assert "res?.is_timeout || res?.status === 408 || res?._status === 408" in shop_js
    assert "/^[✅✔🎉]/u.test(text)" in utils_js


def test_expiry_icon_contrast_pending_rial_and_rtl_placeholders() -> None:
    account_modals = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    app_html = "\n".join([
        Path("bot/web/templates/app.html").read_text(encoding="utf-8"),
        Path("bot/web/templates/partials/app/tab_wallet.html").read_text(encoding="utf-8"),
    ])
    wallet_modals = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    components_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    renew_idx = account_modals.find('data-act="_closeExpiryAndShop"')
    assert renew_idx != -1
    assert "brightness-0" in account_modals[renew_idx:renew_idx + 400]

    pending_line = next(ln for ln in app_html.splitlines() if 'id="activeCryptoPendingAmount"' in ln)
    assert '<b id="activeCryptoPendingAmount"' in pending_line
    assert 'dir="ltr"' not in pending_line
    assert "class=\"num-bidi\" dir=\"ltr\">${Number(rial).toLocaleString('en-US')}</span>" in wallet_js

    trx_line = next(ln for ln in wallet_modals.splitlines() if 'id="trxTxIdInput"' in ln)
    pol_line = next(ln for ln in wallet_modals.splitlines() if 'id="polTxIdInput"' in ln)
    assert "num-bidi" in trx_line and 'dir="ltr"' not in trx_line
    assert "num-bidi" in pol_line and 'dir="ltr"' not in pol_line
    assert 'html[dir="rtl"] :is(#contentArea, #adminContentArea, body) input.num-bidi:placeholder-shown' in components_css


@pytest.mark.anyio
async def test_card_auto_send_admin_retries_on_flood_control() -> None:
    from aiogram.exceptions import TelegramRetryAfter
    from aiogram.methods import SendMessage

    from bot.services.payment.card_auto_service import _send_admin_message_with_retry

    bot = MagicMock()
    err = TelegramRetryAfter(method=SendMessage(chat_id=-1001, text="hi"), message="Too Many Requests", retry_after=2)
    bot.send_message = AsyncMock(side_effect=[err, "ok"])

    with patch("bot.services.payment.card_auto_service.asyncio.sleep", new_callable=AsyncMock) as sleep_mock:
        res = await _send_admin_message_with_retry(bot, -1004330881185, "msg", min_interval_sec=0.0)

    assert res == "ok"
    assert bot.send_message.await_count == 2
    sleep_mock.assert_awaited()


@pytest.mark.anyio
async def test_new_device_notification_includes_full_hwid() -> None:
    from bot.services.devices import check_account_new_devices

    for lang in ("fa", "en"):
        bot = MagicMock()
        bot.send_message = AsyncMock()
        remnawave = MagicMock()
        remnawave.get_user_hwid_devices = AsyncMock(
            return_value=[
                {"hwid": "old-hwid", "platform": "Android", "deviceModel": "Old"},
                {"hwid": "FULL-HWID-9988776655", "platform": "Android", "deviceModel": "realme RMX3700", "requestIp": "151.233.18.190"},
            ]
        )
        with patch("bot.services.devices.DeviceRepository") as MockRepo:
            repo_inst = MagicMock()
            MockRepo.return_value = repo_inst
            repo_inst.get_known_hwids = AsyncMock(return_value={"old-hwid"})
            repo_inst.add_device = AsyncMock()

            res = await check_account_new_devices(bot, MagicMock(), remnawave, {"id": 5, "username": "Mohammad"}, 111, lang)

        assert len(res) == 1
        sent_text = bot.send_message.call_args.args[1]
        assert "FULL-HWID-9988776655" in sent_text


def test_dodo_app_registered_across_docs_guide_admin_and_assets() -> None:
    from bot.handlers.guide import APP_DISPLAY_NAMES, PLATFORMS
    from bot.web.admin_infra_ssl_releases import APPSTORE_IDS, GITHUB_REPOS

    assert "dodo" in APP_DISPLAY_NAMES
    assert GITHUB_REPOS.get("dodo") == "Jaman003/dodo_program"
    assert APPSTORE_IDS.get("dodo") == "6759006686"
    for plat in ("android", "ios", "windows"):
        assert any("DoDo APP" in name for name, _ in PLATFORMS[plat][1])

    clients_doc = Path("docs/site/src/content/docs/en/features/clients.md").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    server_py = Path("bot/web/server.py").read_text(encoding="utf-8")
    bridge_js = Path("bot/web/static/js/bridge.js").read_text(encoding="utf-8")

    assert "DoDo APP" in clients_doc and "dodoproxy.app" in clients_doc
    assert "id: 'dodo'" in app_js
    assert "dodo:" in admin_settings_js
    assert '"dodoapp://"' in server_py and "'dodoapp://'" in bridge_js
    assert Path("bot/web/static/img/apps/dodo.png").is_file()
    assert Path("bot/web/static/img/apps/dodo.webp").is_file()


@pytest.mark.anyio
async def test_fetch_single_release_merges_dodo_multi_platform_and_appstore() -> None:
    from bot.web.admin_infra_ssl_releases import _fetch_single_github_release

    releases_list = [
        {
            "tag_name": "windows-v1.0.2",
            "draft": False,
            "assets": [
                {"name": "dodo-setup-1.0.2.exe", "browser_download_url": "https://example.com/dodo-setup-1.0.2.exe"},
            ],
        },
        {
            "tag_name": "android-v2.2.0-2107",
            "draft": False,
            "assets": [
                {"name": "DoDo-Android.apk", "browser_download_url": "https://example.com/DoDo-Android.apk"},
            ],
        },
    ]

    def _fake_get(url: str, **_kwargs: object) -> _MockHttpResp:
        if "itunes.apple.com/lookup" in url:
            return _MockHttpResp(200, {"results": [{"version": "2.5.5"}]})
        if "/releases/latest" in url:
            return _MockHttpResp(200, releases_list[0])
        if "/releases?per_page=" in url:
            return _MockHttpResp(200, releases_list)
        return _MockHttpResp(404, {})

    session = MagicMock()
    session.get = MagicMock(side_effect=_fake_get)

    app_id, ver, dl_map = await _fetch_single_github_release(session, "dodo", "Jaman003/dodo_program")
    assert app_id == "dodo"
    assert ver == "2.2.0-2107"
    assert dl_map["ios"]["version"] == "2.5.5"
    assert dl_map["windows"]["version"] == "1.0.2"
    assert dl_map["windows"]["url"] == "https://example.com/dodo-setup-1.0.2.exe"
    assert dl_map["android"]["version"] == "2.2.0-2107"
    assert dl_map["android"]["direct_url"] == "https://example.com/DoDo-Android.apk"
