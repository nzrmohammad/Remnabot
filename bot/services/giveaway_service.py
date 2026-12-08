"""Scheduled timed giveaway drops with atomic entry tracking and fair cryptographic draws."""
from __future__ import annotations

import asyncio
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import ScheduledGiveaway, ScheduledGiveawayEntry, User
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.locales.texts import normalize_lang
from bot.services.formatting import format_datetime, ltr_frag
from bot.web.cache import invalidate_user_cache

logger = logging.getLogger(__name__)

VALID_PRIZE_TYPES: frozenset[str] = frozenset({"spin_ticket", "wallet_credit"})
MAX_GIVEAWAY_WINNERS = 50
MAX_GIVEAWAY_HOURS = 720
_SYS_RNG = secrets.SystemRandom()


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _generate_giveaway_code() -> str:
    return f"GW{secrets.token_hex(4).upper()}"


def serialize_giveaway(
    gw: ScheduledGiveaway,
    *,
    joined: bool = False,
    bot_username: str = "",
    lang: str = "fa",
    now_utc: datetime | None = None,
) -> dict[str, Any]:
    """Serialize one ScheduledGiveaway record for user/admin APIs."""
    now = now_utc or datetime.now(timezone.utc)
    ends_at = _as_utc(gw.ends_at) or now
    drawn_at = _as_utc(gw.drawn_at)
    rem_sec = max(0, int((ends_at - now).total_seconds())) if gw.status == "active" else 0
    winners: list[dict[str, Any]] = []
    if gw.winners_json:
        try:
            parsed = json.loads(gw.winners_json)
            if isinstance(parsed, list):
                winners = parsed
        except Exception:
            winners = []

    clean_bot = str(bot_username or "").lstrip("@").strip()
    share_url = f"https://t.me/{clean_bot}?start=gw_{gw.code}" if clean_bot else ""
    return {
        "id": int(gw.id),
        "code": gw.code,
        "title": gw.title,
        "prize_type": gw.prize_type,
        "prize_value": int(gw.prize_value or 0),
        "max_winners": int(gw.max_winners or 1),
        "entries_count": int(gw.entries_count or 0),
        "status": gw.status,
        "joined": bool(joined),
        "ends_at": ends_at.isoformat(),
        "ends_at_display": format_datetime(ends_at, normalize_lang(lang)),
        "remaining_seconds": rem_sec,
        "drawn_at": drawn_at.isoformat() if drawn_at else None,
        "winners": winners,
        "share_url": share_url,
    }


async def create_giveaway(
    session: AsyncSession,
    *,
    title: str,
    prize_type: str = "spin_ticket",
    prize_value: int = 1,
    max_winners: int = 1,
    duration_hours: float = 24.0,
    created_by_id: int = 0,
    lang: str = "fa",
) -> dict[str, Any]:
    """Validate bounds and persist a new ScheduledGiveaway."""
    norm_lang = normalize_lang(lang)
    is_en = norm_lang == "en"
    clean_title = str(title or "").strip()[:128]
    if len(clean_title) < 2:
        return {"ok": False, "message": "Giveaway title is too short." if is_en else "عنوان قرعه‌کشی خیلی کوتاه است."}

    p_type = str(prize_type or "spin_ticket").strip().lower()
    if p_type not in VALID_PRIZE_TYPES:
        return {"ok": False, "message": "Invalid prize type." if is_en else "نوع جایزه نامعتبر است."}

    try:
        p_val = int(prize_value)
        winners_n = int(max_winners)
        hours = float(duration_hours)
    except (TypeError, ValueError):
        return {"ok": False, "message": "Invalid numeric values." if is_en else "مقادیر عددی نامعتبر است."}

    if p_type == "spin_ticket" and not (1 <= p_val <= 20):
        return {"ok": False, "message": "Ticket reward must be between 1 and 20." if is_en else "تعداد تیکت جایزه باید بین 1 تا 20 باشد."}
    if p_type == "wallet_credit" and not (5_000 <= p_val <= 10_000_000):
        return {"ok": False, "message": "Wallet prize must be between 5,000 and 10,000,000 Toman." if is_en else "مبلغ جایزه کیف پول باید بین 5,000 تا 10,000,000 تومان باشد."}
    if not (1 <= winners_n <= MAX_GIVEAWAY_WINNERS):
        return {"ok": False, "message": f"Winners count must be 1..{MAX_GIVEAWAY_WINNERS}." if is_en else f"تعداد برندگان باید بین 1 تا {MAX_GIVEAWAY_WINNERS} نفر باشد."}
    if not (0.05 <= hours <= MAX_GIVEAWAY_HOURS):
        return {"ok": False, "message": f"Duration must be at most {MAX_GIVEAWAY_HOURS} hours." if is_en else f"مدت قرعه‌کشی باید حداکثر {MAX_GIVEAWAY_HOURS} ساعت باشد."}

    now = datetime.now(timezone.utc)
    ends_at = now + timedelta(seconds=max(60, int(hours * 3600)))

    code = _generate_giveaway_code()
    for _ in range(4):
        exists = (await session.execute(select(ScheduledGiveaway.id).where(ScheduledGiveaway.code == code))).scalar_one_or_none()
        if not exists:
            break
        code = _generate_giveaway_code()

    gw = ScheduledGiveaway(
        code=code,
        title=clean_title,
        prize_type=p_type,
        prize_value=p_val,
        max_winners=winners_n,
        entries_count=0,
        status="active",
        created_by_id=int(created_by_id or 0),
        ends_at=ends_at,
    )
    session.add(gw)
    await session.commit()
    await session.refresh(gw)
    return {"ok": True, "giveaway": serialize_giveaway(gw, lang=norm_lang)}


