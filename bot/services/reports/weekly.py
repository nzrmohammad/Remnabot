"""User weekly reports generation and delivery."""
import logging
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError

from bot.common import SEPARATOR
from bot.db.models import ReportSettings, User
from bot.locales.texts import t
from bot.services.formatting import (
    _human_bytes_plain,
    country_flag,
    format_date,
    format_datetime,
    human_bytes,
    ltr_frag,
)
from bot.services.remnawave import RemnawaveClient
from bot.services.reports.common import (
    _weekday_name,
    is_periodic_account_relevant,
    make_node_flag_map,
)

logger = logging.getLogger(__name__)


def _week_total(series: list[dict]) -> int:
    return sum(int(r.get("total") or 0) for r in series)


async def _weekly_text_for_user(
    user: User,
    remnawave: RemnawaveClient,
    now: datetime,
    accounts: list[dict] | None = None,
) -> str | None:
    if accounts is None:
        accounts = await remnawave.get_users_by_telegram_id(user.telegram_id)
    if not accounts:
        return None
    lang = user.language or "fa"

    week_start = now - timedelta(days=6)
    prev_start, prev_end = now - timedelta(days=13), now - timedelta(days=7)

    # Gather series across all accounts to build node flag map and stats
    account_data: list[tuple[dict, list[dict], list[dict]]] = []
    all_nodes: list[dict] = []
    for account in accounts:
        account_id = account.get("id")
        if account_id is None:
            continue
        series = (
            await remnawave.get_user_bandwidth_stats(
                int(account_id), week_start.strftime("%Y-%m-%d"), now.strftime("%Y-%m-%d")
            )
            or []
        )
        prev_series = (
            await remnawave.get_user_bandwidth_stats(
                int(account_id), prev_start.strftime("%Y-%m-%d"), prev_end.strftime("%Y-%m-%d")
            )
            or []
        )
        account_data.append((account, series, prev_series))
        all_nodes.extend(series)

    if not account_data:
        return None

    flag_map = make_node_flag_map(all_nodes)
    multi_account = len(account_data) > 1

    blocks = []
    grand_week_total = 0
    grand_prev_total = 0
    all_day_totals: dict[str, int] = {}
    all_node_totals: dict[str, int] = {}

    for account, series, prev_series in account_data:
        u_name = escape(str(account.get("username") or "—"))
        acc_prev_total = _week_total(prev_series)
        grand_prev_total += acc_prev_total

        day_totals: dict[str, int] = {}
        day_rows: dict[str, list[tuple[str, int]]] = {}
        node_totals: dict[str, int] = {}

        for row in series:
            name = row.get("name") or row.get("nodeName") or "—"
            lbl = flag_map.get(name) or country_flag(row.get("countryCode"))
            node_totals[lbl] = node_totals.get(lbl, 0) + int(row.get("total") or 0)
            all_node_totals[lbl] = all_node_totals.get(lbl, 0) + int(row.get("total") or 0)
            data = row.get("data") or []
            last_7 = data[-7:] if len(data) >= 7 else ([0] * (7 - len(data)) + data)
            for offset in range(7):
                day = (week_start + timedelta(days=offset)).strftime("%Y-%m-%d")
                value = int(last_7[offset] or 0)
                if value <= 0:
                    continue
                day_totals[day] = day_totals.get(day, 0) + value
                all_day_totals[day] = all_day_totals.get(day, 0) + value
                day_rows.setdefault(day, []).append((lbl, value))

        acc_week_total = sum(day_totals.values())
        if not is_periodic_account_relevant(account, week_start, acc_week_total):
            continue
        grand_week_total += acc_week_total

        acc_lines = []
        if multi_account:
            acc_lines.append(f"{t(lang, 'stats_account')} : <code>{u_name}</code>")

        if acc_week_total <= 0:
            acc_lines.append("")
            acc_lines.append(t(lang, "weekly_zero_usage"))
        else:
            for offset in range(6, -1, -1):
                day_dt = week_start + timedelta(days=offset)
                day = day_dt.strftime("%Y-%m-%d")
                total = day_totals.get(day, 0)
                d_name = _weekday_name(day_dt, lang)
                date_str = format_date(day_dt, lang)
                acc_lines.append("")
                acc_lines.append(t(lang, "weekly_day", day=d_name, date=date_str))
                rows = sorted(day_rows.get(day, []), key=lambda x: x[1], reverse=True)
                parts = [ltr_frag(f"{lbl} {_human_bytes_plain(val)}") for lbl, val in rows if val > 0]
                total_frag = ltr_frag(_human_bytes_plain(total))
                if parts:
                    acc_lines.append(f"\u200e{total_frag} : {' • '.join(parts)}")
                else:
                    acc_lines.append(f"\u200e{total_frag}")

            acc_lines.append("")
            acc_lines.append(t(lang, "weekly_total", total=human_bytes(acc_week_total)))
        blocks.append("\n".join(acc_lines))

    if not blocks:
        return None

    lines = [
        f"{t(lang, 'weekly_title')} - {format_datetime(now, lang)}",
        SEPARATOR,
    ]

    lines.append(f"\n{SEPARATOR}\n".join(blocks))

    if multi_account:
        lines.append("")
        lines.append(SEPARATOR)
        lines.append(
            t(
                lang,
                "weekly_multi_total",
                count=len(account_data),
                total=human_bytes(grand_week_total),
            )
        )

    lines.append(SEPARATOR)

    # personalized summary
    name = escape(
        str(account_data[0][0].get("username") or user.username or "")
    ) or "👤"
    lines.append(t(lang, "weekly_hi", name=name))
    if grand_week_total <= 0:
        summary = [t(lang, "weekly_sum_zero")]
    else:
        summary = [t(lang, "weekly_sum_total", total=human_bytes(grand_week_total))]

    if grand_prev_total > 0 and grand_week_total > 0:
        change = (grand_week_total - grand_prev_total) / grand_prev_total * 100
        if change >= 5:
            summary.append(t(lang, "weekly_sum_more", percent=f"{change:.0f}"))
        elif change <= -5:
            summary.append(t(lang, "weekly_sum_less", percent=f"{abs(change):.0f}"))
        else:
            summary.append(t(lang, "weekly_sum_same"))

    if all_day_totals and all_node_totals:
        busiest_day = max(all_day_totals, key=all_day_totals.get)
        busiest_dt = datetime.strptime(busiest_day, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        top_label = max(all_node_totals, key=all_node_totals.get)
        summary.append(
            t(
                lang, "weekly_sum_top",
                day=_weekday_name(busiest_dt, lang),
                flag=top_label,
            )
        )

    lines.append(" ".join(summary))
    return "\n".join(lines)


async def _send_weekly_for_user(
    bot: Bot,
    user: User,
    remnawave: RemnawaveClient,
    now: datetime,
    prefs: ReportSettings | None = None,
    accounts: list[dict] | None = None,
) -> None:
    text = await _weekly_text_for_user(user, remnawave, now, accounts=accounts)
    if not text:
        return

    from bot.services.menu import (
        build_tma_open_markup,
        is_clean_scope_enabled,
        is_silent_alert_user,
    )
    from bot.services.reports.common import clean_prior_user_report, save_user_report_msg_id

    lang = user.language or "fa"
    clean_on = bool(prefs) and is_clean_scope_enabled(prefs, "reports")
    cache = getattr(bot, "cache", None)
    cache_key = f"clean:report:weekly:{user.telegram_id}"
    target_msg_id = getattr(prefs, "last_weekly_message_id", None)
    if clean_on:
        await clean_prior_user_report(
            bot,
            user.telegram_id,
            target_msg_id,
            lang=lang,
            cache=cache,
            cache_key=cache_key,
        )

    tma_kb = build_tma_open_markup(lang, path="/app?tab=reports")
    send_kwargs: dict = {}
    if tma_kb is not None:
        send_kwargs["reply_markup"] = tma_kb
    if await is_silent_alert_user(cache, bot, user.telegram_id):
        send_kwargs["disable_notification"] = True
    try:
        sent_msg = await bot.send_message(
            user.telegram_id,
            text,
            **send_kwargs,
        )
        if clean_on and sent_msg:
            await save_user_report_msg_id(
                prefs,
                "last_weekly_message_id",
                sent_msg,
                cache=cache,
                cache_key=cache_key,
            )
    except TelegramAPIError as exc:
        logger.warning("weekly report not delivered to %s: %s", user.telegram_id, exc)
