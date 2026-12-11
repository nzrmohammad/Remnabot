"""Automated Daily Birthday Reward Cron Service."""
import asyncio
import html
import logging
import secrets
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import jdatetime
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.config import get_settings
from bot.db.models import Coupon, Order, User
from bot.services.app_settings import get_store_settings
from bot.services.remnawave import RemnawaveClient
from bot.web.cache import FastCache

logger = logging.getLogger(__name__)


async def birthday_sweep_loop(
    bot, session_factory: async_sessionmaker, remnawave: RemnawaveClient, cache: FastCache | None = None
) -> None:
    """Daily sweep: congratulate users on their Jalali birthday and award VIP gifts."""
    while True:
        try:
            async with session_factory() as session:
                store = await get_store_settings(session)
                if not getattr(store, "birthday_reward_enabled", True):
                    await asyncio.sleep(3600)
                    continue

                tz_name = getattr(get_settings(), "TIMEZONE", "Asia/Tehran") or "Asia/Tehran"
                now_tz_dt = datetime.now(ZoneInfo(tz_name))
                today_j = jdatetime.date.fromgregorian(date=now_tz_dt.date())
                jalali_year = today_j.year
                m_str = f"{today_j.month:02d}"
                d_str = f"{today_j.day:02d}"

                query = select(User).where(
                    User.birth_date.is_not(None),
                    User.is_banned.is_(False),
                    or_(
                        User.birth_date.like(f"%/{m_str}/{d_str}"),
                        User.birth_date.like(f"%-{m_str}-{d_str}"),
                        User.birth_date.like(f"%/{today_j.month}/{today_j.day}"),
                    ),
                )
                res = await session.execute(query)
                users = res.scalars().all()

                traffic_gb = getattr(store, "birthday_reward_traffic_gb", 2) or 2
                discount_pct = getattr(store, "birthday_reward_discount_percent", 20) or 20

                for user in users:
                    dedup_key = f"birthday_reward:{user.telegram_id}:{jalali_year}"
                    if cache:
                        already_given = await cache.get(dedup_key)
                        if already_given:
                            continue

                    # Require at least one real paid order (prevents alt-account / free-trial farming)
                    paid_order = (
                        await session.execute(
                            select(Order.id)
                            .where(
                                Order.telegram_id == user.telegram_id,
                                Order.status == "paid",
                                Order.amount > 0,
                            )
                            .limit(1)
                        )
                    ).first()
                    if not paid_order:
                        continue

                    # Persistent DB check: ensure birthday gift is awarded at most once per 365 days
                    existing_bday = (
                        await session.execute(
                            select(Coupon.id).where(
                                Coupon.code.like(f"BDAY_{user.telegram_id}_%"),
                                Coupon.created_at >= datetime.now(timezone.utc) - timedelta(days=365),
                            )
                        )
                    ).first()
                    if existing_bday:
                        if cache:
                            await cache.set(dedup_key, "1", ttl_seconds=86400 * 400)
                        continue

                    panel_users = []
                    try:
                        panel_users = await remnawave.get_users_by_telegram_id(user.telegram_id) or []
                    except Exception as e:
                        logger.warning("Failed fetching remnawave users for birthday reward %s: %s", user.telegram_id, e)

                    active_sub = next(
                        (u for u in panel_users if (u.get("status") or "").upper() == "ACTIVE"),
                        None,
                    )
                    traffic_added = False
                    is_unlimited = False
                    if active_sub:
                        try:
                            primary_id = int(active_sub.get("id"))
                            current_expire = active_sub.get("expireAt")
                            current_limit = int(active_sub.get("trafficLimitBytes") or 0)
                            if current_limit > 0:
                                new_limit = current_limit + int(traffic_gb * 1024 * 1024 * 1024)
                                await remnawave.update_user_subscription(primary_id, current_expire, new_limit)
                                traffic_added = True
                            else:
                                is_unlimited = True
                        except Exception as e:
                            logger.warning("Failed adding birthday traffic for %s: %s", user.telegram_id, e)

                    coupon_code = f"BDAY_{user.telegram_id}_{secrets.token_hex(3).upper()}"
                    expires_at = datetime.now(timezone.utc) + timedelta(days=7)
                    coupon = Coupon(
                        code=coupon_code,
                        kind="discount",
                        bound_telegram_id=user.telegram_id,
                        discount_percent=discount_pct,
                        discount_amount=0,
                        max_uses=1,
                        expires_at=expires_at,
                        is_active=True,
                    )
                    session.add(coupon)
                    await session.commit()
                    logger.info(
                        "Birthday gift granted: tg_id=%s coupon=%s discount_pct=%s traffic_gb=%s traffic_added=%s",
                        user.telegram_id, coupon_code, discount_pct, traffic_gb, traffic_added,
                    )

                    if cache:
                        await cache.set(dedup_key, "1", ttl_seconds=86400 * 400)

                    if traffic_added:
                        traffic_msg = f"🎁 <b>{traffic_gb} گیگابایت حجم هدیه آنی</b> (به اشتراک فعال شما افزوده شد)\n"
                    elif is_unlimited:
                        traffic_msg = "♾ <b>سرویس فعال شما نامحدود است</b> (هدیه ویژه شما در قالب کد تخفیف تقدیم می‌گردد)\n"
                    else:
                        traffic_msg = f"🎁 <b>{traffic_gb} گیگابایت حجم هدیه</b>\n"
                    custom_msg = (getattr(store, "birthday_custom_message", None) or "").strip()
                    if custom_msg:
                        user_name = html.escape(user.full_name or user.username or "کاربر گرامی")
                        congrats_text = (
                            custom_msg
                            .replace("{first_name}", user_name)
                            .replace("{traffic_msg}", traffic_msg.strip())
                            .replace("{traffic_gb}", str(traffic_gb))
                            .replace("{discount_pct}", str(discount_pct))
                            .replace("{coupon_code}", coupon_code)
                        )
                    else:
                        congrats_text = (
                            "🎂 <b>زادروزتان فرخنده و همایون باد!</b> 🎉\n\n"
                            "کاربر گرامی، فرا رسیدن سالروز تولدتان را صمیمانه تبریک عرض می‌کنیم! 🌸\n\n"
                            "به مناسبت روز زادروز شما، پکیج هدیه اختصاصی VIP تقدیم حضورتان می‌گردد:\n"
                            f"{traffic_msg}"
                            f"🎟 <b>کد تخفیف اختصاصی \u200e{discount_pct}% برای سفارش یا تمدید بعدی:</b>\n"
                            f"<code>{coupon_code}</code>\n"
                            "⏱ (مهلت استفاده: 7 روز در مینی‌اپ و ربات)\n\n"
                            "با آرزوی بهترین‌ها و لحظاتی سرشار از سلامتی و شادی برای شما! 💫"
                        )
                    try:
                        from bot.db.repositories.report_repo import ReportRepository
                        from bot.services.menu import (
                            build_tma_open_markup,
                            is_clean_scope_enabled,
                            send_clean_user_notice,
                        )

                        rep_prefs = await ReportRepository(session).get_settings(user.telegram_id)
                        await send_clean_user_notice(
                            bot,
                            user.telegram_id,
                            congrats_text,
                            reply_markup=build_tma_open_markup(getattr(user, "language", None) or "fa", path="/app?tab=shop"),
                            cache=getattr(bot, "__dict__", {}).get("cache"),
                            cache_key=f"clean:birthday:{user.telegram_id}",
                            clean_enabled=is_clean_scope_enabled(rep_prefs, "promotions"),
                            parse_mode="HTML",
                        )
                    except Exception as msg_err:
                        logger.warning("Failed to send birthday congratulations to %s: %s", user.telegram_id, msg_err)

            await asyncio.sleep(3600)
        except asyncio.CancelledError:
            break
        except Exception as loop_err:
            logger.exception("Error in birthday_sweep_loop: %s", loop_err)
            await asyncio.sleep(300)


