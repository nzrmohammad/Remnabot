"""Tests for SRH user isolation & requestAt, admin user profile editing, and UI polish items."""
import json
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from bot.db.repositories.user_repo import UserRepository
from bot.services.remnawave import RemnawaveClient
from bot.web.admin_users_actions import post_admin_update_user_profile
from bot.web.admin_users_detail import get_admin_user_srh
from bot.web.cache import FastCache


@pytest.mark.anyio
async def test_remnawave_get_user_srh_prevents_cross_user_leak():
    """Global /api/subscription-request-history ignoring query params must never leak another user's Streisand records."""
    client = RemnawaveClient.__new__(RemnawaveClient)
    target_uuid = "11111111-1111-1111-1111-111111111111"
    other_uuid = "22222222-2222-2222-2222-222222222222"

    async def fake_get(path, params=None):
        resp = MagicMock()
        if path == "/api/subscription-request-history":
            resp.status_code = 200
            resp.json.return_value = {
                "response": {
                    "records": [
                        {
                            "userUuid": other_uuid,
                            "userAgent": "Streisand/1.9.2",
                            "requestIp": "5.5.5.5",
                            "requestAt": "2026-11-11T10:00:00Z",
                        }
                    ]
                }
            }
            return resp
        resp.status_code = 404
        return resp

    client._client = MagicMock()
    client._client.get = AsyncMock(side_effect=fake_get)

    # Target user has NO records; must get [] instead of other user's Streisand record
    records = await client.get_user_srh(42, user_uuid=target_uuid, size=50)
    assert records == []

    # Target user HAS one record mixed with another user's record; only target's is returned
    async def fake_get_mixed(path, params=None):
        resp = MagicMock()
        if path == "/api/subscription-request-history":
            resp.status_code = 200
            resp.json.return_value = {
                "response": {
                    "records": [
                        {
                            "userUuid": other_uuid,
                            "userAgent": "Streisand/1.9.2",
                            "requestIp": "5.5.5.5",
                            "requestAt": "2026-11-11T10:00:00Z",
                        },
                        {
                            "userUuid": target_uuid,
                            "userAgent": "v2rayNG/1.8.5",
                            "requestIp": "9.9.9.9",
                            "requestAt": "2026-11-11T09:30:00Z",
                        },
                    ]
                }
            }
            return resp
        resp.status_code = 404
        return resp

    client._client.get = AsyncMock(side_effect=fake_get_mixed)
    filtered = await client.get_user_srh(42, user_uuid=target_uuid, size=50)
    assert len(filtered) == 1
    assert filtered[0]["userAgent"] == "v2rayNG/1.8.5"


@pytest.mark.anyio
async def test_remnawave_get_user_srh_empty_user_endpoint_stops_fallback():
    """If user-specific SRH endpoint explicitly returns empty [], do not fall back to global."""
    client = RemnawaveClient.__new__(RemnawaveClient)
    target_uuid = "11111111-1111-1111-1111-111111111111"
    called_paths = []

    async def fake_get(path, params=None):
        called_paths.append(path)
        resp = MagicMock()
        resp.status_code = 200
        resp.json.return_value = {"response": {"records": []}}
        return resp

    client._client = MagicMock()
    client._client.get = AsyncMock(side_effect=fake_get)

    records = await client.get_user_srh(42, user_uuid=target_uuid, size=50)
    assert records == []
    assert called_paths == [f"/api/users/{target_uuid}/subscription-request-history"]


@pytest.mark.anyio
async def test_admin_user_srh_parses_request_at_and_ignores_null_param():
    """get_admin_user_srh must parse requestAt and ignore literal 'null' user_id query params."""
    mock_remna = MagicMock()
    mock_remna.get_users_by_telegram_id = AsyncMock(return_value=[{"id": 77, "uuid": "uuid-77"}])
    mock_remna.get_user_srh = AsyncMock(return_value=[
        {
            "userUuid": "uuid-77",
            "requestIp": "185.10.10.10",
            "userAgent": "Happ/2.1.0",
            "requestAt": "2026-11-10T12:30:00Z",
        }
    ])

    app = web.Application()
    app["remnawave"] = mock_remna

    req = make_mocked_request("GET", "/api/admin/user/srh?telegram_id=555&user_id=null", app=app)
    with patch("bot.web.admin_users_detail._check_admin", return_value={"id": 1, "is_admin": True}):
        resp = await get_admin_user_srh(req)

    assert resp.status == 200
    payload = json.loads(resp.text)
    assert payload["ok"] is True
    assert len(payload["data"]) == 1
    item = payload["data"][0]
    assert item["request_at"] == "2026-11-10T12:30:00Z"
    assert item["date_str"] != "—"
    assert item["relative_time"] != "—"
    mock_remna.get_user_srh.assert_awaited_once_with("77", user_uuid="uuid-77", size=50)


@pytest.mark.anyio
async def test_admin_update_user_profile_and_validation(session_factory):
    """Admin can edit user's full_name, phone_number, and birth_date from inspector, including duplicate/date guards."""
    async with session_factory() as session:
        u_repo = UserRepository(session)
        await u_repo.get_or_create(8801, "user_one", "User One")
        u2 = await u_repo.get_or_create(8802, "user_two", "User Two")
        u2.phone_number = "09120000002"
        await session.commit()

    app = web.Application()
    app["session_factory"] = session_factory
    app["cache"] = FastCache(redis_client=None)

    def _make_req(body: dict):
        req = make_mocked_request("POST", "/api/admin/user/profile", app=app)
        req.json = AsyncMock(return_value=body)
        return req

    # Non-admin rejected
    with patch("bot.web.admin_users_actions._check_admin", return_value=None):
        r_forbid = await post_admin_update_user_profile(_make_req({"telegram_id": 8801}))
        assert r_forbid.status == 403

    with patch("bot.web.admin_users_actions._check_admin", return_value={"id": 1, "is_admin": True}):
        # Invalid Jalali birth date rejected
        r_bad_bday = await post_admin_update_user_profile(
            _make_req({"telegram_id": 8801, "birth_date": "1375/12/31"})
        )
        assert r_bad_bday.status == 400

        # Duplicate phone number rejected
        r_dup_phone = await post_admin_update_user_profile(
            _make_req({"telegram_id": 8801, "phone_number": "09120000002"})
        )
        assert r_dup_phone.status == 409

        # Valid update succeeds (including Persian digits normalization)
        r_ok = await post_admin_update_user_profile(
            _make_req({
                "telegram_id": 8801,
                "full_name": "علی رضایی",
                "phone_number": "۰۹۱۲۱۱۱۱۱۱۱",
                "birth_date": "۱۳۷۵/۰۷/۲۲",
            })
        )
        assert r_ok.status == 200
        data_ok = json.loads(r_ok.text)
        assert data_ok["ok"] is True
        assert data_ok["user"]["full_name"] == "علی رضایی"
        assert data_ok["user"]["phone_number"] == "+989121111111"
        assert data_ok["user"]["birth_date"] == "1375/07/22"

    async with session_factory() as session:
        refreshed = await UserRepository(session).get_by_telegram_id(8801)
        assert refreshed is not None
        assert refreshed.full_name == "علی رضایی"
        assert refreshed.phone_number == "+989121111111"
        assert refreshed.birth_date == "1375/07/22"


