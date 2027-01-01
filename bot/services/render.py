"""Centralized menu rendering services for user dashboards, services, and wallet."""
import logging
from typing import Any

from aiogram import Bot
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, fmt
from bot.db.repositories.service_repo import ServiceRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.locales.texts import t
from bot.services.menu import render_menu
from bot.services.service_display import fmt_duration, fmt_price, fmt_traffic, service_block

logger = logging.getLogger(__name__)


def classify_service_kind(service) -> str:
    """Classify a Service ORM object as 'traffic', 'time', or 'full' (SSOT)."""
    badge = str(getattr(service, "badge", "") or "").strip().lower()
    dur = int(getattr(service, "duration_days", 0) or 0)
    traf = int(getattr(service, "traffic_gb", 0) or 0)
    if (traf > 0 and dur == 0 and badge != "time") or (badge == "traffic" and dur == 0):
        return "traffic"
    if (dur > 0 and traf == 0 and badge != "traffic") or (badge == "time" and traf == 0):
        return "time"
    return "full"


async def _filter_allowed_services(
    session: AsyncSession,
    telegram_id: int,
    *,
    renew_account_id: str | None = None,
    remnawave: Any = None,
) -> tuple[list, bool]:
    """Return (allowed_services, has_active_account) with strict active-sub & squad checks."""
    from bot.services.purchases import filter_active_panel_users

    active_squad_uuids: set[str] = set()
    has_active_account = False
    if remnawave:
        try:
            accounts = await remnawave.get_users_by_telegram_id(telegram_id) or []
            target_accounts = (
                [a for a in accounts if str(a.get("id")) == str(renew_account_id)]
                if renew_account_id
                else accounts
            )
            active_accounts = filter_active_panel_users(target_accounts)
            for acc in active_accounts:
                has_active_account = True
                raw_sqs = (
                    acc.get("activeInternalSquads")
                    or acc.get("internalSquads")
                    or acc.get("squads")
                    or []
                )
                for sq in raw_sqs:
                    if isinstance(sq, dict):
                        uid = sq.get("uuid") or sq.get("id")
                        if uid:
                            active_squad_uuids.add(str(uid).strip().lower())
                    elif isinstance(sq, str):
                        active_squad_uuids.add(sq.strip().lower())
        except Exception as exc:
            logger.debug("Failed fetching user squads for services catalog: %s", exc)

    all_services = await ServiceRepository(session).list_active()
    allowed = []
    for s in all_services:
        kind = classify_service_kind(s)
        if kind in ("traffic", "time"):
            # Add-ons strictly require an active non-expired account and matching squad
            if not has_active_account or not s.squad_uuid:
                continue
            if str(s.squad_uuid).strip().lower() not in active_squad_uuids:
                continue
        allowed.append(s)
    return allowed, has_active_account


async def render_services_categories(
    bot: Bot,
    user,
    user_repo: UserRepository,
    session: AsyncSession,
    remnawave: Any = None,
    renew_account_id: str | None = None,
) -> None:
    """Render the Services category picker submenu (Full / Extra Traffic / Extra Time / Custom)."""
    lang = user.language or "fa"
    allowed, has_active_account = await _filter_allowed_services(
        session, user.telegram_id, renew_account_id=renew_account_id, remnawave=remnawave
    )
    full_count = sum(1 for s in allowed if classify_service_kind(s) == "full")
    traffic_count = sum(1 for s in allowed if classify_service_kind(s) == "traffic")
    time_count = sum(1 for s in allowed if classify_service_kind(s) == "time")

    cb_prefix = f"svc:rencat:{renew_account_id}:" if renew_account_id else "svc:cat:"
    kb = InlineKeyboardBuilder()
    full_label = (
        f"📦 بسته‌های کامل ({full_count})"
        if lang == "fa"
        else f"📦 Full Plans ({full_count})"
    )
    kb.button(text=full_label, callback_data=f"{cb_prefix}full")

    if has_active_account and traffic_count > 0:
        traf_label = (
            f"⚡ بسته‌های افزایش حجم ({traffic_count})"
            if lang == "fa"
            else f"⚡ Extra Traffic ({traffic_count})"
        )
        kb.button(text=traf_label, callback_data=f"{cb_prefix}traffic")

    if has_active_account and time_count > 0:
        time_label = (
            f"⏱ بسته‌های افزایش زمان ({time_count})"
            if lang == "fa"
            else f"⏱ Extra Time ({time_count})"
        )
        kb.button(text=time_label, callback_data=f"{cb_prefix}time")

    if not renew_account_id:
        try:
            from bot.services.app_settings import get_store_settings
            store_settings = await get_store_settings(session)
            if getattr(store_settings, "custom_plan_enabled", True):
                custom_btn_label = "🛠 ساخت بسته دلخواه (سفارشی)" if lang == "fa" else "🛠 Build Custom Plan"
                kb.button(text=custom_btn_label, callback_data="menu:custom_plan")
        except Exception:
            pass

    if renew_account_id:
        kb.button(text=t(lang, "btn_back"), callback_data=f"acc:view:{renew_account_id}")
    else:
        kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
    kb.adjust(1)

    if lang == "fa":
        addon_hint = (
            "\n\n💡 برای خرید بسته افزایش حجم یا زمان روی اشتراک فعلی، گزینه مربوطه را انتخاب کنید."
            if (has_active_account and (traffic_count > 0 or time_count > 0))
            else "\n\n💡 بسته‌های افزایش حجم و زمان فقط پس از داشتن اشتراک فعال نمایش داده می‌شوند."
        )
        text = f"🛍 <b>بخش سرویس‌ها</b>\n{SEPARATOR}\nلطفاً نوع بسته مورد نظر خود را انتخاب کنید:{addon_hint}"
    else:
        addon_hint = (
            "\n\n💡 Choose an add-on category to top up data or days on your active plan."
            if (has_active_account and (traffic_count > 0 or time_count > 0))
            else "\n\n💡 Extra traffic & time add-ons unlock once you have an active subscription."
        )
        text = f"🛍 <b>Services</b>\n{SEPARATOR}\nPlease select a plan category:{addon_hint}"

    await render_menu(bot, user, user_repo, text, kb.as_markup())


