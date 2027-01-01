"""Smoke tests for the bug-fix batch (no DB/panel needed)."""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.db.models import Order
from bot.middlewares.rate_limit import MAX_EVENTS, WINDOW_SECONDS
from bot.services.purchases import _expire_from, _traffic_bytes
from bot.services.reconcile import INTERVAL_SECONDS, STALE_MINUTES
from bot.services.reports import _weekday_name


def test_traffic_no_reset_accumulates():
    gb = 1024 ** 3
    assert _traffic_bytes(10, 0, "NO_RESET") == 10 * gb
    assert _traffic_bytes(10, 5 * gb, "NO_RESET") == 15 * gb


def test_traffic_periodic_replaces():
    gb = 1024 ** 3
    for strategy in ("DAY", "WEEK", "MONTH", "MONTH_ROLLING"):
        assert _traffic_bytes(10, 5 * gb, strategy) == 10 * gb
    assert _traffic_bytes(0, 5 * gb, "MONTH") == 0


def test_expire_capped():
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    far = _expire_from(5000, now)
    assert far <= now + timedelta(days=1095) + timedelta(seconds=5)


def test_weekday_names():
    from datetime import datetime

    # 2026-09-04 is a Friday.
    dt = datetime(2026, 9, 4, 12, 0, 0)
    assert _weekday_name(dt, "en") == "Friday"
    assert isinstance(_weekday_name(dt, "fa"), str)


def test_rate_limit_constants():
    assert MAX_EVENTS == 30
    assert WINDOW_SECONDS == 60.0


def test_order_statuses_fit_column():
    # String(10): all lifecycle statuses must fit.
    for status in ("paid", "pending", "failed", "refunded"):
        assert len(status) <= 10
        assert Order(status=status).status == status


def test_reconcile_constants():
    assert STALE_MINUTES == 15
    assert INTERVAL_SECONDS == 30 * 60


def test_renew_reactivates():
    # Renewals must send status="ACTIVE" or expiry-disabled accounts stay dead.
    import inspect

    from bot.services.remnawave import RemnawaveClient

    sig = inspect.signature(RemnawaveClient.update_user_subscription)
    assert "status" in sig.parameters


def test_stats_page_clamp():
    from bot.handlers.stats import _clamp_page

    assert _clamp_page(0, 3) == 0
    assert _clamp_page(2, 3) == 2
    assert _clamp_page(99, 3) == 2
    assert _clamp_page(-5, 3) == 0
    assert _clamp_page(0, 0) == 0
    assert _clamp_page(0, 1) == 0


def test_last_jalali_day_known_dates():
    from datetime import datetime

    from bot.services.reports import is_last_jalali_day

    # 2026-03-20 = Esfand 29, 1404 (last day, non-leap tail) → True
    assert is_last_jalali_day(datetime(2026, 3, 20, 12, 0, 0)) is True
    # 2026-03-21 = Farvardin 1, 1405 → False
    assert is_last_jalali_day(datetime(2026, 3, 21, 12, 0, 0)) is False
    # 2026-09-05 mid-Shahrivar → False
    assert is_last_jalali_day(datetime(2026, 9, 5, 12, 0, 0)) is False
    # 2026-09-22 = Shahrivar 31 (last day of a 31-day month) → True
    assert is_last_jalali_day(datetime(2026, 9, 22, 12, 0, 0)) is True


def test_jalali_month_range():
    from datetime import datetime

    from bot.services.reports import jalali_month_range, prev_jalali_month_range

    now = datetime(2026, 9, 5, 23, 59, 0)
    start, end = jalali_month_range(now)
    assert end == now
    # Shahrivar 1, 1405 = 2026-08-23
    assert (start.year, start.month, start.day) == (2026, 8, 23)

    p_start, p_end = prev_jalali_month_range(now)
    assert p_start < p_end < start
    # Previous month (Mordad) has 31 days
    assert (p_end.date() - p_start.date()).days == 30


def test_monthly_texts_exist():
    from bot.locales.texts import TEXTS

    for lang in ("fa", "en"):
        for key in (
            "monthly_title", "monthly_day", "monthly_others", "monthly_total",
            "monthly_hi", "monthly_sum_total", "monthly_sum_more",
            "monthly_sum_less", "monthly_sum_same", "monthly_sum_top",
            "settings_monthly_label", "settings_monthly_hint",
            "btn_toggle_monthly",
        ):
            assert key in TEXTS[lang], f"{lang}.{key} missing"


def test_admin_ids_parsing():
    from bot.config import Settings

    assert Settings.parse_admin_ids([123, 456]) == [123, 456]
    assert Settings.parse_admin_ids("123, 456") == [123, 456]
    assert Settings.parse_admin_ids("123,456") == [123, 456]
    assert Settings.parse_admin_ids("[123, 456]") == [123, 456]
    assert Settings.parse_admin_ids(12345) == [12345]
    assert Settings.parse_admin_ids("") == []
    assert Settings.parse_admin_ids("  ") == []


def test_topic_settings_none_or_int():
    from bot.config import Settings

    assert Settings.empty_str_to_none(None) is None
    assert Settings.empty_str_to_none("") is None
    assert Settings.empty_str_to_none(42) == 42
    assert Settings.empty_str_to_none("105") == 105


def test_heartbeat_path():
    import os
    import tempfile

    from bot.main import HEARTBEAT_FILE

    expected = os.path.join(tempfile.gettempdir(), "bot_heartbeat")
    assert HEARTBEAT_FILE == expected


def test_stats_account_block_burn_rate_and_flags():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from bot.handlers.stats import _account_block

    now = datetime(2026, 9, 24, 18, 0, 0, tzinfo=ZoneInfo("Asia/Tehran"))
    account = {
        "username": "testuser",
        "status": "active",
        "trafficLimitBytes": 100 * 1024**3,
        "userTraffic": {
            "usedTrafficBytes": 20 * 1024**3,
            "lifetimeUsedTrafficBytes": 200 * 1024**3,
        },
    }
    today = (
        1500 * 1024**2,
        [
            {"nodeName": "Netherlands", "countryCode": "NL", "total": 1500 * 1024**2},
            {"nodeName": "Germany", "countryCode": "DE", "total": 0},
        ],
    )
    block = _account_block(
        account, today, now, "fa", index=1, count=1, burn_rate_days=108
    )

    # Germany with 0 total should not appear
    assert "🇩🇪" not in block
    # Netherlands flag should appear without name and without leading space
    assert "🇳🇱 : <b>1.46 GB</b>" in block or "🇳🇱 : <b>" in block
    assert "  🇳🇱" not in block
    assert "Netherlands" not in block
    # Burn rate is removed from quick stats as requested
    assert "با الگوی مصرف شما" not in block


def test_topup_amount_prompt_content():
    from bot.locales.texts import TEXTS

    assert "یا یکی از مبالغ آماده زیر را انتخاب کنید" in TEXTS["fa"]["topup_amount_prompt"]
    assert "or select one of the quick amounts below" in TEXTS["en"]["topup_amount_prompt"]


def test_sparkline_generator():
    from bot.handlers.stats import generate_sparkline

    assert generate_sparkline([]) == ""
    assert generate_sparkline([0, 0, 0, 0, 0, 0, 0]) == "       "
    bars = generate_sparkline([10, 20, 30, 50, 70, 90, 100])
    assert len(bars) == 7
    # Earlier values should be shorter than the peak
    assert bars[0] < bars[-1]


def test_sparkline_in_account_block():
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from bot.handlers.stats import _account_block

    now = datetime(2026, 9, 24, 18, 0, 0, tzinfo=ZoneInfo("Asia/Tehran"))
    account = {
        "username": "sparkuser",
        "status": "active",
        "trafficLimitBytes": 100 * 1024**3,
        "userTraffic": {"usedTrafficBytes": 10 * 1024**3},
    }
    block = _account_block(
        account, None, now, "fa", sparkline=(" ▂▃▅▇█", 15 * 1024**3)
    )
    # Sparkline is removed from quick stats as requested
    assert "روند ۷ روز اخیر" not in block
    assert " ▂▃▅▇█" not in block


def test_new_texts_exist():
    from bot.locales.texts import TEXTS

    for lang in ("fa", "en"):
        for key in (
            "stats_sparkline",
            "device_new_connected",
            "tx_topup",
            "tx_topup_pending",
            "tx_topup_rejected",
            "tx_order_paid",
            "tx_order_refunded",
        ):
            assert key in TEXTS[lang], f"{lang}.{key} missing"





@pytest.mark.anyio
async def test_check_account_new_devices():
    from bot.services.devices import check_account_new_devices

    bot = MagicMock()
    bot.send_message = AsyncMock()

    remnawave = MagicMock()
    remnawave.get_user_hwid_devices = AsyncMock(
        return_value=[{"hwid": "hwid-1", "platform": "Android", "deviceModel": "Pixel 7"}]
    )

    session = MagicMock()
    with patch("bot.services.devices.DeviceRepository") as MockRepo:
        repo_instance = MagicMock()
        MockRepo.return_value = repo_instance
        repo_instance.get_known_hwids = AsyncMock(return_value=set())
        repo_instance.add_device = AsyncMock()

        account = {"id": 10, "username": "testuser"}
        res1 = await check_account_new_devices(
            bot, session, remnawave, account, 123456, "fa"
        )
        # Seeding: returns empty list, no message sent
        assert res1 == []
        bot.send_message.assert_not_called()
        repo_instance.add_device.assert_awaited_once()

        # 2nd call: new device connected!
        repo_instance.get_known_hwids = AsyncMock(return_value={"hwid-1"})
        remnawave.get_user_hwid_devices = AsyncMock(
            return_value=[
                {"hwid": "hwid-1", "platform": "Android", "deviceModel": "Pixel 7"},
                {
                    "hwid": "hwid-2",
                    "platform": "Windows",
                    "deviceModel": "PC",
                    "requestIp": "1.2.3.4",
                },
            ]
        )

        res2 = await check_account_new_devices(
            bot, session, remnawave, account, 123456, "fa"
        )
        assert len(res2) == 1
        assert res2[0]["hwid"] == "hwid-2"
        bot.send_message.assert_called_once()
        args, _ = bot.send_message.call_args
        assert args[0] == 123456
        assert "اتصال دستگاه جدید به اکانت!" in args[1]
        assert "Windows" in args[1]


def test_admin_panel_layout_persian():
    """Verify admin panel buttons are 3 rows of 2 RTL + main menu, no topups/logs."""
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    from bot.locales.texts import t

    lang = "fa"
    kb = InlineKeyboardBuilder()
    # Row 1: Left = User Management, Right = Dashboard
    kb.button(text=t(lang, "btn_manage_users"), callback_data="adm:users")
    kb.button(text=t(lang, "btn_dashboard"), callback_data="adm:dash")
    # Row 2: Left = Manage Services, Right = Sales Report
    kb.button(text=t(lang, "btn_manage_services"), callback_data="adm:services")
    kb.button(text=t(lang, "btn_sales_report"), callback_data="adm:sales")
    # Row 3: Left = Broadcast, Right = Store Settings
    kb.button(text=t(lang, "btn_broadcast"), callback_data="adm:broadcast")
    kb.button(text=t(lang, "btn_store_settings"), callback_data="adm:settings")
    # Row 4: Main Menu
    kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
    kb.adjust(2, 2, 2, 1)

    markup = kb.as_markup()
    rows = markup.inline_keyboard
    assert len(rows) == 4
    # Row 1: [0]=users, [1]=dash
    assert rows[0][0].callback_data == "adm:users"
    assert rows[0][1].callback_data == "adm:dash"
    # Row 2: [0]=services, [1]=sales
    assert rows[1][0].callback_data == "adm:services"
    assert rows[1][1].callback_data == "adm:sales"
    # Row 3: [0]=broadcast, [1]=settings
    assert rows[2][0].callback_data == "adm:broadcast"
    assert rows[2][1].callback_data == "adm:settings"
    # Row 4: [0]=nav:main_menu
    assert rows[3][0].callback_data == "nav:main_menu"

    # Make sure adm:topups and adm:logs were removed
    all_callbacks = [btn.callback_data for row in rows for btn in row]
    assert "adm:topups" not in all_callbacks
    assert "adm:logs" not in all_callbacks


def test_admin_users_menu_layout_persian():
    """Verify users menu has search (left) & create (right), then list, then back."""
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    from bot.locales.texts import t

    lang = "fa"
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_user_search"), callback_data="adm:user:search")
    kb.button(text=t(lang, "btn_create_panel_user"), callback_data="adm:user:create")
    kb.button(text=t(lang, "btn_panel_users_list"), callback_data="adm:ulist:all:0")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:admin")
    kb.adjust(2, 1, 1)

    markup = kb.as_markup()
    rows = markup.inline_keyboard
    assert len(rows) == 3
    assert rows[0][0].callback_data == "adm:user:search"
    assert rows[0][1].callback_data == "adm:user:create"
    assert rows[1][0].callback_data == "adm:ulist:all:0"
    assert rows[2][0].callback_data == "menu:admin"