def test_ui_fixes_markup_and_js_contracts():
    """Verify modal layouts, removed cancel/refresh buttons, expiring contrast, icon bg removal, and redesigned devices."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    profile_py = Path("bot/handlers/profile.py").read_text(encoding="utf-8")

    # 1. Kill All & Kill Single Device modals: header flex close button & no Cancel button
    for modal_id, next_marker in (
        ("killAllSessionsModal", 'id="killSingleDeviceModal"'),
        ("killSingleDeviceModal", 'id="checkoutConfirmModal"'),
    ):
        start = app_html.find(f'id="{modal_id}"')
        end = app_html.find(next_marker, start + 1)
        assert start != -1 and end != -1
        block = app_html[start:end]
        assert "modal-close-btn shrink-0" in block
        assert "modal-close-btn absolute top-3 left-3" not in block
        assert "انصراف" not in block

    # 2. Modify user modal (افزایش حجم و تمدید اشتراک): no Cancel button
    mod_start = admin_html.find('id="modifyUserModal"')
    mod_end = admin_html.find('id="walletModal"', mod_start)
    mod_block = admin_html[mod_start:mod_end]
    assert "انصراف" not in mod_block

    # 3. HWID modal: no refresh icon button in header
    hwid_start = admin_html.find('id="hwidModal"')
    hwid_end = admin_html.find('id="bulkUsersModal"', hwid_start)
    hwid_block = admin_html[hwid_start:hwid_end]
    assert "refreshCurrentDeviceTab" not in hwid_block

    # 4. Admin users expiring badge is icon-only semantic warning pill with accessible label
    assert 'badge badge-warn !px-1.5 !py-1' in admin_users_js
    assert 'aria-label="رو به اتمام"' in admin_users_js

    # 5. Admin devices tab redesigned like user's active sessions
    assert "window.parseDeviceMeta" in admin_users_js
    assert "کلاینت:" in admin_users_js
    assert "زمان ثبت:" in admin_users_js
    assert "آخرین فعالیت:" in admin_users_js

    # 6. User profile modal has birthday-only admin edit UI with icon-only toggle, and bot profile menu hides Edit Birthday when set
    assert 'id="userProfModalEditToggleBtn"' in admin_html
    assert 'id="userProfEditBirthday"' in admin_html
    assert 'id="userProfEditPhone"' not in admin_html
    assert 'id="userProfEditFullName"' not in admin_html
    assert "<span>ویرایش</span>" not in admin_html[admin_html.find('id="userProfileModal"'):admin_html.find('id="modifyUserModal"')]
    assert "saveUserProfileEdit" in admin_users_js
    assert "ویرایش تاریخ تولد" not in profile_py

    # 7. Recommended & alternative app icons in app.js are gold/silver SVG medals with no tinted circular background
    assert 'bg-amber-500/25' not in app_js
    assert 'bg-sky-500/20' not in app_js
    assert ("medal-gold.svg" in app_js or "uiIcon('medal_gold'" in app_js) and """title="${_appTr('پیشنهادی', 'Recommended')}">""" in app_js
    assert "medal-silver.svg" in app_js and """title="${_appTr('جایگزین', 'Alternative')}">""" in app_js

    # 8. Admin devices modal: overflow guards, no IP copy icon in devices tab, create user squad mandatory & HWID placeholder
    assert "btn-copy-hwid-ip" in admin_users_js
    assert 'data-ip="${escapeHtml(ip)}" title="کلیک جهت کپی آی‌پی">${escapeHtml(ip)}</button>' in admin_users_js
    assert 'placeholder="خالی = پیش‌فرض پنل"' in admin_html
    assert "انتخاب اسکواد داخلی الزامی است" in admin_users_js
    create_start = admin_html.find('id="createUserModal"')
    create_end = admin_html.find('id="planPickerModal"', create_start)
    create_block = admin_html[create_start:create_end]
    assert "s-danger-soft border" in create_block
    assert "اختیاری" not in create_block[create_block.find("اسکواد داخلی"):]

    # 9. Admin node billing strip & Iran flag badge & Admin apps tutorial cleanup
    admin_nodes_js = Path("bot/web/static/js/admin_nodes.js").read_text(encoding="utf-8")
    admin_plans_js = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")
    admin_settings_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("admin_settings", "admin_github_sync")
    )
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    components_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    assert "قیمت تمام‌شده به ازای هر گیگ:" in admin_nodes_js
    assert "قیمت تمام‌شده هر گیگ:" not in admin_nodes_js
    assert "roi_percent" not in admin_nodes_js
    assert "iran" in admin_plans_js and "سرور ایران" in admin_plans_js
    assert "badge-iran" in shop_js and "btn-plan-iran" in shop_js
    assert ".shop-plan-badge.badge-iran" in components_css and ".btn-plan-iran" in components_css
    assert "appTutorial_" not in admin_html
    assert "appTutorial_" not in admin_settings_js
    assert "لینک دانلود نسخه اصلی / نصبی (Setup):" not in admin_html
    assert "لینک دانلود نسخه نصبی (Setup):" in admin_html
    assert 'data-store-only="1"' in admin_html
    assert "storeOnly" in admin_settings_js
    assert "DL_ICON_PLAYSTORE" in app_js and "DL_ICON_APPSTORE" in app_js and "DL_ICON_DIRECT" in app_js

    # 10. Banned lock screen, app label cleanup, v2raytun, SRH stacked LTR layout & node FX subrow
    assert 'id="systemBannedScreen"' in app_html
    assert "applySystemBlockScreen('banned'" in app_js
    assert "لینک دانلود نرم‌افزار (اپ‌استور):" not in admin_html
    assert "لینک دانلود نرم‌افزار (گوگل‌پلی):" not in admin_html
    assert "لینک دانلود گیت‌هاب / مستقیم" not in admin_html
    assert "لینک دانلود مستقیم:" in admin_html
    assert "appDownloadExtra_macos_hiddify" in admin_html
    assert "id: 'v2raytun'" in app_js
    assert "v2raytun:" in admin_settings_js
    assert "ارائه‌دهنده (هاست)" not in admin_nodes_js
    assert "هزینه ارزی سرویس:" in admin_nodes_js
    assert "scroll-right pl-2 pr-2.5 text-xs" in admin_html[admin_html.find('id="hwidModal"'):admin_html.find('id="bulkUsersModal"')]
    assert "'موفق'" not in admin_users_js[admin_users_js.find("async loadUserSrh"):admin_users_js.find("async loadHwidDevices")]

    # 11. v2RayTun real PNG/WebP icon, node cost rows (Toman + Dollar + Euro, no due border/icon, inline provider/cost),
    #     user profile no Back button, plans header swap, planModal scroll padding, coupon Toman below price & "+ کارت شارژ"
    assert Path("bot/web/static/img/apps/v2raytun.png").is_file()
    assert Path("bot/web/static/img/apps/v2raytun.webp").is_file()
    assert "هزینه یورویی سرور:" in admin_nodes_js
    assert "🗓️" not in admin_nodes_js
    assert 'روز مانده</span>' in admin_nodes_js
    prof_start = admin_html.find('id="userProfModalEditBody"')
    prof_end = admin_html.find('id="modifyUserModal"', prof_start)
    assert "بازگشت" not in admin_html[prof_start:prof_end]
    plan_modal_start = admin_html.find('id="planModal"')
    plan_modal_end = admin_html.find('id="couponModal"', plan_modal_start)
    assert "py-2 px-2.5" in admin_html[plan_modal_start:plan_modal_end]
    assert "تولید کارت شارژ" not in admin_html[admin_html.find('id="subtabContentCoupons"'):admin_html.find('id="tab-admin-nodes"')]
    assert 'src="/static/img/icons/plus.svg?v=fl2"' in admin_html and '<span>کارت شارژ</span>' in admin_html
    assert "<span>+</span> کارت شارژ" not in admin_html
    assert "Top Row: Price and تومان on Right, Icons + Name + statusBadge flush Left" in admin_plans_js
    assert "flex-col items-center justify-center flex-shrink-0 text-center leading-tight min-w-[45px]" in admin_plans_js


@pytest.mark.anyio
async def test_srh_incy_no_duplicate_os_and_v2raytun_detection():
    """Verify _parse_client_app avoids duplicate OS label on Incy and recognizes v2RayTun."""
    from bot.web.admin_users_detail import _parse_client_app

    incy_win = _parse_client_app("Incy/1.0.8 Windows")
    assert incy_win["name"] == "Incy"
    assert incy_win["tag"] == "ویندوز"

    tun_ios = _parse_client_app("v2RayTun/2.4.0 CFNetwork iOS")
    assert tun_ios["name"] == "v2RayTun"
    assert tun_ios["tag"] == "iOS"


@pytest.mark.anyio
async def test_payment_methods_chart_includes_all_gateways(session_factory):
    """Verify payment distribution includes manual card, auto card, TON, TRX, POL, and Stars."""
    from datetime import datetime, timezone

    from bot.db.models import CardAutoInvoice, CryptoInvoice, Topup, TopupStatus, User
    from bot.web.admin_overview_charts import _calc_retention_and_payments

    async with session_factory() as session:
        session.add_all([User(telegram_id=101, username="u101"), User(telegram_id=102, username="u102")])
        await session.flush()
        session.add(Topup(telegram_id=101, amount=100_000, status=TopupStatus.APPROVED.value, receipt_hash="photo:abc"))
        session.add(Topup(telegram_id=102, amount=50_000, status=TopupStatus.APPROVED.value, receipt_hash="stars:xyz"))
        session.add(CardAutoInvoice(
            invoice_uuid="ca-1",
            telegram_id=103,
            base_amount=200_000,
            exact_amount=200_123,
            exact_rial=2_001_230,
            card_number="6037",
            card_holder="Test",
            status="paid",
            expires_at=datetime.now(timezone.utc),
        ))
        session.add(CryptoInvoice(
            telegram_id=104, amount_toman=300_000, amount_ton="1.5", nanotons=1500, currency="ton", comment="t1", pay_address="a1", status="paid", expires_at=datetime.now(timezone.utc)
        ))
        session.add(CryptoInvoice(
            telegram_id=105, amount_toman=400_000, amount_ton="10", nanotons=1000, currency="TRX", comment="t2", pay_address="a2", status="paid", expires_at=datetime.now(timezone.utc)
        ))
        session.add(CryptoInvoice(
            telegram_id=106, amount_toman=500_000, amount_ton="20", nanotons=2000, currency="POL", comment="t3", pay_address="a3", status="paid", expires_at=datetime.now(timezone.utc)
        ))
        await session.commit()

        p_dist, _ = await _calc_retention_and_payments(session, datetime.now(timezone.utc))
        stats = dict(zip(p_dist["labels"], zip(p_dist["counts"], p_dist["volumes"], strict=True), strict=True))
        assert stats["کارت به کارت (دستی)"] == (1, 100_000)
        assert stats["کارت به کارت (خودکار)"] == (1, 200_000)
        assert stats["تون‌کوین (TON)"] == (1, 300_000)
        assert stats["ترون (TRX)"] == (1, 400_000)
        assert stats["پلیگان (POL)"] == (1, 500_000)
        assert stats["تلگرام استارز (XTR)"] == (1, 50_000)

    # Guard against PostgreSQL GroupingError: must group directly on CryptoInvoice.currency column
    charts_src = Path("bot/web/admin_overview_charts.py").read_text(encoding="utf-8")
    assert ".group_by(CryptoInvoice.currency)" in charts_src

    # 12. Iran badge border removal & margin separation, colored OS icons, larger medals, 6h manual-card lock UI
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    components_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")

    iran_badge_css = components_css[components_css.find(".shop-plan-badge.badge-iran"):components_css.find(".btn-plan-iran") + 260]
    assert "border-bottom: 2px solid #ffffff" not in iran_badge_css
    assert "rgba(255, 255, 255, 0.65)" not in iran_badge_css
    assert "flex items-center justify-between gap-2" in shop_js
    assert """medal-pulse-gold inline-flex items-center justify-center leading-none bg-transparent border-0 shadow-none flex-shrink-0" title="${_appTr('پیشنهادی', 'Recommended')}">""" in app_js
    for color_hex in ("#22c55e", "#3ddc84", "#f25022", "#38bdf8", "#f59e0b"):
        assert color_hex in app_html
        assert color_hex in admin_html
    assert 'id="manualReceiptToggleWrapper"' in app_html
    assert 'id="manualReceiptLockBanner"' in app_html
    assert "applyManualCardLockState" in wallet_js
    assert "_cardTopupGuardState.manualBlockUntilMs" in wallet_js