def days_until_jalali_birthday(birth_date_val: str | None, tz_name: str = "Asia/Tehran") -> int | None:
    """Calculate days until next Jalali birthday. Returns 0 if today is birthday."""
    if not birth_date_val or not isinstance(birth_date_val, str) or not birth_date_val.strip():
        return None

    try:
        clean = birth_date_val.strip().replace("-", "/")
        parts = [int(p) for p in clean.split("/") if p.isdigit()]
        if len(parts) == 3:
            _, b_month, b_day = parts
        elif len(parts) == 2:
            b_month, b_day = parts
        else:
            return None

        now_local = datetime.now(ZoneInfo(tz_name))
        today_j = jdatetime.date.fromgregorian(date=now_local.date())

        if today_j.month == b_month and today_j.day == b_day:
            return 0

        # Try this year
        try:
            this_bday = jdatetime.date(today_j.year, b_month, b_day)
        except ValueError:
            this_bday = jdatetime.date(today_j.year, b_month, 29 if b_month == 12 else max(1, b_day - 1))

        if this_bday >= today_j:
            return (this_bday - today_j).days

        # Next year
        try:
            next_bday = jdatetime.date(today_j.year + 1, b_month, b_day)
        except ValueError:
            next_bday = jdatetime.date(today_j.year + 1, b_month, 29 if b_month == 12 else max(1, b_day - 1))

        return (next_bday - today_j).days
    except Exception:
        return None