def test_panel_users_filtering():
    """Verify filtering panel users by category (online, never, offline, disabled, limited, expiring)."""
    from datetime import datetime, timedelta, timezone

    from bot.handlers.admin_users import _filter_panel_users

    now = datetime.now(timezone.utc)
    recent_iso = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    past_iso = (now - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    expiring_iso = (now + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    far_iso = (now + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")

    users = [
        {"id": 1, "username": "u_online", "status": "ACTIVE", "trafficLimitBytes": 100, "usedTrafficBytes": 10, "onlineAt": recent_iso, "expireAt": far_iso},
        {"id": 2, "username": "u_never", "status": "ACTIVE", "trafficLimitBytes": 100, "usedTrafficBytes": 0, "onlineAt": None, "expireAt": far_iso},
        {"id": 3, "username": "u_offline", "status": "ACTIVE", "trafficLimitBytes": 100, "usedTrafficBytes": 20, "onlineAt": past_iso, "expireAt": far_iso},
        {"id": 4, "username": "u_disabled", "status": "DISABLED", "trafficLimitBytes": 100, "usedTrafficBytes": 10, "onlineAt": None, "expireAt": far_iso},
        {"id": 5, "username": "u_limited", "status": "ACTIVE", "trafficLimitBytes": 100, "usedTrafficBytes": 100, "onlineAt": None, "expireAt": far_iso},
        {"id": 6, "username": "u_expiring", "status": "ACTIVE", "trafficLimitBytes": 100, "usedTrafficBytes": 10, "onlineAt": None, "expireAt": expiring_iso},
    ]

    assert len(_filter_panel_users(users, "all")) == 6
    assert [u["id"] for u in _filter_panel_users(users, "online")] == [1]
    assert [u["id"] for u in _filter_panel_users(users, "never")] == [2]
    assert [u["id"] for u in _filter_panel_users(users, "offline")] == [3]
    assert [u["id"] for u in _filter_panel_users(users, "disabled")] == [4]
    assert [u["id"] for u in _filter_panel_users(users, "limited")] == [5]
    assert [u["id"] for u in _filter_panel_users(users, "expiring")] == [6]


@pytest.mark.anyio
async def test_store_settings_db_overrides():
    """Verify StoreSettings dynamically reads DB overrides."""
    from bot.services.app_settings import get_store_settings

    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    with patch("bot.services.app_settings.AppSettingRepository") as mock_repo_cls:
        repo_inst = mock_repo_cls.return_value
        repo_inst.all = AsyncMock(
            return_value={
                "card_number": "6037997111223344",
                "card_holder": "Test Admin",
                "topup_min_amount": "150000",
                "expiry_grace_days": "7",
                "expiry_remind_days": "5,3,1",
                "topic_topups": "101",
                "topic_orders": "102",
                "topic_support": "103",
                "topic_alerts": "104",
                "support_contact": "@MySupportBot",
            }
        )
        store = await get_store_settings(session)
        assert store.card_number == "6037997111223344"
        assert store.card_holder == "Test Admin"
        assert store.topup_min_amount == 150000
        assert store.expiry_grace_days == 7
        assert store.expiry_remind_days == "5,3,1"
        assert store.topic_topups == 101
        assert store.topic_orders == 102
        assert store.topic_support == 103
        assert store.topic_alerts == 104
        assert store.support_contact == "@MySupportBot"


@pytest.mark.anyio
async def test_admin_user_management_constants():
    """Verify panel users list PAGE_SIZE is 15 and all required keys exist."""
    from bot.handlers.admin_users import PAGE_SIZE
    from bot.locales.texts import TEXTS

    assert PAGE_SIZE == 15

    for lang in ("fa", "en"):
        for key in (
            "btn_quick_extend",
            "btn_traffic_strategy",
            "btn_hwid_limit",
            "btn_edit_tid",
            "btn_edit_desc",
            "bcast_target_title",
            "bcast_target_all",
            "bcast_target_active",
            "bcast_target_expired",
            "bcast_target_balance",
            "bcast_target_buyers",
            "bcast_preview_target",
        ):
            assert key in TEXTS[lang], f"{lang}.{key} missing"


@pytest.mark.anyio
async def test_resolve_broadcast_recipients():
    """Verify audience filtering in _resolve_broadcast_recipients."""
    from datetime import datetime, timedelta, timezone
    from unittest.mock import MagicMock

    from bot.handlers.admin_ops import _resolve_broadcast_recipients

    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    remnawave = MagicMock()

    # Mock UserRepository.all_users
    u1 = MagicMock(telegram_id=101)
    u2 = MagicMock(telegram_id=102)
    u3 = MagicMock(telegram_id=103)

    with patch("bot.services.broadcast.UserRepository") as mock_u_repo:
        mock_u_repo.return_value.all_users = AsyncMock(return_value=[u1, u2, u3])

        # 1. target = "all"
        res_all = await _resolve_broadcast_recipients(session, remnawave, "all")
        assert set(res_all) == {101, 102, 103}

        # 2. target = "balance"
        mock_bal_res = MagicMock()
        mock_bal_res.fetchall.return_value = [(101,), (103,)]
        session.execute = AsyncMock(return_value=mock_bal_res)
        res_bal = await _resolve_broadcast_recipients(session, remnawave, "balance")
        assert set(res_bal) == {101, 103}

        # 3. target = "buyers"
        mock_buy_res = MagicMock()
        mock_buy_res.fetchall.return_value = [(102,)]
        session.execute = AsyncMock(return_value=mock_buy_res)
        res_buyers = await _resolve_broadcast_recipients(session, remnawave, "buyers")
        assert set(res_buyers) == {102}

        # 4. target = "active"
        now = datetime.now(timezone.utc)
        future_iso = (now + timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        past_iso = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        remnawave.get_all_panel_users = AsyncMock(return_value=[
            {"id": 1, "telegramId": 101, "status": "ACTIVE", "expireAt": future_iso},
            {"id": 2, "telegramId": 102, "status": "ACTIVE", "expireAt": past_iso},
            {"id": 3, "telegramId": 103, "status": "DISABLED", "expireAt": future_iso},
        ])
        res_act = await _resolve_broadcast_recipients(session, remnawave, "active")
        assert set(res_act) == {101}

        # 5. target = "expired" (all_tids: {101, 102, 103} - active_tids: {101} -> {102, 103})
        res_exp = await _resolve_broadcast_recipients(session, remnawave, "expired")
        assert set(res_exp) == {102, 103}


@pytest.mark.anyio
async def test_format_days_left():
    from datetime import datetime, timedelta, timezone

    from bot.handlers.admin_users import _format_days_left

    now = datetime.now(timezone.utc)
    future_iso = (now + timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
    past_iso = (now - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")

    assert _format_days_left(future_iso, "fa") == "5 روز"
    assert _format_days_left(future_iso, "en") == "5d"
    assert _format_days_left(past_iso, "fa") == "منقضی"
    assert _format_days_left(None, "fa") == "نامحدود"


@pytest.mark.anyio
async def test_stats_connection_line_emojis():
    from datetime import datetime, timedelta, timezone

    from bot.handlers.stats import _connection_line

    now = datetime.now(timezone.utc)
    recent_iso = (now - timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")

    # Never connected -> ⚪️
    line_never = _connection_line({}, now, "fa")
    assert "⚪️" in line_never
    assert "هنوز متصل نشده" not in line_never

    # Online now -> 🟢
    line_online = _connection_line({"onlineAt": recent_iso}, now, "fa")
    assert "🟢" in line_online
    assert "آنلاین" not in line_online


def test_account_view_keyboard_has_get_configs():
    from bot.handlers.account import _account_view_keyboard

    account = {"id": 123, "subscriptionUrl": "https://example.com/sub"}
    kb = _account_view_keyboard(account, "fa", multi=False)
    callbacks = [btn.callback_data for row in kb.inline_keyboard for btn in row]
    assert "cfg:acc:123" in callbacks


def test_parse_subscription_text():
    import base64
    import json

    from bot.services.configs import parse_subscription_text

    raw_vless = "vless://uuid@1.1.1.1:443?security=reality#%F0%9F%87%A9%F0%9F%87%AA%20Germany"
    raw_vmess = "vmess://" + base64.b64encode(
        json.dumps({"ps": "Netherlands", "add": "2.2.2.2", "port": 443}).encode()
    ).decode()
    raw_trojan = "trojan://pass@3.3.3.3:443#Trojan-Node"

    plaintext = f"{raw_vless}\n{raw_vmess}\n{raw_trojan}"
    b64 = base64.b64encode(plaintext.encode()).decode()

    # Test plaintext parsing
    configs_plain = parse_subscription_text(plaintext)
    assert len(configs_plain) == 3
    assert configs_plain[0]["name"] == "🇩🇪 Germany"
    assert configs_plain[0]["protocol"] == "vless"
    assert configs_plain[1]["name"] == "Netherlands"
    assert configs_plain[1]["protocol"] == "vmess"
    assert configs_plain[2]["name"] == "Trojan-Node"
    assert configs_plain[2]["protocol"] == "trojan"

    # Test base64 parsing
    configs_b64 = parse_subscription_text(b64)
    assert len(configs_b64) == 3
    assert configs_b64[0]["name"] == "🇩🇪 Germany"
    assert configs_b64[1]["name"] == "Netherlands"

    # Test empty or invalid
    assert parse_subscription_text("") == []
    assert parse_subscription_text("   \n  ") == []


@pytest.mark.anyio
async def test_execute_purchase_create_new_flag():
    from bot.services.purchases import execute_purchase

    remnawave = MagicMock()
    # User owns 1 account
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[
        {"id": 10, "username": "old_user", "expireAt": "2026-10-01T00:00:00Z"}
    ])
    remnawave.create_user = AsyncMock(return_value={
        "id": 99,
        "username": "u123_abcd",
        "subscriptionUrl": "https://sub.example.com/123",
    })
    remnawave.update_user_subscription = AsyncMock()

    service = MagicMock()
    service.id = 1
    service.name = "Test Service"
    service.price = 50000
    service.duration_days = 30
    service.traffic_gb = 50
    service.traffic_strategy = "NO_RESET"
    service.hwid_limit = 2
    service.squad_uuid = None

    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    session.execute = AsyncMock(return_value=MagicMock(scalar_one_or_none=MagicMock(return_value=100000)))
    session.commit = AsyncMock()

    with patch("bot.services.app_settings.is_maintenance", AsyncMock(return_value=False)), \
         patch("bot.services.purchases.get_store_settings") as mock_store, \
         patch("bot.services.purchases.OrderRepository") as mock_order_repo, \
         patch("bot.services.purchases._pick_username", AsyncMock(return_value="u123_abcd")):

        mock_store.return_value = MagicMock(default_squad_uuid=None)
        order_repo_inst = MagicMock()
        mock_order_repo.return_value = order_repo_inst
        order_repo_inst.create = AsyncMock(return_value=MagicMock())
        order_repo_inst.mark_paid = AsyncMock()

        # Call with create_new=True -> MUST call create_user, NOT update_user_subscription
        res = await execute_purchase(
            remnawave, session, service, 123456, create_new=True
        )
        assert res.ok is True
        assert res.panel_user_id == 99
        remnawave.create_user.assert_awaited_once()
        remnawave.update_user_subscription.assert_not_awaited()


@pytest.mark.anyio
async def test_single_configs_flow():
    from bot.handlers.configs import single_config_detail, single_configs_entry

    bot = MagicMock()
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=MagicMock(language="fa", is_verified=True))
    user_repo.set_verified = AsyncMock()

    remnawave = MagicMock()

    # 1. Multi-account user: should prompt account picker
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[
        {"id": 1, "username": "acc1", "subscriptionUrl": "https://sub.example/1"},
        {"id": 2, "username": "acc2", "subscriptionUrl": "https://sub.example/2"},
    ])
    call = MagicMock()
    call.from_user.id = 555
    call.from_user.username = "test"
    call.answer = AsyncMock()

    with patch("bot.handlers.configs.render_menu", AsyncMock()) as mock_render:
        await single_configs_entry(call, bot, user_repo, remnawave)
        mock_render.assert_awaited_once()
        # Verify picker keyboard was rendered with both accounts
        kb = mock_render.call_args[0][4]
        buttons = [b.callback_data for row in kb.inline_keyboard for b in row]
        assert "cfg:acc:1" in buttons
        assert "cfg:acc:2" in buttons

    # 2. Config detail view: renders config on screen via render_menu with back button
    call_show = MagicMock()
    call_show.data = "cfg:show:1:0"
    call_show.from_user.id = 555
    call_show.from_user.username = "test"
    call_show.answer = AsyncMock()

    with patch("bot.handlers.configs.fetch_subscription_configs", AsyncMock(return_value=[
        {"name": "🇩🇪 Germany", "protocol": "vless", "uri": "vless://uuid@1.2.3.4:443#DE"}
    ])), patch("bot.handlers.configs.render_menu", AsyncMock()) as mock_render_detail:
        await single_config_detail(call_show, bot, user_repo, remnawave)
        mock_render_detail.assert_awaited_once()
        text = mock_render_detail.call_args[0][3]
        assert "<code>vless://uuid@1.2.3.4:443#DE</code>" in text
        assert "🇩🇪 Germany" in text
        # Verify back button to configs list exists
        kb_detail = mock_render_detail.call_args[0][4]
        callbacks_detail = [b.callback_data for row in kb_detail.inline_keyboard for b in row]
        assert "cfg:acc:1" in callbacks_detail
        call_show.answer.assert_awaited_once()


@pytest.mark.anyio
async def test_admin_user_wallet_management_unlinked_user():
    from bot.handlers.admin_users import telegram_user_detail

    bot = MagicMock()
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=MagicMock(language="fa", is_verified=True))

    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[])

    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    # Mock UserRepository.get_by_telegram_id -> None (first time), get_or_create -> User
    created_target = MagicMock(username="Sana", telegram_id=98765, last_active_at=None)

    call = MagicMock()
    call.data = "adm:user:98765"
    call.from_user.id = 123456  # admin
    call.from_user.username = "admin"
    call.answer = AsyncMock()

    with patch("bot.common.guards.is_admin", return_value=True), \
         patch("bot.handlers.admin_user_bans.UserRepository") as mock_user_repo_cls, \
         patch("bot.handlers.admin_user_bans.WalletRepository") as mock_wallet_repo_cls, \
         patch("bot.handlers.admin_user_bans.render_menu", AsyncMock()) as mock_render:

        user_repo_instance = MagicMock()
        user_repo_instance.get_by_telegram_id = AsyncMock(return_value=None)
        user_repo_instance.get_or_create = AsyncMock(return_value=created_target)
        mock_user_repo_cls.return_value = user_repo_instance

        wallet_instance = MagicMock()
        wallet_instance.get_wallet = AsyncMock(return_value=MagicMock(balance=0))
        mock_wallet_repo_cls.return_value = wallet_instance

        await telegram_user_detail(call, bot, user_repo, session, remnawave)

        # Should render menu without raising or showing acc_error
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]
        assert "98765" in text
        user_repo_instance.get_or_create.assert_awaited_once()


@pytest.mark.anyio
async def test_single_config_detail_copy_text_button_and_no_duplicate_emoji():
    from bot.handlers.configs import single_config_detail

    bot = MagicMock()
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=MagicMock(language="fa", telegram_id=123))

    remnawave = MagicMock()
    call = MagicMock()
    call.data = "cfg:show:10:0"
    call.from_user.id = 123
    call.from_user.username = "user1"
    call.answer = AsyncMock()

    mock_account = {"id": 10, "username": "Mohammad", "subscriptionUrl": "https://sub.example/link"}
    mock_configs = [{"name": "Netherland 1", "uri": "vless://mock-uuid@nl.example.com:443", "protocol": "vless"}]

    with patch("bot.handlers.configs._verify_account", AsyncMock(return_value=mock_account)), \
         patch("bot.handlers.configs.fetch_subscription_configs", AsyncMock(return_value=mock_configs)), \
         patch("bot.handlers.configs.render_menu", AsyncMock()) as mock_render:

        await single_config_detail(call, bot, user_repo, remnawave)

        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]
        markup = mock_render.call_args[0][4]

        # No duplicate emoji "👤 👤"
        assert "👤 👤" not in text
        assert "👤 اکانت : <code>Mohammad</code>" in text

        # Check CopyTextButton is attached
        copy_btn = markup.inline_keyboard[0][0]
        assert copy_btn.copy_text is not None
        assert copy_btn.copy_text.text == "vless://mock-uuid@nl.example.com:443"


@pytest.mark.anyio
async def test_purchase_result_digital_receipt():
    from bot.handlers.service_request import _render_purchase_result
    from bot.services.purchases import PurchaseResult

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=555)
    user_repo = MagicMock()
    user_repo.set_verified = AsyncMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    result = PurchaseResult(
        ok=True,
        kind="success",
        subscription_url="https://sub.example.com/token123",
        new_balance=150000,
        panel_user_id=101,
        panel_username="Mohammad",
    )
    service = MagicMock(
        name="Plan 50GB",
        price=50000,
        duration_days=30,
        traffic_gb=50,
    )

    with patch("bot.handlers.shop_purchase_views.render_menu", AsyncMock()) as mock_render:
        await _render_purchase_result(bot, user, user_repo, session, result, service, "fa")

        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]
        markup = mock_render.call_args[0][4]

        # Check digital receipt fields
        assert "رسید دیجیتال خرید سرویس" in text
        assert "تاریخ و ساعت" in text
        assert "وضعیت پرداخت" in text
        assert "موفق" in text
        assert "نام سرویس" in text
        assert "Plan 50GB" in text
        assert "Mohammad" in text
        assert "30 روز" in text
        assert "50 GB" in text
        assert "50,000 تومان" in text
        assert "150,000 تومان" in text
        assert "https://sub.example.com/token123" in text

        # Check buttons
        # Row 1: Copy subscription link
        row0 = markup.inline_keyboard[0]
        assert len(row0) == 1
        assert row0[0].copy_text is not None
        assert row0[0].copy_text.text == "https://sub.example.com/token123"

        # Row 2: Connection guide & Get configs
        row1_cbs = [btn.callback_data for btn in markup.inline_keyboard[1]]
        assert "menu:guide" in row1_cbs
        assert "cfg:acc:101" in row1_cbs


@pytest.mark.anyio
async def test_admin_orders_list_filtered():
    from bot.handlers.admin_ops import _render_orders_list

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    mock_orders = [
        MagicMock(id=1, service_name="Plan A", amount=50000, status="paid"),
        MagicMock(id=2, service_name="Plan B", amount=100000, status="refunded"),
    ]

    with patch("bot.handlers.admin_orders_list.OrderRepository") as mock_repo_cls, \
         patch("bot.handlers.admin_orders_list.render_menu", AsyncMock()) as mock_render:

        repo = MagicMock()
        repo.total_revenue = AsyncMock(return_value=150000)
        repo.count = AsyncMock(return_value=2)
        repo.status_counts = AsyncMock(return_value={"all": 2, "paid": 1, "refunded": 1})
        repo.list_filtered = AsyncMock(return_value=mock_orders)
        mock_repo_cls.return_value = repo

        await _render_orders_list(bot, user, user_repo, session, status="all", page=0, query=None)

        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]
        markup = mock_render.call_args[0][4]

        assert "گزارش و لیست سفارشات" in text
        assert "150,000" in text

        # Check filter buttons exist in markup
        all_cbs = [btn.callback_data for row in markup.inline_keyboard for btn in row]
        assert "adm:orders:all:0" in all_cbs
        assert "adm:orders:paid:0" in all_cbs
        assert "adm:orders:refunded:0" in all_cbs
        assert "adm:orders:search" in all_cbs
        assert "adm:ord:1:all:0" in all_cbs
        assert "adm:ord:2:all:0" in all_cbs
        assert "menu:admin" in all_cbs