async def list_giveaways(
    session: AsyncSession,
    *,
    active_only: bool = False,
    telegram_id: int | None = None,
    bot_username: str = "",
    lang: str = "fa",
    limit: int = 25,
) -> list[dict[str, Any]]:
    """Return active or recent giveaways, including whether telegram_id has joined."""
    now = datetime.now(timezone.utc)
    stmt = select(ScheduledGiveaway).order_by(ScheduledGiveaway.created_at.desc(), ScheduledGiveaway.id.desc()).limit(limit)
    if active_only:
        stmt = (
            select(ScheduledGiveaway)
            .where(ScheduledGiveaway.status == "active", ScheduledGiveaway.ends_at > now)
            .order_by(ScheduledGiveaway.ends_at.asc())
            .limit(limit)
        )
    rows = (await session.execute(stmt)).scalars().all()
    joined_ids: set[int] = set()
    if telegram_id and rows:
        gw_ids = [int(r.id) for r in rows]
        j_res = await session.execute(
            select(ScheduledGiveawayEntry.giveaway_id).where(
                ScheduledGiveawayEntry.telegram_id == int(telegram_id),
                ScheduledGiveawayEntry.giveaway_id.in_(gw_ids),
            )
        )
        joined_ids = {int(gid) for gid in j_res.scalars().all()}
    return [
        serialize_giveaway(
            gw,
            joined=int(gw.id) in joined_ids,
            bot_username=bot_username,
            lang=lang,
            now_utc=now,
        )
        for gw in rows
    ]


