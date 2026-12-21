"""Lucky Wheel Service: Core business logic, anti-cheat, streaks and prize allocation.

Single Source of Truth (SSOT) shared by both Telegram Mini App and Telegram Bot.
"""
from __future__ import annotations

import logging
import random
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import User
from bot.db.repositories.coupon_repo import CouponRepository
from bot.db.repositories.report_repo import ReportRepository
from bot.services.app_settings import get_store_settings
from bot.services.formatting import ltr_frag

logger = logging.getLogger(__name__)

# Configured prizes
WHEEL_PRIZES_FA = [
    {"id": "1gb", "name": f"{ltr_frag('1 GB')} ترافیک هدیه", "icon": "🎁", "type": "traffic", "value": 1},
    {"id": "blank_1", "name": "پوچ (شانس بعدی فردا)", "icon": "❌", "type": "blank", "value": 0},
    {"id": "discount10", "name": f"{ltr_frag('10%')} کد تخفیف ویژه", "icon": "🎟", "type": "coupon", "code": "OFF10"},
    {"id": "500mb", "name": f"{ltr_frag('500 MB')} ترافیک هدیه", "icon": "⚡️", "type": "traffic", "value": 0.5},
    {"id": "2gb", "name": f"{ltr_frag('2 GB')} ترافیک هدیه (سوپر شانس)", "icon": "👑", "type": "traffic", "value": 2},
    {"id": "again", "name": "دوباره (شانس مجدد!)", "icon": "🔄", "type": "again", "value": 0},
]

WHEEL_PRIZES_EN = [
    {"id": "1gb", "name": "1 GB Bonus Traffic", "icon": "🎁", "type": "traffic", "value": 1},
    {"id": "blank_1", "name": "Empty Slot (Try Tomorrow)", "icon": "❌", "type": "blank", "value": 0},
    {"id": "discount10", "name": "10% Special Discount Code", "icon": "🎟", "type": "coupon", "code": "OFF10"},
    {"id": "500mb", "name": "500 MB Bonus Traffic", "icon": "⚡️", "type": "traffic", "value": 0.5},
    {"id": "2gb", "name": "2 GB Bonus Traffic (Super Luck)", "icon": "👑", "type": "traffic", "value": 2},
    {"id": "again", "name": "Spin Again (Free Retry!)", "icon": "🔄", "type": "again", "value": 0},
]

WHEEL_PRIZES = WHEEL_PRIZES_FA


def get_localized_prizes(lang: str = "fa") -> list[dict[str, Any]]:
    is_en = str(lang or "").strip().lower().split("-")[0].split("_")[0] == "en"
    return [dict(item) for item in (WHEEL_PRIZES_EN if is_en else WHEEL_PRIZES_FA)]


async def invalidate_user_wheel_caches(cache: Any, telegram_id: int) -> None:
    if not cache or not hasattr(cache, "delete"):
        return
    for k in (
        f"tma:user:{telegram_id}:dashboard",
        f"tma:user:{telegram_id}:dashboard:default",
        f"tma:user:{telegram_id}:profile",
        f"tma:user:{telegram_id}:topup_info",
    ):
        await cache.delete(k)