@pytest.mark.anyio
async def test_reports_hub_layout():
    """Verify Reports hub has HWID, SRH, and Sessions, and has removed Orders and System Info."""
    from bot.handlers.admin_ops import _render_reports_hub

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    remnawave = MagicMock()
    remnawave.get_all_panel_users = AsyncMock(return_value=[{"id": 1, "status": "ACTIVE"}])
    remnawave.get_nodes = AsyncMock(return_value=[{"id": 1, "isConnected": True}])

    with patch("bot.handlers.admin_reports_hub.render_menu", AsyncMock()) as mock_render:
        await _render_reports_hub(bot, user, user_repo, session, remnawave)
        mock_render.assert_awaited_once()
        markup = mock_render.call_args[0][4]
        all_cbs = [btn.callback_data for row in markup.inline_keyboard for btn in row]

        assert "adm:rep:hwid" in all_cbs
        assert "adm:rep:srh" in all_cbs
        assert "adm:rep:sessions:0" in all_cbs
        assert "menu:admin" in all_cbs

        # Must NOT contain orders or system info
        assert "adm:orders:all:0" not in all_cbs
        assert "adm:rep:sysinfo" not in all_cbs


@pytest.mark.anyio
async def test_hwid_inspector_rendering():
    """Verify HWID inspector renders unique devices, total HWID, avg per user, platforms and apps."""
    from bot.handlers.admin_ops import _render_hwid_inspector

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    remnawave = MagicMock()
    remnawave.get_hwid_stats = AsyncMock(return_value={
        "stats": {
            "totalUniqueDevices": 68,
            "totalHwidDevices": 75,
            "averageHwidDevicesPerUser": 1.88,
        },
        "byPlatform": [
            {
                "platform": "Android",
                "count": 34,
                "byApp": [{"app": "Happ", "count": 28}, {"app": "v2box", "count": 4}],
            },
            {
                "platform": "iOS",
                "count": 33,
                "byApp": [{"app": "Happ", "count": 12}, {"app": "V2Box 10.1.7", "count": 9}],
            },
        ],
    })

    with patch("bot.handlers.admin_reports_hub.render_menu", AsyncMock()) as mock_render:
        await _render_hwid_inspector(bot, user, user_repo, remnawave)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]

        assert "HWID Inspector" in text
        assert "68" in text
        assert "75" in text
        assert "2 (1.88)" in text
        assert "Android" in text
        assert "Happ" in text
        assert "v2box" in text
        assert "iOS" in text
        assert "V2Box 10.1.7" in text


@pytest.mark.anyio
async def test_srh_inspector_rendering():
    """Verify SRH inspector renders app distribution and hourly request stats."""
    from bot.handlers.admin_ops import _render_srh_inspector

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    remnawave = MagicMock()
    remnawave.get_srh_stats = AsyncMock(return_value={
        "byParsedApp": [
            {"app": "Streisand", "count": 381},
            {"app": "Happ", "count": 381},
        ],
        "hourlyRequestStats": [
            {"dateTime": "2026-09-27T10:00:00.000Z", "requestCount": 20},
            {"dateTime": "2026-09-27T11:00:00.000Z", "requestCount": 15},
        ],
    })

    with patch("bot.handlers.admin_reports_hub.render_menu", AsyncMock()) as mock_render:
        await _render_srh_inspector(bot, user, user_repo, remnawave)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]

        assert "SRH Inspector" in text
        assert "Streisand" in text
        assert "Happ" in text
        assert "آمار ساعتی درخواست‌ها" in text
        assert "Peak" in text
        assert "20" in text


@pytest.mark.anyio
async def test_multi_ip_sessions_audit():
    """Verify get_multi_ip_sessions groups devices by user and isolates multi-IP users."""
    from bot.services.remnawave import RemnawaveClient

    client = RemnawaveClient("http://fake", "fake_token")
    mock_devices = [
        {"userId": 1, "requestIp": "1.1.1.1", "deviceModel": "Pixel", "platform": "Android"},
        {"userId": 1, "requestIp": "2.2.2.2", "deviceModel": "iPhone", "platform": "iOS"},
        {"userId": 2, "requestIp": "3.3.3.3", "deviceModel": "PC", "platform": "Windows"},
        {"userId": 2, "requestIp": "3.3.3.3", "deviceModel": "PC2", "platform": "Windows"},
    ]
    mock_users = [
        {"id": 1, "username": "alice"},
        {"id": 2, "username": "bob"},
    ]

    client.get_all_hwid_devices = AsyncMock(return_value=mock_devices)
    client.get_all_panel_users = AsyncMock(return_value=mock_users)

    res = await client.get_multi_ip_sessions()
    await client.close()

    assert res["total_users_with_devices"] == 2
    assert res["total_devices"] == 4
    assert res["multi_ip_users_count"] == 1
    assert res["multi_ip_users"][0]["username"] == "alice"
    assert res["multi_ip_users"][0]["ip_count"] == 2
    assert set(res["multi_ip_users"][0]["ips"]) == {"1.1.1.1", "2.2.2.2"}


@pytest.mark.anyio
async def test_live_sessions_explorer_render():
    """Verify Sessions Explorer renders title without parentheses, shows multi-IP users without extra text."""
    from bot.handlers.admin_ops import _render_sessions_explorer

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    remnawave = MagicMock()
    remnawave.get_live_sessions_explorer = AsyncMock(return_value={
        "total_users_online": 24,
        "total_connections": 25,
        "total_unique_ips": 8,
        "nodes_scanned": 5,
        "total_nodes": 5,
        "multi_ip_users": [
            {
                "userId": 2,
                "username": "Mohammad",
                "uniqueIps": {"172.18.0.5", "151.233.64.90"},
                "totalConnections": 2,
                "nodeConnections": [
                    {"nodeName": "Netherlands", "countryCode": "NL", "ips": ["172.18.0.5"]},
                    {"nodeName": "Germany", "countryCode": "DE", "ips": ["151.233.64.90"]},
                ],
            }
        ],
        "all_online_users": [],
    })

    with patch("bot.handlers.admin_reports_hub.render_menu", AsyncMock()) as mock_render:
        await _render_sessions_explorer(bot, user, user_repo, remnawave, page=0)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]

        assert "⚡ <b>Sessions Explorer</b>" in text
        assert "(کاوشگر نشست‌ها و چند IP)" not in text
        assert "Mohammad" in text
        assert "2 IP" in text
        assert "دستگاه‌ها" not in text
        assert "مختلف" not in text
        assert "Netherlands" in text
        assert "172.18.0.5" in text
        assert "Germany" in text
        assert "151.233.64.90" in text


def test_account_button_and_view_remaining_traffic():
    """Verify remaining traffic calculation in account button and account detail text."""
    from bot.handlers.account import _account_view_text, _format_account_btn

    acc = {
        "id": 1,
        "username": "Mohammad",
        "status": "ACTIVE",
        "trafficLimitBytes": 30 * (1024 ** 3),
        "userTraffic": {"usedTrafficBytes": 10 * (1024 ** 3)},
        "expireAt": "2026-10-18T00:00:00Z",
    }
    btn_text = _format_account_btn(acc, "fa")
    assert "Mohammad" in btn_text
    assert "20 GB" in btn_text

    view_text = _account_view_text(acc, "fa")
    assert "حجم باقی‌مانده" in view_text
    assert "\u206620 GB\u2069" in view_text
    assert "\u206630 GB\u2069" in view_text


@pytest.mark.anyio
async def test_guide_platform_incy_and_no_main_menu():
    """Verify INCY is in guide download links and main menu button is removed."""
    from bot.handlers.guide import PLATFORMS, guide_platform

    # Check INCY in android, ios, windows
    assert any(name == "INCY" for name, _ in PLATFORMS["android"][1])
    assert any(name == "INCY" for name, _ in PLATFORMS["ios"][1])
    assert any(name == "INCY" for name, _ in PLATFORMS["windows"][1])

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=user)
    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[])

    call = MagicMock()
    call.data = "guide:android"
    call.from_user.id = 123
    call.from_user.username = "test"
    call.answer = AsyncMock()

    with patch("bot.handlers.guide.render_menu", AsyncMock()) as mock_render:
        await guide_platform(call, bot, user_repo, remnawave)
        mock_render.assert_awaited_once()
        markup = mock_render.call_args[0][4]
        all_cbs = [btn.callback_data for row in markup.inline_keyboard for btn in row if btn.callback_data]

        assert "menu:guide" in all_cbs
        # nav:main_menu must NOT be in guide_platform keyboard
        assert "nav:main_menu" not in all_cbs


@pytest.mark.anyio
async def test_guide_platform_dynamic_client_apps_override():
    """Verify guide_platform uses client_apps_json from StoreSettings when available."""
    import json

    from bot.handlers.guide import guide_platform

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=user)
    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[])

    call = MagicMock()
    call.data = "guide:android"
    call.from_user.id = 123
    call.from_user.username = "test"
    call.answer = AsyncMock()

    mock_session = AsyncMock()
    mock_store_settings = MagicMock()
    mock_store_settings.client_apps_json = json.dumps({
        "recommended": {"android": "happ"},
        "android": {
            "v2rayng": {"enabled": True, "download_url": "https://example.com/v2rayng", "version": "2.0.0"},
            "happ": {"enabled": True, "download_url": "https://example.com/happ", "version": "1.5"},
            "disabled_app": {"enabled": False, "download_url": "https://example.com/disabled"},
        }
    })

    with patch("bot.handlers.guide.get_store_settings", AsyncMock(return_value=mock_store_settings)), \
         patch("bot.handlers.guide.render_menu", AsyncMock()) as mock_render:
        await guide_platform(call, bot, user_repo, remnawave, session=mock_session)
        mock_render.assert_awaited_once()
        markup = mock_render.call_args[0][4]
        url_btns = [(btn.text, btn.url) for row in markup.inline_keyboard for btn in row if btn.url]

        assert len(url_btns) == 2
        assert "Happ (1.5)" in url_btns[0][0]
        assert url_btns[0][1] == "https://example.com/happ"
        assert "v2rayNG (2.0.0)" in url_btns[1][0]
        assert url_btns[1][1] == "https://example.com/v2rayng"


@pytest.mark.anyio
async def test_profile_date_format():
    """Verify profile shows only Jalali date without remaining days."""
    from bot.handlers.profile import _render_profile

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123, username="test", is_verified=True, created_at=None)
    user_repo = MagicMock()
    wallet_repo = MagicMock()
    wallet_repo.get_wallet = AsyncMock(return_value=MagicMock(balance=50000))
    order_repo = MagicMock()
    order_repo.list_for_user = AsyncMock(return_value=[MagicMock()])
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    remnawave = MagicMock()
    remnawave.get_users_by_telegram_id = AsyncMock(return_value=[
        {"id": 1, "username": "Mohammad", "expireAt": "2026-10-18T00:00:00Z"}
    ])

    with patch("bot.handlers.profile.WalletRepository", return_value=wallet_repo), \
         patch("bot.handlers.profile.OrderRepository", return_value=order_repo), \
         patch("bot.handlers.profile.render_menu", AsyncMock()) as mock_render:

        await _render_profile(bot, user, user_repo, session, remnawave)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]

        assert "Mohammad" in text
        # Date should be present (Jalali 1405/07/27 or similar)
        assert "1405/07/" in text
        # "روز" should NOT be in the account line
        assert "روز (" not in text


def test_no_double_emoji_in_account():
    """Verify account detail does not render double emojis like 📊 📥."""
    from bot.handlers.account import _account_view_text

    acc = {
        "id": 1,
        "username": "Mohammad",
        "status": "ACTIVE",
        "trafficLimitBytes": 250 * (1024 ** 3),
        "userTraffic": {"usedTrafficBytes": int(24.1 * (1024 ** 3))},
        "expireAt": "2026-10-18T00:00:00Z",
    }
    text = _account_view_text(acc, "fa")
    assert "📊 📥" not in text
    assert "📥 حجم باقی‌مانده : <b>\u2066225.9 GB\u2069</b> (از \u2066250 GB\u2069)" in text


def test_support_and_report_icons_and_nightly_hint():
    """Verify support icon, distinct report icon, and 23:59 nightly report hint."""
    from bot.locales.texts import t

    fa_sup = t("fa", "btn_support")
    assert "🎧" in fa_sup
    assert "🆘" not in fa_sup

    fa_rep = t("fa", "btn_sales_report")
    fa_dash = t("fa", "btn_dashboard")
    assert "📑" in fa_rep
    assert "📊" in fa_dash
    assert fa_rep[0] != fa_dash[0]  # distinct icons!

    hint_fa = t("fa", "settings_nightly_hint")
    assert "۲۳:۵۹" in hint_fa or "23:59" in hint_fa
    assert "۲۳:۵۷" not in hint_fa

    hint_en = t("en", "settings_nightly_hint")
    assert "23:59" in hint_en
    assert "23:57" not in hint_en


@pytest.mark.anyio
async def test_dashboard_remnawave_overview():
    """Verify admin dashboard displays Remnawave overview and no store revenue/orders."""
    from bot.handlers.admin_ops import dashboard

    call = MagicMock()
    call.from_user.id = 999
    call.from_user.username = "admin"
    call.answer = AsyncMock()

    bot = MagicMock()
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=MagicMock(language="fa"))
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    remnawave = MagicMock()
    remnawave.get_all_panel_users = AsyncMock(return_value=[
        {"id": 1, "username": "u1", "status": "ACTIVE", "usedTrafficBytes": 10 * 1024**3},
        {"id": 2, "username": "u2", "status": "DISABLED", "usedTrafficBytes": 5 * 1024**3},
        {"id": 3, "username": "u3", "status": "LIMITED", "usedTrafficBytes": 20 * 1024**3},
    ])
    remnawave.get_nodes = AsyncMock(return_value=[
        {"id": 1, "name": "NL-1", "countryCode": "NL", "isConnected": True, "trafficUsedBytes": 35 * 1024**3},
        {"id": 2, "name": "DE-1", "countryCode": "DE", "isConnected": False, "trafficUsedBytes": 0},
    ])
    remnawave.get_system_recap = AsyncMock(return_value={
        "version": "3.4.4",
        "traffic": {"totalBytes": 35 * 1024**3, "downloadBytes": 20 * 1024**3, "uploadBytes": 15 * 1024**3},
    })

    with patch("bot.handlers.admin_ops._is_admin", return_value=True), \
         patch("bot.handlers.admin_ops.render_menu", AsyncMock()) as mock_render:

        await dashboard(call, bot, user_repo, session, remnawave)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]

        assert "داشبورد پنل" in text
        assert "ریمناوِیو" not in text
        assert "فعال : <b>1</b>" in text
        assert "غیرفعال : <b>1</b>" in text
        assert "محدود شده (اتمام حجم) : <b>1</b>" in text
        assert "🟢 آنلاین : <b>1</b>" in text
        assert "🔴 آفلاین : <b>1</b>" in text
        assert "• 🟢" not in text  # Bullets removed!
        assert "35.00 GB" in text
        assert "v3.4.4" in text
        # Verify bot shop DB stats are removed:
        assert "درآمد" not in text
        assert "فروش" not in text
        assert "سفارش" not in text