async def join_giveaway(
    session: AsyncSession,
    *,
    telegram_id: int,
    display_name: str | None = None,
    giveaway_id: int | None = None,
    code: str | None = None,
    lang: str = "fa",
) -> dict[str, Any]:
    """Register one entry per Telegram ID for an active, unexpired ScheduledGiveaway."""
    norm_lang = normalize_lang(lang)
    is_en = norm_lang == "en"
    db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
    if not db_user:
        db_user = await UserRepository(session).ensure_exists(telegram_id)
    if getattr(db_user, "is_banned", False):
        return {"ok": False, "status_code": 403, "message": "Account is banned." if is_en else "حساب کاربری مسدود شده است."}

    clean_code = str(code or "").strip().upper()
    stmt = select(ScheduledGiveaway)
    if giveaway_id:
        stmt = stmt.where(ScheduledGiveaway.id == int(giveaway_id))
    elif clean_code:
        stmt = stmt.where(ScheduledGiveaway.code == clean_code)
    else:
        return {"ok": False, "status_code": 400, "message": "Giveaway not specified." if is_en else "قرعه‌کشی مشخص نشده است."}

    gw = (await session.execute(stmt)).scalar_one_or_none()
    if not gw:
        return {"ok": False, "status_code": 404, "message": "Giveaway not found." if is_en else "قرعه‌کشی یافت نشد."}

    now = datetime.now(timezone.utc)
    ends_at = _as_utc(gw.ends_at) or now
    if gw.status != "active" or ends_at <= now:
        return {"ok": False, "status_code": 400, "message": "This giveaway has already ended." if is_en else "مهلت این قرعه‌کشی به پایان رسیده است."}

    clean_name = str(display_name or db_user.full_name or db_user.username or f"User {telegram_id}").strip()[:128]
    existing_entry = (
        await session.execute(
            select(ScheduledGiveawayEntry.id).where(
                ScheduledGiveawayEntry.giveaway_id == gw.id,
                ScheduledGiveawayEntry.telegram_id == int(telegram_id),
            )
        )
    ).scalar_one_or_none()
    if existing_entry is not None:
        return {
            "ok": True,
            "already_joined": True,
            "giveaway": serialize_giveaway(gw, joined=True, lang=norm_lang, now_utc=now),
            "message": "You are already entered in this giveaway." if is_en else "شما قبلاً در این قرعه‌کشی شرکت کرده‌اید.",
        }

    entry = ScheduledGiveawayEntry(
        giveaway_id=gw.id,
        telegram_id=int(telegram_id),
        display_name=clean_name,
    )
    try:
        async with session.begin_nested():
            session.add(entry)
            await session.flush()
    except IntegrityError:
        gw_fresh = await session.get(ScheduledGiveaway, gw.id) or gw
        return {
            "ok": True,
            "already_joined": True,
            "giveaway": serialize_giveaway(gw_fresh, joined=True, lang=norm_lang, now_utc=now),
            "message": "You are already entered in this giveaway." if is_en else "شما قبلاً در این قرعه‌کشی شرکت کرده‌اید.",
        }

    await session.execute(
        update(ScheduledGiveaway)
        .where(ScheduledGiveaway.id == gw.id)
        .values(entries_count=func.coalesce(ScheduledGiveaway.entries_count, 0) + 1)
    )
    await session.commit()
    await session.refresh(gw)
    return {
        "ok": True,
        "already_joined": False,
        "giveaway": serialize_giveaway(gw, joined=True, lang=norm_lang, now_utc=now),
        "message": "Successfully entered the giveaway!" if is_en else "ثبت‌نام شما در قرعه‌کشی با موفقیت انجام شد!",
    }


def format_giveaway_winners_text(
    winners: list[dict[str, Any]],
    *,
    lang: str = "fa",
    html_mode: bool = True,
) -> str:
    """Format ranked winners LTR from left edge: [medal] name - telegram_id - @username."""
    if not winners:
        return "بدون شرکت‌کننده" if lang == "fa" else "No participants"
    from bot.services.formatting import ltr_frag

    medals = ("🥇", "🥈", "🥉")
    no_username = "بدون یوزرنیم" if lang == "fa" else "No username"
    lines: list[str] = []
    for idx, w in enumerate(winners, start=1):
        badge = medals[idx - 1] if idx <= 3 else f"#{idx}"
        tid = int(w.get("telegram_id") or 0)
        raw_name = str(w.get("name") or f"User {tid}").strip() or f"User {tid}"
        uname = str(w.get("username") or "").lstrip("@").strip()
        if html_mode:
            name_part = f"{badge} <b>{escape(raw_name)}</b>"
            tid_part = f"<code>{tid}</code>"
            user_part = f"@{escape(uname)}" if uname else no_username
        else:
            name_part = f"{badge} {raw_name}"
            tid_part = str(tid)
            user_part = f"@{uname}" if uname else no_username
        lines.append(ltr_frag(f"{name_part} - {tid_part} - {user_part}"))
    return "\n".join(lines)