def parse_and_validate_jalali_birthdate(raw_input: str) -> tuple[bool, str, str | None]:
    """Parse, normalize and validate user inputted Jalali birth date.

    Supports:
    - Standard: '1378/04/15', '1378-04-15', '1378.04.15'
    - Short (month/day): '04/15' -> defaults year to 1380
    - Persian numerals: '1378/04/15'

    Returns:
        (is_valid, formatted_date_string, error_message_or_none)
    """
    if not raw_input or not raw_input.strip():
        return False, "", "لطفاً تاریخ تولد را وارد نمایید."

    # Convert Persian/Arabic digits to Latin
    persian_to_latin = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
    clean = raw_input.strip().translate(persian_to_latin)

    # Normalize delimiters
    for sep in ("-", ".", " "):
        clean = clean.replace(sep, "/")

    parts = [p.strip() for p in clean.split("/") if p.strip()]

    if len(parts) == 2:
        # User entered MM/DD -> default year to 1380
        year = 1380
        m_str, d_str = parts[0], parts[1]
    elif len(parts) == 3:
        y_str, m_str, d_str = parts[0], parts[1], parts[2]
        if not y_str.isdigit():
            return False, "", "سال تولد باید فقط شامل عدد باشد."
        year = int(y_str)
    else:
        return False, "", "فرمت نامعتبر است. نمونه صحیح: 1378/04/15 یا 04/15"

    if not m_str.isdigit() or not d_str.isdigit():
        return False, "", "ماه و روز باید فقط شامل عدد باشند."

    month = int(m_str)
    day = int(d_str)

    if year < 1300 or year > 1410:
        return False, "", "سال تولد باید بین 1300 تا 1410 باشد."

    if month < 1 or month > 12:
        return False, "", "ماه تولد باید بین 1 تا 12 باشد."

    if month <= 6:
        max_days = 31
    elif month <= 11:
        max_days = 30
    else:
        try:
            is_leap = jdatetime.date(year, 1, 1).isleap()
        except Exception:
            is_leap = False
        max_days = 30 if is_leap else 29

    if day < 1 or day > max_days:
        return False, "", f"روز تولد برای ماه {month} باید بین 1 تا {max_days} باشد."

    formatted = f"{year:04d}/{month:02d}/{day:02d}"
    return True, formatted, None