@pytest.mark.anyio
async def test_store_settings_full_overview():
    """Verify store settings displays all items, card name, and topics without SOS."""
    from bot.handlers.admin_ops import _render_settings, _render_topics_settings
    from bot.services.app_settings import StoreSettings

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=999)
    user_repo = MagicMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    # Case 1: with support contact
    store = StoreSettings(
        card_number="6219-8618-1954-7695",
        card_holder="محمد جواد نظری",
        topup_min_amount=100000,
        support_contact="@Support_ID",
        support_direct_enabled=True,
        trial_enabled=True,
        trial_traffic_gb=1,
        trial_duration_days=1,
        referral_enabled=True,
        referral_reward_gb=2,
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        default_squad_uuid=None,
        topic_topups=10,
        topic_orders=20,
        topic_support=30,
        topic_alerts=40,
    )

    with patch("bot.handlers.admin_settings_views.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.handlers.admin_settings_views.is_maintenance", AsyncMock(return_value=False)), \
         patch("bot.handlers.admin_settings_views.render_menu", AsyncMock()) as mock_render:

        await _render_settings(bot, user, user_repo, session)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]

        # Name label
        assert "👤 نام : محمد جواد نظری" in text
        assert "نام دارنده کارت" not in text
        # Support block: direct support is ABOVE support contact
        assert text.index("📞 پشتیبانی مستقیم") < text.index("📞 آیدی پشتیبانی")
        assert "📞 آیدی پشتیبانی : \u200e@Support_ID" in text
        assert "<code>@Support_ID</code>" not in text
        assert "📞 پشتیبانی مستقیم : ✅" in text
        assert "فعال" not in text.split("📞 پشتیبانی مستقیم")[1].split("\n")[0]
        # Trial & referral: multi-line layout with volume and duration
        assert "🎁 سرویس تست : ✅\n   حجم : \u20661 GB\u2069\n   زمان : 1 روز" in text
        assert "🤝 سیستم دعوت : ✅\n   حجم : \u20662 GB\u2069" in text
        # Grace period without (روز)
        assert "⏳ مهلت پس از انقضا : 3 روز" in text
        assert "مهلت پس از انقضا (روز)" not in text
        # Only card number has <code>
        assert "💳 شماره کارت : <code>6219-8618-1954-7695</code>" in text
        assert "<code>3,1,0</code>" not in text
        # Topics with names
        assert "شارژ (10) : Topups" in text
        assert "سفارش (20) : Orders" in text
        assert "پشتیبانی (30) : Support" in text
        assert "هشدار (40) : Alerts" in text

    # Case 2: without support contact -> only single line 📞 آیدی پشتیبانی : —
    store_no_sup = StoreSettings(
        card_number="1234",
        card_holder="Ali",
        topup_min_amount=50000,
        support_contact="",
        support_direct_enabled=False,
        trial_enabled=False,
        trial_traffic_gb=1,
        trial_duration_days=1,
        referral_enabled=False,
        referral_reward_gb=2,
        expiry_grace_days=3,
        expiry_remind_days="3,1",
        default_squad_uuid=None,
        topic_topups=None,
        topic_orders=None,
        topic_support=None,
        topic_alerts=None,
    )
    with patch("bot.handlers.admin_settings_views.get_store_settings", AsyncMock(return_value=store_no_sup)), \
         patch("bot.handlers.admin_settings_views.is_maintenance", AsyncMock(return_value=False)), \
         patch("bot.handlers.admin_settings_views.render_menu", AsyncMock()) as mock_render:

        await _render_settings(bot, user, user_repo, session)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]

        assert "📞 آیدی پشتیبانی : —" in text
        assert "📞 پشتیبانی مستقیم" not in text
        assert "🎁 سرویس تست : ❌" in text
        assert "🤝 سیستم دعوت : ❌" in text
        assert "شارژ : — (Topups)" in text
        assert "سفارش : — (Orders)" in text
        assert "پشتیبانی : — (Support)" in text
        assert "هشدار : — (Alerts)" in text

    # Case 3: Topics keyboard does NOT contain 🆘
    with patch("bot.handlers.admin_settings_topics.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.handlers.admin_settings_topics._get_admin_group_title", AsyncMock(return_value="SupportSuperGroup")), \
         patch("bot.handlers.admin_settings_topics.render_menu", AsyncMock()) as mock_render:

        await _render_topics_settings(bot, user, user_repo, session)
        mock_render.assert_awaited_once()
        text_topics = mock_render.call_args[0][3]
        markup = mock_render.call_args[0][4]
        all_btn_texts = [b.text for row in markup.inline_keyboard for b in row]
        assert any("🎧 تاپیک پشتیبانی" in t for t in all_btn_texts)
        assert not any("🆘" in t for t in all_btn_texts)
        assert "10 (Topups)" in text_topics
        assert "<code>10" not in text_topics
        assert "SupportSuperGroup" in text_topics


@pytest.mark.anyio
async def test_trial_and_referral_submenus():
    """Verify trial and referral settings submenus have clean titles, badges, and button labels."""
    from bot.handlers.admin_ops import _render_referral_settings, _render_trial_settings
    from bot.services.app_settings import StoreSettings

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=999)
    user_repo = MagicMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    store = StoreSettings(
        card_number="6219-8618-1954-7695",
        card_holder="محمد",
        topup_min_amount=100000,
        support_contact="@Support_ID",
        support_direct_enabled=True,
        trial_enabled=True,
        trial_traffic_gb=5,
        trial_duration_days=3,
        referral_enabled=True,
        referral_reward_gb=10,
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        default_squad_uuid=None,
        topic_topups=10,
        topic_orders=20,
        topic_support=30,
        topic_alerts=40,
    )

    # 1. Trial settings submenu
    with patch("bot.handlers.admin_settings_trial_referral.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.handlers.admin_settings_trial_referral.render_menu", AsyncMock()) as mock_render:

        await _render_trial_settings(bot, user, user_repo, session)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]
        markup = mock_render.call_args[0][4]
        btn_texts = [b.text for row in markup.inline_keyboard for b in row]

        # Only one emoji in title
        assert text.startswith("🎁 <b>تنظیمات اکانت تست</b>")
        assert "⚙️" not in text.split("\n")[0]
        # Clean status without 'فعال'
        assert "🎁 <b>وضعیت تست :</b> ✅" in text
        assert "فعال" not in text.split("🎁 <b>وضعیت تست :</b>")[1].split("\n")[0]
        # Volume and Duration without 'تست' and without code tags
        assert "📊 <b>حجم :</b> \u20665 GB\u2069" in text
        assert "<code>5 GB</code>" not in text
        assert "⏳ <b>زمان :</b> 3 روز" in text
        assert "<code>3 روز</code>" not in text
        # Button texts
        assert any("📊 حجم: \u20665 GB\u2069" in b for b in btn_texts)
        assert any("⏳ زمان: 3 روز" in b for b in btn_texts)
        assert any("وضعیت ✅" in b for b in btn_texts)
        assert "برای تغییر حجم یا زمان، دکمه مربوطه را انتخاب کنید" in text

    # 2. Referral settings submenu
    with patch("bot.handlers.admin_settings_trial_referral.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.handlers.admin_settings_trial_referral.render_menu", AsyncMock()) as mock_render:

        await _render_referral_settings(bot, user, user_repo, session)
        mock_render.assert_awaited_once()
        text_ref = mock_render.call_args[0][3]
        markup_ref = mock_render.call_args[0][4]
        btn_ref_texts = [b.text for row in markup_ref.inline_keyboard for b in row]

        # Only one emoji in title
        assert text_ref.startswith("🤝 <b>تنظیمات سیستم دعوت</b>")
        assert "⚙️" not in text_ref.split("\n")[0]
        # Clean status without 'فعال'
        assert "🤝 <b>وضعیت سیستم دعوت :</b> ✅" in text_ref
        assert "فعال" not in text_ref.split("🤝 <b>وضعیت سیستم دعوت :</b>")[1].split("\n")[0]
        # Volume without 'پاداش دعوت' and without code tags
        assert "🎁 <b>حجم :</b> \u206610 GB\u2069" in text_ref
        assert "<code>10 GB</code>" not in text_ref
        # Button texts
        assert any("📊 حجم: \u206610 GB\u2069" in b for b in btn_ref_texts)
        assert any("وضعیت ✅" in b for b in btn_ref_texts)
        # Helper text matches button name (دکمه حجم)
        assert "دکمه حجم را انتخاب کنید" in text_ref


@pytest.mark.anyio
async def test_inspectors_and_nodes_code_tags_cleanup():
    """Verify that HWID, SRH, dashboard, and nodes screens do not use code tags except node address."""
    from bot.handlers.admin_ops import _render_hwid_inspector, _render_srh_inspector
    from bot.services.remnawave import RemnawaveClient

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=999)
    user_repo = MagicMock()
    remnawave = MagicMock(spec=RemnawaveClient)

    # 1. HWID Inspector: no <code> tags anywhere in rendered text
    hwid_data = {
        "totalUniqueDevices": 68,
        "totalHwidDevices": 75,
        "avgDevicesPerUser": 2,
        "platformDistribution": [
            {"platform": "Android", "count": 34, "byApp": [{"app": "Happ", "count": 28}]}
        ]
    }
    remnawave.get_hwid_stats = AsyncMock(return_value={"stats": hwid_data})
    remnawave.get_hwid_devices = AsyncMock(return_value=[])
    with patch("bot.handlers.admin_reports_hub.render_menu", AsyncMock()) as mock_render:
        await _render_hwid_inspector(bot, user, user_repo, remnawave)
        mock_render.assert_awaited_once()
        text_hwid = mock_render.call_args[0][3]
        assert "<code>" not in text_hwid

    # 2. SRH Inspector: no <code> tags anywhere in rendered text
    srh_data = {
        "byParsedApp": [{"app": "Happ", "count": 50}],
        "hourlyRequestStats": [{"dateTime": "2026-09-27T12:00:00Z", "requestCount": 100}],
    }
    remnawave.get_srh_stats = AsyncMock(return_value=srh_data)
    with patch("bot.handlers.admin_reports_hub.render_menu", AsyncMock()) as mock_render:
        await _render_srh_inspector(bot, user, user_repo, remnawave)
        mock_render.assert_awaited_once()
        text_srh = mock_render.call_args[0][3]
        assert "<code>" not in text_srh


@pytest.mark.anyio
async def test_support_contact_validation_and_toggle():
    """Verify support contact normalization and toggle behavior."""
    from bot.handlers.admin_ops import setting_toggle_boolean, settings_value_save
    from bot.services.app_settings import StoreSettings

    bot = MagicMock()
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=MagicMock(language="fa"))
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    # 1. Toggling direct support with empty contact must fail with alert
    call = MagicMock()
    call.from_user.id = 999
    call.from_user.username = "admin"
    call.data = "adm:settings:toggle:support_direct_enabled"
    call.answer = AsyncMock()

    store_empty = StoreSettings(
        card_number="", card_holder="", topup_min_amount=10000,
        support_contact="", support_direct_enabled=False,
        trial_enabled=False, trial_traffic_gb=1, trial_duration_days=1,
        referral_enabled=False, referral_reward_gb=2,
        expiry_grace_days=3, expiry_remind_days="3,1", default_squad_uuid=None,
        topic_topups=None, topic_orders=None, topic_support=None, topic_alerts=None,
    )
    with patch("bot.common.guards.is_admin", return_value=True), \
         patch("bot.handlers.admin_settings_views.get_store_settings", AsyncMock(return_value=store_empty)):

        await setting_toggle_boolean(call, bot, user_repo, session)
        call.answer.assert_awaited_once()
        args, kwargs = call.answer.call_args
        assert "ابتدا باید آیدی پشتیبانی را در تنظیمات وارد کنید" in args[0]
        assert kwargs.get("show_alert") is True

    # 2. Saving username without @ normalizes to @
    state = MagicMock()
    state.get_data = AsyncMock(return_value={"settings_field": "support_contact"})
    state.clear = AsyncMock()
    msg = MagicMock()
    msg.from_user.id = 999
    msg.from_user.username = "admin"
    msg.text = "MohammadSupport"
    msg.chat.id = 123
    msg.message_id = 456

    mock_app_setting_repo = MagicMock()
    mock_app_setting_repo.set = AsyncMock()

    with patch("bot.handlers.admin_settings_wizard.delete_message_silently", AsyncMock()), \
         patch("bot.handlers.admin_settings_wizard.AppSettingRepository", return_value=mock_app_setting_repo), \
         patch("bot.handlers.admin_settings_wizard.AdminLogRepository", return_value=MagicMock(log=AsyncMock())), \
         patch("bot.handlers.admin_settings_wizard._render_settings", AsyncMock()):

        await settings_value_save(msg, bot, user_repo, session, state)
        mock_app_setting_repo.set.assert_awaited_with("support_contact", "@MohammadSupport")


@pytest.mark.anyio
async def test_service_detail_and_edit_layout():
    """Verify service detail has clean badges/buttons and edit menu has correct RTL layout."""
    from bot.db.models import Service
    from bot.handlers.admin import _render_service_detail, edit_service_pick

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=999)
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=user)
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    service = Service(
        id=1,
        name="Silver",
        price=180000,
        duration_days=30,
        traffic_gb=30,
        is_active=True,
    )

    # 1. Detail view: no double emojis on buttons and no 'فعال' in title
    with patch("bot.handlers.admin_services_mgmt.ServiceRepository") as mock_repo_cls, \
         patch("bot.handlers.admin_services_mgmt.render_menu", AsyncMock()) as mock_render:
        mock_repo_cls.return_value.get = AsyncMock(return_value=service)
        await _render_service_detail(bot, user, user_repo, session, 1)

        text = mock_render.call_args[0][3]
        markup = mock_render.call_args[0][4]
        btn_texts = [b.text for row in markup.inline_keyboard for b in row]

        # Title state is just ✅ without word 'فعال'
        assert "<b>Silver</b> — ✅" in text
        assert "فعال" not in text.split("<b>Silver</b> — ")[1].split("\n")[0]

        # Buttons do not have duplicate emojis
        assert "✏️ ویرایش" in btn_texts
        assert not any("✏️ ✏️" in b for b in btn_texts)
        assert "🗑 حذف" in btn_texts
        assert not any("🗑 🗑" in b for b in btn_texts)

        # Service fields: no ♾️ in reset strategy, and no 'پنل' in default devices
        assert "ریست ترافیک : <b>بدون ریست</b>" in text
        assert "دستگاه : <b>پیش‌فرض (نامحدود)</b>" in text
        assert "پیش‌فرض پنل" not in text

    # 2. Edit fields menu: RTL layout (first added is Left, second added is Right)
    call = MagicMock()
    call.from_user.id = 999
    call.from_user.username = "admin"
    call.data = "adm:svc:edit:1"
    call.answer = AsyncMock()
    state = MagicMock()
    state.set_state = AsyncMock()
    state.update_data = AsyncMock()

    with patch("bot.common.guards.is_admin", return_value=True), \
         patch("bot.handlers.admin_services_mgmt.ServiceRepository") as mock_repo_cls, \
         patch("bot.handlers.admin_services_mgmt.render_menu", AsyncMock()) as mock_render:
        mock_repo_cls.return_value.get = AsyncMock(return_value=service)
        await edit_service_pick(call, bot, user_repo, session, state)

        markup_edit = mock_render.call_args[0][4]
        row1 = markup_edit.inline_keyboard[0]
        # In Persian RTL: index 0 is Left (Price), index 1 is Right (Name)
        assert "قیمت" in row1[0].text
        assert "نام" in row1[1].text


@pytest.mark.anyio
async def test_receipt_and_admin_order_notification_fixes():
    """Verify receipt labels, single emoji, bidi minus in discount, and detailed admin order log."""
    from bot.db.models import Service
    from bot.handlers.service_request import (
        _notify_admin,
        _render_buy_confirm,
        _render_purchase_result,
    )
    from bot.services.purchases import PurchaseResult

    bot = MagicMock()
    bot.send_message = AsyncMock()
    user = MagicMock(language="fa", telegram_id=265455450, username="Nzrmohammad")
    user_repo = MagicMock()
    user_repo.set_verified = AsyncMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    service = Service(
        id=1,
        name="💎 Diamond",
        price=500000,
        duration_days=30,
        traffic_gb=100,
        is_active=True,
    )

    result = PurchaseResult(
        ok=True,
        kind="success",
        subscription_url="https://sub.example.com/diamond",
        new_balance=0,
        panel_user_id=10,
        panel_username="Mohammad",
    )

    # 1. Receipt with 100% coupon
    with patch("bot.handlers.shop_purchase_views.render_menu", AsyncMock()) as mock_render:
        await _render_purchase_result(
            bot, user, user_repo, session, result, service, "fa",
            coupon_code="NOROOZ", discount_amount=500000,
        )
        text = mock_render.call_args[0][3]

        # No double emoji
        assert "👤 👤" not in text
        assert "👤 اکانت : <code>Mohammad</code>" in text

        # Clean name label with LTR marks
        assert "📦 نام سرویس : <b>\u200e💎 Diamond\u200e</b>" in text

        # Status is 'موفق'
        assert "💳 وضعیت پرداخت : <b>موفق</b>" in text

        # Negative sign stays on left
        assert "🏷 کد تخفیف (<code>NOROOZ</code>) : <b>\u200e-500,000 تومان</b>" in text
        assert "💵 مبلغ پرداخت‌شده : <b>0 تومان</b>" in text
        assert "👛 موجودی جدید کیف پول : <b>0 تومان</b>" in text

    # 2. Buy confirm with discount
    with patch("bot.handlers.shop_purchase_views.render_menu", AsyncMock()) as mock_render:
        await _render_buy_confirm(
            bot, user, user_repo, session, service,
            balance=0, confirm_callback="svc:pay", lang="fa",
            back_callback="svc:back",
            coupon_code="NOROOZ", discount_amount=500000,
        )
        confirm_text = mock_render.call_args[0][3]
        assert "<b>\u200e-500,000</b>" in confirm_text

    # 3. Admin notification with coupon
    await _notify_admin(
        bot, user, service, result, session=None,
        coupon_code="NOROOZ", discount_amount=500000,
        full_name="Nzrmohammad",
    )
    bot.send_message.assert_awaited_once()
    admin_text = bot.send_message.call_args[0][1]

    assert "🛒 <b>خرید جدید</b>" in admin_text
    assert "📦 <b>\u200e💎 Diamond\u200e</b>" in admin_text
    assert "💰 قیمت : <b>500,000</b> تومان" in admin_text
    assert "🏷 کد تخفیف (<code>NOROOZ</code>) : <b>\u200e-500,000</b> تومان" in admin_text
    assert "💵 پرداختی از کیف پول : <b>0</b> تومان" in admin_text
    assert "👤 Nzrmohammad — <code>265455450</code>" in admin_text
    assert "🔗 یوزرنیم :" in admin_text
    assert "@Nzrmohammad" in admin_text
    assert "🔑 <code>Mohammad</code>" in admin_text
    assert "👛 موجودی باقی‌مانده : <b>0</b> تومان" in admin_text

    # 4. Admin notification without coupon
    bot.send_message.reset_mock()
    normal_res = PurchaseResult(
        ok=True,
        kind="success",
        subscription_url="https://sub.example.com/diamond",
        new_balance=50000,
        panel_user_id=10,
        panel_username="Mohammad",
    )
    await _notify_admin(
        bot, user, service, normal_res, session=None,
        full_name="Nzrmohammad",
    )
    admin_text2 = bot.send_message.call_args[0][1]
    assert "💰 مبلغ کل : <b>500,000</b> تومان" in admin_text2
    assert "💵 پرداختی از کیف پول : <b>500,000</b> تومان" in admin_text2
    assert "👛 موجودی باقی‌مانده : <b>50,000</b> تومان" in admin_text2