async def get_wheel_status(
    session: AsyncSession,
    cache: Any,
    telegram_id: int,
    tz_name: str = "Asia/Tehran",
) -> dict[str, Any]:
    """Retrieve user's current lucky wheel status, streak, tickets and cooldown."""
    wheel_ts_key = f"tma:user:{telegram_id}:wheel_last_spin"
    now_ts = time.time()
    now_utc = datetime.now(timezone.utc)

    is_cooldown = False
    rem_secs = 0

    if cache and hasattr(cache, "get"):
        last_spin = await cache.get(wheel_ts_key)
        if last_spin is not None:
            try:
                elapsed = now_ts - float(last_spin)
                if elapsed < 86400:
                    is_cooldown = True
                    rem_secs = max(1, int(86400 - elapsed))
            except (ValueError, TypeError):
                pass

    user_res = await session.execute(
        select(User).where(User.telegram_id == telegram_id)
    )
    db_user = user_res.scalar_one_or_none()

    if not is_cooldown and db_user and db_user.wheel_last_spin_at:
        db_last_spin_utc = db_user.wheel_last_spin_at
        if db_last_spin_utc.tzinfo is None:
            db_last_spin_utc = db_last_spin_utc.replace(tzinfo=timezone.utc)
        elapsed_db = (now_utc - db_last_spin_utc).total_seconds()
        if elapsed_db < 86400:
            is_cooldown = True
            rem_secs = max(1, int(86400 - elapsed_db))

    has_free_retry = False
    if cache and hasattr(cache, "get"):
        has_free_retry = bool(await cache.get(f"wheel:has_free_retry:{telegram_id}"))
    if has_free_retry:
        is_cooldown = False
        rem_secs = 0

    streak = int(getattr(db_user, "wheel_streak", 0) or 0) if db_user else 0
    spin_tickets = int(getattr(db_user, "spin_tickets", 0) or 0) if db_user else 0

    won_traffic = 0.0
    user_coupons: list[dict] = []
    if cache and hasattr(cache, "get"):
        try:
            won_traffic = float(await cache.get(f"wheel:total_won_traffic:{telegram_id}") or 0.0)
            user_coupons = (await cache.get(f"wheel:user_coupons:{telegram_id}")) or []
        except Exception as exc:
            logger.debug("Wheel cache read failed for user %s: %s", telegram_id, exc)

    # Fallback to DB for bound wheel coupons when cache/Redis is empty or restarted
    if not user_coupons and session is not None:
        try:
            from bot.db.models import Coupon

            c_rows = await session.execute(
                select(Coupon)
                .where(
                    Coupon.bound_telegram_id == telegram_id,
                    Coupon.is_active.is_(True),
                    Coupon.code.like("WHEEL%"),
                    (Coupon.max_uses.is_(None) | (Coupon.used_count < Coupon.max_uses)),
                    (Coupon.expires_at.is_(None) | (Coupon.expires_at > now_utc)),
                )
                .order_by(Coupon.id.desc())
                .limit(10)
            )
            db_coupons = c_rows.scalars().all()
            if db_coupons:
                user_coupons = [
                    {
                        "code": c.code,
                        "discount_percent": int(c.discount_percent or 0),
                        "expires_at": c.expires_at.isoformat() if c.expires_at else None,
                    }
                    for c in db_coupons
                ]
                if cache and hasattr(cache, "set"):
                    await cache.set(
                        f"wheel:user_coupons:{telegram_id}",
                        user_coupons,
                        ttl_seconds=86400 * 8,
                    )
        except Exception as exc:
            logger.debug("Wheel coupon cache backfill failed for user %s: %s", telegram_id, exc)

    return {
        "can_spin": not is_cooldown or spin_tickets > 0,
        "is_cooldown": is_cooldown,
        "remaining_seconds": rem_secs,
        "hours_left": rem_secs // 3600,
        "mins_left": (rem_secs % 3600) // 60,
        "streak": max(1, streak) if streak > 0 else 0,
        "spin_tickets": spin_tickets,
        "total_won_traffic": won_traffic,
        "user_coupons": user_coupons,
    }


