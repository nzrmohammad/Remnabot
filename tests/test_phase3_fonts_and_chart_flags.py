"""Phase 3 regression tests: Dastkhat WOFF2 font switcher & report bar chart country flags."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import jdatetime
import pytest

from bot.db.models import HourlyTrafficSnapshot
from bot.db.repositories.traffic_snapshot_repo import TrafficSnapshotRepository
from bot.services.backup_export import _DECLARATIVE_EXPORT_SPECS
from bot.services.traffic_monitor import (
    _LAST_COUNTRY_TRAFFIC,
    record_hourly_traffic_snapshot_once,
)
from bot.web.user_subscription_detail import calc_bandwidth_stats, calc_usage_curves


def test_dastkhat_font_asset_css_and_switcher_ui() -> None:
    woff2_path = Path("bot/web/static/fonts/dastkhat-variable.woff2")
    assert woff2_path.is_file() and woff2_path.stat().st_size > 100_000
    assert woff2_path.read_bytes()[:4] == b"wOF2"

    tokens_css = Path("bot/web/static/css/tokens.css").read_text(encoding="utf-8")
    base_css = Path("bot/web/static/css/base.css").read_text(encoding="utf-8")
    comp_css = Path("bot/web/static/css/components.css").read_text(encoding="utf-8")
    bootstrap_js = Path("bot/web/static/js/bootstrap.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    i18n_js = Path("bot/web/static/js/i18n.js").read_text(encoding="utf-8")

    assert "--app-font-family: 'Dastkhat';" in tokens_css
    assert "font-family: 'Dastkhat';" in base_css
    assert "dastkhat-variable.woff2" in base_css
    assert "html.font-dastkhat" in base_css
    assert "font-family: var(--font-sans);" in comp_css
    assert "remna_user_font" in bootstrap_js and "font-dastkhat" in bootstrap_js

    tab_profile_html = Path("bot/web/templates/partials/app/tab_profile.html").read_text(encoding="utf-8")
    for btn_id in ("fontVazirBtn", "fontDastkhatBtn", "chartFlagModeFlagsBtn", "chartFlagModeSimpleBtn"):
        assert f'id="{btn_id}"' in tab_profile_html

    for key in (
        "font_setting_t", "font_setting_d", "font_vazir_btn", "font_dastkhat_btn",
        "chart_flags_t", "chart_flags_d", "chart_flags_simple_btn", "chart_flags_on_btn",
    ):
        assert f"{key}:" in i18n_js

    assert "window.setUserFont = function(" in app_js
    assert "window.setUserChartFlagMode = function(" in app_js
    assert "_syncUserAppearanceControls()" in app_js


@pytest.mark.anyio
async def test_traffic_snapshot_captures_dominant_country_and_backup_spec(session_factory) -> None:
    _LAST_COUNTRY_TRAFFIC.clear()
    mock_rm = AsyncMock()
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    mock_rm.get_all_panel_users.return_value = [{"id": 1, "usedTrafficBytes": 10 * (1024**3)}]
    mock_rm.get_nodes.return_value = [
        {"countryCode": "DE", "trafficUsedBytes": 6 * (1024**3), "isDisabled": False},
        {"countryCode": "NL", "trafficUsedBytes": 4 * (1024**3), "isDisabled": False},
    ]

    await record_hourly_traffic_snapshot_once(session_factory, mock_rm, now_utc=t0)

    # Second hour: NL gains 8 GB while DE gains 1 GB -> NL must win hourly delta
    mock_rm.get_all_panel_users.return_value = [{"id": 1, "usedTrafficBytes": 19 * (1024**3)}]
    mock_rm.get_nodes.return_value = [
        {"countryCode": "DE", "trafficUsedBytes": 7 * (1024**3), "isDisabled": False},
        {"countryCode": "NL", "trafficUsedBytes": 12 * (1024**3), "isDisabled": False},
    ]
    await record_hourly_traffic_snapshot_once(session_factory, mock_rm, now_utc=t0 + timedelta(hours=1))

    async with session_factory() as session:
        rows = await TrafficSnapshotRepository(session).get_last_hours(48, now=t0 + timedelta(hours=2))
        assert [r.top_country_code for r in rows] == ["DE", "NL"]

    ts_spec = next(spec for spec in _DECLARATIVE_EXPORT_SPECS if spec[0] == "traffic_snapshots")
    assert any(
        col == "top_country_code" or (isinstance(col, tuple) and col[0] == "top_country_code")
        for col in ts_spec[2]
    )


@pytest.mark.anyio
async def test_calc_usage_curves_and_bandwidth_stats_expose_bar_countries(session_factory) -> None:
    from bot.web.admin_overview_charts import _calc_hourly_distribution

    tz_name = "UTC"
    now_dt = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)
    snaps = [
        SimpleNamespace(
            timestamp=datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc),
            delta_bytes=2 * (1024**3),
            top_country_code="DE",
        ),
        SimpleNamespace(
            timestamp=datetime(2026, 12, 1, 14, 0, tzinfo=timezone.utc),
            delta_bytes=5 * (1024**3),
            top_country_code="NL",
        ),
        SimpleNamespace(
            timestamp=datetime(2026, 11, 30, 16, 0, tzinfo=timezone.utc),
            delta_bytes=3 * (1024**3),
            top_country_code="FI",
        ),
    ]
    curves = calc_usage_curves(
        primary={},
        devices=[],
        traffic={},
        used_bytes=10 * (1024**3),
        today_used_gb=7.0,
        week_used_gb=12.0,
        panel_user_id=1,
        source_breakdown=[{"country_code": "TR", "total_bytes": 1000}],
        snapshots_24h=snaps,
        now_dt=now_dt,
        tz_name=tz_name,
        yesterday_used_gb=3.0,
    )

    # Hourly bars expose dominant server of total traffic per hour when consistent with user breakdown
    h_today = curves["hourly_usage"]
    assert h_today["countries"][5] == "DE"  # 10-12 slot
    assert h_today["countries"][7] == "NL"  # 14-16 slot
    assert h_today["countries"][0] is None  # 0-byte bar has no flag
    assert h_today["hourly_countries_24"][10] == "DE"
    assert h_today["hourly_countries_24"][14] == "NL"
    assert curves["yesterday_hourly_usage"]["countries"][8] == "FI"  # 16-18 UTC slot

    # Admin hourly bar distribution carries cluster-wide dominant countries per clock hour
    async with session_factory() as session:
        repo = TrafficSnapshotRepository(session)
        for s in snaps:
            await repo.record_snapshot(
                timestamp=s.timestamp,
                total_bytes=s.delta_bytes,
                delta_bytes=s.delta_bytes,
                top_country_code=s.top_country_code,
            )
        await session.commit()
        admin_hourly = await _calc_hourly_distribution(session, now_dt)
    assert any(c in ("DE", "NL") for c in admin_hourly["today_countries"] if c)
    assert "FI" in admin_hourly["yesterday_countries"]

    # Weekly & monthly per-day / per-week dominant countries from Remnawave node series
    mock_rm = AsyncMock()
    mock_rm.get_user_bandwidth_stats.return_value = [
        {
            "name": "Germany-1",
            "countryCode": "DE",
            "total": 500_000_000,
            "data": [0, 0, 0, 0, 100_000_000, 400_000_000, 50_000_000],
        },
        {
            "name": "Netherlands-1",
            "countryCode": "NL",
            "total": 900_000_000,
            "data": [0, 0, 0, 0, 50_000_000, 50_000_000, 600_000_000],
        },
    ]
    bw = await calc_bandwidth_stats(mock_rm, {}, 1, now_dt, tz_name)
    assert bw["week_day_countries"][4] == "DE"
    assert bw["week_day_countries"][5] == "DE"
    assert bw["week_day_countries"][6] == "NL"
    assert bw["week_day_countries"][0] is None

    cur_w_idx = min(3, (jdatetime.datetime.fromgregorian(datetime=now_dt).day - 1) // 7)
    assert bw["month_weeks_countries"][cur_w_idx] in ("DE", "NL")
    assert hasattr(HourlyTrafficSnapshot, "top_country_code")


def test_charts_js_bar_flag_plugin_and_callers() -> None:
    charts_js = Path("bot/web/static/js/charts.js").read_text(encoding="utf-8")
    app_js = Path("bot/web/static/js/app.js").read_text(encoding="utf-8")
    reports_hub = Path("bot/web/static/js/reports_hub.js").read_text(encoding="utf-8")

    assert "const _barCountryFlagsPlugin = {" in charts_js
    assert "async function renderBarChart(containerId, totals, labels, isMonthly = false, countries = null)" in charts_js
    assert "/static/img/flags/${code}.svg" in charts_js
    assert "isChartBarFlagsEnabled" in charts_js
    assert "_chartFontFamily()" in charts_js

    assert "currentSub.hourly_usage?.countries || null" in app_js
    assert "currentSub.week_day_countries || null" in app_js
    assert "mData.month_weeks_countries || sub.month_weeks_countries || null" in reports_hub
    assert "renderBarChart('repPeakHoursBarCanvas', barData, barLabels, false, barCountries)" in reports_hub