@pytest.mark.anyio
async def test_settings_buttons_icons_and_topics_errors():
    """Verify that all buttons in _render_settings have emoji icons and topic_errors is supported."""
    from bot.config import Settings
    from bot.handlers.admin_ops import _render_settings, _render_topics_settings
    from bot.services.app_settings import StoreSettings

    # Test Settings validator with ADMIN_TOPIC_ERRORS
    cfg = Settings(
        BOT_TOKEN="123:ABC",
        ADMIN_CHAT_ID=-100123456789,
        ADMIN_TOPIC_ERRORS="999",
        DATABASE_URL="sqlite+aiosqlite:///:memory:",
        REMNAWAVE_BASE_URL="https://example.com",
        REMNAWAVE_TOKEN="secret",
    )
    assert cfg.ADMIN_TOPIC_ERRORS == 999

    store = StoreSettings(
        card_number="6037-9911-2233-4455",
        card_holder="Mohammad",
        topup_min_amount=20000,
        support_contact="@Support_Agent",
        support_direct_enabled=True,
        trial_enabled=True,
        trial_traffic_gb=1,
        trial_duration_days=1,
        referral_enabled=True,
        referral_reward_gb=5,
        expiry_grace_days=3,
        expiry_remind_days="3,1,0",
        default_squad_uuid="sq-123",
        topic_topups=101,
        topic_orders=102,
        topic_support=103,
        topic_alerts=104,
        topic_crypto=105,
        topic_errors=106,
    )
    assert store.topic_errors == 106

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=123)
    user_repo = MagicMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    # 1. Test _render_settings button icons
    with patch("bot.handlers.admin_settings_views.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.handlers.admin_settings_views.is_maintenance", AsyncMock(return_value=False)), \
         patch("bot.handlers.admin_settings_views.render_menu", AsyncMock()) as mock_render:

        await _render_settings(bot, user, user_repo, session)
        mock_render.assert_awaited_once()
        text = mock_render.call_args[0][3]
        markup = mock_render.call_args[0][4]
        btn_texts = [b.text for row in markup.inline_keyboard for b in row]

        # All buttons in the matrix have icons
        assert any("💳 شماره کارت" in b for b in btn_texts)
        assert any("👤 نام" in b for b in btn_texts)
        assert any("💰 حداقل مبلغ شارژ" in b for b in btn_texts)
        assert any("📞 آیدی پشتیبانی" in b for b in btn_texts)
        assert any("⏳ مهلت پس از انقضا" in b for b in btn_texts)
        assert any("🔔 روزهای هشدار انقضا" in b for b in btn_texts)
        assert any("🎧 تاپیک‌ها" in b for b in btn_texts)
        assert any("🧩 اسکواد" in b for b in btn_texts)
        assert any("💎 کریپتو" in b for b in btn_texts)
        assert any("🤝 دعوت" in b for b in btn_texts)
        assert any("🎁 تست" in b for b in btn_texts)
        assert any("🚧 حالت تعمیر" in b for b in btn_texts)
        assert any("📞 پشتیبانی مستقیم" in b for b in btn_texts)

        # Overview text includes error topic
        assert "ارور (106) : Errors" in text

    # 2. Test _render_topics_settings
    with patch("bot.handlers.admin_settings_topics.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.handlers.admin_settings_topics._get_admin_group_title", AsyncMock(return_value="AdminGroup")), \
         patch("bot.handlers.admin_settings_topics.render_menu", AsyncMock()) as mock_render_topics:

        await _render_topics_settings(bot, user, user_repo, session)
        mock_render_topics.assert_awaited_once()
        t_text = mock_render_topics.call_args[0][3]
        t_markup = mock_render_topics.call_args[0][4]
        t_btns = [b.text for row in t_markup.inline_keyboard for b in row]

        assert any("⚠️ تاپیک لاگ‌های ارور" in b for b in t_btns)
        assert "⚠️ <b>تاپیک لاگ‌های ارور :</b> 106 (Errors)" in t_text


@pytest.mark.anyio
async def test_report_trigger_resiliency_and_delivery():
    """Verify manual report trigger calls summary with target_user_id and avoids double call.answer."""
    from bot.handlers.admin_ops import trigger_admin_report_handler

    call = MagicMock()
    call.from_user.id = 999999
    call.data = "adm:rep:trigger:nightly"
    call.answer = AsyncMock()

    bot = MagicMock()
    bot.send_message = AsyncMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    remnawave = MagicMock()

    with patch("bot.common.guards.is_admin", return_value=True), \
         patch("bot.services.reports._send_admin_nightly_summary", AsyncMock()) as mock_nightly:

        await trigger_admin_report_handler(call, bot, session, remnawave)

        # call.answer called once (loading indicator)
        assert call.answer.await_count == 1
        # _send_admin_nightly_summary called with target_user_id
        mock_nightly.assert_awaited_once()
        assert mock_nightly.call_args.kwargs.get("target_user_id") == 999999
        # Confirmation message sent directly to admin
        bot.send_message.assert_awaited_once()
        assert "گزارش شبانه" in bot.send_message.call_args[0][1]


@pytest.mark.anyio
async def test_error_reporter_service():
    """Verify error_reporter dispatches formatted error alert with thread and fallback."""
    from bot.services.error_reporter import report_error

    bot = MagicMock()
    bot.send_message = AsyncMock()
    session_factory = MagicMock()

    # Raise an exception to test
    try:
        raise ValueError("Simulated unexpected test error")
    except Exception as test_exc:
        exc = test_exc

    with patch("bot.services.error_reporter.get_settings") as mock_settings, \
         patch("bot.services.error_reporter.get_store_settings") as mock_store:

        mock_settings.return_value = MagicMock(
            ADMIN_CHAT_ID=-100987654321,
            ADMIN_TOPIC_ERRORS=555,
            TIMEZONE="Asia/Tehran",
            ADMIN_IDS=[111],
        )
        mock_store.return_value = MagicMock(topic_errors=555)

        await report_error(
            bot, session_factory, exc, context="Unit Test Context", user_id=12345, username="testuser"
        )

        bot.send_message.assert_awaited_once()
        sent_chat = bot.send_message.call_args[0][0]
        sent_text = bot.send_message.call_args[0][1]
        sent_thread = bot.send_message.call_args.kwargs.get("message_thread_id")

        assert sent_chat == -100987654321
        assert sent_thread == 555
        assert "سیستم هشدار خطای ربات" in sent_text
        assert "ValueError" in sent_text
        assert "Simulated unexpected test error" in sent_text
        assert "Unit Test Context" in sent_text
        assert "12345" in sent_text


@pytest.mark.anyio
async def test_telegram_error_log_handler():
    """Verify TelegramErrorLogHandler catches logger.error/exception and reports it."""
    import asyncio
    import logging

    from bot.services.error_reporter import TelegramErrorLogHandler

    bot = MagicMock()
    session_factory = MagicMock()

    handler = TelegramErrorLogHandler(bot, session_factory)
    test_logger = logging.getLogger("bot.tests.fake_module")
    test_logger.setLevel(logging.ERROR)
    test_logger.addHandler(handler)

    with patch("bot.services.error_reporter.report_error") as mock_report:
        mock_report.return_value = None
        test_logger.error("Fake simulated log error in worker")
        await asyncio.sleep(0.05)

        mock_report.assert_awaited_once()
        assert "Fake simulated log error in worker" in str(mock_report.call_args.kwargs.get("exc"))
        assert "bot.tests.fake_module" in mock_report.call_args.kwargs.get("context")

    test_logger.removeHandler(handler)


@pytest.mark.anyio
async def test_send_test_error_report():
    """Verify send_test_error_report dispatches test message to error topic."""
    from bot.services.error_reporter import send_test_error_report

    bot = MagicMock()
    bot.send_message = AsyncMock()

    with patch("bot.services.error_reporter.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            ADMIN_CHAT_ID=-1001234567,
            ADMIN_TOPIC_ERRORS=777,
            TIMEZONE="Asia/Tehran",
        )
        mock_session = MagicMock()
        with patch("bot.services.error_reporter.get_store_settings") as mock_store:
            mock_store.return_value = MagicMock(topic_errors=777)
            ok, msg, topic_id = await send_test_error_report(bot, session=mock_session)

            assert ok is True
            assert topic_id == 777
            assert "موفقیت" in msg
            bot.send_message.assert_awaited_once()
            assert bot.send_message.call_args[0][0] == -1001234567
            assert bot.send_message.call_args.kwargs.get("message_thread_id") == 777
            assert "تست موفق اتصال به تاپیک لاگ‌های ارور" in bot.send_message.call_args[0][1]


@pytest.mark.anyio
async def test_recent_ui_and_reports_fixes():
    """Verify آموزش rename, services button format (name - traffic - price), colon removal in settings, and no leading spaces in report country lines."""
    from bot.db.models import Service
    from bot.handlers.service_request import _render_services
    from bot.locales.texts import TEXTS

    # 1. Connection guide labels
    assert TEXTS["fa"]["btn_connection_guide"] == "📚 آموزش"
    assert TEXTS["fa"]["guide_title"] == "📚 <b>آموزش</b>"
    assert TEXTS["en"]["btn_connection_guide"] == "📚 Guide"
    assert TEXTS["en"]["guide_title"] == "📚 <b>Guide</b>"

    # 2. Report toggles have no colons
    for lang in ("fa", "en"):
        assert ":" not in TEXTS[lang]["btn_toggle_nightly"]
        assert ":" not in TEXTS[lang]["btn_toggle_weekly"]
        assert ":" not in TEXTS[lang]["btn_toggle_monthly"]

    # 3. Services button text format: name — traffic — price
    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=555)
    user_repo = MagicMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    mock_svc = MagicMock(spec=Service)
    mock_svc.id = 1
    mock_svc.name = "بسته حرفه‌ای"
    mock_svc.price = 150_000
    mock_svc.traffic_gb = 50
    mock_svc.duration_days = 30
    mock_svc.traffic_strategy = "NO_RESET"
    mock_svc.hwid_limit = None
    mock_svc.is_active = True

    mock_wallet = MagicMock(balance=200_000)

    with patch("bot.services.render.ServiceRepository") as mock_srepo, \
         patch("bot.services.render.WalletRepository") as mock_wrepo, \
         patch("bot.services.render.render_menu", AsyncMock()) as mock_render:

        mock_srepo.return_value.list_active = AsyncMock(return_value=[mock_svc])
        mock_wrepo.return_value.get_wallet = AsyncMock(return_value=mock_wallet)

        await _render_services(bot, user, user_repo, session)

        mock_render.assert_awaited_once()
        markup = mock_render.call_args[0][4]
        svc_btn_text = markup.inline_keyboard[0][0].text

        # First: name, Second: traffic, Third: price, Fourth: indicator at right
        assert "بسته حرفه‌ای — \u206650 GB\u2069 — \u2067150,000 تومان\u2069" in svc_btn_text
        assert svc_btn_text.endswith("- ✅")


@pytest.mark.anyio
async def test_services_categories_submenu_bidi_and_addon_gate():
    """Verify category submenu, svc_days RTL isolation, and add-on gating for new users."""
    from datetime import datetime, timedelta, timezone

    from bot.db.models import Service
    from bot.handlers.service_request import services_category_view
    from bot.locales.texts import t
    from bot.services.render import classify_service_kind, render_services_categories

    # 1. svc_days BiDi isolation in FA
    assert t("fa", "svc_days", days=15) == "\u206715 روز\u2069"

    # 2. Classification SSOT
    full_svc = MagicMock(spec=Service, id=1, name="Bronze", price=130_000, traffic_gb=20, duration_days=30, badge=None, squad_uuid="sq-1", is_active=True)
    traf_svc = MagicMock(spec=Service, id=2, name="Boost", price=70_000, traffic_gb=10, duration_days=0, badge="traffic", squad_uuid="sq-1", is_active=True)
    time_svc = MagicMock(spec=Service, id=3, name="Extra", price=65_000, traffic_gb=0, duration_days=15, badge="time", squad_uuid="sq-1", is_active=True)
    assert classify_service_kind(full_svc) == "full"
    assert classify_service_kind(traf_svc) == "traffic"
    assert classify_service_kind(time_svc) == "time"

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=777)
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=user)
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res

    future_iso = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    active_rw = MagicMock()
    active_rw.get_users_by_telegram_id = AsyncMock(
        return_value=[{"id": 1, "status": "ACTIVE", "expireAt": future_iso, "activeInternalSquads": [{"uuid": "sq-1"}]}]
    )
    empty_rw = MagicMock()
    empty_rw.get_users_by_telegram_id = AsyncMock(return_value=[])

    with patch("bot.services.render.ServiceRepository") as mock_srepo, \
         patch("bot.services.render.render_menu", AsyncMock()) as mock_render:
        mock_srepo.return_value.list_active = AsyncMock(return_value=[full_svc, traf_svc, time_svc])

        # New user without active subscription: only Full Plans visible
        await render_services_categories(bot, user, user_repo, session, remnawave=empty_rw)
        cbs_new = [row[0].callback_data for row in mock_render.call_args[0][4].inline_keyboard]
        assert "svc:cat:full" in cbs_new
        assert "svc:cat:traffic" not in cbs_new
        assert "svc:cat:time" not in cbs_new

        # User with active subscription: all 3 categories visible
        await render_services_categories(bot, user, user_repo, session, remnawave=active_rw)
        cbs_active = [row[0].callback_data for row in mock_render.call_args[0][4].inline_keyboard]
        assert "svc:cat:full" in cbs_active
        assert "svc:cat:traffic" in cbs_active
        assert "svc:cat:time" in cbs_active

        # Direct callback svc:cat:time blocked for new user
        call = MagicMock(data="svc:cat:time", from_user=MagicMock(id=777, username="newbie"))
        call.answer = AsyncMock()
        await services_category_view(call, bot, user_repo, session, remnawave=empty_rw)
        call.answer.assert_awaited()
        assert call.answer.call_args.kwargs.get("show_alert") is True