@pytest.mark.anyio
async def test_manual_card_blocked_for_1h_after_card_auto_invoice_and_clears_on_cancel(session_factory, tmp_path, monkeypatch):
    """Ensure pending/paid CardAutoInvoice blocks manual card topup for 1h across WebApp and Bot, and cancelling clears lock & countdown immediately."""
    import base64
    from contextlib import asynccontextmanager
    from datetime import datetime, timedelta, timezone
    from types import SimpleNamespace

    from bot.db.models import CardAutoInvoice
    from bot.db.repositories.card_auto_repo import MANUAL_CARD_COOLDOWN_HOURS, CardAutoRepository
    from bot.handlers.wallet import c2c_cancel_callback, c2c_manual_receipt_callback
    from bot.web.cache import FastCache
    from bot.web.user_topup import (
        get_user_topup_card_auto_status,
        get_user_topup_info,
        post_user_topup_card,
        post_user_topup_card_auto_cancel,
    )

    assert MANUAL_CARD_COOLDOWN_HOURS == 1
    monkeypatch.chdir(tmp_path)
    tg_id = 555666777
    now = datetime.now(timezone.utc)
    store = SimpleNamespace(
        card_require_phone_verification=False,
        card_number="6219861912345678",
        card_holder="Test",
        card_enabled=True,
        card_auto_enabled=True,
        crypto_enabled=False,
        trx_enabled=False,
        pol_enabled=False,
        stars_enabled=False,
        topup_min_amount=10000,
        topup_max_amount=50000000,
    )
    cache = FastCache(redis_client=None)

    async with session_factory() as session:
        @asynccontextmanager
        async def _fake_db_session(_req):
            yield session

        def _make_post_req(img_payload: bytes, amount: int = 50000):
            b64 = "data:image/jpeg;base64," + base64.b64encode(b"\xff\xd8\xff\xe0" + img_payload).decode()
            body = {"amount": amount, "receipt_text": "", "receipt_image": b64}
            req = make_mocked_request("POST", "/api/user/topup/card")
            fake_app = {"cache": cache, "bot": None, "settings": SimpleNamespace(ADMIN_CHAT_ID=0)}
            return SimpleNamespace(app=fake_app, headers=req.headers, query={}, json=AsyncMock(return_value=body))

        # 1. Pending auto-invoice locks manual entry & upload for 1h (~3600s)
        pending_inv = CardAutoInvoice(
            invoice_uuid="c2c_lock_pending",
            telegram_id=tg_id,
            base_amount=50000,
            exact_amount=50321,
            exact_rial=503210,
            card_number="6219861912345678",
            card_holder="Test",
            status="pending",
            expires_at=now + timedelta(minutes=55),
            created_at=now,
        )
        session.add(pending_inv)
        await session.commit()

        info_req = SimpleNamespace(app={"cache": cache}, query={}, headers={})
        with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False, "first_name": "T"}, None)), \
             patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
             patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
             patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
            info_resp = await get_user_topup_info(info_req)
            info_data = json.loads(info_resp.text)
            assert info_data["manual_card_blocked"] is True
            assert 3000 < info_data["manual_card_block_remaining_seconds"] <= 3600

            post_resp = await post_user_topup_card(_make_post_req(b"receipt-pending" * 8, amount=50000))
            assert post_resp.status == 400
            post_data = json.loads(post_resp.text)
            assert post_data["error"] == "manual_card_cooldown"

        # 1b. Cancelling the main card-auto invoice must immediately clear lock, countdown & cached topup_info
        cancel_req = SimpleNamespace(
            app={"cache": cache},
            headers={},
            query={},
            json=AsyncMock(return_value={"uuid": "c2c_lock_pending"}),
        )
        status_req = SimpleNamespace(app={"cache": cache}, headers={}, query={})
        with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False, "first_name": "T"}, None)), \
             patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
             patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
             patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
            cancel_resp = await post_user_topup_card_auto_cancel(cancel_req)
            cancel_data = json.loads(cancel_resp.text)
            assert cancel_data["ok"] is True
            assert cancel_data["status"] == "cancelled"
            assert cancel_data["manual_card_blocked"] is False
            assert cancel_data["manual_card_block_remaining_seconds"] == 0

            status_resp = await get_user_topup_card_auto_status(status_req)
            status_data = json.loads(status_resp.text)
            assert status_data["status"] == "none"
            assert status_data["manual_card_blocked"] is False

            info_after_cancel = json.loads((await get_user_topup_info(info_req)).text)
            assert info_after_cancel["manual_card_blocked"] is False
            assert info_after_cancel["manual_card_block_remaining_seconds"] == 0

        # Restore a pending invoice & invalidate cache cleanly, then verify bot c2c_cancel_callback clears cache & unlocks
        pending_inv_bot = CardAutoInvoice(
            invoice_uuid="c2c_lock_bot",
            telegram_id=tg_id,
            base_amount=60000,
            exact_amount=60321,
            exact_rial=603210,
            card_number="6219861912345678",
            card_holder="Test",
            status="pending",
            expires_at=now + timedelta(minutes=55),
            created_at=now,
        )
        session.add(pending_inv_bot)
        await session.commit()
        await cache.invalidate_user(tg_id)

        # Bot callback c2c_manual_receipt_callback must refuse while locked
        call = MagicMock()
        call.from_user = SimpleNamespace(id=tg_id, username="tester")
        call.data = f"wallet:manual_receipt:{pending_inv_bot.invoice_uuid}"
        call.answer = AsyncMock()
        mock_user_repo = MagicMock()
        mock_user_repo.get_or_create = AsyncMock(return_value=SimpleNamespace(telegram_id=tg_id, language="fa"))
        mock_state = MagicMock()
        mock_state.set_state = AsyncMock()
        mock_state.clear = AsyncMock()
        await c2c_manual_receipt_callback(call, MagicMock(), mock_user_repo, session, mock_state)
        call.answer.assert_awaited_once()
        assert call.answer.call_args.kwargs.get("show_alert") is True
        mock_state.set_state.assert_not_awaited()

        # Warm cache while pending, then cancel via bot callback -> cache must invalidate immediately
        with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False, "first_name": "T"}, None)), \
             patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
             patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
             patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
            warm_data = json.loads((await get_user_topup_info(info_req)).text)
            assert warm_data["manual_card_blocked"] is True

        bot_cancel_call = MagicMock()
        bot_cancel_call.from_user = SimpleNamespace(id=tg_id, username="tester")
        bot_cancel_call.data = f"wallet:c2c_cancel:{pending_inv_bot.invoice_uuid}"
        bot_cancel_call.answer = AsyncMock()
        with patch("bot.handlers.wallet._render_wallet", AsyncMock()):
            await c2c_cancel_callback(bot_cancel_call, MagicMock(), mock_user_repo, session, mock_state, cache=cache)
        with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False, "first_name": "T"}, None)), \
             patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
             patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
             patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
            after_bot_cancel = json.loads((await get_user_topup_info(info_req)).text)
            assert after_bot_cancel["manual_card_blocked"] is False

        # 2. Paid auto-invoice within 1h STILL locks manual upload even when amount differs
        paid_inv = CardAutoInvoice(
            invoice_uuid="c2c_lock_paid",
            telegram_id=tg_id,
            base_amount=50000,
            exact_amount=50444,
            exact_rial=504440,
            card_number="6219861912345678",
            card_holder="Test",
            status="paid",
            expires_at=now + timedelta(minutes=30),
            created_at=now - timedelta(minutes=30),
            paid_at=now - timedelta(minutes=30),
        )
        session.add(paid_inv)
        await session.commit()

        with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False, "first_name": "T"}, None)), \
             patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
             patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
             patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
            post_paid_resp = await post_user_topup_card(_make_post_req(b"receipt-paid-diff" * 8, amount=50000))
            assert post_paid_resp.status == 400
            assert json.loads(post_paid_resp.text)["error"] == "manual_card_cooldown"

        # 3. Past 1 hour unlocks cleanly
        paid_inv.paid_at = now - timedelta(hours=1, minutes=1)
        paid_inv.created_at = now - timedelta(hours=1, minutes=1)
        await session.commit()

        block = await CardAutoRepository(session).get_manual_card_block_info(tg_id)
        assert block is None

        with patch("bot.web.user_topup.require_user", return_value=({"id": tg_id, "is_preview": False, "first_name": "T"}, None)), \
             patch("bot.web.user_topup.enforce_invite_only", AsyncMock(return_value=None)), \
             patch("bot.web.user_topup.db_session", side_effect=_fake_db_session), \
             patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)):
            post_ok_resp = await post_user_topup_card(_make_post_req(b"receipt-after-1h" * 8, amount=50000))
            assert post_ok_resp.status == 200


