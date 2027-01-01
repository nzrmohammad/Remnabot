"""Crypto price notification scheduler and admin topic broadcaster."""
import asyncio
import json
import logging
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from aiogram import Bot

from bot.common import admin_thread_kwargs
from bot.config import get_settings
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.services.app_settings import get_store_settings
from bot.services.crypto.crypto_fetcher import fetch_all_exchange_prices
from bot.services.crypto.crypto_rates import (
    format_full_crypto_market_alert,
)

logger = logging.getLogger(__name__)

# Daily scheduled hours (Asia/Tehran) — 4 times per day: 10:00, 14:00, 18:00, 22:00
RATE_CHECK_HOURS = (10, 14, 18, 22)


def _seconds_until_next_target(
    target_hours: tuple[int, ...] = RATE_CHECK_HOURS,
    tz_name: str = "Asia/Tehran",
) -> tuple[float, int]:
    """Calculate seconds until the next target hour in Tehran timezone."""
    now = datetime.now(ZoneInfo(tz_name))
    candidates = []
    for h in sorted(target_hours):
        dt = now.replace(hour=h, minute=0, second=0, microsecond=0)
        if dt > now:
            candidates.append((dt, h))

    if candidates:
        target_dt, target_h = candidates[0]
    else:
        tomorrow = now + timedelta(days=1)
        target_h = sorted(target_hours)[0]
        target_dt = tomorrow.replace(hour=target_h, minute=0, second=0, microsecond=0)

    wait = (target_dt - now).total_seconds()
    return max(1.0, wait), target_h


async def _delete_stored_topic_msgs(bot: Bot, app_repo: AppSettingRepository, key: str, default_chat_id: int | str) -> None:
    """Delete previously tracked topic alerts (supports legacy [mid] and [cid, mid] / dict records)."""
    prev_raw = await app_repo.get(key)
    if not prev_raw:
        return
    try:
        items = json.loads(prev_raw)
    except Exception as parse_err:
        logger.debug("Invalid stored message list for %s: %s", key, parse_err)
        return
    if not isinstance(items, list):
        return
    for entry in items:
        if isinstance(entry, dict):
            cid, mid = entry.get("chat_id") or default_chat_id, entry.get("message_id")
        elif isinstance(entry, (list, tuple)) and len(entry) == 2:
            cid, mid = entry[0], entry[1]
        else:
            cid, mid = default_chat_id, entry
        if not cid or not mid:
            continue
        try:
            await bot.delete_message(chat_id=cid, message_id=mid)
        except Exception as del_err:
            logger.debug("Could not delete prior topic message %s/%s: %s", key, mid, del_err)


async def send_rate_notification(bot: Bot, session_factory, hour_str: str = "") -> bool:
    """Fetch market prices, delete previous rate message, and send comprehensive rate alert to crypto topic."""
    settings = get_settings()
    async with session_factory() as session:
        store = await get_store_settings(session)
        market_data = await fetch_all_exchange_prices(usdt_rate=store.usdt_rate_toman)
        best_ton, _ = market_data.get("best_ton", (None, ""))
        if best_ton is None and not market_data.get("usdt"):
            logger.warning("Could not fetch TON or USDT price from any exchange for scheduled alert")
            return False

        topic_id = (
            store.topic_crypto
            or settings.ADMIN_TOPIC_CRYPTO
            or store.topic_alerts
            or settings.ADMIN_TOPIC_ALERTS
            or store.topic_topups
            or settings.ADMIN_TOPIC_TOPUPS
        )
        thread_kwargs = admin_thread_kwargs(topic_id=topic_id)

        app_repo = AppSettingRepository(session)

        # 1. Delete previous price alert message(s) when auto_clean_reports is enabled
        if getattr(store, "auto_clean_reports", True) and settings.ADMIN_CHAT_ID:
            await _delete_stored_topic_msgs(bot, app_repo, "last_admin_crypto_rate_msg_ids", settings.ADMIN_CHAT_ID)

        # 2. Format comprehensive rate alert covering TON, USDT, Stars, and EUR
        alert_text, alert_kb = format_full_crypto_market_alert(
            market_data=market_data,
            store=store,
            hour_str=hour_str,
        )

        delivered = False
        if settings.ADMIN_CHAT_ID:
            try:
                sent_msg = await bot.send_message(
                    settings.ADMIN_CHAT_ID,
                    alert_text,
                    reply_markup=alert_kb,
                    **thread_kwargs,
                )
                delivered = True
                if sent_msg and getattr(sent_msg, "message_id", None):
                    await app_repo.set(
                        "last_admin_crypto_rate_msg_ids",
                        json.dumps([{"chat_id": settings.ADMIN_CHAT_ID, "message_id": sent_msg.message_id}]),
                    )
                    await session.commit()
            except Exception as exc:
                logger.warning(
                    "Failed to send crypto rate alert to admin chat %s (topic %s, refusing General fallback): %s",
                    settings.ADMIN_CHAT_ID,
                    topic_id,
                    exc,
                )

        return delivered


_AUTO_RATE_KEY_MAP: tuple[tuple[str, str, str], ...] = (
    ("best_ton", "ton_rate_toman", "TON"),
    ("best_usdt", "usdt_rate_toman", "USDT"),
    ("best_eur", "eur_rate_toman", "EUR"),
    ("best_trx", "trx_rate_toman", "TRX"),
    ("best_pol", "pol_rate_toman", "POL"),
    ("best_bnb", "bnb_rate_toman", "BNB"),
    ("best_doge", "doge_rate_toman", "DOGE"),
    ("best_sol", "sol_rate_toman", "SOL"),
    ("best_xrp", "xrp_rate_toman", "XRP"),
    ("best_xlm", "xlm_rate_toman", "XLM"),
)