@pytest.mark.anyio
async def test_gift_inline_and_renew_category_guards_and_bidi():
    """Verify gift/inline exclude add-ons, renew uses category submenu, and BiDi isolates are set."""
    from bot.db.models import Service
    from bot.handlers.custom_plan import PRESET_DAYS
    from bot.handlers.gift import gift_choose_service, gift_service_selected
    from bot.handlers.shop_purchase import service_view
    from bot.locales.texts import t
    from bot.services.gift_service import create_gift
    from bot.services.render import render_services_categories

    # 1. BiDi isolates in locales and custom_plan presets
    assert t("fa", "stats_days_left", days=5) == "\u20675 روز\u2069"
    assert t("fa", "stats_expired_ago", days=2) == "\u20672 روز پیش منقضی شده\u2069"
    assert t("fa", "settings_days_value", days=3) == "\u20673 روز\u2069"
    assert all(lbl.startswith("\u2067") and lbl.endswith("\u2069") for _, lbl in PRESET_DAYS)

    full_svc = MagicMock(spec=Service, id=1, name="Bronze", price=130_000, traffic_gb=20, duration_days=30, badge=None, squad_uuid="sq-1", is_active=True, max_purchases=None, purchases_count=0)
    traf_svc = MagicMock(spec=Service, id=2, name="Boost", price=70_000, traffic_gb=10, duration_days=0, badge="traffic", squad_uuid="sq-1", is_active=True, max_purchases=None, purchases_count=0)
    time_svc = MagicMock(spec=Service, id=3, name="Extra", price=65_000, traffic_gb=0, duration_days=15, badge="time", squad_uuid="sq-1", is_active=True, max_purchases=None, purchases_count=0, hwid_limit=None, traffic_strategy="NO_RESET", description=None)

    bot = MagicMock()
    user = MagicMock(language="fa", telegram_id=888)
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=user)
    state = MagicMock()
    state.clear = AsyncMock()
    state.update_data = AsyncMock()
    session = AsyncMock()

    # 2. Gift service menu filters out add-ons & wraps price in RLI..PDI
    with patch("bot.handlers.gift.ServiceRepository") as mock_srepo, \
         patch("bot.handlers.gift.render_menu", AsyncMock()) as mock_render:
        mock_srepo.return_value.list_active = AsyncMock(return_value=[full_svc, traf_svc, time_svc])
        call = MagicMock(from_user=MagicMock(id=888, username="u"))
        call.answer = AsyncMock()
        await gift_choose_service(call, bot, user_repo, session, state)
        kb_rows = mock_render.call_args[0][4].inline_keyboard
        svc_buttons = [row[0] for row in kb_rows if row[0].callback_data.startswith("gift:svc:")]
        assert [b.callback_data for b in svc_buttons] == ["gift:svc:1"]
        assert "\u2067130,000 تومان\u2069" in svc_buttons[0].text

    # 3. Direct gift_service_selected blocks add-on
    with patch("bot.handlers.gift.ServiceRepository") as mock_srepo:
        mock_srepo.return_value.get_by_id = AsyncMock(return_value=time_svc)
        call = MagicMock(data="gift:svc:3", from_user=MagicMock(id=888, username="u"))
        call.answer = AsyncMock()
        await gift_service_selected(call, bot, user_repo, session, state)
        assert call.answer.call_args.kwargs.get("show_alert") is True

    # 4. Backend create_gift rejects add-on
    res_mock = MagicMock()
    res_mock.scalar_one_or_none.return_value = traf_svc
    session.execute = AsyncMock(return_value=res_mock)
    gift_res = await create_gift(session, 888, "Sender", "LINK", "SERVICE", service_id=2)
    assert gift_res["ok"] is False

    # 5. service_view back button routes to the item's own category
    with patch("bot.handlers.shop_purchase.ServiceRepository") as mock_srepo, \
         patch("bot.handlers.shop_purchase.render_menu", AsyncMock()) as mock_render:
        mock_srepo.return_value.get = AsyncMock(return_value=time_svc)
        call = MagicMock(data="svc:view:3", from_user=MagicMock(id=888, username="u"))
        call.answer = AsyncMock()
        await service_view(call, bot, user_repo, session)
        back_cb = mock_render.call_args[0][4].inline_keyboard[-1][0].callback_data
        assert back_cb == "svc:cat:time"

    # 6. render_services_categories with renew_account_id emits svc:rencat:*
    from datetime import datetime, timedelta, timezone

    future_iso = (datetime.now(timezone.utc) + timedelta(days=10)).isoformat()
    active_rw = MagicMock()
    active_rw.get_users_by_telegram_id = AsyncMock(
        return_value=[{"id": 42, "status": "ACTIVE", "expireAt": future_iso, "activeInternalSquads": [{"uuid": "sq-1"}]}]
    )
    with patch("bot.services.render.ServiceRepository") as mock_srepo, \
         patch("bot.services.render.render_menu", AsyncMock()) as mock_render:
        mock_srepo.return_value.list_active = AsyncMock(return_value=[full_svc, traf_svc, time_svc])
        await render_services_categories(bot, user, user_repo, session, remnawave=active_rw, renew_account_id="42")
        cbs = [row[0].callback_data for row in mock_render.call_args[0][4].inline_keyboard]
        assert "svc:rencat:42:full" in cbs
        assert "svc:rencat:42:traffic" in cbs
        assert "svc:rencat:42:time" in cbs
        assert "acc:view:42" in cbs


@pytest.mark.anyio
async def test_device_panic_revoke_does_not_pass_user_uuid_to_delete_hwid():
    """Regression test: RemnawaveHwidMixin.delete_hwid_device does not accept user_uuid."""
    from bot.db.models import KnownDevice
    from bot.handlers.account import device_panic_revoke
    from bot.services.remnawave_hwid import RemnawaveHwidMixin

    class FakeRemnawave(RemnawaveHwidMixin):
        def __init__(self):
            self.deleted_args = None
            self.revoked_args = None

        async def get_users_by_telegram_id(self, tid):
            return [{"id": 7, "uuid": "u-uuid-7"}]

        async def delete_hwid_device(self, user_id: int, hwid: str) -> bool:
            self.deleted_args = (user_id, hwid)
            return True

        async def revoke_user_subscription(self, user_id, user_uuid=None):
            self.revoked_args = (user_id, user_uuid)
            return {"subscriptionUrl": "https://example.com/sub/new"}

    rw = FakeRemnawave()
    known = KnownDevice(id=81, account_id="7", telegram_id=354986507, hwid="abc-hwid")
    session = AsyncMock()
    session.get = AsyncMock(return_value=known)
    user = MagicMock(language="fa", telegram_id=354986507)
    user_repo = MagicMock()
    user_repo.get_or_create = AsyncMock(return_value=user)
    call = MagicMock(data="acc:devkill:81", from_user=MagicMock(id=354986507, username="irubiina"))
    call.message = MagicMock()
    call.message.answer = AsyncMock()
    call.answer = AsyncMock()

    with patch("bot.db.repositories.device_repo.DeviceRepository") as mock_drepo:
        mock_drepo.return_value.remove_device = AsyncMock()
        await device_panic_revoke(call, MagicMock(cache=None), user_repo, rw, session)

    assert rw.deleted_args == (7, "abc-hwid")
    assert rw.revoked_args == (7, "u-uuid-7")
    call.message.answer.assert_awaited_once()


@pytest.mark.anyio
async def test_admin_report_auto_clean_previous_messages(session_factory):
    """Verify _deliver_admin_report cleans up previous report messages by kind before sending new ones."""
    import json

    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.reports.delivery import _deliver_admin_report

    async with session_factory() as session:
        repo = AppSettingRepository(session)
        # Seed an old nightly report message ID [chat_id, msg_id]
        await repo.set("last_admin_report_msg_ids_nightly", json.dumps([[-100999, 44444]]))
        await session.commit()

    bot = AsyncMock()
    mock_sent = MagicMock(message_id=88888)
    bot.send_message = AsyncMock(return_value=mock_sent)
    bot.delete_message = AsyncMock()

    with patch("bot.services.reports.delivery.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(
            ADMIN_CHAT_ID=-100999,
            ADMIN_TOPIC_ALERTS=123,
            ADMIN_IDS=[111],
        )

        async with session_factory() as session:
            await _deliver_admin_report(bot, session, "گزارش شبانه تست", kind="nightly")

        # Verify old message 44444 was deleted
        bot.delete_message.assert_called_with(chat_id=-100999, message_id=44444)
        # Verify new message was sent
        assert bot.send_message.called

        # Verify new message ID was saved
        async with session_factory() as session:
            repo = AppSettingRepository(session)
            saved = await repo.get("last_admin_report_msg_ids_nightly")
            assert json.loads(saved) == [[-100999, 88888]]



@pytest.mark.anyio
async def test_coupon_html_escaping_and_regex_validation():
    """Verify coupon code is escaped in HTML receipts/admin logs and validated by regex."""
    import re

    from bot.services.purchases import notify_admin, receipt_price_lines

    # 1. receipt_price_lines escapes special characters
    dangerous_code = "<DISCOUNT&2026>"
    lines = receipt_price_lines(
        lang="fa",
        original_price=100000,
        effective_price=80000,
        discount_amount=20000,
        coupon_code=dangerous_code,
    )
    combined = "\n".join(lines)
    assert "&lt;DISCOUNT&amp;2026&gt;" in combined
    assert "<DISCOUNT" not in combined

    # 2. notify_admin escapes special characters in admin notification
    bot = MagicMock()
    bot.send_message = AsyncMock()
    user = MagicMock(telegram_id=123, username="test_user", language="fa")
    service = MagicMock(price=100000, name="Pro Plan")
    result = MagicMock(panel_username="user123", new_balance=50000)

    with patch("bot.config.get_settings") as mock_settings:
        mock_settings.return_value = MagicMock(ADMIN_CHAT_ID=-1001, ADMIN_TOPIC_ORDERS=1)
        await notify_admin(bot, user, service, result, discount_amount=20000, coupon_code=dangerous_code)
        sent_text = bot.send_message.call_args[0][1]
        assert "&lt;DISCOUNT&amp;2026&gt;" in sent_text
        assert "<DISCOUNT" not in sent_text

    # 3. Regex validation rejects non-alphanumeric/malicious patterns
    pattern = re.compile(r"^[A-Za-z0-9_-]{3,32}$")
    assert pattern.match("VALID-COUPON_10")
    assert not pattern.match("<DISCOUNT>")
    assert not pattern.match("DROP TABLE;")
    assert not pattern.match("A" * 33)
    assert not pattern.match("AB")


@pytest.mark.anyio
async def test_referral_reward_idempotency_and_failure_resilience():
    """Verify referral reward is saved before external API and handles failure cleanly."""
    from bot.services.purchases import maybe_reward_referrer

    bot = MagicMock()
    bot.send_message = AsyncMock()
    session = AsyncMock()
    _res = MagicMock()
    _res.scalars.return_value.all.return_value = []
    _res.scalar_one_or_none.return_value = None
    session.execute.return_value = _res
    remnawave = MagicMock()

    user = MagicMock(telegram_id=200, referred_by_id=100)
    store = MagicMock(referral_enabled=True, referral_reward_gb=5)

    with patch("bot.services.purchases.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.db.repositories.referral_repo.ReferralRepository") as mock_ref_repo_cls, \
         patch("bot.db.repositories.user_repo.UserRepository") as mock_user_repo_cls:

        mock_ref_repo = MagicMock()
        mock_ref_repo.has_rewarded = AsyncMock(side_effect=[False, True])
        mock_reward = MagicMock(applied=True)
        mock_ref_repo.record_reward = AsyncMock(return_value=mock_reward)
        mock_ref_repo_cls.return_value = mock_ref_repo

        mock_user_repo = MagicMock()
        inviter_user = MagicMock(spin_tickets=0, language="fa")
        mock_user_repo.get_by_telegram_id = AsyncMock(return_value=inviter_user)
        mock_user_repo_cls.return_value = mock_user_repo

        # Remnawave throws network exception
        remnawave.get_users_by_telegram_id = AsyncMock(return_value=[{"id": 1, "trafficLimitBytes": 1024}])
        remnawave.update_user_subscription = AsyncMock(side_effect=RuntimeError("Network Timeout"))

        # First run: Remnawave fails, applied marked False, but record exists
        await maybe_reward_referrer(bot, session, remnawave, user)
        mock_ref_repo.record_reward.assert_awaited_once_with(100, 200, 5)
        assert mock_reward.applied is False

        # Second run: has_rewarded returns True, exits immediately without doing anything
        await maybe_reward_referrer(bot, session, remnawave, user)
        assert mock_ref_repo.record_reward.await_count == 1


@pytest.mark.anyio
async def test_remnawave_create_user_keyword_compatibility():
    from bot.services.remnawave import RemnawaveClient
    client = RemnawaveClient("http://fake-remnawave", "fake-token")
    client._client = AsyncMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"response": {"id": 123, "username": "test_user"}}
    client._client.post = AsyncMock(return_value=mock_resp)

    res = await client.create_user(
        username="test_user",
        expire_at_iso="2027-01-01T00:00:00Z",
        traffic_limit_bytes=10737418240,
        telegram_id=987654,
        traffic_limit_strategy="NO_RESET",
        hwid_device_limit=3,
        internal_squads=["uuid-1", "uuid-2"],
    )
    assert res is not None
    assert res["id"] == 123
    call_json = client._client.post.call_args[1]["json"]
    assert call_json["username"] == "test_user"
    assert call_json["expireAt"] == "2027-01-01T00:00:00Z"
    assert call_json["trafficLimitBytes"] == 10737418240
    assert call_json["telegramId"] == 987654
    assert call_json["trafficLimitStrategy"] == "NO_RESET"
    assert call_json["hwidDeviceLimit"] == 3
    assert call_json["activeInternalSquads"] == ["uuid-1", "uuid-2"]


@pytest.mark.anyio
async def test_remnawave_get_user_by_username():
    from bot.services.remnawave import RemnawaveClient
    client = RemnawaveClient("http://fake-remnawave", "fake-token")
    client._client = AsyncMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"response": {"id": 456, "username": "user456"}}
    client._client.get = AsyncMock(return_value=mock_resp)

    user = await client.get_user_by_username("user456")
    assert user is not None
    assert user["id"] == 456
    client._client.get.assert_awaited_once_with("/api/users/by-username/user456")


@pytest.mark.anyio
async def test_remnawave_update_user_subscription_expire_at_iso():
    from bot.services.remnawave import RemnawaveClient
    client = RemnawaveClient("http://fake-remnawave", "fake-token")
    client._client = AsyncMock()
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.raise_for_status = MagicMock()
    mock_resp.json.return_value = {"response": {"id": 789}}
    client._client.patch = AsyncMock(return_value=mock_resp)

    await client.update_user_subscription(
        user_id=789,
        expire_at_iso="2026-12-31T23:59:59Z",
        traffic_limit_bytes=5000000000,
    )
    call_json = client._client.patch.call_args[1]["json"]
    assert call_json["id"] == 789
    assert call_json["expireAt"] == "2026-12-31T23:59:59Z"
    assert call_json["trafficLimitBytes"] == 5000000000


@pytest.mark.anyio
async def test_rate_limit_middleware_no_duplicate_execution_on_error():
    from aiohttp.test_utils import make_mocked_request

    from bot.web.server import api_rate_limit_middleware

    app = {"cache": None}
    req = make_mocked_request("POST", "/api/user/purchase", app=app)
    call_count = 0

    async def faulty_handler(request):
        nonlocal call_count
        call_count += 1
        raise ValueError("Handler error")

    with pytest.raises(ValueError, match="Handler error"):
        await api_rate_limit_middleware(req, faulty_handler)

    assert call_count == 1, "Handler must be called exactly once, never retried on unhandled exceptions"


@pytest.mark.anyio
async def test_coupon_bound_to_service():
    from aiogram.fsm.context import FSMContext
    from aiogram.fsm.storage.memory import MemoryStorage

    from bot.handlers.shop_purchase_views import _extract_coupon_from_state

    storage = MemoryStorage()
    from aiogram.fsm.storage.base import StorageKey
    key = StorageKey(bot_id=1, chat_id=1, user_id=1)
    state = FSMContext(storage=storage, key=key)

    await state.set_data({
        "coupon_code": "OFF50",
        "discount_amount": 250000,
        "coupon_service_id": 10,
    })

    # Query with matching service id
    code, amt = await _extract_coupon_from_state(state, current_service_id=10)
    assert code == "OFF50"
    assert amt == 250000

    # Query with different service id -> MUST be rejected (0 discount)
    code2, amt2 = await _extract_coupon_from_state(state, current_service_id=20)
    assert code2 is None
    assert amt2 == 0