async def execute_lucky_wheel_spin(
    session: AsyncSession,
    remnawave: Any,
    cache: Any,
    bot: Any,
    telegram_id: int,
    use_ticket: bool = False,
    tz_name: str = "Asia/Tehran",
    lang: str = "fa",
) -> dict[str, Any]:
    """Atomically execute lucky wheel spin, calculate anti-cheat prize, and apply rewards."""
    is_en = str(lang or "").strip().lower().split("-")[0].split("_")[0] == "en"
    # 1. Require active panel subscription
    panel_users = await remnawave.get_users_by_telegram_id(telegram_id) or []
    has_active_sub = any(
        (u.get("status") or "").upper() == "ACTIVE" for u in panel_users
    )

    if not has_active_sub:
        return {
            "ok": False,
            "error": (
                "An active subscription is required to spin the Lucky Wheel."
                if is_en
                else "برای استفاده از گردونه شانس، داشتن یک اشتراک فعال در پنل الزامی است."
            ),
            "code": "sub_required",
        }

    # 2. Channel Join Gate check
    if session is not None:
        store = await get_store_settings(session)
        if getattr(store, "join_gate_enabled", False) and getattr(store, "join_gate_channel", ""):
            from bot.common.helpers import check_channel_membership, format_channel_link
            is_member = await check_channel_membership(bot, store.join_gate_channel, telegram_id)
            if not is_member:
                return {
                    "ok": False,
                    "error": (
                        "Please join our Telegram channel first to spin the Lucky Wheel."
                        if is_en
                        else "برای چرخاندن گردونه شانس، ابتدا باید در کانال ما عضو شوید."
                    ),
                    "code": "channel_required",
                    "channel_url": format_channel_link(store.join_gate_channel),
                }

    wheel_ts_key = f"tma:user:{telegram_id}:wheel_last_spin"
    now_ts = time.time()
    now_utc = datetime.now(timezone.utc)

    # 3. Lock user row
    db_user = None
    if session is not None:
        user_res = await session.execute(
            select(User).where(User.telegram_id == telegram_id).with_for_update()
        )
        db_user = user_res.scalar_one_or_none()

    # 4. Check cooldown & ticket
    last_spin = await cache.get(wheel_ts_key) if cache and hasattr(cache, "get") else None
    is_cooldown = False
    rem_secs = 0
    if last_spin is not None:
        try:
            elapsed = now_ts - float(last_spin)
            if elapsed < 86400:
                is_cooldown = True
                rem_secs = max(1, int(86400 - elapsed))
        except (ValueError, TypeError):
            pass

    if not is_cooldown and db_user and db_user.wheel_last_spin_at:
        db_last_spin_utc = db_user.wheel_last_spin_at
        if db_last_spin_utc.tzinfo is None:
            db_last_spin_utc = db_last_spin_utc.replace(tzinfo=timezone.utc)
        elapsed_db = (now_utc - db_last_spin_utc).total_seconds()
        if elapsed_db < 86400:
            is_cooldown = True
            rem_secs = max(1, int(86400 - elapsed_db))

    has_free_retry = False
    if cache and hasattr(cache, "get"):
        has_free_retry = bool(await cache.get(f"wheel:has_free_retry:{telegram_id}"))
    if has_free_retry:
        is_cooldown = False
        rem_secs = 0

    using_ticket = False
    cur_tickets = int(getattr(db_user, "spin_tickets", 0) or 0) if db_user else 0
    if use_ticket:
        if cur_tickets > 0:
            using_ticket = True
            if db_user:
                db_user.spin_tickets = cur_tickets - 1
        else:
            return {
                "ok": False,
                "error": "Insufficient spin tickets." if is_en else "شما تیکت شانس کافی ندارید.",
                "code": "no_tickets",
            }
    else:
        if is_cooldown:
            hours = rem_secs // 3600
            mins = (rem_secs % 3600) // 60
            return {
                "ok": False,
                "error": (
                    f"Lucky Wheel is available once every 24h. Time left: {hours}h {mins}m."
                    if is_en
                    else f"گردونه شانس هر 24 ساعت یک‌بار قابل استفاده است. زمان باقیمانده: {hours} ساعت و {mins} دقیقه."
                ),
                "next_spin_seconds": rem_secs,
                "code": "cooldown",
            }

    was_using_ticket = using_ticket

    # 5. Calculate streak
    now_local = now_utc.astimezone(ZoneInfo(tz_name))
    today_date = now_local.date()

    last_spin_at = getattr(db_user, "wheel_last_spin_at", None) if db_user else None
    cur_streak = int(getattr(db_user, "wheel_streak", 0) or 0) if db_user else 0

    if not using_ticket:
        if not last_spin_at:
            new_streak = 1
        else:
            if last_spin_at.tzinfo is None:
                last_spin_at = last_spin_at.replace(tzinfo=timezone.utc)
            last_local = last_spin_at.astimezone(ZoneInfo(tz_name))
            days_diff = (today_date - last_local.date()).days
            if days_diff == 1:
                new_streak = min(cur_streak + 1, 7)
            elif days_diff == 0:
                new_streak = max(1, cur_streak)
            elif days_diff == 2 and (now_local - last_local).total_seconds() <= 36 * 3600:
                new_streak = min(cur_streak + 1, 7)
            else:
                new_streak = 1

        if db_user:
            db_user.wheel_streak = new_streak
    else:
        new_streak = max(1, cur_streak)

    streak_multiplier = 1.5 if new_streak >= 3 else (1.2 if new_streak == 2 else 1.0)

    # 6. Anti-cheat dynamic weighted random prize
    prizes = get_localized_prizes(lang)
    for item in prizes:
        if item["id"] == "discount10" and not is_en:
            item["name"] = "10% کد تخفیف ویژه (کد: OFF10)"
        elif item["id"] == "discount10" and is_en:
            item["name"] = "10% Special Promo Code (OFF10)"

    w_1gb = max(8.0, 10.0 * streak_multiplier)
    w_500mb = max(12.0, 15.0 * streak_multiplier)
    w_disc = max(12.0, 15.0 * streak_multiplier)
    w_again = 10.0
    w_blank1 = max(20.0, 45.0 / streak_multiplier)
    w_2gb = max(1.0, round(1.5 * streak_multiplier, 2))
    weights = [w_1gb, w_blank1, w_disc, w_500mb, w_2gb, w_again]
    chosen = random.choices(prizes, weights=weights, k=1)[0]

    applied = False
    panel_rollback_info: tuple[int, Any, int] | None = None
    if panel_users and chosen["type"] in ("traffic", "days"):
        primary = next(
            (u for u in panel_users if (u.get("status") or "").upper() == "ACTIVE"),
            panel_users[0],
        )
        primary_id = int(primary.get("id"))
        current_expire = primary.get("expireAt")
        current_limit = int(primary.get("trafficLimitBytes") or 0)
        try:
            if chosen["type"] == "traffic":
                if current_limit > 0:
                    traffic_bytes = int(chosen["value"] * 1024 * 1024 * 1024)
                    new_limit = current_limit + traffic_bytes
                    up_res = await remnawave.update_user_subscription(
                        primary_id,
                        current_expire,
                        new_limit,
                    )
                    if up_res is not None:
                        applied = True
                        panel_rollback_info = (primary_id, current_expire, current_limit)
                        if cache and hasattr(cache, "set"):
                            try:
                                cur_traffic = float(await cache.get(f"wheel:total_won_traffic:{telegram_id}") or 0.0)
                                await cache.set(f"wheel:total_won_traffic:{telegram_id}", cur_traffic + float(chosen["value"]), ttl_seconds=86400 * 365)
                            except Exception as exc:
                                logger.debug("Wheel total_won_traffic cache update failed for user %s: %s", telegram_id, exc)
                else:
                    # Unlimited traffic account: convert volume prize into +1 day bonus so the spin isn't wasted
                    from bot.services.formatting import parse_iso
                    cur_dt = parse_iso(current_expire)
                    base = cur_dt if cur_dt and cur_dt > now_utc else now_utc
                    new_expire_dt = base + timedelta(days=1)
                    up_res = await remnawave.update_user_subscription(
                        primary_id,
                        new_expire_dt.isoformat(),
                        current_limit,
                    )
                    if up_res is not None:
                        applied = True
                        panel_rollback_info = (primary_id, current_expire, current_limit)
                        chosen["name"] = (
                            f"{chosen['name']} -> +1 day bonus (Unlimited traffic)"
                            if is_en
                            else f"{chosen['name']} ← معادل 1 روز تمدید (حجم نامحدود)"
                        )
            elif chosen["type"] == "days":
                from bot.services.formatting import parse_iso
                cur_dt = parse_iso(current_expire)
                base = cur_dt if cur_dt and cur_dt > now_utc else now_utc
                new_expire_dt = base + timedelta(days=int(chosen["value"]))
                up_res = await remnawave.update_user_subscription(
                    primary_id,
                    new_expire_dt.isoformat(),
                    current_limit,
                )
                if up_res is not None:
                    applied = True
                    panel_rollback_info = (primary_id, current_expire, current_limit)
        except Exception as exc:
            logger.warning("Failed to auto-apply wheel prize to panel: %s", exc)

    if chosen["type"] == "coupon":
        if session is not None:
            try:
                coupon_repo = CouponRepository(session)
                unique_code = f"WHEEL10_{secrets.token_hex(4).upper()}"
                expire_time = now_utc + timedelta(days=7)
                await coupon_repo.create(
                    code=unique_code,
                    discount_percent=10,
                    max_uses=1,
                    expires_at=expire_time,
                    kind="discount",
                    bound_telegram_id=telegram_id,
                )
                chosen["code"] = unique_code
                chosen["name"] = (
                    f"10% Promo Code (7d valid): {unique_code}"
                    if is_en
                    else f"کد تخفیف 10% (مهلت 7 روز): {unique_code}"
                )

                if cache and hasattr(cache, "get"):
                    user_coupons = await cache.get(f"wheel:user_coupons:{telegram_id}") or []
                    user_coupons.insert(0, {
                        "code": unique_code,
                        "discount_percent": 10,
                        "expires_at": expire_time.isoformat(),
                    })
                    await cache.set(f"wheel:user_coupons:{telegram_id}", user_coupons[:10], ttl_seconds=86400 * 8)
                applied = True
            except Exception as exc:
                logger.warning("Failed to prepare coupon for wheel prize: %s", exc)

    # Protect user against losing tickets/cooldown if prize delivery failed (e.g. panel outage or DB error)
    prize_delivery_failed = (
        (chosen["type"] in ("traffic", "days") and bool(panel_users) and not applied)
        or (chosen["type"] == "coupon" and session is not None and not applied)
    )

    # Record spin in DB report & update spin cooldown
    if chosen["type"] != "again" and not prize_delivery_failed:
        if not was_using_ticket:
            if cache and hasattr(cache, "delete"):
                await cache.delete(f"wheel:has_free_retry:{telegram_id}")
            if db_user:
                db_user.wheel_last_spin_at = now_utc
            if cache and hasattr(cache, "set"):
                await cache.set(wheel_ts_key, now_ts, ttl_seconds=86400)
        if session is not None:
            try:
                rep_repo = ReportRepository(session)
                await rep_repo.record_wheel_spin(telegram_id, now_utc)
                from bot.services.engagement_service import record_weekly_quest_event
                await record_weekly_quest_event(session, telegram_id, "spin", tz_name=tz_name, commit=False)
            except Exception as exc:
                logger.warning("Failed to record wheel spin in DB for %s: %s", telegram_id, exc)
    else:
        # Free retry prize or delivery failure:
        # Ticket spins only restore the spent ticket (never clear daily cooldown!).
        if was_using_ticket and db_user:
            db_user.spin_tickets = cur_tickets
            using_ticket = False
        elif not was_using_ticket and cache and hasattr(cache, "set"):
            await cache.set(f"wheel:has_free_retry:{telegram_id}", 1, ttl_seconds=86400)

    if session is not None:
        try:
            await session.commit()
        except Exception as commit_err:
            logger.error("Wheel commit failed for user %s: %s", telegram_id, commit_err, exc_info=True)
            await session.rollback()
            if panel_rollback_info is not None and remnawave is not None:
                p_id, prev_exp, prev_lim = panel_rollback_info
                try:
                    await remnawave.update_user_subscription(p_id, prev_exp, prev_lim)
                except Exception as rb_err:
                    logger.critical("Wheel panel compensation failed for user %s: %s", telegram_id, rb_err)
            return {
                "ok": False,
                "error": "Database commit failed; spin rolled back." if is_en else "خطا در ثبت نتیجه گردونه؛ عملیات لغو شد.",
                "code": "commit_failed",
            }

    remaining_tickets = int(getattr(db_user, "spin_tickets", 0) or 0) if db_user else 0

    await invalidate_user_wheel_caches(cache, telegram_id)

    return {
        "ok": True,
        "prize": chosen,
        "applied": applied,
        "streak": new_streak,
        "streak_multiplier": streak_multiplier,
        "spin_tickets": remaining_tickets,
        "used_ticket": using_ticket,
    }
