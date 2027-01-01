"""Telegram Inline Mode handler.

Provides rich interactive inline query results:
1. User's active subscription card(s) with live traffic and expiration
2. Referral invitation card with 1-click invite link
3. Live network server status and online locations (100% real data, zero fake fallbacks)
4. Free trial invitation card
"""
import logging
import weakref
from html import escape

from aiogram import Bot, Router
from aiogram.types import (
    CopyTextButton,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InlineQuery,
    InlineQueryResultArticle,
    InputTextMessageContent,
)
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common.links import ref_link
from bot.config import get_settings
from bot.db.models import GiftCard, RedPacket, Service
from bot.db.repositories.user_repo import UserRepository
from bot.services.app_settings import get_store_settings
from bot.services.formatting import (
    compact_traffic,
    country_flag,
    country_name,
    now_tz,
    parse_iso,
)
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)
router = Router(name="inline")
_BOT_USERNAME_CACHE: weakref.WeakKeyDictionary[object, str] = weakref.WeakKeyDictionary()


def _format_traffic_compact(used: int, limit: int) -> str:
    if limit <= 0:
        return "نامحدود"
    return compact_traffic(max(0, limit - used))


def _format_days_left(expire_at_raw: str | None, tz_name: str) -> str:
    expire_at = parse_iso(expire_at_raw)
    if expire_at is None:
        return "بدون انقضا"
    now = now_tz(tz_name)
    delta_days = (expire_at - now).days
    if delta_days > 0:
        return f"{delta_days} روز"
    if delta_days == 0:
        return "امروز"
    return "منقضی شده"


