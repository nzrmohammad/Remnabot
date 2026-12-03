"""Regression tests for the latest user-reported fixes, Freeze/Remnawave sync, i18n, Red Packet refund, and client releases."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from aiohttp.test_utils import TestClient, TestServer

from bot.db.models import CryptoInvoice, RedPacket, User, Wallet
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.services.app_settings import get_store_settings
from bot.services.crypto.chains import translate_chain_message
from bot.services.crypto.watcher import verify_and_process_multi_chain_payments
from bot.services.freeze import pause_subscription, resume_subscription, serialize_freeze_state
from bot.services.remnawave import RemnawaveClient
from bot.web.admin_infra_ssl_releases import (
    APPSTORE_IDS,
    GITHUB_REPOS,
    _clean_tag_version,
    _extract_github_downloads,
)
from bot.web.cache import FastCache
from bot.web.server import create_web_app
from tests.test_tma_web import generate_valid_init_data

BOT_TOKEN = "123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11"


@pytest.mark.anyio
async def test_remnawave_set_user_status_uppercase_and_v2_fallback() -> None:
    """set_user_status sends uppercase status and falls back to UUID /actions/disable on HTTP 400."""
    client = RemnawaveClient("https://panel.example.com", "tok-test")
    calls: list[tuple[str, str, dict | None]] = []

    async def _patch(path: str, json: dict | None = None, **_kw):
        calls.append(("PATCH", path, json))
        if json and json.get("id") == 2:
            req = httpx.Request("PATCH", "https://panel.example.com" + path)
            return httpx.Response(400, json={"message": "Bad Request"}, request=req)
        req = httpx.Request("PATCH", "https://panel.example.com" + path)
        return httpx.Response(200, json={"response": {"uuid": "u-22", "status": "DISABLED"}}, request=req)

    async def _get(path: str, **_kw):
        calls.append(("GET", path, None))
        req = httpx.Request("GET", "https://panel.example.com" + path)
        return httpx.Response(200, json={"response": {"id": 2, "uuid": "u-22"}}, request=req)

    client._client = SimpleNamespace(patch=_patch, get=_get, post=AsyncMock())
    res = await client.set_user_status(2, "DISABLED")
    assert res is not None and res["status"] == "DISABLED"
    assert calls[0] == ("PATCH", "/api/users", {"id": 2, "status": "DISABLED"})
    assert ("PATCH", "/api/users", {"uuid": "u-22", "status": "DISABLED"}) in calls

    # Also test direct uppercase action fallback when PATCH returns 400 for both id & uuid
    action_calls: list[tuple[str, str]] = []

    async def _patch_reject(path: str, json: dict | None = None, **_kw):
        req = httpx.Request("PATCH", "https://panel.example.com" + path)
        return httpx.Response(400, json={"message": "use actions"}, request=req)

    async def _post_action(path: str, json: dict | None = None, **_kw):
        action_calls.append(("POST", path))
        req = httpx.Request("POST", "https://panel.example.com" + path)
        return httpx.Response(200, json={"response": {"status": "DISABLED"}}, request=req)

    client2 = RemnawaveClient("https://panel.example.com", "tok-test")
    client2._client = SimpleNamespace(patch=_patch_reject, get=_get, post=_post_action)
    res2 = await client2.set_user_status(2, "DISABLED")
    assert res2 is not None and res2["status"] == "DISABLED"
    assert ("POST", "/api/users/u-22/actions/disable") in action_calls


@pytest.mark.anyio
async def test_freeze_lifetime_limit_two_and_max_seven_days(session_factory) -> None:
    """Freeze allows max 2 total freezes across months (not 2/month) and caps max_days at 7."""
    t_jan = datetime(2026, 1, 10, 12, 0, tzinfo=timezone.utc)
    t_feb = datetime(2026, 2, 15, 12, 0, tzinfo=timezone.utc)
    t_mar = datetime(2026, 3, 20, 12, 0, tzinfo=timezone.utc)

    remna = MagicMock()
    remna.set_user_status = AsyncMock(return_value={"status": "DISABLED"})
    remna.update_user_subscription = AsyncMock(return_value={"status": "ACTIVE"})
    cache = FastCache()

    async with session_factory() as session:
        session.add(User(telegram_id=88101, username="lifefreeze", language="fa"))
        await AppSettingRepository(session).set("freeze_max_days", "21")
        await session.commit()

        store = await get_store_settings(session)
        assert store.freeze_monthly_limit == 2
        assert store.freeze_max_days == 7  # Hard capped at 7 days max

        acc = {"id": 901, "username": "lf901", "status": "ACTIVE", "expireAt": (t_jan + timedelta(days=20)).isoformat()}
        ok1, code1, st1 = await pause_subscription(session, remna, 88101, acc, cache=cache, now=t_jan)
        assert ok1 and code1 == "paused"
        assert st1["used_total"] == 1 and st1["max_days"] == 7

        acc["status"] = "DISABLED"
        ok_r1, _, _ = await resume_subscription(session, remna, 88101, acc, cache=cache, now=t_jan + timedelta(days=2))
        assert ok_r1

        # Next month -> still counts toward lifetime total (2/2), NOT reset to 0!
        acc["status"] = "ACTIVE"
        acc["expireAt"] = (t_feb + timedelta(days=18)).isoformat()
        ok2, code2, st2 = await pause_subscription(session, remna, 88101, acc, cache=cache, now=t_feb)
        assert ok2 and code2 == "paused"
        assert st2["used_total"] == 2 and st2["total_limit"] == 2

        acc["status"] = "DISABLED"
        ok_r2, _, _ = await resume_subscription(session, remna, 88101, acc, cache=cache, now=t_feb + timedelta(days=2))
        assert ok_r2

        # Third month -> blocked because lifetime total = 2/2 already consumed
        acc["status"] = "ACTIVE"
        acc["expireAt"] = (t_mar + timedelta(days=10)).isoformat()
        ok3, code3, st3 = await pause_subscription(session, remna, 88101, acc, cache=cache, now=t_mar)
        assert ok3 is False and code3 == "monthly_limit_reached"
        assert st3["can_freeze_now"] is False

        # Empty serialize defaults
        empty_st = serialize_freeze_state(None)
        assert empty_st["max_days"] == 7 and empty_st["total_limit"] == 2


@pytest.mark.anyio
async def test_expired_crypto_invoice_notifies_user_once_bilingual(session_factory) -> None:
    """When a pending crypto invoice expires without payment, watcher notifies user once in their language."""
    async with session_factory() as session:
        session.add_all([
            User(telegram_id=88201, username="exp_en", language="en"),
            User(telegram_id=88202, username="exp_fa", language="fa"),
        ])
        await session.flush()
        inv_en = CryptoInvoice(
            telegram_id=88201,
            amount_toman=100_000,
            amount_ton="10.0500",
            nanotons=10_050_000,
            currency="TRX",
            comment="EXP1",
            pay_address="TTestAddr",
            status="pending",
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=2),
        )
        inv_fa = CryptoInvoice(
            telegram_id=88202,
            amount_toman=200_000,
            amount_ton="0.7000",
            nanotons=700_000_000,
            currency="TON",
            comment="EXP2",
            pay_address="UQTestAddr",
            status="pending",
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=2),
        )
        session.add_all([inv_en, inv_fa])
        await session.commit()

        bot_mock = MagicMock()
        bot_mock.send_message = AsyncMock()
        await verify_and_process_multi_chain_payments(bot_mock, session_factory)

        # Verify EN invoice received English expiration message and status became expired
        assert bot_mock.send_message.await_count == 2
        sent_by_uid = {c.args[0]: c.args[1] for c in bot_mock.send_message.await_args_list}
        assert "Expired" in sent_by_uid[88201] and "TRX" in sent_by_uid[88201]
        assert "انقضای مهلت" in sent_by_uid[88202]

        # Re-running does NOT send duplicate notifications
        bot_mock.send_message.reset_mock()
        await verify_and_process_multi_chain_payments(bot_mock, session_factory)
        bot_mock.send_message.assert_not_awaited()


def test_translate_chain_message_english() -> None:
    """Blockchain verification errors translate cleanly into English when lang='en'."""
    fa_msg = "مبلغ واریزی (9.5000 TRX) کمتر از مقدار فاکتور (10.0500 TRX) است."
    en_msg = translate_chain_message(fa_msg, currency_code="TRX", currency_en="TRON", lang="en")
    assert "9.5000 TRX" in en_msg and "10.0500 TRX" in en_msg and "less" in en_msg.lower()
    assert translate_chain_message("تراکنش هنوز در شبکه ترون تأیید نشده است.", "TRX", "TRON", "en").startswith("Transaction not confirmed")


@pytest.mark.anyio
async def test_crypto_check_endpoints_honor_english_language(session_factory) -> None:
    """Check Status and TRX verify return English messages when X-App-Language: en."""
    async with session_factory() as session:
        session.add(User(telegram_id=88301, username="ck_en", language="en"))
        await AppSettingRepository(session).set("crypto_enabled", "1")
        await AppSettingRepository(session).set("trx_enabled", "1")
        await AppSettingRepository(session).set("ton_wallet_address", "EQTEST")
        await AppSettingRepository(session).set("trx_wallet_address", "TTestAddr123")
        await session.flush()
        inv = CryptoInvoice(
            telegram_id=88301,
            amount_toman=100_000,
            amount_ton="0.6970",
            nanotons=697_000_000,
            currency="TON",
            comment="CHK1",
            pay_address="EQTEST",
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=30),
        )
        session.add(inv)
        await session.commit()
        inv_id = inv.id

    settings = SimpleNamespace(
        BOT_TOKEN=BOT_TOKEN, ADMIN_IDS=[999001], WEB_TRUSTED_ORIGINS=[],
        TIMEZONE="Asia/Tehran", TOPUP_MIN_AMOUNT=10000, TOPUP_MAX_AMOUNT=50000000,
        CARD_NUMBER="", CARD_HOLDER="", EXPIRY_GRACE_DAYS=3, EXPIRY_REMIND_DAYS="3,1,0",
        ADMIN_TOPIC_TOPUPS=None, ADMIN_TOPIC_ORDERS=None, ADMIN_TOPIC_SUPPORT=None,
    )
    app = create_web_app(
        bot=SimpleNamespace(_me=SimpleNamespace(username="testbot")),
        session_factory=session_factory,
        remnawave=MagicMock(),
        settings=settings,
        cache=FastCache(),
    )
    headers = {
        "X-Telegram-Init-Data": generate_valid_init_data(BOT_TOKEN, {"id": 88301, "first_name": "En"}),
        "X-App-Language": "en",
    }
    with patch("bot.web.user_topup_crypto.fetch_ton_transactions", AsyncMock(return_value=[])):
        async with TestClient(TestServer(app)) as client:
            resp = await client.post("/api/user/topup/crypto/check", json={"invoice_id": inv_id}, headers=headers)
            data = await resp.json()
            assert data["ok"] is True and data["paid"] is False
            assert "TON network yet" in data["message"]

            resp_trx = await client.post("/api/user/topup/trx/verify", json={"invoice_id": inv_id, "tx_hash": ""}, headers=headers)
            data_trx = await resp_trx.json()
            assert data_trx["ok"] is False
            assert "TRX" in data_trx["message"] and not any("\u0600" <= c <= "\u06FF" for c in data_trx["message"])


@pytest.mark.anyio
async def test_red_packet_refund_exposes_refunded_amount(session_factory) -> None:
    """Refunding a group red packet sets remaining_amount=0 AND preserves refunded_amount for history UI."""
    from bot.services.engagement_service import (
        create_red_packet,
        get_user_red_packets,
        refund_red_packet,
    )

    async with session_factory() as session:
        session.add_all([
            User(telegram_id=88401, username="rp_owner", full_name="Owner", language="en"),
            Wallet(telegram_id=88401, balance=100_000),
        ])
        await session.commit()

        created = await create_red_packet(
            session, sender_telegram_id=88401, sender_name="Owner",
            total_amount=60_000, max_claims=3, split_mode="equal",
        )
        assert created["ok"] is True
        hist_pre = await get_user_red_packets(session, 88401)
        rp_id = hist_pre["sent"][0]["id"]

        # Fast-forward expiry and refund
        rp_row = await session.get(RedPacket, rp_id)
        rp_row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        await session.commit()

        ref = await refund_red_packet(session, sender_telegram_id=88401, packet_id=rp_id, lang="en")
        assert ref["ok"] is True and ref["refunded_amount"] == 60_000

        hist = await get_user_red_packets(session, 88401)
        sent_item = hist["sent"][0]
        assert sent_item["is_refunded"] is True
        assert sent_item["remaining_amount"] == 0
        assert sent_item["refunded_amount"] == 60_000


def test_new_client_apps_github_extraction_and_assets() -> None:
    """Verify TunRay, Rawline, Ghostlane registrations, tag normalization, Ghostlane APK filter, and icon files."""
    assert GITHUB_REPOS["tunray"] == "Mahan-Imanian/tunray"
    assert GITHUB_REPOS["rawline"] == "ttrroyy/RawlineMobile"
    assert GITHUB_REPOS["ghostlane"] == "ghostlane-project/ghostlane"
    assert APPSTORE_IDS["ghostlane"] == "6795355210"

    assert _clean_tag_version("rawline-1.1.8") == ("1.1.8", False)
    assert _clean_tag_version("v0.2.6") == ("0.2.6", False)
    assert _clean_tag_version("v1.0.514") == ("1.0.514", False)

    ghostlane_assets = [
        {"name": "ghostlane-cli-1.0.514-linux-arm64.apk", "browser_download_url": "https://example.com/cli-arm64.apk"},
        {"name": "ghostlane-cli-1.0.514-linux-amd64.deb", "browser_download_url": "https://example.com/cli.deb"},
        {"name": "Ghostlane-1.0.514-android-release.apk", "browser_download_url": "https://example.com/android.apk"},
        {"name": "Ghostlane-1.0.514-windows-amd64.exe", "browser_download_url": "https://example.com/win.exe"},
        {"name": "Ghostlane-1.0.514-windows-amd64-portable.zip", "browser_download_url": "https://example.com/win-portable.zip"},
        {"name": "Ghostlane-1.0.514-macos-arm64.dmg", "browser_download_url": "https://example.com/mac.dmg"},
        {"name": "Ghostlane-1.0.514-linux-amd64.AppImage", "browser_download_url": "https://example.com/linux.AppImage"},
    ]
    dl = _extract_github_downloads("ghostlane", ghostlane_assets)
    assert dl["android"]["direct_url"] == "https://example.com/android.apk"
    assert dl["windows"]["url"] == "https://example.com/win.exe"
    assert dl["windows"]["portable_url"] == "https://example.com/win-portable.zip"
    assert dl["macos"]["url"] == "https://example.com/mac.dmg"
    assert dl["linux"]["url"] == "https://example.com/linux.AppImage"

    apps_dir = Path("bot/web/static/img/apps")
    for app_id in ("tunray", "rawline", "ghostlane"):
        assert (apps_dir / f"{app_id}.png").is_file()
        assert (apps_dir / f"{app_id}.webp").is_file()


def test_template_ui_guards_for_user_feedback_items() -> None:
    """Assert critical HTML layout fixes stay intact (TON QR, copy icon side, Loyalty header, Gift unified box)."""
    wallet_html = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    assert 'id="tonQrWrap"' in wallet_html and 'id="tonQrImg"' in wallet_html
    assert wallet_html.count("ltr:flex-row-reverse") >= 3
    assert wallet_html.count("space-y-2 t-muted ps-5 list-disc") >= 3

    commerce_html = Path("bot/web/templates/partials/app/commerce_modals.html").read_text(encoding="utf-8")
    assert 'id="giftCreatedLinkInput"' in commerce_html
    assert 'data-act="closeLoyaltyModal" class="modal-close-btn shrink-0"' in commerce_html

    account_html = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    assert 'id="appShowcaseVersion" class="hidden text-[11px]' in account_html

    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    ref_idx = app_html.index('id="profileReferralNoteText"')
    assert "lightbulb.svg" in app_html[max(0, ref_idx - 260):ref_idx]


def test_recent_ui_polish_stars_freeze_and_depletion_guards() -> None:
    """Guard recent UI/pricing/feature removals: Dastkhat default, QR toggle, headers, Stars +10%, freeze/advisor cleanup."""
    from dataclasses import fields

    from bot.services.app_settings import StoreSettings
    from bot.services.crypto.crypto_rates import resolve_stars_rate

    stars_field = next(f for f in fields(StoreSettings) if f.name == "stars_rate_toman")
    assert stars_field.default == 1650
    assert resolve_stars_rate(0, 100_000) == 1430

    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    assert "font-dastkhat" in app_html[:220]
    assert "dashboardFreezeBar" not in app_html
    assert "dashboardRenewalAdvisorChip" not in app_html

    wallet_html = Path("bot/web/templates/partials/app/wallet_modals.html").read_text(encoding="utf-8")
    assert 'id="topupModalScrollBody"' in wallet_html and "scroll-right" in wallet_html
    assert wallet_html.count("topup-method-tab") >= 10
    for qr_slug in ("ton", "trx", "pol"):
        assert f'data-qr-toggle="{qr_slug}"' in wallet_html
        assert f'id="{qr_slug}QrWrap" class="hidden' in wallet_html
    hint_line = next(ln for ln in wallet_html.splitlines() if 'data-i18n="ton_copy_hint"' in ln)
    assert "Tonkeeper" not in hint_line
    assert 'data-i18n="card_lock_desc"' in wallet_html
    assert "clock.svg" in wallet_html

    account_html = Path("bot/web/templates/partials/app/account_modals.html").read_text(encoding="utf-8")
    assert "kill_all_sub" not in account_html

    i18n_js = Path("bot/web/static/js/i18n.js").read_text(encoding="utf-8")
    assert "kill_all_sub" not in i18n_js
    assert all("Tonkeeper" not in ln for ln in i18n_js.splitlines() if "ton_copy_hint:" in ln)

    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    assert "toggleSubscriptionFreeze" not in app_js

    engagement_js = Path("bot/web/static/js/engagement.js").read_text(encoding="utf-8")
    assert "dashboardRenewalAdvisorChip" not in engagement_js
    assert "عودت وجه" in engagement_js and "دریافت‌کنندگان:" in engagement_js
    rp_idx = engagement_js.index("rp-claims-toggle-btn")
    assert "${statusBadge}" in engagement_js[max(0, rp_idx - 220):rp_idx]

    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")
    assert "topupGatewayCheckWarning" in wallet_js
    assert "data-qr-toggle" in wallet_js