@pytest.mark.anyio
async def test_node_billing_inline_rows_due_date_ui_plan_align_and_due_alert(session_factory):
    """Verify inline node revenue/profit rows, per-GB label, polished date input & fonts, left-aligned plan icons, and immediate/retryable 3-day node alerts."""
    from datetime import datetime, timedelta, timezone

    from aiohttp.test_utils import make_mocked_request

    from bot.db.repositories.node_cost_repo import NodeCostRepository
    from bot.services.node_monitor import check_nodes_billing_due_dates
    from bot.web.admin_infra_api import post_admin_node_cost
    from bot.web.cache import FastCache

    admin_nodes_js = Path("bot/web/static/js/admin_nodes.js").read_text(encoding="utf-8")
    admin_plans_js = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    components_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")

    # 1. Node inline revenue/net profit rows & per-GB label
    rev_idx = admin_nodes_js.find("درآمد تخمینی نود:")
    prof_idx = admin_nodes_js.find("سود/زیان خالص:")
    assert 'flex items-center justify-between gap-2' in admin_nodes_js[rev_idx - 300:prof_idx]
    assert 'flex items-center justify-between gap-2' in admin_nodes_js[prof_idx - 300:prof_idx + 20]
    assert "قیمت تمام‌شده به ازای هر گیگ:" in admin_nodes_js

    # 2. Node billing modal: deduplicated panel description, separated due tab, polished Vazirmatn date input & no font-mono
    billing_modal = admin_html[admin_html.find('id="nodeBillingModal"'):admin_html.find('id="campaignDetailModal"')]
    assert "node-date-input" in billing_modal
    assert "[color-scheme:dark]" not in billing_modal
    assert 'data-act="adminActions.addDaysToNodeBillingDueDate" data-args="[30]"' in billing_modal
    assert ">توضیحات سرور:</label>" in billing_modal
    assert "توضیحات سرور در پنل:" not in billing_modal
    assert "یادداشت و مشخصات:" not in billing_modal
    assert "scroll-right" in billing_modal
    assert 'id="nodeBillingInboundsWrap" class="hidden grid grid-cols-2 gap-1.5 pt-1"' in billing_modal
    assert 'id="adminContentArea"' in admin_html and 'overflow-y-auto custom-scroll scroll-right p-4"' in admin_html
    assert 'id="deleteNodeFromModalBtn"' not in billing_modal and 'id="nodeBillingDueSourceBadge"' not in billing_modal
    plan_modal = admin_html[admin_html.find('id="planModal"'):admin_html.find('id="couponModal"')]
    assert "overflow-y-auto custom-scroll scroll-right" in plan_modal
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    assert "تعداد روز تمدید:" in admin_users_js and "تعداد روز تمدید (روز):" not in admin_users_js
    bulk_bar = admin_html[admin_html.find('id="panelHostsBulkBar"'):admin_html.find('id="panelHostsList"')]
    assert bulk_bar.find("runBulkHosts('enable')") < bulk_bar.find('id="panelHostsSelectedCount"')
    sub_row = admin_html[admin_html.find('id="panelSubUpdateInterval"'):admin_html.find('id="panelSubServeJson"') + 120]
    assert 'grid grid-cols-2 gap-2.5 items-center' in sub_row
    assert 'id="nodesStatusFilterBar"' in admin_html
    assert 'no-scrollbar' in admin_html[admin_html.find('id="nodesStatusFilterBar"'):admin_html.find('id="adminNodesFullList"')]
    assert 'id="nodeBillingBillsCard"' in billing_modal and 'id="nodeBillingBillsList"' in billing_modal
    assert 'id="nodeBillingBillsCount" class="text-[10.5px] font-sans t-muted" dir="rtl"' in billing_modal
    assert 'id="nodeBillingDueSyncStatus"' not in billing_modal
    bill_modal = admin_html[admin_html.find('id="panelBillCreateModal"'):admin_html.find('id="panelBillProviderPickerModal"')]
    assert 'id="panelBillExtendWrap"' in bill_modal and 'id="panelBillExtendNextMonth"' in bill_modal
    assert 'id="panelBillProviderPickerBtn"' in bill_modal
    assert 'مطابق پنل' not in bill_modal
    assert '<span dir="ltr" class="num-bidi inline-block font-bold">+30</span> روز' in bill_modal
    squads_pane = admin_html[admin_html.find('id="panelCtrlPane_squads"'):admin_html.find('id="panelCtrlPane_configs"')]
    assert 'id="panelInternalSquadsList"' in squads_pane and 'id="panelIntSquadEditorModal"' in admin_html
    assert squads_pane.find('id="panelInternalSquadsList"') < squads_pane.find('id="panelSubSettingsUuid"')
    hosts_toolbar = admin_html[admin_html.find('id="panelCtrlPane_hosts"'):admin_html.find('id="panelHostsBulkBar"')]
    assert hosts_toolbar.find('openHostModal()') < hosts_toolbar.find('id="panelHostsSelectAllBtn"')
    assert 'id="nodeBillingTabBtn_due"' in billing_modal
    assert 'id="syncNodePanelBillingBtn"' not in billing_modal
    assert "syncNodeBillingToPanel" not in admin_nodes_js
    assert 'id="nodesSearchInput"' in admin_html and 'id="createNodeBtn"' in admin_html
    assert 'id="panelBillsFilterBar"' in admin_html and 'id="panelBillsSummaryBar"' in admin_html
    for mid in ("nodeCreateModal", "nodeCountryPickerModal", "panelConfigProfileEditorModal", "panelExtSquadEditorModal"):
        assert f'id="{mid}"' in admin_html
    assert 'id="quickDiagnosticModal"' not in admin_html
    assert admin_html.find('id="panelCreateNodePort"') < admin_html.find('id="panelCreateNodeAddress"')
    assert admin_html.find('id="nodeBillingPanelPort"') < admin_html.find('id="nodeBillingPanelAddress"')
    assert 'id="panelCreateNodeComposeOut"' in admin_html
    assert 'id="quickDiagModeTcp"' not in admin_html
    assert 'id="nodeCountrySearchInput"' not in admin_html
    assert "مرکز کنترل پنل Remnawave" not in admin_html and 'id="refreshPanelControlBtn"' not in admin_html
    assert "سفارش معلق:" not in admin_nodes_js and "size_mb" not in admin_nodes_js
    assert "btn-delete-node" in admin_nodes_js
    assert "renderCurrencyIcon" in admin_nodes_js and "openQuickDiagnosticModal" not in admin_nodes_js
    assert 'input[type="date"]' in components_css
    assert "::-webkit-datetime-edit" in components_css
    assert "font-mono" not in charts_js

    # 3. Admin plan card: flush left with unboxed icons before English name
    plan_top = admin_plans_js[admin_plans_js.find("Top Row:"):admin_plans_js.find("Bottom Row:")]
    assert "flex items-center justify-start gap-2 min-w-0 flex-1" in plan_top
    assert -1 < plan_top.find("${pkgIconHtml}") < plan_top.find("${escapeHtml(cleanName)}")

    # 4. Failed Telegram delivery must NOT mark alert_notified=True, and saving <=3d due_date fires alert immediately
    now_utc = datetime.now(timezone.utc)
    async with session_factory() as session:
        repo = NodeCostRepository(session)
        await repo.upsert(
            node_uuid="nl-node-1",
            node_name="Netherlands",
            provider="Worldstream",
            monthly_cost_toman=1200000,
            due_date=now_utc + timedelta(days=3),
        )
        await session.commit()

    failing_bot = MagicMock()
    failing_bot.send_message = AsyncMock(side_effect=RuntimeError("Telegram temporary timeout"))
    with patch("bot.services.node_monitor.get_settings") as mock_cfg:
        mock_cfg.return_value.ADMIN_CHAT_ID = 0
        mock_cfg.return_value.ADMIN_IDS = [777001]
        mock_cfg.return_value.TIMEZONE = "Asia/Tehran"
        await check_nodes_billing_due_dates(failing_bot, session_factory)

    async with session_factory() as session:
        item = await NodeCostRepository(session).get_by_uuid("nl-node-1")
        assert item is not None and item.alert_notified is False

    ok_bot = MagicMock()
    ok_bot.send_message = AsyncMock()
    req_post = make_mocked_request(
        "POST",
        "/api/admin/infra/node-cost",
        headers={"content-type": "application/json"},
        app={
            "session_factory": session_factory,
            "cache": FastCache(),
            "bot": ok_bot,
        },
    )
    req_post.json = AsyncMock(return_value={
        "node_uuid": "nl-node-1",
        "node_name": "Netherlands",
        "provider": "Worldstream",
        "monthly_cost_toman": 1200000,
        "monthly_cost_eur": 10.0,
        "currency": "EUR",
        "due_date": (now_utc + timedelta(days=2)).strftime("%Y-%m-%d"),
    })
    with patch("bot.web.admin_infra_api._check_admin", return_value={"id": 12345, "is_admin": True}), \
         patch("bot.services.node_monitor.get_settings") as mock_cfg:
        mock_cfg.return_value.ADMIN_CHAT_ID = 0
        mock_cfg.return_value.ADMIN_IDS = [777001]
        mock_cfg.return_value.TIMEZONE = "Asia/Tehran"
        resp = await post_admin_node_cost(req_post)
        assert resp.status == 200
        assert ok_bot.send_message.called
        assert "Netherlands" in ok_bot.send_message.call_args[0][1]

    async with session_factory() as session:
        item_after = await NodeCostRepository(session).get_by_uuid("nl-node-1")
        assert item_after is not None and item_after.alert_notified is True


