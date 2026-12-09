"""Extended Bot Admin panels: Health & Reconcile, Growth/Promos/Giveaways, Support Tickets & Tools."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, admin_thread_kwargs, authorize_callback, is_admin
from bot.config import get_settings
from bot.db.models import CryptoInvoice, User
from bot.db.repositories.admin_log_repo import AdminLogRepository
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.db.repositories.coupon_repo import CouponRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.app_settings import get_store_settings
from bot.services.menu import render_menu
from bot.services.promotions import get_active_flash_sale, get_active_wallet_bonus
from bot.services.rbac import get_effective_admin_role, has_admin_permission
from bot.services.remnawave import RemnawaveClient
from bot.states.admin import AdminExtendedStates
from bot.web.cache import invalidate_settings_cache

logger = logging.getLogger(__name__)
router = Router(name="admin_extended")


def _fmt_iso_left(ends_at: str | None, lang: str) -> str:
    if not ends_at:
        return "نامحدود" if lang == "fa" else "No expiry"
    try:
        dt = datetime.fromisoformat(str(ends_at).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        hrs = max(0.0, (dt - datetime.now(timezone.utc)).total_seconds() / 3600)
        return f"{hrs:.1f}h"
    except Exception:
        return "—"


async def _require_msg_scope(
    message: Message, session: AsyncSession, bot: Bot, scope: str, state: FSMContext
) -> bool:
    role = await get_effective_admin_role(
        message.from_user.id, session=session, cache=getattr(bot, "cache", None)
    )
    if not role or not has_admin_permission(role, scope):
        if not is_admin(message.from_user.id):
            await state.clear()
            return False
    return True


_BG_MAINT_TASKS: set[asyncio.Task] = set()


def _spawn_maint_notify_task(bot: Bot, notice_cfg: dict) -> None:
    if getattr(bot, "session_factory", None) is None:
        return
    from bot.services.promotions import notify_squad_maintenance_to_users

    task = asyncio.create_task(
        notify_squad_maintenance_to_users(
            bot,
            bot.session_factory,
            notice_cfg,
            web_app_url=str(getattr(get_settings(), "WEB_APP_URL", "") or "").strip(),
        )
    )
    _BG_MAINT_TASKS.add(task)
    task.add_done_callback(_BG_MAINT_TASKS.discard)


def _back_btn_kb(lang: str, callback_data: str = "adm:growth") -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_back"), callback_data=callback_data)
    kb.adjust(1)
    return kb


# --------------------------------------------------------------------------- #
# 1. System Health & Manual Reconcile
# --------------------------------------------------------------------------- #
@router.callback_query(F.data == "adm:health")
async def admin_system_health_view(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    remnawave: RemnawaveClient,
):
    if not await authorize_callback(call, "superadmin_only", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"

    from bot.services.system_health import collect_system_health

    health = await collect_system_health(
        session,
        remnawave,
        cache=getattr(bot, "cache", None),
        settings=get_settings(),
        force_refresh=True,
    )
    db_info = health.get("db") or {}
    red_info = health.get("redis") or {}
    rem_info = health.get("remnawave") or {}
    rec_info = health.get("reconciliation") or {}
    watchers = health.get("watchers") or {}

    db_badge = "🟢" if db_info.get("ok") else "🔴"
    red_badge = "🟢" if red_info.get("status") != "error" else "🔴"
    rem_badge = "🟢" if rem_info.get("healthy") else "🔴"
    w_lines = []
    for k, v in watchers.items():
        st = v.get("status") if isinstance(v, dict) else "unknown"
        w_lines.append(f"   • <code>{escape(str(k))}</code>: {'🟢' if st == 'ok' else '🟡'} {escape(str(st))}")

    txt = (
        f"🩺 <b>{'پایش سلامت سیستم و سرویس‌ها' if lang == 'fa' else 'System Health Monitor'}</b>\n{SEPARATOR}\n"
        f"{db_badge} <b>Database:</b> latency <code>{db_info.get('latency_ms', '—')} ms</code>\n"
        f"{red_badge} <b>Redis:</b> <code>{escape(str(red_info.get('status', '—')))}</code>\n"
        f"{rem_badge} <b>Remnawave Panel:</b> <code>{rem_info.get('nodes_online', 0)}/{rem_info.get('nodes_total', 0)}</code> nodes online\n"
        f"⚠️ <b>Mismatches / Stale:</b> orders=<code>{rec_info.get('stale_pending_orders', 0)}</code> | "
        f"crypto=<code>{rec_info.get('stalled_crypto_invoices', 0)}</code> | "
        f"card=<code>{rec_info.get('stalled_card_invoices', 0)}</code>\n"
        + ("\n<b>Workers:</b>\n" + "\n".join(w_lines) if w_lines else "")
    )
    kb = InlineKeyboardBuilder()
    kb.button(
        text="🔄 آشتی و همگام‌سازی خودکار (Reconcile)" if lang == "fa" else "🔄 Run Reconcile Now",
        callback_data="adm:reconcile",
    )
    kb.button(text="🔄 بروزرسانی" if lang == "fa" else "🔄 Refresh", callback_data="adm:health")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:admin")
    kb.adjust(1, 2)
    await render_menu(bot, user, user_repo, txt, kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "adm:reconcile")
async def admin_reconcile_trigger(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    remnawave: RemnawaveClient,
    session_factory=None,
):
    if not await authorize_callback(call, "superadmin_only", session=session, bot=bot, sync_check=is_admin):
        return
    sf = session_factory or getattr(bot, "session_factory", None)
    if sf is None:
        await call.answer("SessionFactory در دسترس نیست.", show_alert=True)
        return
    from bot.services.reconcile import run_reconcile

    closed_count = await run_reconcile(bot, sf, remnawave=remnawave)
    await AdminLogRepository(session).log(call.from_user.id, "setting", detail=f"manual_reconcile={closed_count}")
    await call.answer(f"✅ آشتی انجام شد ({closed_count} مورد اصلاح شد).", show_alert=True)
    await admin_system_health_view(call, bot, user_repo, session, remnawave)


# --------------------------------------------------------------------------- #
# 2. Growth & Promos Control Center (Flash Sale, Happy Hour, Squad Maint, Batch Vouchers)
# --------------------------------------------------------------------------- #
@router.callback_query(F.data == "adm:growth")
async def admin_growth_menu(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    store = await get_store_settings(session)
    flash = get_active_flash_sale(store)
    hh = get_active_wallet_bonus(store)

    try:
        sm = json.loads(getattr(store, "squad_maintenance_json", "") or "{}")
    except Exception:
        sm = {}
    sm_on = bool(isinstance(sm, dict) and sm.get("enabled"))
    sm_targets = sm.get("squad_uuids") or [] if isinstance(sm, dict) else []

    flash_txt = f"✅ {flash['discount_percent']}% (تا {_fmt_iso_left(flash.get('ends_at'), lang)})" if flash.get("active") else "❌ غیرفعال"
    hh_txt = f"✅ +{hh['percent']}% (تا {_fmt_iso_left(hh.get('ends_at'), lang)})" if hh.get("active") else "❌ غیرفعال"
    sm_txt = f"⚠️ فعال ({len(sm_targets)} هدف)" if sm_on else "❌ غیرفعال"

    txt = (
        f"🚀 <b>{'مرکز رشد، کمپین و قرعه‌کشی' if lang == 'fa' else 'Growth & Promotions'}</b>\n{SEPARATOR}\n"
        f"⚡ <b>فروش ویژه (Flash Sale):</b> {flash_txt}\n"
        f"💸 <b>ساعت طلایی شارژ (Happy Hour):</b> {hh_txt}\n"
        f"🚧 <b>بنر نگهداری اسکواد:</b> {sm_txt}\n"
    )

    kb = InlineKeyboardBuilder()
    kb.button(
        text=f"⚡ فروش ویژه {'✅' if store.flash_sale_enabled else '❌'}",
        callback_data="adm:gr:tgl_flash",
    )
    kb.button(text="⚙️ تنظیم فروش ویژه", callback_data="adm:gr:cfg_flash")
    kb.button(
        text=f"💸 ساعت طلایی {'✅' if store.wallet_bonus_enabled else '❌'}",
        callback_data="adm:gr:tgl_hh",
    )
    kb.button(text="⚙️ تنظیم ساعت طلایی", callback_data="adm:gr:cfg_hh")
    kb.button(
        text=f"🚧 بنر نگهداری {'✅' if sm_on else '❌'}",
        callback_data="adm:gr:tgl_sqmaint",
    )
    kb.button(text="📝 ویرایش بنر نگهداری", callback_data="adm:gr:cfg_sqmaint")
    kb.button(text="🎁 قرعه‌کشی‌ها (Giveaways)", callback_data="adm:giveaways")
    kb.button(text="🎟 تولید دسته‌ای کارت هدیه", callback_data="adm:vouchers:batch")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:admin")
    kb.adjust(2, 2, 2, 1, 1, 1)
    await render_menu(bot, user, user_repo, txt, kb.as_markup())
    await call.answer()


async def _save_app_settings_kv(session: AsyncSession, bot: Bot, pairs: dict[str, str]) -> None:
    repo = AppSettingRepository(session)
    for k, v in pairs.items():
        await repo.set(k, str(v))
    await session.commit()
    await invalidate_settings_cache(getattr(bot, "cache", None))


@router.callback_query(F.data == "adm:gr:tgl_flash")
async def admin_toggle_flash_sale(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    store = await get_store_settings(session)
    new_val = not bool(store.flash_sale_enabled)
    await _save_app_settings_kv(session, bot, {"flash_sale_enabled": "1" if new_val else "0"})
    await call.answer(f"فروش ویژه {'فعال' if new_val else 'غیرفعال'} شد.", show_alert=False)
    await admin_growth_menu(call, bot, user_repo, session)


@router.callback_query(F.data == "adm:gr:tgl_hh")
async def admin_toggle_happy_hour(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    store = await get_store_settings(session)
    new_val = not bool(store.wallet_bonus_enabled)
    await _save_app_settings_kv(session, bot, {"wallet_bonus_enabled": "1" if new_val else "0"})
    await call.answer(f"ساعت طلایی شارژ {'فعال' if new_val else 'غیرفعال'} شد.", show_alert=False)
    await admin_growth_menu(call, bot, user_repo, session)


@router.callback_query(F.data == "adm:gr:tgl_sqmaint")
async def admin_toggle_sqmaint(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    store = await get_store_settings(session)
    try:
        sm = json.loads(getattr(store, "squad_maintenance_json", "") or "{}")
    except Exception:
        sm = {}
    if not isinstance(sm, dict):
        sm = {}
    sm["enabled"] = not bool(sm.get("enabled"))
    if not sm.get("squad_uuids"):
        sm["squad_uuids"] = ["*"]
    await _save_app_settings_kv(session, bot, {"squad_maintenance_json": json.dumps(sm, ensure_ascii=False)})
    if sm.get("enabled"):
        _spawn_maint_notify_task(bot, sm)
    await call.answer(f"بنر نگهداری {'فعال' if sm['enabled'] else 'غیرفعال'} شد.", show_alert=False)
    await admin_growth_menu(call, bot, user_repo, session)


@router.callback_query(F.data == "adm:gr:cfg_flash")
async def admin_cfg_flash_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.growth_flash_value)
    await render_menu(
        bot, user, user_repo,
        "⚡ <b>تنظیم فروش ویژه</b>\n\nفرمت ورودی را ارسال کنید:\n<code>درصد ساعت حداقل_حجم</code>\nمثال: <code>20 6 30</code> (20% تخفیف به مدت 6 ساعت برای بسته‌های 30GB+):",
        _back_btn_kb(user.language or "fa").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.growth_flash_value)
async def admin_cfg_flash_save(message: Message, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "campaigns", state):
        return
    parts = (message.text or "").strip().split()
    try:
        pct = min(80, max(1, int(parts[0])))
        hrs = float(parts[1]) if len(parts) > 1 else 6.0
        min_gb = max(0, int(parts[2])) if len(parts) > 2 else 0
    except Exception:
        await message.answer("❌ فرمت نامعتبر است؛ مثال صحیح: <code>20 6 30</code>", parse_mode="HTML")
        return
    ends_iso = (datetime.now(timezone.utc) + timedelta(hours=max(0.25, min(720.0, hrs)))).isoformat() if hrs > 0 else ""
    await _save_app_settings_kv(session, bot, {
        "flash_sale_enabled": "1",
        "flash_sale_discount_pct": str(pct),
        "flash_sale_min_gb": str(min_gb),
        "flash_sale_ends_at": ends_iso,
    })
    await state.clear()
    await message.answer(f"✅ فروش ویژه با <b>{pct}%</b> تخفیف فعال و ذخیره شد.", parse_mode="HTML")


@router.callback_query(F.data == "adm:gr:cfg_hh")
async def admin_cfg_hh_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.growth_hh_value)
    await render_menu(
        bot, user, user_repo,
        "💸 <b>تنظیم ساعت طلایی شارژ کیف پول</b>\n\nفرمت ورودی را ارسال کنید:\n<code>درصد ساعت حداقل_تومان</code>\nمثال: <code>15 3 100000</code> (+15% بونوس به مدت 3 ساعت برای شارژ 100 هزار+):",
        _back_btn_kb(user.language or "fa").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.growth_hh_value)
async def admin_cfg_hh_save(message: Message, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "campaigns", state):
        return
    parts = (message.text or "").strip().split()
    try:
        pct = min(50, max(1, int(parts[0])))
        hrs = float(parts[1]) if len(parts) > 1 else 3.0
        min_amt = max(0, int(parts[2])) if len(parts) > 2 else 0
    except Exception:
        await message.answer("❌ فرمت نامعتبر است؛ مثال صحیح: <code>15 3 100000</code>", parse_mode="HTML")
        return
    ends_iso = (datetime.now(timezone.utc) + timedelta(hours=max(0.25, min(720.0, hrs)))).isoformat() if hrs > 0 else ""
    await _save_app_settings_kv(session, bot, {
        "wallet_bonus_enabled": "1",
        "wallet_bonus_percent": str(pct),
        "wallet_bonus_min_amount": str(min_amt),
        "wallet_bonus_ends_at": ends_iso,
    })
    await state.clear()
    await message.answer(f"✅ ساعت طلایی شارژ با <b>+{pct}%</b> بونوس فعال شد.", parse_mode="HTML")


@router.callback_query(F.data == "adm:gr:cfg_sqmaint")
async def admin_cfg_sqmaint_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.growth_squad_msg)
    await render_menu(
        bot, user, user_repo,
        "🚧 <b>متن بنر نگهداری سرورها</b>\n\nپیام اطلاعیه نگهداری را ارسال کنید (اگر می‌خواهید برای همه نمایش داده شود بنویسید، وگرنه در خط اول پیشوند <code>*</code> یا نام عادی پیام را بفرستید):",
        _back_btn_kb(user.language or "fa").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.growth_squad_msg)
async def admin_cfg_sqmaint_save(message: Message, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "campaigns", state):
        return
    txt_msg = (message.text or "").strip()[:300]
    if not txt_msg:
        return
    store = await get_store_settings(session)
    try:
        sm = json.loads(getattr(store, "squad_maintenance_json", "") or "{}")
    except Exception:
        sm = {}
    if not isinstance(sm, dict):
        sm = {}
    sm["enabled"] = True
    sm["message"] = txt_msg
    if not sm.get("squad_uuids"):
        sm["squad_uuids"] = ["*"]
    await _save_app_settings_kv(session, bot, {"squad_maintenance_json": json.dumps(sm, ensure_ascii=False)})
    _spawn_maint_notify_task(bot, sm)
    await state.clear()
    await message.answer("✅ بنر نگهداری ذخیره و فعال شد و اطلاعیه به کاربران ارسال گردید.")


# --------------------------------------------------------------------------- #
# 3. Scheduled Giveaways & Batch Vouchers
# --------------------------------------------------------------------------- #
@router.callback_query(F.data == "adm:giveaways")
async def admin_giveaways_list(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    from bot.services.giveaway_service import format_giveaway_winners_text, list_giveaways

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    items = await list_giveaways(session, active_only=False, lang=lang, limit=8)

    lines = [f"🎁 <b>{'مدیریت قرعه‌کشی‌ها' if lang == 'fa' else 'Giveaways'}</b>", SEPARATOR]
    kb = InlineKeyboardBuilder()
    counts: list[int] = []
    kb.button(text="➕ ساخت قرعه‌کشی جدید", callback_data="adm:gw_new")
    counts.append(1)

    if not items:
        lines.append("هیچ قرعه‌کشی ثبت نشده است." if lang == "fa" else "No giveaways found.")
    else:
        for g in items:
            st = "✅ فعال" if g["status"] == "active" else ("🏆 پایان‌یافته" if g["status"] == "completed" else f"({g['status']})")
            lines.append(
                f"• <b>{escape(g['title'])}</b> [{st}] — 👥 {g['entries_count']} | 🏆 {g['max_winners']}"
            )
            if g.get("winners"):
                lines.append(format_giveaway_winners_text(g["winners"], lang=lang, html_mode=True))
            if g["status"] == "active":
                kb.button(text=f"🎲 قرعه‌کشی #{g['id']}", callback_data=f"adm:gw_draw:{g['id']}")
                kb.button(text=f"❌ لغو #{g['id']}", callback_data=f"adm:gw_cancel:{g['id']}")
                counts.append(2)

    kb.button(text=t(lang, "btn_back"), callback_data="adm:growth")
    counts.append(1)
    kb.adjust(*counts)
    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "adm:gw_new")
async def admin_giveaway_create_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.giveaway_title)
    await render_menu(
        bot, user, user_repo,
        "🎁 <b>ساخت قرعه‌کشی سریع</b>\n\nعنوان + جزئیات را در یک خط یا صرفاً عنوان را بفرستید:\n"
        "فرمت اختیاری تک‌خطی: <code>عنوان | نوع(ticket/wallet) | مقدار | برندگان | ساعت</code>\n"
        "مثال: <code>قرعه‌کشی آخر هفته | wallet | 50000 | 3 | 24</code>",
        _back_btn_kb(user.language or "fa", "adm:giveaways").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.giveaway_title)
async def admin_giveaway_create_finish(message: Message, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "campaigns", state):
        return
    raw = (message.text or "").strip()
    if not raw:
        return
    from bot.services.giveaway_service import create_giveaway

    segs = [s.strip() for s in raw.split("|")]
    title = segs[0]
    raw_kind = segs[1].lower() if len(segs) > 1 else "spin_ticket"
    p_type = "wallet_credit" if "wal" in raw_kind or "تومان" in raw_kind else "spin_ticket"
    p_val = int(segs[2]) if len(segs) > 2 and segs[2].isdigit() else (50_000 if p_type == "wallet_credit" else 3)
    winners = int(segs[3]) if len(segs) > 3 and segs[3].isdigit() else 1
    hours = float(segs[4]) if len(segs) > 4 else 24.0

    res = await create_giveaway(
        session,
        title=title,
        prize_type=p_type,
        prize_value=p_val,
        max_winners=winners,
        duration_hours=hours,
        created_by_id=message.from_user.id,
    )
    if not res.get("ok"):
        await message.answer(f"❌ {escape(str(res.get('message') or 'خطا'))}", parse_mode="HTML")
        return
    await state.clear()
    gw = res["giveaway"]
    await message.answer(f"✅ قرعه‌کشی «<b>{escape(gw['title'])}</b>» ساخته شد! کد: <code>{gw['code']}</code>", parse_mode="HTML")


@router.callback_query(F.data.startswith("adm:gw_draw:"))
async def admin_giveaway_draw_now(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    gid = int((call.data or "").split(":")[-1])
    from bot.services.giveaway_service import draw_giveaway_winners

    res = await draw_giveaway_winners(session, gid, force=True, bot=bot, cache=getattr(bot, "cache", None))
    if not res.get("ok"):
        await call.answer(str(res.get("message") or "خطا در قرعه‌کشی"), show_alert=True)
        return
    await call.answer(f"✅ قرعه‌کشی با {len(res.get('winners') or [])} برنده انجام شد!", show_alert=True)
    await admin_giveaways_list(call, bot, user_repo, session)


@router.callback_query(F.data.startswith("adm:gw_cancel:"))
async def admin_giveaway_cancel_now(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "campaigns", session=session, bot=bot, sync_check=is_admin):
        return
    gid = int((call.data or "").split(":")[-1])
    from bot.services.giveaway_service import cancel_giveaway

    res = await cancel_giveaway(session, gid)
    await call.answer("✅ لغو شد." if res.get("ok") else str(res.get("message") or "خطا"), show_alert=True)
    await admin_giveaways_list(call, bot, user_repo, session)


@router.callback_query(F.data == "adm:vouchers:batch")
async def admin_batch_vouchers_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "coupons", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.batch_voucher_amount)
    await render_menu(
        bot, user, user_repo,
        "🎟 <b>تولید دسته‌ای کارت هدیه / ووچر شارژ</b>\n\nمبلغ و تعداد را ارسال کنید: <code>مبلغ_تومان تعداد</code>\nمثال: <code>100000 5</code>",
        _back_btn_kb(user.language or "fa").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.batch_voucher_amount)
async def admin_batch_vouchers_generate(message: Message, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "coupons", state):
        return
    parts = (message.text or "").strip().split()
    try:
        amt = int(parts[0])
        cnt = max(1, min(100, int(parts[1]) if len(parts) > 1 else 1))
        if amt <= 0:
            raise ValueError("amt<=0")
    except Exception:
        await message.answer("❌ مثال صحیح: <code>100000 5</code>", parse_mode="HTML")
        return
    codes = await CouponRepository(session).batch_generate_vouchers(count=cnt, amount=amt, prefix="GIFT-")
    await AdminLogRepository(session).log(message.from_user.id, "batch_vouchers", detail=f"{cnt}x{amt}")
    await state.clear()
    codes_block = "\n".join(codes[:40])
    await message.answer(
        f"✅ <b>{len(codes)} کارت شارژ ({amt:,} تومانی) ساخته شد:</b>\n<pre>{escape(codes_block)}</pre>",
        parse_mode="HTML",
    )


# --------------------------------------------------------------------------- #
# 4. Support Tickets Inbox & Direct Reply
# --------------------------------------------------------------------------- #
@router.callback_query(F.data == "adm:tickets")
async def admin_tickets_inbox(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "tickets", session=session, bot=bot, sync_check=is_admin):
        return
    from bot.services.support_chat import get_active_thread_ids

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    tids = await get_active_thread_ids(cache=getattr(bot, "cache", None), session=session)
    tids = tids[:12]

    kb = InlineKeyboardBuilder()
    counts: list[int] = []
    if tids:
        rows = (await session.execute(select(User).where(User.telegram_id.in_(tids)))).scalars().all()
        u_map = {int(u.telegram_id): u for u in rows}
        for tid in tids:
            u_obj = u_map.get(int(tid))
            label = (u_obj.full_name or u_obj.username or str(tid)) if u_obj else str(tid)
            kb.button(text=f"💬 {label[:24]} ({tid})", callback_data=f"adm:tkt:view:{tid}")
            counts.append(1)

    kb.button(text="🔄 بروزرسانی", callback_data="adm:tickets")
    kb.button(text=t(lang, "btn_back"), callback_data="menu:admin")
    counts.extend([1, 1])
    kb.adjust(*counts)

    txt = (
        f"💬 <b>{'تیکت‌ها و گفت‌وگوهای پشتیبانی' if lang == 'fa' else 'Support Tickets'}</b>\n{SEPARATOR}\n"
        + ("یک کاربر را برای مشاهده تاریخچه و ارسال پاسخ انتخاب کنید:" if tids else "در حال حاضر تیکت فعالی یافت نشد.")
    )
    await render_menu(bot, user, user_repo, txt, kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("adm:tkt:view:"))
async def admin_ticket_thread_view(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "tickets", session=session, bot=bot, sync_check=is_admin):
        return
    from bot.services.support_chat import get_support_messages

    tid = int((call.data or "").split(":")[-1])
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    msgs = await get_support_messages(tid, cache=getattr(bot, "cache", None), session=session)
    lines = [f"💬 <b>گفت‌وگو با کاربر <code>{tid}</code></b>", SEPARATOR]
    for m in msgs[-10:]:
        who = "👤 کاربر" if m.get("sender") == "user" else "🛡 ادمین"
        lines.append(f"{who}: {escape(str(m.get('text') or '')[:300])}")
    if not msgs:
        lines.append("پیامی ثبت نشده است.")

    kb = InlineKeyboardBuilder()
    kb.button(text="✍️ ارسال پاسخ", callback_data=f"adm:tkt:reply:{tid}")
    kb.button(text=t(user.language or "fa", "btn_back"), callback_data="adm:tickets")
    kb.adjust(1, 1)
    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("adm:tkt:reply:"))
async def admin_ticket_reply_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "tickets", session=session, bot=bot, sync_check=is_admin):
        return
    tid = int((call.data or "").split(":")[-1])
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.ticket_reply_text)
    await state.update_data(reply_target_tid=tid)
    await render_menu(
        bot, user, user_repo,
        f"✍️ متن پاسخ برای کاربر <code>{tid}</code> را ارسال کنید:",
        _back_btn_kb(user.language or "fa", f"adm:tkt:view:{tid}").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.ticket_reply_text)
async def admin_ticket_reply_send(message: Message, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "tickets", state):
        return
    reply_text = (message.text or "").strip()
    if not reply_text:
        return
    data = await state.get_data()
    tid = int(data.get("reply_target_tid") or 0)
    if not tid:
        await state.clear()
        return

    from bot.services.support_chat import append_support_message

    try:
        await bot.send_message(
            chat_id=tid,
            text=f"💬 <b>پاسخ پشتیبانی به پیام شما:</b>\n\n{escape(reply_text)}",
            parse_mode="HTML",
        )
    except Exception as exc:
        await message.answer(f"❌ ارسال پیام به کاربر ناموفق بود: {escape(str(exc))}", parse_mode="HTML")
        return

    await append_support_message(
        tid,
        sender="admin",
        text=reply_text,
        cache=getattr(bot, "cache", None),
        session_factory=getattr(bot, "session_factory", None),
    )
    await state.clear()
    await message.answer(f"✅ پاسخ به کاربر <code>{tid}</code> ارسال و ذخیره شد.", parse_mode="HTML")


# --------------------------------------------------------------------------- #
# 5. Advanced Tools Hub (Accounting CSV, Crypto Tx Inspector, SSL Health, Check-Host, Logs)
# --------------------------------------------------------------------------- #
@router.callback_query(F.data == "adm:ext_tools")
async def admin_ext_tools_hub(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    role = await get_effective_admin_role(call.from_user.id, session=session, cache=getattr(bot, "cache", None))
    if not role and not is_admin(call.from_user.id):
        await call.answer(t("fa", "not_authorized"), show_alert=True)
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language or "fa"
    eff_role = role or "superadmin"

    kb = InlineKeyboardBuilder()
    counts: list[int] = []
    if has_admin_permission(eff_role, "topups"):
        kb.button(text="🧾 خروجی حسابداری CSV", callback_data="adm:csv:menu")
        kb.button(text="🔍 استعلام هش کریپتو", callback_data="adm:txverify")
        counts.append(2)
    if has_admin_permission(eff_role, "superadmin_only"):
        kb.button(text="🔒 سلامت SSL دامنه‌ها", callback_data="adm:infra:ssl")
        kb.button(text="🌐 تست شبکه Check-Host", callback_data="adm:infra:checkhost")
        counts.append(2)
    if has_admin_permission(eff_role, "logs"):
        kb.button(text="📜 لاگ عملیات ادمین", callback_data="adm:logs")
        counts.append(1)

    kb.button(text=t(lang, "btn_back"), callback_data="menu:admin")
    counts.append(1)
    kb.adjust(*counts)
    await render_menu(
        bot, user, user_repo,
        f"🧰 <b>{'ابزارهای پیشرفته مدیریت' if lang == 'fa' else 'Advanced Admin Tools'}</b>\n{SEPARATOR}\n"
        "ابزار مورد نظر را انتخاب کنید:",
        kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data == "adm:csv:menu")
async def admin_csv_menu(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession):
    if not await authorize_callback(call, "topups", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    kb = InlineKeyboardBuilder()
    kb.button(text="📊 کل تراکنش‌ها (30 روز)", callback_data="adm:csv:dl:all")
    kb.button(text="📦 سفارش‌ها", callback_data="adm:csv:dl:orders")
    kb.button(text="💳 شارژها", callback_data="adm:csv:dl:topups")
    kb.button(text="💎 کریپتو", callback_data="adm:csv:dl:crypto")
    kb.button(text=t(user.language or "fa", "btn_back"), callback_data="adm:ext_tools")
    kb.adjust(2, 2, 1)
    await render_menu(bot, user, user_repo, "🧾 <b>نوع فایل حسابداری CSV را انتخاب کنید:</b>", kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("adm:csv:dl:"))
async def admin_csv_download(call: CallbackQuery, bot: Bot, session: AsyncSession):
    if not await authorize_callback(call, "topups", session=session, bot=bot, sync_check=is_admin):
        return
    from bot.services.accounting_export import build_accounting_csv

    kind = (call.data or "").split(":")[-1]
    csv_bytes, row_count = await build_accounting_csv(session, kind=kind, days=30)
    doc = BufferedInputFile(csv_bytes, filename=f"remnabot_{kind}_30d.csv")

    settings = get_settings()
    admin_chat_id = getattr(settings, "ADMIN_CHAT_ID", None)
    store = await get_store_settings(session)
    thread_kwargs = admin_thread_kwargs(store, settings, kind="reports") or admin_thread_kwargs(store, settings, kind="alerts")

    target_chat = admin_chat_id if (admin_chat_id and thread_kwargs) else call.from_user.id
    send_kw = thread_kwargs if (admin_chat_id and thread_kwargs) else {}
    await bot.send_document(
        chat_id=target_chat,
        document=doc,
        caption=f"🧾 گزارش حسابداری CSV ({kind} | {row_count} ردیف)",
        **send_kw,
    )
    await call.answer(f"✅ فایل CSV ({row_count} ردیف) ارسال شد.", show_alert=True)


@router.callback_query(F.data == "adm:txverify")
async def admin_tx_verify_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "topups", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.tx_verify_hash)
    await render_menu(
        bot, user, user_repo,
        "🔍 <b>بررسی و رهگیری تراکنش بلاکچین (TxID / Hash)</b>\n\nشناسه تراکنش (TxHash) را ارسال کنید:",
        _back_btn_kb(user.language or "fa", "adm:ext_tools").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.tx_verify_hash)
async def admin_tx_verify_inspect(message: Message, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "topups", state):
        return
    tx_id = (message.text or "").strip()
    if not tx_id:
        return
    from bot.services.crypto.tx_inspector import (
        _ton_hash_candidates,
        extract_tx_id_from_input,
        inspect_blockchain_transaction,
    )

    store = await get_store_settings(session)
    wallets = {k: str(getattr(store, f"{k.lower()}_wallet_address", "") or "").strip() for k in ("TON", "TRX", "POL", "BNB", "DOGE", "SOL", "XRP", "XLM")}
    rates = {k: int(getattr(store, f"{k.lower()}_rate_toman", 0) or 0) for k in wallets}
    res = await inspect_blockchain_transaction(tx_id=tx_id, network="auto", store_wallets=wallets, rates_toman=rates)
    await state.clear()
    if not res.get("ok"):
        await message.answer(f"❌ {escape(str(res.get('error') or 'تراکنش یافت نشد.'))}", parse_mode="HTML")
        return

    clean_tx_id, _ = extract_tx_id_from_input(tx_id)
    cands = {tx_id, clean_tx_id} | _ton_hash_candidates(clean_tx_id)
    if res.get("tx_hash"):
        cands |= _ton_hash_candidates(str(res["tx_hash"]))
    used = (await session.execute(select(CryptoInvoice).where(CryptoInvoice.tx_hash.in_([c for c in cands if c])).limit(1))).scalar_one_or_none()
    used_txt = f"⚠️ قبلاً در فاکتور #{used.id} (کاربر {used.telegram_id}) ثبت شده!" if used else "✅ قابل قبول (تکراری نیست)"
    await message.answer(
        f"🔍 <b>نتیجه استعلام تراکنش</b>\n{SEPARATOR}\n"
        f"🌐 شبکه: <code>{escape(str(res.get('network', '—')))}</code>\n"
        f"💰 مقدار: <b>{escape(str(res.get('amount', '—')))}</b>\n"
        f"🏦 تطابق با کیف پول فروشگاه: {'✅ بله' if res.get('matched_store_wallet') else '❌ خیر'}\n"
        f"📌 وضعیت استفاده در ربات: {used_txt}",
        parse_mode="HTML",
    )


@router.callback_query(F.data == "adm:infra:ssl")
async def admin_ssl_health_view(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, remnawave: RemnawaveClient
):
    if not await authorize_callback(call, "superadmin_only", session=session, bot=bot, sync_check=is_admin):
        return
    from bot.services.ssl_checker import check_domains_ssl, get_system_ssl_domains

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    domain_items = await get_system_ssl_domains(remnawave, session)
    results = await check_domains_ssl([d["domain"] for d in domain_items])
    lines = ["🔒 <b>وضعیت گواهی SSL دامنه‌ها</b>", SEPARATOR]
    for r in results[:12]:
        ok_icon = "🟢" if r.get("ok") else "🔴"
        days = r.get("days_left")
        days_txt = f"{days} روز مانده" if days is not None else str(r.get("error") or "نامشخص")
        lines.append(f"{ok_icon} <code>{escape(str(r.get('domain', '—')))}</code> — {escape(days_txt)}")
    if not results:
        lines.append("دامنه‌ای برای پایش SSL ثبت نشده است.")

    kb = InlineKeyboardBuilder()
    kb.button(text="🔄 بررسی مجدد", callback_data="adm:infra:ssl")
    kb.button(text=t(user.language or "fa", "btn_back"), callback_data="adm:ext_tools")
    kb.adjust(1, 1)
    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "adm:infra:checkhost")
async def admin_checkhost_start(call: CallbackQuery, bot: Bot, user_repo: UserRepository, session: AsyncSession, state: FSMContext):
    if not await authorize_callback(call, "superadmin_only", session=session, bot=bot, sync_check=is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    await state.set_state(AdminExtendedStates.checkhost_target)
    await render_menu(
        bot, user, user_repo,
        "🌐 <b>تست پینگ و دسترس‌پذیری (Check-Host)</b>\n\nآدرس IP یا دامنه را ارسال کنید (مثال: <code>1.1.1.1</code> یا <code>ping example.com</code>):",
        _back_btn_kb(user.language or "fa", "adm:ext_tools").as_markup(),
    )
    await call.answer()


@router.message(AdminExtendedStates.checkhost_target)
async def admin_checkhost_run(message: Message, bot: Bot, session: AsyncSession, state: FSMContext):
    if not await _require_msg_scope(message, session, bot, "superadmin_only", state):
        return
    raw = (message.text or "").strip().split()
    if not raw:
        return
    check_type = "ping"
    host = raw[0]
    if len(raw) >= 2 and raw[0].lower() in ("ping", "tcp", "http", "dns"):
        check_type = raw[0].lower()
        host = raw[1]
    from bot.web.admin_infra_tools import run_check_host_probe

    res = await run_check_host_probe(host, check_type)
    await state.clear()
    if not res.get("ok"):
        await message.answer(f"❌ {escape(str(res.get('error') or 'خطا'))}", parse_mode="HTML")
        return
    lines = [f"🌐 <b>نتیجه {escape(check_type.upper())} برای <code>{escape(res.get('host', host))}</code></b>", SEPARATOR]
    for item in (res.get("results") or [])[:10]:
        icon = "🟢" if item.get("ok") else "🔴"
        ms = f" ({item['ping_ms']} ms)" if item.get("ping_ms") is not None else ""
        lines.append(f"{icon} {escape(str(item.get('flag') or ''))} {escape(str(item.get('node_name') or 'Node'))}: {escape(str(item.get('status') or '—'))}{ms}")
    await message.answer("\n".join(lines), parse_mode="HTML")