async def render_services(
    bot: Bot, user, user_repo: UserRepository, session: AsyncSession,
    renew_account_id: str | None = None,
    remnawave: Any = None,
    category: str | None = None,
) -> None:
    """Render the active services catalog keyboard and balance status with squad-aware filtering."""
    lang = user.language or "fa"
    allowed, _has_active_account = await _filter_allowed_services(
        session,
        user.telegram_id,
        renew_account_id=renew_account_id,
        remnawave=remnawave,
    )
    norm_cat = (category or "").strip().lower()
    services = (
        [s for s in allowed if classify_service_kind(s) == norm_cat]
        if norm_cat in ("full", "traffic", "time")
        else allowed
    )
    wallet = await WalletRepository(session).get_wallet(user.telegram_id)
    balance = wallet.balance

    title_map = {
        "full": "📦 <b>بسته‌های کامل</b>" if lang == "fa" else "📦 <b>Full Plans</b>",
        "traffic": "⚡ <b>بسته‌های افزایش حجم</b>" if lang == "fa" else "⚡ <b>Extra Traffic Add-ons</b>",
        "time": "⏱ <b>بسته‌های افزایش زمان</b>" if lang == "fa" else "⏱ <b>Extra Time Add-ons</b>",
    }
    lines = [title_map.get(norm_cat, t(lang, "services_title")), SEPARATOR]
    if not services:
        lines.append(t(lang, "services_active_empty"))
    else:
        for i, service in enumerate(services, start=1):
            lines.append(f"{i}) {service_block(service, lang)}")
            if i < len(services):
                lines.append("")
        lines.append(SEPARATOR)
        lines.append(t(lang, "services_policy_hint"))

    kb = InlineKeyboardBuilder()
    for service in services:
        indicator = "✅" if balance >= service.price else "❌"
        cb = (
            f"svc:buya:{service.id}:{renew_account_id}"
            if renew_account_id
            else f"svc:view:{service.id}"
        )
        if service.traffic_gb == 0 and service.duration_days > 0:
            spec_str = fmt_duration(service.duration_days, lang)
        else:
            spec_str = fmt_traffic(service.traffic_gb, lang)
        price_raw = f"{fmt_price(service.price)} {t(lang, 'svc_currency')}"
        price_str = f"\u2067{price_raw}\u2069" if lang == "fa" else price_raw
        kb.button(
            text=f"{service.name} — {spec_str} — {price_str} - {indicator}",
            callback_data=cb,
        )

    if not renew_account_id and norm_cat != "traffic" and norm_cat != "time":
        try:
            from bot.services.app_settings import get_store_settings
            store_settings = await get_store_settings(session)
            if getattr(store_settings, "custom_plan_enabled", True):
                custom_btn_label = "🛠 ساخت بسته دلخواه (سفارشی)" if lang == "fa" else "🛠 Build Custom Plan"
                kb.button(text=custom_btn_label, callback_data="menu:custom_plan")
        except Exception:
            pass

    if norm_cat in ("full", "traffic", "time"):
        back_cb = f"svc:renacc:{renew_account_id}" if renew_account_id else "menu:services"
        kb.button(text=t(lang, "btn_back"), callback_data=back_cb)
    else:
        kb.button(text=t(lang, "btn_back_to_menu"), callback_data="nav:main_menu")
    kb.adjust(1)

    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())


async def render_wallet(
    bot: Bot, user, user_repo: UserRepository, wallet_repo: WalletRepository, lang: str,
) -> None:
    """Render user wallet balance and options."""
    wallet = await wallet_repo.get_wallet(user.telegram_id)
    pending = await wallet_repo.pending_count(user.telegram_id)

    lines = [
        t(lang, "wallet_title"),
        SEPARATOR,
        t(lang, "wallet_balance", balance=fmt(wallet.balance)),
    ]
    if pending:
        lines.append(t(lang, "wallet_pending", count=pending))

    kb = InlineKeyboardBuilder()
    if lang == "fa":
        kb.button(text=t(lang, "btn_topup_history"), callback_data="wallet:history")
        kb.button(text=t(lang, "btn_topup"), callback_data="wallet:topup")
    else:
        kb.button(text=t(lang, "btn_topup"), callback_data="wallet:topup")
        kb.button(text=t(lang, "btn_topup_history"), callback_data="wallet:history")

    menu_label = "🏠 منوی اصلی" if lang == "fa" else "🏠 Main Menu"
    kb.button(text=menu_label, callback_data="nav:main_menu")
    kb.adjust(2, 1)

    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())


_render_services = render_services
_render_wallet = render_wallet