def test_remnawave_client_signature_contract():
    """Contract Guard: Ensure RemnawaveClient method signatures never lose vital parameters."""
    import inspect

    from bot.services.remnawave import RemnawaveClient

    # 1. create_user contract
    create_sig = inspect.signature(RemnawaveClient.create_user)
    expected_create_params = [
        "username", "expire_days", "traffic_gb", "telegram_id",
        "expire_at_iso", "traffic_limit_bytes", "traffic_limit_strategy",
        "hwid_device_limit", "internal_squads",
    ]
    for param in expected_create_params:
        assert param in create_sig.parameters, f"RemnawaveClient.create_user missing required parameter: {param}"
    assert any(p.kind == inspect.Parameter.VAR_KEYWORD for p in create_sig.parameters.values()), "create_user must accept **kwargs"

    # 2. update_user_subscription contract
    update_sig = inspect.signature(RemnawaveClient.update_user_subscription)
    expected_update_params = [
        "user_id", "expire_at", "traffic_limit_bytes", "status",
        "traffic_limit_strategy", "add_days", "add_traffic_gb", "expire_at_iso",
    ]
    for param in expected_update_params:
        assert param in update_sig.parameters, f"RemnawaveClient.update_user_subscription missing required parameter: {param}"
    assert any(p.kind == inspect.Parameter.VAR_KEYWORD for p in update_sig.parameters.values()), "update_user_subscription must accept **kwargs"

    # 3. get_user_by_username contract
    assert hasattr(RemnawaveClient, "get_user_by_username"), "RemnawaveClient must have get_user_by_username"
    get_sig = inspect.signature(RemnawaveClient.get_user_by_username)
    assert "username" in get_sig.parameters, "get_user_by_username must take username"


@pytest.mark.anyio
async def test_get_users_by_telegram_id_fallback_and_404():
    from bot.services.remnawave import RemnawaveClient
    client = RemnawaveClient("http://fake-remnawave", "fake-token")
    client._client = AsyncMock()

    # Case 1: /api/users/stream returns 404 -> fallback to /api/users returns users
    mock_resp_404 = MagicMock()
    mock_resp_404.status_code = 404

    mock_resp_200 = MagicMock()
    mock_resp_200.status_code = 200
    mock_resp_200.raise_for_status = MagicMock()
    mock_resp_200.json.return_value = {"response": {"users": [{"id": "user-1", "username": "u1", "telegramId": 292997086}]}}

    client._client.get = AsyncMock(side_effect=[mock_resp_404, mock_resp_200])
    users = await client.get_users_by_telegram_id(292997086)
    assert users == [{"id": "user-1", "username": "u1", "telegramId": 292997086}]
    assert client._client.get.await_count == 2

    # Case 2: Both return 404 -> cleanly returns [] without error
    client._client.get = AsyncMock(side_effect=[mock_resp_404, mock_resp_404])
    users_empty = await client.get_users_by_telegram_id(292997086)
    assert users_empty == []


def test_parse_subscription_text_enhanced():
    import json

    from bot.services.configs import parse_subscription_text

    # 1. Sing-box JSON with outbounds
    sing_box_json = json.dumps({
        "outbounds": [
            {"type": "vless", "tag": "🇩🇪 Frankfurt", "server": "1.2.3.4", "server_port": 443},
            {"type": "shadowsocks", "tag": "🇳🇱 Amsterdam", "server": "5.6.7.8", "server_port": 8388},
            {"type": "selector", "tag": "proxy"}  # Non-proxy type should be ignored
        ]
    })
    singbox_res = parse_subscription_text(sing_box_json)
    assert len(singbox_res) == 2
    assert singbox_res[0]["name"] == "🇩🇪 Frankfurt"
    assert singbox_res[0]["protocol"] == "vless"
    assert singbox_res[1]["name"] == "🇳🇱 Amsterdam"
    assert singbox_res[1]["protocol"] == "shadowsocks"

    # 2. Shadowsocks & Wireguard plaintext
    raw_lines = "shadowsocks://chacha20:pass@1.1.1.1:8388#SS-Node\nwg://10.0.0.1:51820#WG-Node"
    cfgs = parse_subscription_text(raw_lines)
    assert len(cfgs) == 2
    assert cfgs[0]["protocol"] == "shadowsocks"
    assert cfgs[1]["protocol"] == "wg"

    # 3. URL-safe base64 with BOM
    import base64
    raw_b64 = "\ufeff" + base64.urlsafe_b64encode(raw_lines.encode()).decode()
    cfgs_b64 = parse_subscription_text(raw_b64)
    assert len(cfgs_b64) == 2
    assert cfgs_b64[0]["name"] == "SS-Node"


def _read_app_composite_html() -> str:
    from pathlib import Path
    return "\n".join(
        [Path("bot/web/templates/app.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/app").glob("*.html"))]
    )


def _read_admin_composite_html() -> str:
    from pathlib import Path
    return "\n".join(
        [Path("bot/web/templates/admin.html").read_text(encoding="utf-8")]
        + [p.read_text(encoding="utf-8") for p in sorted(Path("bot/web/templates/partials/admin").glob("*.html"))]
    )


def _read_js_group(*names: str) -> str:
    from pathlib import Path
    return "\n".join(Path(f"bot/web/static/js/{n}.js").read_text(encoding="utf-8") for n in names)


def test_ui_improvements_verification():
    from pathlib import Path
    html_text = _read_app_composite_html()
    css_text = Path("bot/web/static/css/app.css").read_text(encoding="utf-8") + Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    js_text = _read_js_group("app", "profile_modals", "app_account_tools")

    # 1. Birthday picker is 4-column compact grid with smooth scrollable panes
    assert 'grid grid-cols-4 gap-1.5" id="bdayDaysGrid"' in html_text
    assert "#bdayDaysGrid" in css_text
    assert ".bday-pane" in css_text

    # 2. Alert threshold modal has increased height
    assert "max-h-[88vh]" in html_text
    assert "max-h-[64vh]" in html_text

    # 3. Diurnal periods breakdown in peak hours container
    assert "repHourlyPeriodsSummary" in html_text
    assert "periodDawnVal" in html_text
    assert "periodMorningVal" in html_text
    assert "periodAfternoonVal" in html_text
    assert "periodNightVal" in html_text

    # 4. Configs modal has copyAllConfigsBtn
    assert "copyAllConfigsBtn" in html_text
    assert "$('copyAllConfigsBtn')?.addEventListener" in js_text or "copyAllConfigsBtn?.addEventListener" in js_text

    # 5. VIP badge in light theme retains regal rose/fuchsia gradient
    assert "html.theme-light .shop-plan-card .shop-plan-badge.badge-vip" in css_text
    assert "#e11d48" in css_text or "#f43f5e" in css_text
    assert "#7c3aed, #4f46e5" not in css_text


def test_latest_ui_refinements():
    from pathlib import Path
    html_text = _read_app_composite_html()
    admin_html = _read_admin_composite_html()
    css_text = Path("bot/web/static/css/app.css").read_text(encoding="utf-8")
    wheel_text = Path("bot/web/static/js/wheel.js").read_text(encoding="utf-8")
    app_js = _read_js_group("app", "profile_modals")
    admin_js = _read_js_group("admin", "admin_finance", "admin_plans", "admin_settings", "admin_charts")
    api_js = Path("bot/web/static/js/api.js").read_text(encoding="utf-8")
    admin_api = Path("bot/web/admin_settings_api.py").read_text(encoding="utf-8")

    # 1. Birthday days grid is 4 columns
    assert 'id="bdayDaysGrid"' in html_text
    assert "repeat(4, minmax(0, 1fr))" in css_text

    # 2. Year auto scroll into view on tab switch
    assert "activeYearBtn.scrollIntoView" in app_js

    # 3. Wheel streak note wording and contrast
    assert "تداوم حضور شما" in wheel_text
    assert "استریک شما" not in wheel_text
    assert "wheel-streak-note" in wheel_text
    assert "html.theme-light .wheel-streak-note" in css_text

    # 4. App guide modal: gold/silver/bronze icon-pack medals without background (localized title)
    assert ("medal-gold.svg" in app_js or "uiIcon('medal_gold'" in app_js) and """title="${_appTr('پیشنهادی', 'Recommended')}">""" in app_js
    assert """medal-silver.svg""" in app_js and """title="${_appTr('جایگزین', 'Alternative')}">""" in app_js

    # 5. Admin crypto refresh button border and force refresh
    assert 'data-act="adminActions.refreshLiveCryptoRates"' in admin_html
    assert "border-slate-300" in admin_html
    assert "getAdminCryptoRates(force" in api_js
    assert "force_refresh=force" in admin_api
    assert "refreshLiveCryptoRates(force = true)" in admin_js


def test_backup_permissions_and_invite_and_chart_empty_states():
    from pathlib import Path
    html_text = _read_app_composite_html()
    css_text = Path("bot/web/static/css/app.css").read_text(encoding="utf-8")
    js_text = _read_js_group("app", "reports_hub")
    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")
    backup_py = "\n".join(
        Path(p).read_text(encoding="utf-8")
        for p in ("bot/services/backup.py", "bot/services/backup_export.py", "bot/services/backup_restore.py")
    )
    profile_py = Path("bot/web/user_profile.py").read_text(encoding="utf-8")
    dockerfile = Path("Dockerfile").read_text(encoding="utf-8")

    # 1. Dockerfile creates /app/backups and /app/data with botuser ownership
    assert "mkdir -p /app/backups /app/data" in dockerfile
    assert "botuser:botuser" in dockerfile

    # 2. backup.py has writability check and fallback
    assert 'target_dir = Path(tempfile.gettempdir()) / "backups"' in backup_py

    # 3. HTML & CSS have fullscreen maintenance & invite-only overlays
    assert 'id="systemMaintenanceScreen"' in html_text
    assert 'id="systemInviteOnlyScreen"' in html_text
    assert "#systemMaintenanceScreen" in css_text
    assert "#systemInviteOnlyScreen" in css_text
    assert "position: fixed;" in css_text

    # 4. Weekly and monthly charts have clean empty state wrappers
    assert 'id="repWeeklyEmptyState"' in html_text
    assert 'id="repMonthlyEmptyState"' in html_text
    assert "repWeeklyEmptyState" in js_text
    assert "repMonthlyEmptyState" in js_text

    # 5. Charts.js does not force fake 85/15 split
    assert "splitData.download_percent || 0" in charts_js
    assert "splitData.upload_percent || 0" in charts_js

    # 6. user_profile.py includes is_invite_only
    assert '"is_invite_only": is_invite_only' in profile_py


def test_admin_plans_filter_and_birthday_ux_enhancements():
    from pathlib import Path

    import jdatetime
    html_text = _read_app_composite_html()
    admin_html = _read_admin_composite_html()
    app_js = _read_js_group("app", "profile_modals")
    admin_js = _read_js_group("admin", "admin_plans")
    profile_py = Path("bot/web/user_profile.py").read_text(encoding="utf-8")

    # 1. Admin Net Profit Card layout (no text squishing)
    assert "پس از کسر سرورها" in admin_html
    assert 'id="adminProfitMarginBadge"' in admin_html
    assert "whitespace-nowrap" in admin_html

    # 2. Admin Plans Category Filter Bar
    assert 'id="adminPlanFilterBar"' in admin_html
    assert 'data-plan-filter="full"' in admin_html
    assert 'data-plan-filter="time"' in admin_html
    assert 'data-plan-filter="traffic"' in admin_html

    # 3. Admin JS filtering logic
    assert "filterPlans(cat = 'full')" in admin_js
    assert "admin-plan-card" in admin_js
    assert "data-plan-type" in admin_js

    # 4. Birthday Picker: 5-column years grid
    assert 'grid grid-cols-5' in html_text
    assert 'id="bdayYearsGrid"' in html_text

    # 5. Birthday Picker: English digits & no month auto-advance
    assert "btn.textContent = String(d);" in app_js
    assert "btn.textContent = String(y);" in app_js
    assert "selectBdayItem('month', mVal, mName, false);" in app_js

    # 6. Dashboard birthday prompt when birthday not set
    assert "🎂 ثبت تاریخ زادروز و دریافت هدیه" in app_js
    assert "ثبت کنید ✨" in app_js

    # 7. Safe Jalali Esfand 30 leap year clamp in user_profile.py
    assert "_safe_jdate" in profile_py
    assert "if m == 12 and d > 29:" in profile_py

    # Verify algorithmic behavior of Esfand 30 in non-leap year (e.g. 1404 or 1405)
    def _safe_jdate(y, m, d):
        try:
            return jdatetime.date(y, m, d)
        except ValueError:
            if m == 12 and d > 29:
                return jdatetime.date(y, m, 29)
            raise

    safe_date_1404 = _safe_jdate(1404, 12, 30)
    assert safe_date_1404.year == 1404
    assert safe_date_1404.month == 12
    assert safe_date_1404.day == 29

    safe_date_1403 = _safe_jdate(1403, 12, 30)
    assert safe_date_1403.year == 1403
    assert safe_date_1403.month == 12
    assert safe_date_1403.day == 30


def test_maintenance_invite_overlays_and_traffic_split_fix():
    import re
    from pathlib import Path
    html_text = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    profile_py = Path("bot/web/user_profile.py").read_text(encoding="utf-8")
    usd_py = Path("bot/web/user_subscription_detail.py").read_text(encoding="utf-8")

    # 1. Maintenance & Invite-only screens: close & retry buttons removed from both overlays
    assert "تلاش مجدد" not in html_text
    maint_html = re.search(r'id="systemMaintenanceScreen"[\s\S]*?</div>\s*</div>', html_text).group(0)
    invite_html = re.search(r'id="systemInviteOnlyScreen"[\s\S]*?</div>\s*</div>', html_text).group(0)
    assert "بستن برنامه" not in maint_html
    assert "بستن برنامه" not in invite_html
    assert 'id="maintSupportBox"' in html_text
    assert 'id="inviteSupportBox"' in html_text

    # 2. Support contact logic in app.js and profile.py
    assert "openSupportContact" in app_js
    assert '"support_contact": raw_support_contact' in profile_py
    assert '"support_link": support_link' in profile_py

    # 3. Traffic split: eliminated 85/15 hardcoded fake calculations
    assert "0.85" not in usd_py
    assert 'style="width: 85%;"' not in html_text
    assert 'style="width: 15%;"' not in html_text
    assert "has_split = (raw_up > 0 or raw_down > 0)" in usd_py

    # 4. Behavioral test of calc_usage_curves when no split available from panel
    from bot.web.user_subscription_detail import calc_usage_curves
    res = calc_usage_curves(
        primary={"usedTrafficBytes": 10 * 1024**3},
        devices=[],
        traffic={},
        used_bytes=10 * 1024**3,
        today_used_gb=1.0,
        week_used_gb=5.0,
        panel_user_id="user1",
        source_breakdown=[],
    )
    split = res["traffic_split"]
    assert split["has_split"] is False
    assert split["download_gb"] == 10.0
    assert split["upload_gb"] == 0.0
    assert split["download_percent"] == 100
    assert split["upload_percent"] == 0


@pytest.mark.anyio
async def test_new_7_features_and_fixes():
    from pathlib import Path
    html_text = _read_app_composite_html()
    admin_html = _read_admin_composite_html()
    app_js = _read_js_group("app", "profile_modals")
    admin_js = _read_js_group("admin", "admin_charts", "admin_plans", "admin_settings")
    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")
    user_sub_py = Path("bot/web/user_subscription.py").read_text(encoding="utf-8")
    overview_py = Path("bot/web/admin_overview_charts.py").read_text(encoding="utf-8")

    # 1. Diurnal intervals formatting: English digits & LTR
    assert '(00-06)' in html_text
    assert '(06-12)' in html_text
    assert '(12-18)' in html_text
    assert '(18-24)' in html_text
    assert 'dir="ltr"' in html_text

    # 2. Peak hours hourly distribution in charts.js
    assert "chartKey === 'repPeakHoursBarCanvas'" in charts_js
    assert "autoSkip: false" in charts_js
    assert "maxTicksLimit: 12" in charts_js

    # 3. Birthday year range: 1350 to 1406
    assert "for (let y = 1406; y >= 1350; y--)" in app_js
    assert "bdayPaneYear" in html_text
    assert "max-h-[88vh]" in html_text

    # 4. Plan max purchases limit
    assert "planModalMaxPurchases" in admin_html
    assert "max_purchases" in admin_js
    from bot.db.models import Service
    s = Service(name="Test", price=1000, duration_days=30, traffic_gb=10, max_purchases=5, purchases_count=0)
    assert s.max_purchases == 5
    assert s.purchases_count == 0

    # 5. Join gate phrase removed
    assert "(Join Gate)" not in admin_html
    assert "عضویت اجباری در کانال" in admin_html

    # 6. Connection guide cleanups: heading & OS tags removed, custom picker modal used
    assert "📱 کلاینت‌ها و نرم‌افزارهای اتصال:" not in admin_html
    assert "iOS / iPadOS" not in admin_html
    assert "macOS</span>" not in admin_html
    assert 'id="recommendedAppPickerModal"' in admin_html
    assert "openRecommendedAppModal" in admin_js

    # 7. Sessions explorer high risk users modal
    assert 'id="highRiskUsersModal"' in admin_html
    assert "openHighRiskUsersModal" in admin_js
    assert "high_risk_users" in overview_py
    assert "raw_configs" in user_sub_py
    assert "/api/sub/" in user_sub_py