def test_shop_card_header_invoice_buyer_modals_and_banned_scroll_fixes():
    """Verify shop card alignment, invoice buyer alignment, light-mode report label, access mode dropdown, create/modify placeholders, bulk status picker modal, and banned scroll/CTA."""
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    app_js = "\n".join(
        Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    components_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")

    # 1. Shop card: corner badge top-left, Price & Title header, safeDesc & single-row discount badges with spacing
    assert "rounded-br-xl" in shop_js
    assert 'max-w-[46%] ${planBadge ? \'mt-4\' : \'\'}" dir="ltr"' in shop_js
    assert 'flex items-baseline justify-start gap-1.5 flex-wrap font-sans" dir="${isEn ? \'ltr\' : \'rtl\'}"' in shop_js
    assert "shop-plan-desc min-w-0 text-[10.5px] leading-snug t-muted ${isEn ? 'text-left' : 'text-right'} line-clamp-2 tracking-tight" in shop_js
    assert "border-bottom: 1.5px solid" in components_css[components_css.find("/* --- 16. Shop Plan Badges --- */"):]

    # 2. Invoice modal Buyer content full-width left-aligned in both HTML and JS (no inline-block .num-bidi override)
    buyer_idx = app_html.find('data-i18n="inv_buyer_lbl">خریدار:</span>')
    buyer_block = app_html[buyer_idx:buyer_idx + 400]
    assert 'class="w-full text-left font-sans" dir="ltr"' in buyer_block
    assert 'id="invBuyerName" class="font-bold t-main block w-full truncate text-xs select-all text-left"' in buyer_block
    assert 'id="invBuyerId" class="text-[11px] text-slate-400 font-sans block w-full select-all text-left"' in buyer_block
    assert "text-[11px] text-slate-400 font-sans block w-full select-all text-left" in app_js

    # 3. Broadcast report modal light-mode contrast
    report_block = admin_html[admin_html.find('id="broadcastReportModal"'):admin_html.find('id="dismissReportModalBtn"')]
    assert 'id="reportTargetLabel" class="text-cyan-700 dark:text-cyan-300 font-extrabold text-[11px]"' in report_block

    # 4. Access mode button matches Timezone selector styling
    assert 'id="openAccessModeModalBtn"' in admin_html
    access_btn_block = admin_html[admin_html.find('id="openAccessModeModalBtn"'):admin_html.find('id="openTimezoneModalBtn"')]
    assert 'id="accessModeBadge"' in access_btn_block
    assert "▾" in access_btn_block
    assert "t-success font-bold text-[11px] whitespace-nowrap" in admin_settings_js

    # 5. Create user modal cleanup (no asterisk before الزامی, select placeholder, input placeholders, bordered اختیاری, planPickerList scroll gap)
    create_block = admin_html[admin_html.find('id="createUserModal"'):admin_html.find('id="planPickerModal"')]
    assert "* الزامی" not in create_block
    assert '>الزامی</span>' in create_block
    assert 's-neutral-soft border text-[10.5px] font-bold px-2 py-0.5 rounded-lg font-sans">اختیاری</span>' in create_block
    assert 'placeholder="پیش\u200cفرض: خودکار"' in create_block
    assert 'id="createUserPlanLabel" class="text-xs text-white font-medium truncate">انتخاب کنید<' in create_block
    assert 'placeholder="0 = نامحدود"' in create_block
    assert 'placeholder="30"' in create_block
    assert 'id="planPickerList" class="space-y-2 flex-1 overflow-y-auto custom-scroll max-h-[72vh] text-xs px-2.5 py-1.5"' in admin_html
    assert "if (labelEl) labelEl.innerText = 'انتخاب کنید';" in admin_users_js

    # 5b. High-risk users modal device count renders in explicit RTL order (5 دستگاه, not دستگاه 5)
    admin_charts_js = Path("bot/web/static/js/admin_charts.js").read_text(encoding="utf-8")
    assert '<span>🔥</span><bdi dir="ltr" class="num-bidi font-bold">${devCount}</bdi><span>دستگاه</span>' in admin_charts_js

    # 6. Bulk users modal uses dedicated custom status picker modal instead of raw select
    bulk_block = admin_html[admin_html.find('id="bulkUsersModal"'):admin_html.find('id="bulkStatusPickerModal"')]
    assert '<select id="bulkStatusSelect"' not in bulk_block
    assert 'type="hidden" id="bulkStatusSelect"' in bulk_block
    assert "openBulkStatusPickerModal" in admin_html and "openBulkStatusPickerModal" in admin_users_js
    assert 'id="bulkStatusPickerModal"' in admin_html

    # 7. Modify user modal placeholders & labels
    mod_block = admin_html[admin_html.find('id="modifyUserModal"'):admin_html.find('id="walletModal"')]
    assert "اختیاری (0 = بدون تغییر)" not in mod_block
    assert mod_block.count('placeholder="0 = بدون تغییر"') == 2

    # 8. Banned screen dark-mode CTA polish & scroll lock
    assert "linear-gradient(135deg, #e11d48 0%, #be123c 100%)" in components_css
    assert "contentArea.classList.toggle('system-blocked-active', isBlocked)" in app_js
    assert "contentArea.classList.toggle('overflow-hidden', isBlocked)" in app_js


def test_admin_plan_card_and_picker_ltr_and_shop_compact_price():
    """Verify cube icon & active badge removal, compact inline shop card, RTL custom plan option, clean squad picker, and batch voucher modal."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    admin_plans_js = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")

    # 1. Admin plan card cube SVG icon removed & redundant 'فعال' pill removed in both plans and coupons
    assert 'title="بسته"' not in admin_plans_js
    plans_status_idx = admin_plans_js.find("adminPlansData.map(p => {")
    assert plans_status_idx != -1
    plans_status_block = admin_plans_js[plans_status_idx:plans_status_idx + 400]
    assert ">فعال<" not in plans_status_block
    assert ">غیرفعال<" in plans_status_block
    coupons_idx = admin_plans_js.find("adminCouponsData.map(c => {")
    assert coupons_idx != -1
    coupons_block = admin_plans_js[coupons_idx:coupons_idx + 450]
    assert ">فعال<" not in coupons_block
    assert ">مصرف\u200cشده<" in coupons_block

    # 2. Shop plan card: conditional price (strikethrough at top when discount, final price inside button; or regular price at top when no discount)
    assert 'class="shop-plan-card card p-3' in shop_js
    assert "${formattedOriginal}" in shop_js
    assert "${formattedFinal}" in shop_js
    assert "تومان" in shop_js
    assert "buttonPriceText" in shop_js and "${buttonPriceText}" in shop_js
    assert "${safeDesc}" in shop_js
    assert 'plan-discounts-box hidden' in shop_js
    assert "Loyalty (-${loyaltyPctEnglish}%)" in shop_js
    assert "p.squad_uuid" in shop_js and "(isExplicitIranPlan ? ['🇮🇷'] : [])" in shop_js
    assert "راهنمای سرویس سرور ایران" in shop_js
    assert "هشدار مهم تغییر دسته سرور" in shop_js
    assert "سرویس فعال دارید" in shop_js
    assert "SHOP_GUIDANCE_TONES" in shop_js and "_buildGuidanceCardContent" in shop_js

    # 3. Create user Plan Picker uses RTL for custom manual option, and LTR balanced layout for packages; Squad Picker removes right 🧩 icon
    plan_picker_section = admin_users_js[admin_users_js.find("openPlanPickerModal"):admin_users_js.find("closePlanPickerModal")]
    assert 'data-act="adminActions.selectCreateUserPlan" data-arg="custom" dir="rtl" class="p-3 rounded-2xl' in plan_picker_section
    assert 'data-act="adminActions.selectCreateUserPlan" data-arg="${escapeHtml(String(p.id))}" dir="ltr"' in plan_picker_section

    squad_picker_section = admin_users_js[admin_users_js.find("openSquadPickerModal"):admin_users_js.find("closeSquadPickerModal")]
    assert 'dir="ltr" class="p-3 rounded-2xl' in squad_picker_section
    assert "min-w-0 flex-1" in squad_picker_section
    assert "leading-none\">🧩<" in squad_picker_section

    # 4. Plan Squad Picker uses LTR layout and excludes 'انتخاب کنید' as a selectable option while preserving initial label on #planModal
    plan_squad_picker_section = admin_plans_js[admin_plans_js.find("openPlanSquadPickerModal"):admin_plans_js.find("closePlanSquadPickerModal")]
    assert "selectPlanSquad(''," not in plan_squad_picker_section
    assert "انتخاب کنید" not in plan_squad_picker_section
    assert 'dir="ltr" class="p-3 rounded-2xl' in plan_squad_picker_section
    assert 'id="planModalSquadLabel" class="text-xs t-main font-medium truncate">انتخاب کنید<' in admin_html
    assert 'id="planSquadPickerList" class="space-y-2 flex-1 overflow-y-auto custom-scroll text-xs px-2.5 py-1.5"' in admin_html
    assert 'id="squadPickerList" class="space-y-2 flex-1 overflow-y-auto custom-scroll text-xs px-2.5 py-1.5"' in admin_html

    # 5. Batch voucher modal: LTR prefix input & expire days placeholder
    batch_block = admin_html[admin_html.find('id="batchVoucherModal"'):admin_html.find('id="batchVoucherResultsBox"')]
    assert 'id="batchVoucherPrefix" value="GIFT-" dir="ltr"' in batch_block
    assert 'id="batchVoucherExpireDays" value="" placeholder="0 = نامحدود"' in batch_block
    assert "0=نامحدود</label>" not in batch_block
    assert "parseInt($('batchVoucherExpireDays')?.value || '0', 10)" in admin_plans_js


@pytest.mark.anyio
async def test_remnawave_squad_accessible_nodes_and_plan_country_flags(session_factory):
    """Verify dedicated squad plans resolve exact country flags via activeInbounds and accessible-nodes without leaking foreign cluster flags."""
    from bot.db.models import Service, User
    from bot.web.user_profile import get_user_me

    # 1. Verify RemnawaveClient.get_internal_squad_accessible_nodes parsing
    client = RemnawaveClient.__new__(RemnawaveClient)

    async def fake_get(path):
        resp = MagicMock()
        if path == "/api/internal-squads/sq-ir-acc/accessible-nodes":
            resp.status_code = 200
            resp.json.return_value = {
                "response": {
                    "accessibleNodes": [
                        {"uuid": "node-ir-2", "nodeName": "Tehran Edge", "countryCode": "IR"}
                    ]
                }
            }
            return resp
        resp.status_code = 404
        return resp

    client._client = MagicMock()
    client._client.get = AsyncMock(side_effect=fake_get)
    acc = await client.get_internal_squad_accessible_nodes("sq-ir-acc")
    assert len(acc) == 1 and acc[0]["countryCode"] == "IR"

    # 2. Verify get_user_me resolves per-squad country flags separately from foreign cluster flags
    async with session_factory() as session:
        session.add(User(telegram_id=880011, username="tester", full_name="Tester"))
        session.add_all([
            Service(name="Iran Inbound", price=100000, traffic_gb=20, duration_days=30, is_active=True, squad_uuid="sq-ir-ib", badge="iran"),
            Service(name="Iran Accessible", price=120000, traffic_gb=30, duration_days=30, is_active=True, squad_uuid="sq-ir-acc", badge=""),
            Service(name="Cluster Plan", price=150000, traffic_gb=40, duration_days=30, is_active=True, squad_uuid="", badge=""),
        ])
        await session.commit()

    mock_remna = MagicMock()
    mock_remna.get_users_by_telegram_id = AsyncMock(return_value=[])
    mock_remna.get_nodes = AsyncMock(return_value=[
        {
            "uuid": "node-nl-1",
            "name": "Netherlands 1",
            "countryCode": "NL",
            "configProfile": {"activeInbounds": [{"uuid": "ib-eu-1", "tag": "VLESS-EU"}]},
        },
        {
            "uuid": "node-ir-1",
            "name": "Iran Direct",
            "countryCode": "IR",
            "configProfile": {"activeInbounds": [{"uuid": "ib-ir-1", "tag": "VLESS-IR"}]},
        },
        {
            "uuid": "node-ir-2",
            "name": "Tehran Node 2",
            "countryCode": "IR",
        },
    ])
    mock_remna.get_internal_squads = AsyncMock(return_value=[
        {"uuid": "sq-ir-ib", "name": "Iran Only", "inbounds": [{"uuid": "ib-ir-1", "tag": "VLESS-IR"}]},
        {"uuid": "sq-ir-acc", "name": "Dedicated Access", "inbounds": []},
    ])
    mock_remna.get_internal_squad_accessible_nodes = AsyncMock(
        side_effect=lambda uid: [{"uuid": "node-ir-2", "nodeName": "Tehran Node 2", "countryCode": "IR"}]
        if str(uid).lower() == "sq-ir-acc"
        else []
    )

    mock_settings = MagicMock()
    mock_settings.TIMEZONE = "Asia/Tehran"
    mock_settings.DEFAULT_LANGUAGE = "fa"

    req = make_mocked_request(
        "GET",
        "/api/me",
        app={
            "session_factory": session_factory,
            "remnawave": mock_remna,
            "cache": FastCache(redis_client=None),
            "settings": mock_settings,
            "bot": None,
        },
    )
    with patch("bot.web.user_profile.require_user", return_value=({"id": 880011, "is_admin": False}, None)):
        resp = await get_user_me(req)
        assert resp.status == 200
        payload = json.loads(resp.text)

    assert payload["ok"] is True
    data = payload["data"]
    plans_by_name = {p["name"]: p for p in data["plans"]}
    assert plans_by_name["Iran Inbound"]["flags"] == ["🇮🇷"]
    assert plans_by_name["Iran Accessible"]["flags"] == ["🇮🇷"]
    assert plans_by_name["Cluster Plan"]["flags"] == ["🇳🇱", "🇮🇷"]


def test_plan_picker_icon_removal_1h_lock_ui_and_colored_service_icons():
    """Verify clean plan picker without circular icon boxes, 1h manual-card lock & immediate cancel clear in UI, and semantic colored icons in admin Services tab."""
    admin_html = "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )
    admin_plans_js = Path("bot/web/static/js/admin_plans.js").read_text(encoding="utf-8")
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    app_html = "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )
    wallet_js = Path("bot/web/static/js/wallet.js").read_text(encoding="utf-8")

    # 1. Plan picker modal removes circular ⚙️ and per-plan icon boxes
    plan_picker = admin_users_js[admin_users_js.find("openPlanPickerModal"):admin_users_js.find("closePlanPickerModal")]
    assert "⚙️" not in plan_picker
    assert "${pIcon}" not in plan_picker
    assert "w-8 h-8 rounded-xl bg-blue-500/15" not in plan_picker

    # 2. Manual card lock UI updated from 6h to 1h and immediately clears countdown when cancelled
    lock_banner = app_html[app_html.find('id="manualReceiptLockBanner"'):app_html.find('id="manualCardTopupSection"')]
    assert ">01:00:00<" in lock_banner
    assert "تا 1 ساعت" in lock_banner
    assert "تا 6 ساعت" not in lock_banner
    assert "const MANUAL_CARD_LOCK_HOURS = 1;" in wallet_js
    assert "تا 6 ساعت" not in wallet_js
    cancel_fn = wallet_js[wallet_js.find("window.cancelCardAutoInvoice ="):wallet_js.find("window.copyCardNumber =")]
    assert "applyManualCardLockState(" in cancel_fn
    assert "applyManualCardLockState(null, 0)" in cancel_fn
    check_fn = wallet_js[wallet_js.find("async function checkActiveCardAutoInvoice"):wallet_js.find("function renderCardAutoInvoice")]
    assert "applyManualCardLockState(null, 0)" in check_fn

    # 3. Admin Services section icons use unified SVG icons & semantically colored action buttons
    plans_tab = admin_html[admin_html.find('id="tab-admin-plans"'):admin_html.find('id="tab-admin-nodes"')]
    assert 'id="subtabBtnPlans"' in plans_tab and "/static/img/icons/package.svg" in plans_tab
    assert 'id="subtabBtnCoupons"' in plans_tab
    assert "تعرفه‌های فروش" in plans_tab
    action_block = admin_plans_js[admin_plans_js.find("<!-- 3 Action Buttons"):admin_plans_js.find("filterPlans(this.currentPlanFilter")]
    assert "text-slate-400" not in action_block
    for token_cls in ("t-accent", "t-warn", "t-success", "t-danger"):
        assert token_cls in action_block


@pytest.mark.anyio
async def test_plan_reorder_api_persists_sort_order_and_updates_shop_and_repo(session_factory):
    """Admin reorder API persists sort_order across admin list, Shop (/api/me), and ServiceRepository."""
    import json
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from aiohttp.test_utils import make_mocked_request

    from bot.db.models import Service, User
    from bot.db.repositories.service_repo import ServiceRepository
    from bot.web.admin_plans import get_admin_plans, post_admin_plan_reorder, post_admin_plan_save
    from bot.web.cache import FastCache
    from bot.web.user_profile import get_user_me

    # Ensure schema includes sort_order with default 0
    col = Service.__table__.columns["sort_order"]
    assert str(getattr(col.server_default, "arg", "")) == "0"

    cache = FastCache(redis_client=None)
    app = {
        "bot_token": "123:abc",
        "admin_ids": [99999],
        "is_dev": True,
        "session_factory": session_factory,
        "cache": cache,
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran", PANEL_URL="https://panel.example.com"),
        "remnawave": SimpleNamespace(
            get_users_by_telegram_id=AsyncMock(return_value=[]),
            get_nodes=AsyncMock(return_value=[]),
            get_all_users=AsyncMock(return_value=[]),
            get_internal_squads=AsyncMock(return_value=[]),
        ),
    }

    async with session_factory() as session:
        session.add(User(telegram_id=777, username="buyer_user", full_name="Buyer User"))
        await session.commit()

    # Seed 3 plans via admin save endpoint (unsorted prices -> price asc order initially)
    created_ids = {}
    for name, price in (("Bronze", 50000), ("Silver", 100000), ("Gold", 200000)):
        req = make_mocked_request("POST", "/api/admin/plan/save?user_id=99999", app=app)
        req.json = AsyncMock(return_value={
            "name": name,
            "price": price,
            "traffic_gb": 30,
            "duration_days": 30,
            "squad_uuid": "sq-order",
            "is_active": True,
        })
        resp = await post_admin_plan_save(req)
        assert resp.status == 200
        body = json.loads(resp.text)
        assert body["ok"] is True
        created_ids[name] = body["plan"]["id"]

    # Seed cached user dashboard entry to ensure reorder invalidates Store cache
    await cache.set("tma:user:777:dashboard:default", {"stale": True}, ttl_seconds=30)

    # Validation checks on /api/admin/plan/reorder
    req_forbidden = make_mocked_request("POST", "/api/admin/plan/reorder?user_id=777", app=app)
    req_forbidden.json = AsyncMock(return_value={"plan_ids": list(created_ids.values())})
    assert (await post_admin_plan_reorder(req_forbidden)).status == 403

    req_bad = make_mocked_request("POST", "/api/admin/plan/reorder?user_id=99999", app=app)
    req_bad.json = AsyncMock(return_value={"plan_ids": []})
    assert (await post_admin_plan_reorder(req_bad)).status == 400

    # Reorder: Gold first, then Bronze, then Silver
    desired_order = [created_ids["Gold"], created_ids["Bronze"], created_ids["Silver"]]
    req_reorder = make_mocked_request("POST", "/api/admin/plan/reorder?user_id=99999", app=app)
    req_reorder.json = AsyncMock(return_value={"plan_ids": desired_order})
    resp_reorder = await post_admin_plan_reorder(req_reorder)
    assert resp_reorder.status == 200
    reorder_data = json.loads(resp_reorder.text)
    assert reorder_data["ok"] is True
    assert reorder_data["order"] == desired_order

    # Cache invalidated immediately
    assert await cache.get("tma:user:777:dashboard:default") is None

    # Admin plans listing matches custom order
    req_admin_list = make_mocked_request("GET", "/api/admin/plans?user_id=99999", app=app)
    resp_admin_list = await get_admin_plans(req_admin_list)
    admin_plans = json.loads(resp_admin_list.text)["plans"]
    assert [p["name"] for p in admin_plans] == ["Gold", "Bronze", "Silver"]
    assert [p["sort_order"] for p in admin_plans] == [1, 2, 3]

    # ServiceRepository (bot handlers) matches custom order
    async with session_factory() as session:
        repo = ServiceRepository(session)
        assert [s.name for s in await repo.list_active()] == ["Gold", "Bronze", "Silver"]
        assert [s.name for s in await repo.list_all()] == ["Gold", "Bronze", "Silver"]

    # Shop (/api/me) returns plans in exact custom order
    req_me = make_mocked_request("GET", "/api/me?user_id=777", app=app)
    resp_me = await get_user_me(req_me)
    assert resp_me.status == 200
    me_plans = json.loads(resp_me.text)["data"]["plans"]
    assert [p["name"] for p in me_plans] == ["Gold", "Bronze", "Silver"]
    assert [p["sort_order"] for p in me_plans] == [1, 2, 3]

    # Creating a new/duplicated plan after reordering appends to the end (sort_order = 4)
    req_dup = make_mocked_request("POST", "/api/admin/plan/save?user_id=99999", app=app)
    req_dup.json = AsyncMock(return_value={
        "name": "Gold (کپی)",
        "price": 10000,  # Cheaper than all others, yet must appear last due to sort_order
        "traffic_gb": 30,
        "duration_days": 30,
        "squad_uuid": "sq-order",
        "is_active": True,
    })
    resp_dup = await post_admin_plan_save(req_dup)
    assert resp_dup.status == 200
    assert json.loads(resp_dup.text)["plan"]["sort_order"] == 4

    resp_admin_after = await get_admin_plans(req_admin_list)
    assert [p["name"] for p in json.loads(resp_admin_after.text)["plans"]] == [
        "Gold", "Bronze", "Silver", "Gold (کپی)"
    ]


def test_plan_duplicate_and_reorder_frontend_contracts():
    """Verify duplicate plan modal copy flow and move up/down reorder controls in admin frontend."""
    root = Path(__file__).resolve().parents[1]
    api_js = (root / "bot" / "web" / "static" / "js" / "api.js").read_text(encoding="utf-8")
    admin_plans_js = (root / "bot" / "web" / "static" / "js" / "admin_plans.js").read_text(encoding="utf-8")
    server_py = (root / "bot" / "web" / "server.py").read_text(encoding="utf-8")
    routes_admin_py = (root / "bot" / "web" / "routes_admin.py").read_text(encoding="utf-8")

    assert "/api/admin/plan/reorder" in api_js
    assert "async reorderAdminPlans(plan_ids)" in api_js
    assert '"/api/admin/plan/reorder"' in server_py
    assert "post_admin_plan_reorder" in routes_admin_py

    assert "function getPlanCategory(p)" in admin_plans_js
    assert "duplicatePlan(planId)" in admin_plans_js
    assert "openPlanModal(planId, { duplicate: true })" in admin_plans_js
    assert "$('planModalId').value = (plan && !isDuplicate) ? plan.id : '';" in admin_plans_js
    assert "تکثیر تعرفه:" in admin_plans_js
    assert "(کپی)" in admin_plans_js

    # Card includes semantic colored duplicate button and accessible move up/down buttons
    assert "t-purple" in admin_plans_js
    assert 'data-act="adminActions.movePlan" data-args=\'[${Number(p.id)}, "up"]\'' in admin_plans_js
    assert 'data-act="adminActions.movePlan" data-args=\'[${Number(p.id)}, "down"]\'' in admin_plans_js
    assert "data-move-up" in admin_plans_js
    assert "data-move-down" in admin_plans_js
    assert "window.api.reorderAdminPlans" in admin_plans_js


@pytest.mark.anyio
async def test_family_dns_hosts_pagination_and_referral_ui_contracts(session_factory):
    """Verify Family DNS category/presets, hosts pagination UI, and referral commission Mini App + /api/me payload."""
    from types import SimpleNamespace

    from bot.db.models import User
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.web.user_profile import get_user_me

    root = Path(__file__).resolve().parents[1]
    app_js = "\n".join(
        (root / "bot" / "web" / "static" / "js" / f"{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    admin_settings_js = (root / "bot" / "web" / "static" / "js" / "admin_settings.js").read_text(encoding="utf-8")
    admin_panel_js = (root / "bot" / "web" / "static" / "js" / "admin_panel.js").read_text(encoding="utf-8")
    app_html = "\n".join(
        [(root / "bot" / "web" / "templates" / "app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted((root / "bot" / "web" / "templates" / "partials" / "app").glob("*.html"))]
    )
    admin_html = "\n".join(
        [(root / "bot" / "web" / "templates" / "admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted((root / "bot" / "web" / "templates" / "partials" / "admin").glob("*.html"))]
    )

    # 1. Family DNS presets synced across Mini App and Admin + category filter tab
    for preset in (
        "Cloudflare (Family)",
        "Cloudflare (Family IPv6)",
        "AdGuard (Family IPv6)",
        "CleanBrowsing (Family)",
        "OpenDNS (Family)",
    ):
        assert preset in app_js
        assert preset in admin_settings_js

    assert "'cleanbrowsing'" in app_js
    assert "lowerName.includes('family')" in app_js
    assert "if (_currentDnsCategory === 'family') return d.isFamily;" in app_js
    assert 'data-act="setDnsCategory" data-arg="family"' in app_js
    assert "(Family IPv6)" in app_js

    # 2. Hosts pagination controls & export
    assert 'id="panelHostsPagination"' in admin_html
    assert admin_html.find('id="panelHostsList"') < admin_html.find('id="panelHostsPagination"')
    assert "const HOSTS_PAGE_SIZE = 15;" in admin_panel_js
    assert "const pageItems = filtered.slice(startIdx, startIdx + HOSTS_PAGE_SIZE);" in admin_panel_js
    assert "function setHostsPage(page = 1)" in admin_panel_js
    assert "setHostsPage," in admin_panel_js

    # 3. Referral commission Mini App card elements & /api/me exposure
    assert 'id="profileReferralCardTitle"' in app_html
    assert 'id="profileReferralNoteText"' in app_html
    assert 'id="profileReferralCommissionStatBox"' in app_html
    assert 'id="profileReferralCommissionTotal"' in app_html
    assert "data.referral_commission_percent" in app_js
    assert "data.referral_renew_commission_enabled" in app_js
    assert "user.referral_earned_gb" in app_js
    assert "user.referral_earned_commission" in app_js
    assert "فعالسازی پاداش ترافیک و پورسانت نقدی برای دعوت از دوستان" in admin_html
    assert '50%</span> مجاز است' in admin_html and "حداکثر " in admin_html

    cache = FastCache(redis_client=None)
    app = {
        "bot_token": "123:abc",
        "admin_ids": [99999],
        "is_dev": True,
        "session_factory": session_factory,
        "cache": cache,
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran", PANEL_URL="https://panel.example.com"),
        "remnawave": SimpleNamespace(
            get_users_by_telegram_id=AsyncMock(return_value=[]),
            get_nodes=AsyncMock(return_value=[]),
            get_all_users=AsyncMock(return_value=[]),
            get_internal_squads=AsyncMock(return_value=[]),
        ),
    }

    async with session_factory() as session:
        from bot.db.repositories.referral_repo import ReferralRepository

        session.add(User(telegram_id=8801, username="ref_tester", full_name="Ref Tester"))
        srepo = AppSettingRepository(session)
        await srepo.set("referral_enabled", "1")
        await srepo.set("referral_reward_gb", "7")
        await srepo.set("referral_commission_percent", "15")
        await srepo.set("referral_renew_commission_enabled", "1")
        await srepo.set("trial_enabled", "0")
        await ReferralRepository(session).record_reward(8801, 8802, reward_gb=7, commission_toman=35000)
        await session.commit()

    req_me = make_mocked_request("GET", "/api/me?user_id=8801", app=app)
    resp_me = await get_user_me(req_me)
    assert resp_me.status == 200
    me_data = json.loads(resp_me.text)["data"]
    assert me_data["referral_reward_gb"] == 7
    assert me_data["referral_commission_percent"] == 15
    assert me_data["referral_renew_commission_enabled"] is True
    assert me_data["trial_enabled"] is False
    assert me_data["user"]["referral_earned_gb"] == 7
    assert me_data["user"]["referral_earned_commission"] == 35000


@pytest.mark.anyio
async def test_tma_currency_ui_polish_and_profile_latency_optimizations(session_factory):
    """Verify /api/me speed optimizations, wallet tx EN fix, currency unification, and UI polish contracts."""
    from types import SimpleNamespace

    from bot.db.models import User
    from bot.web.user_profile import get_user_me

    root = Path(__file__).resolve().parents[1]
    app_html = "\n".join(
        [(root / "bot" / "web" / "templates" / "app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted((root / "bot" / "web" / "templates" / "partials" / "app").glob("*.html"))]
    )
    app_js = "\n".join(
        (root / "bot" / "web" / "static" / "js" / f"{n}.js").read_text(encoding="utf-8")
        for n in ("app", "gift_invoice", "reports_hub", "profile_modals")
    )
    wallet_js = (root / "bot" / "web" / "static" / "js" / "wallet.js").read_text(encoding="utf-8")
    shop_js = (root / "bot" / "web" / "static" / "js" / "shop.js").read_text(encoding="utf-8")
    utils_js = (root / "bot" / "web" / "static" / "js" / "utils.js").read_text(encoding="utf-8")
    i18n_js = (root / "bot" / "web" / "static" / "js" / "i18n.js").read_text(encoding="utf-8")
    app_css = (root / "bot" / "web" / "static" / "css" / "app.css").read_text(encoding="utf-8")
    sub_detail_py = (root / "bot" / "web" / "user_subscription_detail.py").read_text(encoding="utf-8")

    # 1. Wallet Transactions & Orders no longer uses undefined isEnLang inside getTxPurchaseInfo
    tx_info_start = wallet_js.index("function getTxPurchaseInfo")
    tx_info_end = wallet_js.index("function formatTxPlan", tx_info_start)
    assert "isEnLang" not in wallet_js[tx_info_start:tx_info_end]

    # 2. SSOT Display Currency helper wired across Wallet, Shop, Commission, Custom Plan, Gift & Loyalty
    assert "function formatDisplayMoneyParts(" in utils_js
    assert "function _shopMoneyParts(" in shop_js
    assert 'id="shopWalletBalanceUnit"' in app_html
    assert 'id="customPlanFinalUnit"' in app_html
    assert 'id="profileReferralCommissionUnit"' in app_html
    assert 'id="giftCostUnit"' in app_html and 'id="giftBalanceUnit"' in app_html
    assert "window.syncAllCurrencyViews" in app_js

    # 3. Reports 5 tabs, Achievements footer, Diurnal Late Night, Voucher Apply & Chevrons
    assert '<div class="flex items-center gap-2" dir="rtl">\n            <button id="redeemVoucherBtn"' in app_html
    assert 'flex-col sm:flex-row items-center justify-center gap-0.5 sm:gap-1 whitespace-nowrap text-[10px] sm:text-xs' in app_html
    assert 'grid grid-cols-2 gap-2 text-[11px]' in app_html
    assert '<span class="truncate" data-i18n="diurnal_dawn">بامداد</span>' in app_html
    assert 'id="tutorialOsTabsBar"' in app_html
    assert 'rotate(90deg)' in utils_js and 'syncAccordionChevrons' in utils_js
    assert 'syncAccordionChevrons' in i18n_js

    # 4. Connection Guide / Tier medal pulse keyframes + reduced-motion guard
    for cls_name in (".medal-pulse-gold", ".medal-pulse-silver", ".medal-pulse-bronze"):
        assert cls_name in app_css
    assert "prefers-reduced-motion: reduce" in app_css
    assert "medal-pulse-gold" in app_js and "medal-pulse-silver" in app_js and "medal-pulse-bronze" in app_js

    # 5. Concurrent subscription detail build (calc_bandwidth_stats + get_user_hwid_devices via asyncio.gather)
    assert "await asyncio.gather(" in sub_detail_py
    assert "calc_bandwidth_stats(" in sub_detail_py and "_fetch_hwid_devices()" in sub_detail_py

    # 6. /api/me FastCache hits on X-App-Language header differences + internal_squads cached across rebuilds
    cache = FastCache(redis_client=None)
    get_squads_mock = AsyncMock(return_value=[{"uuid": "sq-1", "name": "VIP"}])
    app = {
        "bot_token": "123:abc",
        "admin_ids": [99999],
        "is_dev": True,
        "session_factory": session_factory,
        "cache": cache,
        "settings": SimpleNamespace(TIMEZONE="Asia/Tehran", PANEL_URL="https://panel.example.com"),
        "remnawave": SimpleNamespace(
            get_users_by_telegram_id=AsyncMock(return_value=[]),
            get_nodes=AsyncMock(return_value=[]),
            get_all_panel_users=AsyncMock(return_value=[]),
            get_internal_squads=get_squads_mock,
        ),
    }
    async with session_factory() as session:
        session.add(User(telegram_id=8809, username="speed_tester", full_name="Speed Tester", language="fa"))
        await session.commit()

    req1 = make_mocked_request("GET", "/api/me?user_id=8809", app=app)
    resp1 = await get_user_me(req1)
    assert resp1.status == 200
    assert get_squads_mock.call_count == 1

    # Different X-App-Language header MUST hit cached payload rather than rebuilding from Remnawave
    req2 = make_mocked_request("GET", "/api/me?user_id=8809", headers={"X-App-Language": "en"}, app=app)
    resp2 = await get_user_me(req2)
    assert resp2.status == 200
    assert json.loads(resp2.text).get("cached") is True

    # Forced rebuild (?refresh=1) reuses cached tma:cluster:internal_squads instead of calling Remnawave again
    req3 = make_mocked_request("GET", "/api/me?user_id=8809&refresh=1", app=app)
    resp3 = await get_user_me(req3)
    assert resp3.status == 200
    assert get_squads_mock.call_count == 1


@pytest.mark.anyio
async def test_round11_backend_and_subadmin_and_flash_sale_notifications(session_factory, monkeypatch):
    """Verify B104 host helper, config hint removal, DB sub-admin bot access, and Flash Sale notifications."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    from bot.db.models import AppSetting, User
    from bot.services.promotions import (
        format_flash_sale_telegram_notification,
        notify_flash_sale_to_users,
    )
    from bot.services.rbac import is_admin_or_subadmin
    from bot.web.user_subscription import _classify_config_entry
    from bot.web.user_topup_crypto import _is_local_manifest_host

    # 1. TonConnect manifest host helper works safely without hardcoded B104 string literal
    crypto_src = Path("bot/web/user_topup_crypto.py").read_text(encoding="utf-8")
    assert '"0.0.0.0"' not in crypto_src
    assert _is_local_manifest_host("localhost:8080") is True
    assert _is_local_manifest_host("127.0.0.1:8080") is True
    assert _is_local_manifest_host("[::1]:8080") is True
    assert _is_local_manifest_host("miniapp.example.com") is False

    # 2. VLESS WS config entry omits redundant hint in FA & EN
    assert _classify_config_entry("vless", "vless://uuid@example.com?type=ws", "", is_en=False)[2] == ""
    assert _classify_config_entry("vless", "vless://uuid@example.com?type=ws", "", is_en=True)[2] == ""

    # 3. DB sub-admin gets recognized by is_admin_or_subadmin in bot handlers
    async with session_factory() as session:
        session.add(AppSetting(key="admin_roles_json", value='{"55501":"support","55502":"finance"}'))
        session.add(User(telegram_id=55501, username="sub_sup", language="fa", is_banned=False))
        session.add(User(telegram_id=55599, username="banned_u", language="en", is_banned=True))
        await session.commit()

        assert await is_admin_or_subadmin(55501, env_admin_ids=set(), session=session) is True
        assert await is_admin_or_subadmin(55502, env_admin_ids=set(), session=session) is True
        assert await is_admin_or_subadmin(99999, env_admin_ids=set(), session=session) is False

    # 4. Flash Sale Telegram notification sends only to non-banned users cleanly
    monkeypatch.setattr("bot.services.promotions.asyncio.sleep", AsyncMock())
    fake_bot = SimpleNamespace(send_message=AsyncMock())
    flash_info = {
        "active": True,
        "discount_percent": 25,
        "title": "حراج شب یلدا",
        "min_gb": 50,
        "ends_at": None,
    }
    fa_msg = format_flash_sale_telegram_notification(flash_info, lang="fa")
    assert "25%" in fa_msg and "50 GB" in fa_msg and "فروش ویژه" in fa_msg
    en_msg = format_flash_sale_telegram_notification(flash_info, lang="en")
    assert "25% OFF" in en_msg and "50+ GB" in en_msg

    stats = await notify_flash_sale_to_users(
        fake_bot,
        session_factory,
        flash_info,
        web_app_url="https://bot.example.com",
    )
    assert stats["sent"] == 1 and stats["total"] == 1
    assert fake_bot.send_message.await_count == 1
    assert fake_bot.send_message.await_args.args[0] == 55501


def test_round11_ui_ux_fixes_markup_and_js():
    """Verify Round 11 UI/UX fixes across configs, invoice, users, modals, RBAC, and shop guidance."""
    app_html = "\n".join([
        Path("bot/web/templates/app.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))),
    ])
    admin_html = "\n".join([
        Path("bot/web/templates/admin.html").read_text(encoding="utf-8"),
        *(p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))),
    ])
    account_tools_js = Path("bot/web/static/js/app_account_tools.js").read_text(encoding="utf-8")
    gift_invoice_js = Path("bot/web/static/js/gift_invoice.js").read_text(encoding="utf-8")
    admin_users_js = Path("bot/web/static/js/admin_users.js").read_text(encoding="utf-8")
    admin_settings_js = Path("bot/web/static/js/admin_settings.js").read_text(encoding="utf-8")
    shop_js = Path("bot/web/static/js/shop.js").read_text(encoding="utf-8")
    engagement_js = Path("bot/web/static/js/engagement.js").read_text(encoding="utf-8")

    # 1. Config row uses uniform LTR ordering (Name left, Copy+QR right)
    assert '<div class="config-row-item card-inset p-2.5 rounded-xl flex items-center justify-between gap-2.5 transition hover:border-slate-500 border border-card-border" dir="ltr">' in account_tools_js
    assert account_tools_js.index('class="copy-single-cfg-btn') > account_tools_js.index('class="config-row-item')

    # 2. Invoice modal uses text-start + LTR icon positioning
    assert "modal-card invoice-modal-card border border-cyan-500/40 rounded-xl p-4 sm:p-5 w-full text-start" in app_html
    assert 'id="invItemHeaderRow"' in app_html
    assert "invItemRow.appendChild($('invItemIcon'))" in gift_invoice_js

    # 3. Users banned filter pill has ban.svg icon & User Card swaps Balance right / Avatar+Name+Status left
    assert 'data-filter="banned">\n              <img src="/static/img/icons/ban.svg?v=fl2"' in admin_html
    assert "<!-- Right: Wallet Balance" in admin_users_js
    assert admin_users_js.index("<!-- Right: Wallet Balance") < admin_users_js.index("<!-- Left: Checkbox + Avatar")

    # 4. deleteUserModal places ID right, Name left, and excludes Quick Ban button; no trial btn on user card; hidden horizontal scrollbars
    assert admin_html.index('id="deleteUserModalId"') < admin_html.index('id="deleteUserModalName"')
    assert 'id="deleteUserQuickBanBtn"' not in admin_html
    assert "toggleBanFromDeleteModal" not in admin_users_js
    assert "<span>اکانت تست</span>" not in admin_users_js
    assert "مرتب‌سازی:</span>" not in admin_html
    assert "overflow-x-auto no-scrollbar" in admin_html
    assert 'id="userProfModalScrollBody" class="flex-1 min-h-0 overflow-y-auto custom-scroll scroll-right' in admin_html

    # 5. Topup modal removes empty vertical gap via hidden attribute on shortage banner & compact padding
    assert 'id="topupModalScrollBody" class="flex-1 min-h-0 overflow-y-auto custom-scroll scroll-right space-y-2.5 pt-1.5 pr-2 pl-0.5"' in app_html
    assert 'id="topupShortageContextBanner" hidden class="hidden' in app_html

    # 6. Shop guidance removes duplicate eyebrow badge & swaps plan title with days/percent badge
    assert 'id="shopGuidanceBadge"' not in app_html
    active_blk = shop_js[shop_js.find("Active Service Notice"):shop_js.find("Rule 3:")]
    assert active_blk.index("safePctRemaining}%") < active_blk.index("${safePlanTitle}")
    assert "formatPlanTitle(planObj.name, { iconPosition: 'left' })" in shop_js
    assert ".scroll-right > [dir=\"ltr\"]" in Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    assert 'id="customPlanBuilderContainer" class="card p-4 hidden shadow-md"' in app_html
    assert 'id="customPlanDisabledNotice" hidden class="hidden' in app_html
    assert 'id="customPlanUnauthorizedNotice" hidden class="hidden' in app_html

    # 7. RBAC list: trash right, text-only role pill before ID, role icon left of ID; flattened settings box; no Nobitex top divider
    assert admin_settings_js.index('removeAdminRbacEntry') < admin_settings_js.index('openSubAdminRoleModal" data-arg="${esc(cleanRole)}"')
    assert admin_settings_js.index('${esc(tid)}</code>') < admin_settings_js.index('<img src="${m.icon}"')
    rbac_box = admin_html[admin_html.index('id="settingsBoxRbacOps"'):admin_html.index('id="saveAllSettingsBtn"')]
    assert '<div class="card rounded-2xl p-3' not in rbac_box
    assert 'border-t border-[var(--card-border)] pt-2.5 form-group' not in rbac_box
    assert '<!-- Auto-Sync Crypto Rates + Anti-Spike Guard -->\n            <div class="pt-1 space-y-2.5">' in admin_html
    assert "توکن دسترسی Prometheus (" not in admin_html
    assert "text-justify\">بررسی اصالت کد تراکنش" in admin_html

    # 8. Personalization quest wired in engagement.js; Profile admin shortcut removed; check-only claimed badge
    assert "weekly_personalize_1" in engagement_js
    assert "reportPersonalizationQuestAction" in engagement_js
    assert 'id="profileAdminShortcutWrap"' not in app_html
    assert ">دریافت شد<" not in engagement_js
    assert "${_isEn() ? 'Claimed' : 'دریافت شد'}</span>" not in engagement_js



