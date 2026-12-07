"""Admin panel: dashboard entry and admin navigation."""
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, WebAppInfo
from aiogram.utils.keyboard import InlineKeyboardBuilder

from bot.common import SEPARATOR, is_admin, parse_int
from bot.config import get_settings
from bot.db.repositories.service_repo import ServiceRepository
from bot.db.repositories.user_repo import UserRepository
from bot.handlers.admin_extended import router as extended_router
from bot.handlers.admin_services_mgmt import (
    ADMIN_EMOJI,
    EDIT_FIELDS,
    FIELD_TO_COLUMN,
    STRATEGY_KEYS,
    _cancel_kb,
    _render_admin_services,
    _render_service_detail,
    add_service_start,
    admin_cancel,
    admin_services,
    create_description,
    create_duration,
    create_hwid,
    create_name,
    create_price,
    create_squad,
    create_strategy_pick,
    create_traffic,
    delete_service_confirm,
    delete_service_do,
    edit_service_field,
    edit_service_pick,
    edit_value_save,
    service_view_detail,
    toggle_service,
)
from bot.handlers.admin_services_mgmt import (
    router as services_router,
)
from bot.locales.texts import t
from bot.services.menu import render_menu
from bot.services.rbac import get_effective_admin_role, has_admin_permission, is_admin_or_subadmin

logger = logging.getLogger(__name__)

router = Router(name="admin")
router.include_router(services_router)
router.include_router(extended_router)

_is_admin = is_admin
_parse_int = parse_int


def _resolve_admin_tma_url(clear_cache: bool = False) -> str:
    """Resolve and cache-bust the Admin WebApp URL from WEB_APP_URL."""
    from bot.web.server import build_versioned_tma_url

    if clear_cache:
        try:
            get_settings.cache_clear()
        except Exception:
            pass
    settings = get_settings()
    web_app_url = str(getattr(settings, "WEB_APP_URL", "") or "").strip()
    if not web_app_url and not clear_cache:
        try:
            get_settings.cache_clear()
            settings = get_settings()
            web_app_url = str(getattr(settings, "WEB_APP_URL", "") or "").strip()
        except Exception:
            pass
    return build_versioned_tma_url(web_app_url, "/admin")


@router.callback_query(F.data == "menu:admin")
async def admin_panel(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, state: FSMContext, session=None
):
    cache = getattr(bot, "cache", None)
    role = await get_effective_admin_role(call.from_user.id, session=session, cache=cache)
    if not role:
        await call.answer(t(call.from_user.language_code, "not_authorized"), show_alert=True)
        return
    await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    # (right_btn_in_fa, left_btn_in_fa) pairs filtered dynamically by RBAC role
    button_rows = [
        (("btn_dashboard", "adm:dash", "overview"), ("btn_manage_users", "adm:users", "users_read")),
        (("btn_sales_report", "adm:sales", "topups"), ("btn_manage_services", "adm:services", "plans")),
        (("btn_admin_coupons", "adm:coupons", "coupons"), ("btn_admin_orders", "adm:orders", "topups")),
        (("btn_admin_growth", "adm:growth", "campaigns"), ("btn_admin_tickets", "adm:tickets", "tickets")),
        (("btn_store_settings", "adm:settings", "superadmin_only"), ("btn_broadcast", "adm:broadcast", "campaigns")),
        (("btn_backup_db", "adm:backup", "superadmin_only"), ("btn_nodes_monitor", "adm:nodes", "superadmin_only")),
        (("btn_admin_health", "adm:health", "superadmin_only"), ("btn_admin_tools", "adm:ext_tools", "logs")),
    ]
    kb = InlineKeyboardBuilder()
    grid_counts: list[int] = []
    visible_buttons: list[tuple[str, str]] = []
    for right_spec, left_spec in button_rows:
        row_items: list[tuple[str, str]] = []
        ordered = (left_spec, right_spec) if lang == "fa" else (right_spec, left_spec)
        for text_key, cb_data, scope in ordered:
            if has_admin_permission(role, scope):
                row_items.append((t(lang, text_key), cb_data))
        if row_items:
            visible_buttons.extend(row_items)

    # Pack into 2-column rows for clean layout
    for i in range(0, len(visible_buttons), 2):
        chunk = visible_buttons[i : i + 2]
        for label, cb_data in chunk:
            kb.button(text=label, callback_data=cb_data)
        grid_counts.append(len(chunk))

    # Admin Web Panel
    admin_tma_url = _resolve_admin_tma_url()
    tma_btn_text = "👑 پنل مدیریت" if lang == "fa" else "👑 Admin Panel"

    if admin_tma_url:
        kb.button(text=tma_btn_text, web_app=WebAppInfo(url=admin_tma_url))
    else:
        kb.button(text=tma_btn_text, callback_data="adm:tma:nourl")
    grid_counts.append(1)

    # Main Menu
    kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
    grid_counts.append(1)
    kb.adjust(*grid_counts)

    await render_menu(
        bot, user, user_repo,
        f"{t(lang, 'admin_panel_title')}\n{SEPARATOR}\n{t(lang, 'admin_panel_hint')}",
        kb.as_markup(),
    )
    await call.answer()


@router.callback_query(F.data == "adm:tma:nourl")
async def admin_tma_nourl(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    state: FSMContext,
    session=None,
):
    """Fallback handler: if URL is configured, send direct link & refresh menu."""
    if not await is_admin_or_subadmin(
        call.from_user.id,
        session=session,
        cache=getattr(bot, "cache", None),
    ):
        await call.answer()
        return

    admin_tma_url = _resolve_admin_tma_url(clear_cache=True)

    if admin_tma_url:
        from aiogram.utils.keyboard import InlineKeyboardBuilder
        kb = InlineKeyboardBuilder()
        kb.button(text="🚀 ورود به پنل مدیریت", web_app=WebAppInfo(url=admin_tma_url))
        await call.message.answer(
            "🔐 <b>لینک ورود به پنل مدیریت:</b>\n\n"
            f"🔗 آدرس: <code>{admin_tma_url}</code>\n\n"
            "جهت ورود، روی دکمه زیر کلیک فرمایید:",
            reply_markup=kb.as_markup(),
        )
        try:
            await admin_panel(call, bot, user_repo, state)
        except Exception:
            pass
        await call.answer()
        return

    await call.answer(
        "⚠️ لطفاً ابتدا آدرس اینترنتی WEB_APP_URL را با پروتکل https در فایل .env تنظیم فرمایید.",
        show_alert=True,
    )


__all__ = [
    "router",
    "_is_admin",
    "_parse_int",
    "EDIT_FIELDS",
    "FIELD_TO_COLUMN",
    "ADMIN_EMOJI",
    "STRATEGY_KEYS",
    "ServiceRepository",
    "render_menu",
    "_render_admin_services",
    "_render_service_detail",
    "_cancel_kb",
    "admin_panel",
    "admin_services",
    "service_view_detail",
    "admin_cancel",
    "add_service_start",
    "create_name",
    "create_price",
    "create_duration",
    "create_traffic",
    "create_strategy_pick",
    "create_hwid",
    "create_squad",
    "create_description",
    "edit_service_pick",
    "edit_service_field",
    "edit_value_save",
    "toggle_service",
    "delete_service_confirm",
    "delete_service_do",
    "admin_tma_nourl",
]