async def draw_giveaway_winners(
    session: AsyncSession,
    giveaway_id: int,
    *,
    force: bool = False,
    bot: Any = None,
    cache: Any = None,
) -> dict[str, Any]:
    """Atomically draw random winners, credit rewards, and notify recipients."""
    now = datetime.now(timezone.utc)
    lock_stmt = (
        update(ScheduledGiveaway)
        .where(
            ScheduledGiveaway.id == int(giveaway_id),
            ScheduledGiveaway.status == "active",
            *([] if force else [ScheduledGiveaway.ends_at <= now]),
        )
        .values(status="drawing")
        .returning(ScheduledGiveaway.id)
    )
    locked_id = (await session.execute(lock_stmt)).scalar_one_or_none()
    if locked_id is None:
        return {"ok": False, "message": "Giveaway not ready or already drawn."}

    gw = await session.get(ScheduledGiveaway, int(giveaway_id))
    if not gw:
        return {"ok": False, "message": "Giveaway not found."}

    entries = (
        await session.execute(
            select(ScheduledGiveawayEntry).where(ScheduledGiveawayEntry.giveaway_id == gw.id)
        )
    ).scalars().all()
    pick_count = min(max(1, int(gw.max_winners or 1)), len(entries))
    chosen = _SYS_RNG.sample(list(entries), pick_count) if pick_count > 0 else []

    user_meta_map: dict[int, tuple[str | None, str | None]] = {}
    chosen_ids = [int(w_entry.telegram_id) for w_entry in chosen]
    if chosen_ids:
        u_rows = (
            await session.execute(
                select(User.telegram_id, User.username, User.full_name).where(User.telegram_id.in_(chosen_ids))
            )
        ).all()
        user_meta_map = {int(r[0]): (r[1], r[2]) for r in u_rows}

    winners_payload: list[dict[str, Any]] = []
    wallet_repo = WalletRepository(session)
    prize_val = int(gw.prize_value or 1)

    for w_entry in chosen:
        tid = int(w_entry.telegram_id)
        if gw.prize_type == "wallet_credit":
            await wallet_repo.add_balance_atomic(
                tid,
                prize_val,
                reason="giveaway_prize",
                reference=f"giveaway:{gw.id}",
                idempotency_key=f"giveaway:{gw.id}:{tid}",
                note=gw.title,
            )
        else:
            await session.execute(
                update(User)
                .where(User.telegram_id == tid)
                .values(spin_tickets=func.coalesce(User.spin_tickets, 0) + prize_val)
            )
        u_username, u_full_name = user_meta_map.get(tid, (None, None))
        clean_uname = str(u_username or "").lstrip("@").strip()
        display_name = str(u_full_name or w_entry.display_name or f"User {tid}").strip() or f"User {tid}"
        winners_payload.append({
            "telegram_id": tid,
            "username": clean_uname,
            "name": display_name,
            "prize_type": gw.prize_type,
            "prize_value": prize_val,
        })

    gw.status = "completed"
    gw.drawn_at = now
    gw.winners_json = json.dumps(winners_payload, ensure_ascii=False)
    await session.commit()
    await session.refresh(gw)

    rep_map: dict[int, Any] = {}
    if bot is not None and winners_payload:
        from bot.db.repositories.report_repo import ReportRepository

        try:
            rep_map = await ReportRepository(session).get_or_create_settings_map(
                [int(w["telegram_id"]) for w in winners_payload]
            )
        except Exception:
            rep_map = {}

    for w_item in winners_payload:
        await invalidate_user_cache(cache, w_item["telegram_id"])
        if bot is not None:
            try:
                from bot.services.menu import is_clean_scope_enabled, send_clean_user_notice

                prize_text = (
                    f"<b>{ltr_frag(f'{prize_val:,}')} تومان</b> شارژ کیف پول"
                    if gw.prize_type == "wallet_credit"
                    else f"<b>{ltr_frag(str(prize_val))} بلیت گردونه شانس</b>"
                )
                tid_w = int(w_item["telegram_id"])
                await send_clean_user_notice(
                    bot,
                    tid_w,
                    (
                        f"🎉 <b>تبریک! شما برنده قرعه‌کشی «{escape(gw.title)}» شدید!</b>\n\n"
                        f"🎁 جایزه شما: {prize_text} به صورت خودکار به حساب شما اضافه شد."
                    ),
                    cache=cache,
                    cache_key=f"clean:giveaway:{tid_w}",
                    clean_enabled=is_clean_scope_enabled(rep_map.get(tid_w), "promotions"),
                    parse_mode="HTML",
                )
            except Exception as notify_err:
                logger.debug("Giveaway winner DM failed for %s: %s", w_item["telegram_id"], notify_err)

    if bot is not None:
        try:
            from bot.services.admin_notifier import send_admin_topic_notification

            prize_summary = (
                f"{ltr_frag(f'{prize_val:,}')} تومان"
                if gw.prize_type == "wallet_credit"
                else f"{ltr_frag(str(prize_val))} بلیت گردونه"
            )
            winners_block = format_giveaway_winners_text(winners_payload, lang="fa", html_mode=True)
            admin_msg = (
                f"🏆 <b>نتیجه قرعه‌کشی زمان‌دار «{escape(gw.title)}»</b>\n"
                f"🎁 جایزه هر نفر: <b>{prize_summary}</b>\n"
                f"👥 شرکت‌کنندگان: <code>{int(gw.entries_count or len(entries))}</code> نفر\n\n"
                f"📋 <b>لیست برندگان:</b>\n{winners_block}"
            )
            await send_admin_topic_notification(
                bot,
                admin_msg,
                kind="alerts",
                session=session,
                parse_mode="HTML",
            )
        except Exception as adm_notify_err:
            logger.debug("Giveaway admin announcement failed for %s: %s", gw.id, adm_notify_err)

    return {"ok": True, "giveaway": serialize_giveaway(gw, now_utc=now), "winners": winners_payload}