@router.inline_query()
async def inline_query_handler(
    query: InlineQuery,
    bot: Bot,
    session: AsyncSession,
    user_repo: UserRepository,
    remnawave: RemnawaveClient,
    cache=None,
) -> None:
    user_id = query.from_user.id
    settings = get_settings()
    tz_name = getattr(settings, "TIMEZONE", "Asia/Tehran")

    try:
        bot_username = _BOT_USERNAME_CACHE.get(bot)
    except TypeError:
        bot_username = None
    if not bot_username:
        me_uname = getattr(getattr(bot, "_me", None), "username", None)
        if isinstance(me_uname, str) and me_uname:
            bot_username = me_uname
        else:
            try:
                bot_info = await bot.get_me()
                raw_uname = getattr(bot_info, "username", None)
                bot_username = raw_uname if isinstance(raw_uname, str) and raw_uname else "bot"
                if bot_username != "bot":
                    try:
                        _BOT_USERNAME_CACHE[bot] = bot_username
                    except TypeError:
                        pass
            except Exception:
                bot_username = "bot"

    user = await user_repo.get_by_telegram_id(user_id)
    if user and user.is_banned:
        await query.answer(results=[], cache_time=30, is_personal=True)
        return

    store_settings = await get_store_settings(session)
    invite_link = ref_link(bot_username, user_id)
    search_text = (query.query or "").strip().lower()

    results: list[InlineQueryResultArticle] = []

    # 1. User Accounts / Subscriptions
    accounts = []
    if remnawave:
        try:
            raw_accounts = await remnawave.get_users_by_telegram_id(user_id) or []
            seen = set()
            for a in raw_accounts:
                aid = str(a.get("id"))
                if aid not in seen and str(a.get("status", "")).upper() not in ("DELETED",):
                    seen.add(aid)
                    accounts.append(a)
        except Exception as exc:
            logger.debug("Inline: failed fetching panel accounts for %s: %s", user_id, exc)

    if accounts:
        for acc in accounts:
            acc_id = str(acc.get("id", ""))
            uname = escape(str(acc.get("username", "—")))
            limit = int(acc.get("trafficLimitBytes") or 0)
            traffic = acc.get("userTraffic") or {}
            used = int(traffic.get("usedTrafficBytes") or acc.get("usedTrafficBytes") or 0)
            status_raw = str(acc.get("status", "ACTIVE")).upper()
            status_fa = {
                "ACTIVE": "فعال ✅",
                "DISABLED": "غیرفعال ⏸",
                "LIMITED": "اتمام حجم ⚠️",
                "EXPIRED": "منقضی شده ❌",
            }.get(status_raw, "فعال ✅")

            traffic_str = _format_traffic_compact(used, limit)
            days_str = _format_days_left(acc.get("expireAt"), tz_name)
            sub_url = acc.get("subscriptionUrl") or ""

            msg_lines = [
                f"⚡ <b>وضعیت اشتراک {uname}</b>",
                "──────────────────",
                f"📊 <b>حجم باقی‌مانده:</b> <code>{traffic_str}</code>",
                f"🗓 <b>اعتبار باقی‌مانده:</b> <code>{days_str}</code>",
                f"📶 <b>وضعیت سرویس:</b> <code>{status_fa}</code>",
                "──────────────────",
                f"🚀 ارائه شده توسط @{bot_username}",
            ]

            chat_type = str(getattr(query, "chat_type", "") or "").lower()
            is_public_chat = chat_type in ("group", "supergroup", "channel")
            buttons = []
            if sub_url and not is_public_chat:
                buttons.append([
                    InlineKeyboardButton(
                        text="📋 کپی فوری لینک اتصال",
                        copy_text=CopyTextButton(text=sub_url),
                    )
                ])
            buttons.append([InlineKeyboardButton(text="📱 ورود به مینی‌اپ", url=f"https://t.me/{bot_username}?start=app")])

            results.append(
                InlineQueryResultArticle(
                    id=f"sub_{acc_id}",
                    title=f"⚡ اشتراک من: {acc.get('username')}",
                    description=f"باقی‌مانده: {traffic_str} | اعتبار: {days_str} | وضعیت: {status_fa}",
                    input_message_content=InputTextMessageContent(
                        message_text="\n".join(msg_lines),
                        parse_mode="HTML",
                    ),
                    reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons),
                )
            )
    else:
        # Prompt to buy subscription if no active accounts
        results.append(
            InlineQueryResultArticle(
                id="sub_buy",
                title="🛍 خرید و فعال‌سازی اشتراک",
                description="مشاهده پلن‌ها و خرید آنی اشتراک پرسرعت و پایدار",
                input_message_content=InputTextMessageContent(
                    message_text=(
                        "🚀 <b>خرید و فعال‌سازی آنی اشتراک</b>\n"
                        "──────────────────\n"
                        "⚡️ سرورهای قدرتمند، آی‌پی ثابت و پشتیبانی از تمامی اپراتورها\n"
                        "جهت مشاهده تعرفه‌ها و خرید اشتراک، روی دکمه زیر کلیک کنید:"
                    ),
                    parse_mode="HTML",
                ),
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="🛍 مشاهده تعرفه‌ها و خرید", url=f"https://t.me/{bot_username}?start=shop")]
                    ]
                ),
            )
        )

    # 2. Referral Invite Card
    trial_enabled = bool(getattr(store_settings, "trial_enabled", True))
    invite_headline = (
        "🎁 با عضویت از طریق لینک زیر اکانت تست رایگان و اشتراک باکیفیت دریافت کنید:"
        if trial_enabled
        else "🚀 از طریق لینک اختصاصی زیر وارد ربات شوید و اشتراک پرسرعت خود را تهیه کنید:"
    )
    ref_msg = (
        f"🚀 <b>تجربه اینترنت آزاد، امن و پرسرعت بدون قطعی!</b>\n"
        f"──────────────────\n"
        f"{invite_headline}\n"
        f"🔗 <code>{invite_link}</code>\n"
        f"──────────────────\n"
        f"🛡 تونل اختصاصی، پینگ پایین و بدون افت سرعت"
    )
    results.append(
        InlineQueryResultArticle(
            id=f"ref_{user_id}",
            title="🤝 دعوت از دوستان و اشتراک لینک اختصاصی",
            description="اشتراک‌گذاری لینک دعوت اختصاصی خود با دوستان در گروه‌ها و چت‌ها",
            input_message_content=InputTextMessageContent(
                message_text=ref_msg,
                parse_mode="HTML",
            ),
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="🎁 دریافت تست رایگان و شروع" if trial_enabled else "🚀 شروع و مشاهده تعرفه‌ها",
                            url=invite_link,
                        )
                    ]
                ]
            ),
        )
    )

    # 3. Live Server Status Card (Zero fake data; reuse warm snapshot when available)
    nodes = []
    c = cache or getattr(bot, "cache", None)
    if c and hasattr(c, "get"):
        try:
            snap = await c.get("snapshot:remnawave:cluster")
            if isinstance(snap, dict) and isinstance(snap.get("nodes"), list):
                nodes = snap["nodes"]
        except Exception:
            pass
    if not nodes and remnawave:
        try:
            nodes = await remnawave.get_nodes() or []
        except Exception as exc:
            logger.debug("Inline: failed fetching nodes: %s", exc)

    if nodes:
        # Group by country code
        country_nodes: dict[str, int] = {}
        for n in nodes:
            if isinstance(n, dict):
                cc = str(n.get("countryCode") or n.get("country_code") or "").strip().upper()
                if cc:
                    country_nodes[cc] = country_nodes.get(cc, 0) + 1

        if country_nodes:
            loc_lines = []
            for cc, count in sorted(country_nodes.items(), key=lambda x: x[1], reverse=True):
                flag = country_flag(cc)
                c_fa = country_name(cc) or cc
                loc_lines.append(f"{flag} <b>{c_fa}:</b> <code>{count} سرور آنلاین</code>")

            server_msg = (
                "🌐 <b>وضعیت آنلاین سرورها و لوکیشن‌های فعال</b>\n"
                "──────────────────\n"
                + "\n".join(loc_lines)
                + "\n──────────────────\n"
                "✅ کلیه سرورها مجهز به پروتکل‌های ضد فیلتر و رمزنگاری پیشرفته هستند."
            )
            results.append(
                InlineQueryResultArticle(
                    id="server_status",
                    title="🌐 وضعیت سرورها و لوکیشن‌های فعال",
                    description=f"نمایش زنده {len(country_nodes)} لوکیشن متصل و آنلاین در شبکه",
                    input_message_content=InputTextMessageContent(
                        message_text=server_msg,
                        parse_mode="HTML",
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [InlineKeyboardButton(text="🚀 خرید و اتصال به سرورها", url=f"https://t.me/{bot_username}?start=shop")]
                        ]
                    ),
                )
            )

    # 4. Free Trial Card (if trial is enabled in store settings)
    trial_enabled = bool(getattr(store_settings, "trial_enabled", True))
    if trial_enabled:
        trial_msg = (
            "⚡️ <b>تست رایگان کیفیت و سرعت</b>\n"
            "──────────────────\n"
            "جهت دریافت اکانت تست رایگان و بررسی کیفیت، سرعت و پینگ سرورها، روی دکمه زیر کلیک کنید:\n"
            "──────────────────\n"
            "⏱ فعال‌سازی آنی و خودکار"
        )
        results.append(
            InlineQueryResultArticle(
                id="trial_invite",
                title="⚡ دریافت اشتراک تست رایگان",
                description="ارسال دعوت تست رایگان برای سنجش پایداری و سرعت سرورها",
                input_message_content=InputTextMessageContent(
                    message_text=trial_msg,
                    parse_mode="HTML",
                ),
                reply_markup=InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(text="⚡️ شروع تست رایگان", url=f"https://t.me/{bot_username}?start=trial")]
                    ]
                ),
            )
        )

    # 5. User's Shareable Gift Cards, Red Packets & Active Plans
    try:
        from datetime import datetime, timezone

        now_utc = datetime.now(timezone.utc)
        gift_rows = (
            await session.execute(
                select(GiftCard)
                .where(
                    and_(
                        GiftCard.sender_telegram_id == user_id,
                        GiftCard.is_claimed.is_(False),
                        GiftCard.delivery_type == "LINK",
                    )
                )
                .order_by(GiftCard.id.desc())
                .limit(3)
            )
        ).scalars().all()
        for gc in gift_rows:
            amt_label = (
                f"{int(gc.amount or 0):,} تومان"
                if str(gc.gift_type).upper() == "BALANCE"
                else str(gc.service_name or "سرویس هدیه")
            )
            gift_url = f"https://t.me/{bot_username}?start=gift_{gc.code}"
            msg_note = f"\n💬 <i>{escape(gc.message)}</i>\n" if gc.message else "\n"
            results.append(
                InlineQueryResultArticle(
                    id=f"gift_{gc.id}",
                    title=f"🎁 ارسال کارت هدیه ({amt_label})",
                    description=f"کد هدیه: {gc.code} — ارسال مستقیم در چت",
                    input_message_content=InputTextMessageContent(
                        message_text=(
                            f"🎁 <b>کارت هدیه اختصاصی برای شما!</b>\n"
                            f"──────────────────\n"
                            f"🎀 هدیه: <b>{escape(amt_label)}</b>{msg_note}"
                            f"🏷 کد: <code>{escape(gc.code)}</code>\n\n"
                            f"👇 برای دریافت آنی روی دکمه زیر کلیک کنید:"
                        ),
                        parse_mode="HTML",
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[[InlineKeyboardButton(text="🎁 دریافت هدیه", url=gift_url)]]
                    ),
                )
            )

        pkt_rows = (
            await session.execute(
                select(RedPacket)
                .where(
                    and_(
                        RedPacket.sender_telegram_id == user_id,
                        RedPacket.is_refunded.is_(False),
                        RedPacket.claimed_count < RedPacket.max_claims,
                        RedPacket.expires_at > now_utc,
                    )
                )
                .order_by(RedPacket.id.desc())
                .limit(3)
            )
        ).scalars().all()
        for pkt in pkt_rows:
            pkt_url = f"https://t.me/{bot_username}?start=pkt_{pkt.code}"
            rem_cnt = max(0, int(pkt.max_claims) - int(pkt.claimed_count))
            results.append(
                InlineQueryResultArticle(
                    id=f"pkt_{pkt.id}",
                    title=f"🧧 پاکت شانس گروهی ({int(pkt.total_amount):,} تومان)",
                    description=f"{rem_cnt} سهم باقی‌مانده — ارسال فوری در گروه یا چت",
                    input_message_content=InputTextMessageContent(
                        message_text=(
                            f"🧧 <b>پاکت شانس ({int(pkt.total_amount):,} تومان)!</b>\n"
                            f"──────────────────\n"
                            f"👥 ظرفیت باقی‌مانده: <b>{rem_cnt} نفر</b>\n"
                            + (f"💬 <i>{escape(pkt.message)}</i>\n" if pkt.message else "")
                            + "\n👇 سریع‌تر سهم خودت رو بردار:"
                        ),
                        parse_mode="HTML",
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[[InlineKeyboardButton(text="🧧 باز کردن پاکت شانس", url=pkt_url)]]
                    ),
                )
            )

        raw_plan_rows = (
            await session.execute(
                select(Service)
                .where(Service.is_active.is_(True))
                .order_by(Service.sort_order.asc(), Service.price.asc())
            )
        ).scalars().all()
        from bot.services.formatting import ltr_frag
        from bot.services.render import classify_service_kind

        plan_rows = [s for s in raw_plan_rows if classify_service_kind(s) == "full"][:4]

        for srv in plan_rows:
            vol_str = "نامحدود" if int(srv.traffic_gb or 0) <= 0 else ltr_frag(f"{srv.traffic_gb} GB")
            dur_str = "نامحدود" if int(srv.duration_days or 0) <= 0 else f"\u2067{srv.duration_days} روز\u2069"
            price_str = f"\u2067{int(srv.price):,} تومان\u2069"
            results.append(
                InlineQueryResultArticle(
                    id=f"plan_{srv.id}",
                    title=f"📦 پلن {srv.name} — {price_str}",
                    description=f"حجم: {vol_str} | اعتبار: {dur_str}",
                    input_message_content=InputTextMessageContent(
                        message_text=(
                            f"📦 <b>معرفی پلن {escape(str(srv.name))}</b>\n"
                            f"──────────────────\n"
                            f"📊 حجم: <b>{vol_str}</b>\n"
                            f"🗓 اعتبار: <b>{dur_str}</b>\n"
                            f"💳 تعرفه: <b>{price_str}</b>\n\n"
                            f"🚀 خرید و تحویل آنی در ربات:"
                        ),
                        parse_mode="HTML",
                    ),
                    reply_markup=InlineKeyboardMarkup(
                        inline_keyboard=[
                            [InlineKeyboardButton(text="🛍 مشاهده و خرید پلن", url=f"https://t.me/{bot_username}?start=shop")]
                        ]
                    ),
                )
            )
    except Exception as exc:
        logger.debug("Inline: optional gifts/plans fetch skipped: %s", exc)

    # Keyword search filtering if user typed words after @bot
    if search_text:
        filtered = []
        for r in results:
            text_haystack = f"{r.id} {r.title} {r.description}".lower()
            if search_text in text_haystack:
                filtered.append(r)
            elif any(w in text_haystack for w in search_text.split()):
                filtered.append(r)
        if filtered:
            results = filtered

    await query.answer(
        results=results,
        cache_time=15,
        is_personal=True,
    )