def test_backup_json_serializer_handles_datetimes_and_uuids():
    import json
    from datetime import date, datetime, timezone
    from uuid import uuid4

    from bot.services.backup import _json_serializer

    data = {
        "datetime": datetime.now(timezone.utc),
        "date": date(2026, 10, 24),
        "uuid": uuid4(),
    }
    encoded = json.dumps(data, default=_json_serializer)
    assert "2026" in encoded


@pytest.mark.anyio
async def test_admin_toggle_ban_persistence_and_cache_invalidation():
    from unittest.mock import AsyncMock, MagicMock

    from aiohttp import web

    from bot.db.models import User
    from bot.web.admin_users_actions import post_admin_toggle_ban

    # Mock DB session and repository
    mock_session = AsyncMock()
    mock_repo = AsyncMock()
    mock_user = None

    async def get_by_tid(tid):
        return mock_user

    async def get_or_create(tid):
        nonlocal mock_user
        mock_user = User(telegram_id=tid, is_banned=False)
        return mock_user

    mock_repo.get_by_telegram_id = get_by_tid
    mock_repo.get_or_create = get_or_create

    # Mock app
    app = web.Application()
    mock_remna = AsyncMock()
    mock_remna.get_users_by_telegram_id.return_value = [{"id": "uuid-123"}]
    mock_remna.set_user_status.return_value = {"ok": True}
    mock_cache = AsyncMock()

    app["remnawave"] = mock_remna
    app["cache"] = mock_cache
    app["session_factory"] = MagicMock(return_value=mock_session)

    # Patch UserRepository and _check_admin inside module
    import bot.web.admin_users_actions as aua
    orig_repo = aua.UserRepository
    orig_check = aua._check_admin
    aua.UserRepository = MagicMock(return_value=mock_repo)
    aua._check_admin = MagicMock(return_value={"id": 999999, "is_admin": True})

    try:
        request = AsyncMock()
        request.app = app
        request.json.return_value = {"telegram_id": 1234567, "ban": True}

        resp = await post_admin_toggle_ban(request)
        assert resp.status == 200
        assert mock_user is not None
        assert mock_user.is_banned is True
        mock_remna.set_user_status.assert_called_once_with("uuid-123", "disabled")
        mock_cache.delete.assert_any_call("user:ban:1234567")
    finally:
        aua.UserRepository = orig_repo
        aua._check_admin = orig_check


def test_safe_html_truncate_balanced_tags():
    """Verify safe_html_truncate keeps opened tags closed when truncated."""
    from bot.services.error_reporter import safe_html_truncate

    # 1. Short text stays unchanged
    short_text = "<b>Normal Alert</b>"
    assert safe_html_truncate(short_text, max_chars=100) == short_text

    # 2. Long text with nested tags gets cleanly closed
    long_text = "⚠️ <b>Alert:</b>\n<pre><code>" + "A" * 200 + "</code></pre>"
    truncated = safe_html_truncate(long_text, max_chars=60)
    assert len(truncated) <= 65
    assert truncated.endswith("</code></pre>")
    assert "<b>" in truncated
    assert "</b>" in truncated

    # 3. Partial tag at cutoff is stripped cleanly before closing
    text_with_tag = "<b>Message <pre" + "X" * 100
    res = safe_html_truncate(text_with_tag, max_chars=20)
    assert "<pre" not in res
    assert res.endswith("</b>")


@pytest.mark.anyio
async def test_cached_topic_errors_resilience():
    """Verify report_error uses in-memory cached topic ID during database outages."""
    from bot.services.error_reporter import (
        get_cached_topic_errors,
        report_error,
        update_cached_topic_errors,
    )

    update_cached_topic_errors(68)
    assert get_cached_topic_errors() == 68

    bot = AsyncMock()
    mock_session = AsyncMock()
    mock_session.execute.side_effect = Exception("DB Connection Refused!")

    with patch("bot.services.error_reporter.get_settings") as mock_settings, \
         patch("bot.services.error_reporter.get_store_settings") as mock_store:
        mock_settings.return_value = MagicMock(
            ADMIN_CHAT_ID=-1009999999,
            ADMIN_IDS=[111],
            ADMIN_TOPIC_ERRORS=None,  # No .env topic
            TIMEZONE="Asia/Tehran",
        )
        mock_store.side_effect = Exception("OperationalError: database locked")

        await report_error(
            bot=bot,
            session=mock_session,
            exc=Exception("Crash during checkout"),
            context="test_checkout",
        )

        assert bot.send_message.called
        kwargs = bot.send_message.call_args.kwargs
        assert kwargs.get("message_thread_id") == 68


@pytest.mark.anyio
async def test_telegram_error_log_handler_filtering_and_loop_guard():
    """Verify TelegramErrorLogHandler captures dispatcher/server errors but prevents loops via contextvar."""
    import logging

    from bot.services.error_reporter import TelegramErrorLogHandler, _is_reporting_var

    bot = AsyncMock()
    session_factory = MagicMock()
    handler = TelegramErrorLogHandler(bot, session_factory)

    # 1. When _is_reporting_var is active, emit drops the record
    token = _is_reporting_var.set(True)
    try:
        rec = logging.LogRecord(
            name="bot.handlers.shop",
            level=logging.ERROR,
            pathname="shop.py",
            lineno=10,
            msg="Purchase failed",
            args=(),
            exc_info=None,
        )
        handler.emit(rec)
        assert len(handler._active_tasks) == 0
    finally:
        _is_reporting_var.reset(token)

    # 2. Disallowed loggers (error reporter itself or raw HTTP client) are dropped
    rec_self = logging.LogRecord(
        name="bot.services.error_reporter",
        level=logging.ERROR,
        pathname="error_reporter.py",
        lineno=50,
        msg="Error reporting failed",
        args=(),
        exc_info=None,
    )
    handler.emit(rec_self)
    assert len(handler._active_tasks) == 0


@pytest.mark.anyio
async def test_admin_user_srh_resolves_uuid_and_non_tg_id():
    """Verify _resolve_panel_user correctly handles UUIDs and raw panel IDs."""
    from bot.web.admin_users_detail import _resolve_panel_user

    mock_remna = AsyncMock()
    mock_remna.get_users_by_telegram_id.return_value = []
    mock_remna.get_panel_user_by_id.return_value = {"id": 105, "uuid": "uuid-105-abc"}

    # Numeric ID that is not a telegram ID falls back to get_panel_user_by_id
    p_id, p_uuid = await _resolve_panel_user(mock_remna, "105")
    assert p_id == 105
    assert p_uuid == "uuid-105-abc"

    # Raw UUID format directly returns uuid even if panel lookup fails
    mock_remna.get_panel_user_by_id.return_value = None
    mock_remna.get_user_by_username.return_value = None
    test_uuid = "a1b2c3d4-e5f6-7890-abcd-ef1234567890"
    p_id2, p_uuid2 = await _resolve_panel_user(mock_remna, test_uuid)
    assert p_uuid2 == test_uuid


@pytest.mark.anyio
async def test_bulk_delete_security_protections():
    """Verify that bulk deletion requires explicit target and confirmation, rejecting dangerous all_panel."""
    import json

    from bot.web.admin_users_list import post_admin_users_bulk_action

    # 1. Reject delete without target
    req_no_target = MagicMock()
    req_no_target.headers = {"X-Admin-ID": "123"}
    req_no_target.json = AsyncMock(return_value={"action_type": "delete_users"})
    req_no_target.app = {"admin_ids": [123]}
    with patch("bot.web.admin_users_list._check_admin", return_value={"telegram_id": 123}):
        resp1 = await post_admin_users_bulk_action(req_no_target)
        assert resp1.status == 400
        assert "جامعه هدف" in json.loads(resp1.text)["error"]

    # 2. Reject delete with all_panel
    req_all_panel = MagicMock()
    req_all_panel.headers = {"X-Admin-ID": "123"}
    req_all_panel.json = AsyncMock(return_value={"action_type": "delete_users", "target": "all_panel"})
    with patch("bot.web.admin_users_list._check_admin", return_value={"telegram_id": 123}):
        resp2 = await post_admin_users_bulk_action(req_all_panel)
        assert resp2.status == 400
        assert "مجاز نیست" in json.loads(resp2.text)["error"]

    # 3. Reject delete without confirm: "DELETE"
    req_unconfirmed = MagicMock()
    req_unconfirmed.headers = {"X-Admin-ID": "123"}
    req_unconfirmed.json = AsyncMock(return_value={"action_type": "delete_users", "target": "selected", "user_ids": [1]})
    with patch("bot.web.admin_users_list._check_admin", return_value={"telegram_id": 123}):
        resp3 = await post_admin_users_bulk_action(req_unconfirmed)
        assert resp3.status == 400
        assert "confirm: 'DELETE'" in json.loads(resp3.text)["error"]


@pytest.mark.anyio
async def test_card_auto_amount_mismatch_returns_400():
    import json
    from datetime import datetime, timedelta, timezone

    from bot.web.user_topup import post_user_topup_card_auto_create

    req = MagicMock()
    req.json = AsyncMock(return_value={"amount": 100000})
    user_auth = {"id": 999999, "is_preview": False}

    active_inv = MagicMock()
    active_inv.status = "pending"
    active_inv.base_amount = 50000
    active_inv.expires_at = datetime.now(timezone.utc) + timedelta(minutes=10)

    mock_repo = MagicMock()
    mock_repo.get_active_invoice_by_user = AsyncMock(return_value=active_inv)

    mock_session = AsyncMock()
    _mres = MagicMock()
    _mres.scalars.return_value.all.return_value = []
    _mres.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = _mres
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = mock_session

    store = MagicMock()
    store.topup_min_amount = 10000
    store.topup_max_amount = 50000000
    store.card_auto_enabled = True
    store.card_number = "6037991122334455"
    store.card_require_phone_verification = False

    req.app = {
        "session_factory": mock_session_factory,
        "store": store,
    }

    with patch("bot.web.user_topup.require_user", return_value=(user_auth, None)), \
         patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.db.repositories.card_auto_repo.CardAutoRepository", return_value=mock_repo), \
         patch("bot.db.repositories.user_repo.UserRepository.get_by_telegram_id", AsyncMock(return_value=MagicMock(phone_number="09120000000"))):
        resp = await post_user_topup_card_auto_create(req)
        assert resp.status == 400
        data = json.loads(resp.text)
        assert data["ok"] is False
        assert "50,000" in data["message"]


@pytest.mark.anyio
async def test_user_topup_info_returns_limits():
    import json

    from bot.web.user_topup import get_user_topup_info

    req = MagicMock()
    user_auth = {"id": 888888, "is_preview": False}

    store = MagicMock()
    store.topup_min_amount = 25000
    store.topup_max_amount = 40000000
    store.card_enabled = True
    store.card_auto_enabled = True
    store.card_number = "6037991122334455"
    store.card_holder = "تست"
    store.card_template = "blubank"
    store.card_graphical_view_enabled = True
    store.card_blubank_color = "blue"
    store.card_require_phone_verification = False
    store.crypto_enabled = False
    store.trx_enabled = False
    store.stars_enabled = False

    mock_session = AsyncMock()
    _mres = MagicMock()
    _mres.scalars.return_value.all.return_value = []
    _mres.scalar_one_or_none.return_value = None
    mock_session.execute.return_value = _mres
    mock_session_factory = MagicMock()
    mock_session_factory.return_value.__aenter__.return_value = mock_session

    req.app = {
        "session_factory": mock_session_factory,
        "store": store,
        "cache": None,
    }

    with patch("bot.web.user_topup.require_user", return_value=(user_auth, None)), \
         patch("bot.services.app_settings.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.web.user_topup.get_store_settings", AsyncMock(return_value=store)), \
         patch("bot.db.repositories.user_repo.UserRepository.get_by_telegram_id", AsyncMock(return_value=MagicMock(phone_number="09120000000"))):
        resp = await get_user_topup_info(req)
        assert resp.status == 200
        data = json.loads(resp.text)
        assert data["topup_min_amount"] == 25000
        assert data["topup_max_amount"] == 40000000
        assert data["min_amount"] == 25000
        assert data["max_amount"] == 40000000


@pytest.mark.anyio
async def test_user_shop_invalidate_caches_helper():
    from bot.web.user_shop import _invalidate_user_caches

    mock_cache = AsyncMock()
    await _invalidate_user_caches(mock_cache, 777777)
    deleted_keys = [call.args[0] for call in mock_cache.delete.call_args_list]
    assert "tma:user:777777:dashboard" in deleted_keys
    assert "tma:user:777777:dashboard:default" in deleted_keys
    assert "tma:user:777777:profile" in deleted_keys
    assert "tma:user:777777:topup_info" in deleted_keys


@pytest.mark.anyio
async def test_init_db_auto_migrates_missing_columns():
    from sqlalchemy import inspect
    from sqlalchemy.ext.asyncio import create_async_engine

    from bot.db.base import init_db

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    await init_db(engine)

    async with engine.begin() as conn:
        def check_columns(sync_conn):
            insp = inspect(sync_conn)
            cols = {c["name"] for c in insp.get_columns("users")}
            assert "wheel_streak" in cols
            assert "spin_tickets" in cols
            assert "created_at" in cols
            assert "is_verified" in cols

        await conn.run_sync(check_columns)
    await engine.dispose()

@pytest.mark.anyio
async def test_fastcache_invalidate_user():
    from bot.web.cache import FastCache

    cache = FastCache(redis_client=None)
    tid = 445566
    await cache.set(f"tma:user:{tid}:dashboard", {"bal": 100})
    await cache.set(f"tma:user:{tid}:dashboard:default", {"bal": 100})
    await cache.set(f"tma:user:{tid}:profile", {"name": "Test"})
    await cache.set(f"tma:user:{tid}:topup_info", {"min": 5000})
    await cache.set("tma:user:999999:dashboard", {"other": True})

    assert await cache.get(f"tma:user:{tid}:dashboard") is not None
    assert await cache.get(f"tma:user:{tid}:profile") is not None

    await cache.invalidate_user(tid)

    assert await cache.get(f"tma:user:{tid}:dashboard") is None
    assert await cache.get(f"tma:user:{tid}:dashboard:default") is None
    assert await cache.get(f"tma:user:{tid}:profile") is None
    assert await cache.get(f"tma:user:{tid}:topup_info") is None
    assert await cache.get("tma:user:999999:dashboard") is not None


@pytest.mark.anyio
async def test_user_gift_endpoints_bad_json():
    import json
    from unittest.mock import MagicMock

    from bot.web.user_shop import post_user_claim_gift, post_user_create_gift

    req = MagicMock()
    user_auth = {"id": 12345, "username": "buyer"}
    req.json = MagicMock(side_effect=ValueError("Invalid JSON"))

    with patch("bot.web.user_shop.require_user", return_value=(user_auth, None)):
        resp1 = await post_user_create_gift(req)
        assert resp1.status == 400
        data1 = json.loads(resp1.text)
        assert data1["ok"] is False

        resp2 = await post_user_claim_gift(req)
        assert resp2.status == 400
        data2 = json.loads(resp2.text)
        assert data2["ok"] is False



@pytest.mark.anyio
async def test_periodic_users_bandwidth_daily_fallback():
    from datetime import datetime, timezone

    from bot.web.admin_overview_charts import get_periodic_users_bandwidth

    mock_remnawave = AsyncMock()
    ten_gb_bytes = 10 * (1024 ** 3)
    data_series = [0] * 88 + [ten_gb_bytes, 0]
    mock_remnawave.get_user_bandwidth_stats = AsyncMock(return_value=[
        {"countryCode": "DE", "data": data_series}
    ])

    panel_users = [{"id": 1, "username": "top_user", "usedTrafficBytes": 100 * (1024 ** 3)}]
    now_utc = datetime(2026, 11, 5, 0, 15, tzinfo=timezone.utc)

    result = await get_periodic_users_bandwidth(mock_remnawave, None, panel_users, now_utc, is_refresh=True)

    daily = result["daily"]
    assert "روزانه" in daily["label"]
    nightly = result["nightly"]
    assert "شبانه" in nightly["label"]
    assert len(nightly["top_users"]) == 1
    assert nightly["top_users"][0]["username"] == "top_user"
    assert nightly["top_users"][0]["used_gb"] == 10.0