async def cancel_giveaway(session: AsyncSession, giveaway_id: int) -> dict[str, Any]:
    """Cancel an active giveaway cleanly."""
    res = await session.execute(
        update(ScheduledGiveaway)
        .where(ScheduledGiveaway.id == int(giveaway_id), ScheduledGiveaway.status == "active")
        .values(status="cancelled")
        .returning(ScheduledGiveaway.id)
    )
    if res.scalar_one_or_none() is None:
        return {"ok": False, "message": "قرعه‌کشی فعال یافت نشد."}
    await session.commit()
    return {"ok": True}


async def delete_giveaway(session: AsyncSession, giveaway_id: int) -> dict[str, Any]:
    """Permanently remove a giveaway and its entry rows."""
    gid = int(giveaway_id)
    await session.execute(delete(ScheduledGiveawayEntry).where(ScheduledGiveawayEntry.giveaway_id == gid))
    res = await session.execute(
        delete(ScheduledGiveaway).where(ScheduledGiveaway.id == gid).returning(ScheduledGiveaway.id)
    )
    if res.scalar_one_or_none() is None:
        return {"ok": False, "message": "قرعه‌کشی یافت نشد."}
    await session.commit()
    return {"ok": True}


async def process_due_giveaways(
    session_factory: Any,
    *,
    bot: Any = None,
    cache: Any = None,
) -> int:
    """Find expired active giveaways and execute their draws."""
    now = datetime.now(timezone.utc)
    drawn = 0
    async with session_factory() as session:
        due_ids = (
            await session.execute(
                select(ScheduledGiveaway.id).where(
                    ScheduledGiveaway.status == "active",
                    ScheduledGiveaway.ends_at <= now,
                )
            )
        ).scalars().all()
    for gid in due_ids:
        async with session_factory() as draw_sess:
            res = await draw_giveaway_winners(draw_sess, int(gid), force=False, bot=bot, cache=cache)
            if res.get("ok"):
                drawn += 1
    return drawn


async def giveaway_sweep_loop(
    bot: Any,
    session_factory: Any,
    *,
    cache: Any = None,
    interval_seconds: int = 45,
) -> None:
    """Background worker periodically drawing overdue ScheduledGiveaways."""
    logger.info("Scheduled giveaway sweep loop started (interval=%ss)", interval_seconds)
    while True:
        try:
            await process_due_giveaways(session_factory, bot=bot, cache=cache)
            from bot.services.promotions import auto_disable_expired_promotions

            async with session_factory() as promo_sess:
                await auto_disable_expired_promotions(promo_sess, cache=cache)
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.warning("Giveaway sweep iteration error: %s", exc)
        try:
            await asyncio.sleep(interval_seconds)
        except asyncio.CancelledError:
            break