async def sync_crypto_rates_with_guard(
    bot: Bot | None,
    session_factory,
    market_data: dict | None = None,
) -> dict[str, list[str]]:
    """Optionally sync stored Toman exchange rates from market feed with anti-spike protection."""
    updated: list[str] = []
    blocked: list[str] = []
    settings = get_settings()

    async with session_factory() as session:
        store = await get_store_settings(session)
        if not getattr(store, "crypto_auto_rate_sync_enabled", False):
            return {"updated": updated, "blocked": blocked}

        data = market_data or await fetch_all_exchange_prices(usdt_rate=store.usdt_rate_toman)
        max_delta_pct = max(3, min(50, int(getattr(store, "crypto_auto_rate_max_delta_pct", 15) or 15)))
        app_repo = AppSettingRepository(session)

        for market_key, setting_key, label in _AUTO_RATE_KEY_MAP:
            best_pair = data.get(market_key) or (None, "")
            raw_price = best_pair[0] if isinstance(best_pair, (list, tuple)) and best_pair else None
            if not raw_price or float(raw_price) <= 0:
                continue
            new_price = int(round(float(raw_price)))
            old_price = int(getattr(store, setting_key, 0) or 0)
            if old_price > 0:
                delta_pct = abs(new_price - old_price) / old_price * 100.0
                if delta_pct > max_delta_pct:
                    blocked.append(f"{label}: {old_price:,} -> {new_price:,} ({delta_pct:.1f}%)")
                    continue
            if new_price != old_price:
                await app_repo.set(setting_key, str(new_price))
                updated.append(f"{label}: {old_price:,} -> {new_price:,}")

        if updated:
            await session.commit()
            cache = getattr(bot, "cache", None) if bot else None
            if cache and hasattr(cache, "delete"):
                try:
                    await cache.delete("store_settings")
                    await cache.delete("tma:admin:overview")
                    await cache.delete("tma:user")
                except Exception:
                    pass

        admin_chat_id = getattr(settings, "ADMIN_CHAT_ID", None)
        if blocked and bot and admin_chat_id:
            app_repo = AppSettingRepository(session)
            if getattr(store, "auto_clean_reports", True):
                await _delete_stored_topic_msgs(bot, app_repo, "last_admin_crypto_antispike_msg_ids", admin_chat_id)
            topic_id = (
                store.topic_crypto
                or getattr(settings, "ADMIN_TOPIC_CRYPTO", None)
                or store.topic_alerts
                or getattr(settings, "ADMIN_TOPIC_ALERTS", None)
            )
            thread_kwargs = admin_thread_kwargs(topic_id=topic_id)
            try:
                spike_msg = await bot.send_message(
                    admin_chat_id,
                    "🛡️ <b>محافظ ضدجهش نرخ ارز (Anti-Spike Guard)</b>\n\n"
                    f"تغییر نرخ‌های زیر بیش از سقف مجاز (<b>{max_delta_pct}%</b>) بود و اعمال نشدند:\n• "
                    + "\n• ".join(blocked),
                    **thread_kwargs,
                )
                if spike_msg and getattr(spike_msg, "message_id", None):
                    await app_repo.set(
                        "last_admin_crypto_antispike_msg_ids",
                        json.dumps([{"chat_id": admin_chat_id, "message_id": spike_msg.message_id}]),
                    )
                    await session.commit()
            except Exception as exc:
                logger.debug("Failed sending anti-spike alert: %s", exc)

    return {"updated": updated, "blocked": blocked}


async def nobitex_rate_loop(bot: Bot, session_factory) -> None:
    """Runs 4 times a day for admin rate alerts and periodically syncs rates when enabled."""
    settings = get_settings()
    tz_name = settings.TIMEZONE or "Asia/Tehran"
    logger.info("Starting Nobitex rate scheduler (target hours: %s %s)", RATE_CHECK_HOURS, tz_name)

    await asyncio.sleep(20)
    sync_interval_secs = 1800.0

    while True:
        wait_seconds, next_hour = _seconds_until_next_target(RATE_CHECK_HOURS, tz_name)
        logger.info(
            "Next Nobitex rate alert scheduled in %.0f s (at %02d:00 %s)",
            wait_seconds, next_hour, tz_name,
        )
        remaining = wait_seconds
        while remaining > 0:
            step = min(remaining, sync_interval_secs)
            await asyncio.sleep(step)
            remaining -= step
            if remaining > 5:
                try:
                    await sync_crypto_rates_with_guard(bot, session_factory)
                except Exception as sync_exc:
                    logger.debug("Periodic auto-rate sync skipped/failed: %s", sync_exc)

        hour_str = f"{next_hour:02d}:00"
        try:
            async with session_factory() as session:
                store = await get_store_settings(session)
                market_data = None
                if getattr(store, "crypto_auto_rate_sync_enabled", False):
                    market_data = await fetch_all_exchange_prices(usdt_rate=store.usdt_rate_toman)
                    await sync_crypto_rates_with_guard(bot, session_factory, market_data=market_data)
                if store.crypto_enabled or store.ton_wallet_address or store.ton_rate_toman > 0:
                    await send_rate_notification(bot, session_factory, hour_str)
        except Exception as exc:
            logger.error("Error in Nobitex rate scheduled task: %s", exc)

        await asyncio.sleep(120)
