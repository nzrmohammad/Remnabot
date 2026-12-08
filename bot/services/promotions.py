"""Promotions engine: Flash Sale window pricing and Contextual Upgrade Upsell."""
from __future__ import annotations

import asyncio
import contextlib
import html
import logging
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime
from sqlalchemy import select

from bot.db.models import User
from bot.services.formatting import ltr_frag
from bot.services.loyalty import apply_loyalty_discount

logger = logging.getLogger(__name__)


def _parse_flash_end(raw: str | None, tz_name: str = "Asia/Tehran") -> datetime | None:
    text = str(raw or "").strip()
    if not text:
        return None
    norm = text.replace("Z", "+00:00").replace(" ", "T") if " " in text and "T" not in text else text.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(norm)
    except ValueError:
        return None
    if dt.tzinfo is None:
        try:
            dt = dt.replace(tzinfo=ZoneInfo(tz_name or "Asia/Tehran"))
        except Exception:
            dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_active_flash_sale(store_settings: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """Return active Flash Sale metadata after validating enable flag, discount %, and end timestamp."""
    enabled = bool(getattr(store_settings, "flash_sale_enabled", False))
    pct = min(max(int(getattr(store_settings, "flash_sale_discount_pct", 0) or 0), 0), 80)
    min_gb = max(0, int(getattr(store_settings, "flash_sale_min_gb", 0) or 0))
    title = str(getattr(store_settings, "flash_sale_title", "") or "").strip()
    tz_name = str(getattr(store_settings, "timezone", "Asia/Tehran") or "Asia/Tehran")
    ends_raw = str(getattr(store_settings, "flash_sale_ends_at", "") or "").strip()

    empty = {
        "active": False,
        "discount_percent": 0,
        "title": title,
        "ends_at": None,
        "seconds_left": None,
        "min_gb": min_gb,
    }
    if not enabled or pct <= 0:
        return empty

    current_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    ends_dt = _parse_flash_end(ends_raw, tz_name)
    seconds_left: int | None = None
    if ends_dt is not None:
        diff = int((ends_dt - current_utc).total_seconds())
        if diff <= 0:
            return empty
        seconds_left = diff

    return {
        "active": True,
        "discount_percent": pct,
        "title": title,
        "ends_at": ends_dt.isoformat() if ends_dt else None,
        "seconds_left": seconds_left,
        "min_gb": min_gb,
    }


def compute_effective_plan_pricing(
    base_price: int,
    traffic_gb: int,
    loyalty_percent: int,
    flash_sale: dict[str, Any] | None = None,
    *,
    coupon_discount: int = 0,
) -> dict[str, int]:
    """Unified SSOT pricing calculator stacking Loyalty/Reseller + Flash Sale + Coupon."""
    base = max(0, int(base_price or 0))
    gb = max(0, int(traffic_gb or 0))
    loy_amt, after_loyalty = apply_loyalty_discount(base, int(loyalty_percent or 0))

    flash_pct = 0
    if isinstance(flash_sale, dict) and flash_sale.get("active"):
        min_gb = max(0, int(flash_sale.get("min_gb") or 0))
        if gb >= min_gb:
            flash_pct = min(80, max(0, int(flash_sale.get("discount_percent") or 0)))

    flash_amt = int((after_loyalty * flash_pct) / 100) if flash_pct > 0 and after_loyalty > 0 else 0
    auto_discount = min(base, loy_amt + flash_amt)
    sale_price = max(0, base - auto_discount)

    coupon_amt = max(0, int(coupon_discount or 0))
    total_discount = min(base, auto_discount + coupon_amt)
    final_payable = max(0, base - total_discount)

    return {
        "original_price": base,
        "loyalty_discount_amount": loy_amt,
        "flash_discount_percent": flash_pct,
        "flash_discount_amount": flash_amt,
        "auto_discount_amount": auto_discount,
        "sale_price": sale_price,
        "coupon_discount_amount": coupon_amt,
        "total_discount_amount": total_discount,
        "final_payable": final_payable,
    }


def compute_contextual_upsell(
    active_sub: dict[str, Any] | None,
    plans: list[dict[str, Any]] | None = None,
    *,
    lang: str = "fa",
) -> dict[str, Any] | None:
    """Recommend a targeted 1-tap upgrade when quota >= 85%, device slots full, or expiring soon."""
    if not isinstance(active_sub, dict):
        return None
    status = str(active_sub.get("status") or "").upper()
    if status in ("DISABLED", "DELETED"):
        return None
    if bool(active_sub.get("is_paused")):
        return None

    is_en = str(lang or "fa").lower().startswith("en")
    catalog = [p for p in (plans or []) if isinstance(p, dict)]

    limit_gb = float(active_sub.get("traffic_limit_gb") or 0)
    used_gb = float(active_sub.get("traffic_used_gb") or 0)
    pct = int(round((used_gb / limit_gb) * 100)) if limit_gb > 0 else 0
    rem_gb = max(0.0, limit_gb - used_gb) if limit_gb > 0 else None

    if limit_gb > 0 and (pct >= 85 or (rem_gb is not None and rem_gb <= 2.5)):
        addon = next(
            (p for p in catalog if int(p.get("traffic_gb") or 0) > 0 and int(p.get("duration_days") or 0) == 0),
            None,
        )
        bigger = next(
            (p for p in catalog if int(p.get("traffic_gb") or 0) > limit_gb and int(p.get("duration_days") or 0) > 0),
            None,
        )
        target = addon or bigger or (catalog[0] if catalog else None)
        if is_en:
            title = f"{pct}% of your traffic is used"
            subtitle = "Top up data immediately without changing your subscription link."
            cta = "Add Data Now"
        else:
            title = f"حجم سرویس شما به {pct}% رسیده است"
            subtitle = "پیش از قطع اتصال، با یک لمس حجم اضافه یا تمدید آنی تهیه کنید."
            cta = "خرید حجم اضافه / تمدید"
        return {
            "reason": "high_usage",
            "usage_percent": min(100, pct),
            "badge": "Traffic Alert" if is_en else "هشدار حجم",
            "title": title,
            "subtitle": subtitle,
            "cta_label": cta,
            "action": "buy_plan" if target else "open_shop",
            "plan": target,
        }

    hwid_limit = int(active_sub.get("hwid_limit") or 0)
    devices_cnt = len(active_sub.get("devices") or [])
    if hwid_limit > 0 and devices_cnt >= hwid_limit:
        multi_plan = next((p for p in catalog if int(p.get("hwid_limit") or 0) > hwid_limit), None)
        if is_en:
            title = f"All {hwid_limit} device slots are occupied"
            subtitle = "Upgrade your plan for extra simultaneous devices or manage connected sessions."
            cta = "Upgrade Devices"
        else:
            title = f"ظرفیت {hwid_limit} دستگاه همزمان تکمیل شده است"
            subtitle = "برای اتصال همزمان دستگاه‌های بیشتر، بسته چندکاربره یا دلخواه بسازید."
            cta = "ارتقای تعداد دستگاه"
        return {
            "reason": "hwid_full",
            "devices_count": devices_cnt,
            "hwid_limit": hwid_limit,
            "badge": "Device Limit" if is_en else "تکمیل ظرفیت دستگاه",
            "title": title,
            "subtitle": subtitle,
            "cta_label": cta,
            "action": "buy_plan" if multi_plan else "custom_plan",
            "plan": multi_plan,
        }

    days_left = active_sub.get("days_left")
    if isinstance(days_left, (int, float)) and 0 <= days_left <= 3:
        renew_plan = next((p for p in catalog if int(p.get("duration_days") or 0) >= 30), catalog[0] if catalog else None)
        d_int = int(days_left)
        if is_en:
            title = f"Only {d_int} day(s) remaining on this subscription"
            subtitle = "Renew now to carry forward unused balance/continuity without interruption."
            cta = "Quick Renew"
        else:
            title = f"تنها {d_int} روز تا پایان اعتبار اشتراک باقی مانده"
            subtitle = "همین حالا تمدید کنید تا سرویس بدون وقفه و قطعی فعال بماند."
            cta = "تمدید سریع اشتراک"
        return {
            "reason": "expiring_soon",
            "days_left": d_int,
            "badge": "Renewal Reminder" if is_en else "یادآور تمدید",
            "title": title,
            "subtitle": subtitle,
            "cta_label": cta,
            "action": "buy_plan" if renew_plan else "open_shop",
            "plan": renew_plan,
        }

    return None


def format_flash_banner_text(flash_sale: dict[str, Any], lang: str = "fa") -> str:
    """Concise single-line label for bot notifications or shop headers."""
    if not flash_sale or not flash_sale.get("active"):
        return ""
    pct = int(flash_sale.get("discount_percent") or 0)
    min_gb = int(flash_sale.get("min_gb") or 0)
    title = flash_sale.get("title") or ("Flash Sale" if lang == "en" else "فروش ویژه")
    if lang == "en":
        cond = f" on {min_gb}+ GB plans" if min_gb > 0 else ""
        return f"⚡ {title}: {pct}% extra off{cond}!"
    cond = f" برای بسته‌های بالای {ltr_frag(f'{min_gb} GB')}" if min_gb > 0 else ""
    return f"⚡ {title}: {pct}% تخفیف شگفت‌انگیز{cond}"


def _format_flash_expiry_text(ends_at: str | None, *, lang: str = "fa", store_tz: str = "Asia/Tehran") -> str:
    """Format Flash Sale expiration timestamp cleanly in Jalali (FA) or Gregorian (EN)."""
    if not ends_at:
        return ""
    try:
        dt = datetime.fromisoformat(str(ends_at).replace("Z", "+00:00"))
        local_dt = dt.astimezone(ZoneInfo(store_tz or "Asia/Tehran"))
    except Exception:
        return ""
    if lang == "en":
        return local_dt.strftime("%Y-%m-%d %H:%M")
    try:
        jdt = jdatetime.datetime.fromgregorian(datetime=local_dt.replace(tzinfo=None))
        return jdt.strftime("%Y/%m/%d - %H:%M")
    except Exception:
        return local_dt.strftime("%Y-%m-%d %H:%M")


def format_flash_sale_telegram_notification(
    flash_sale: dict[str, Any],
    *,
    lang: str = "fa",
    store_tz: str = "Asia/Tehran",
) -> str:
    """Build localized Telegram HTML message announcing an activated Flash Sale."""
    pct = min(80, max(0, int(flash_sale.get("discount_percent") or 0)))
    min_gb = max(0, int(flash_sale.get("min_gb") or 0))
    raw_title = str(flash_sale.get("title") or "").strip()
    expiry_text = _format_flash_expiry_text(flash_sale.get("ends_at"), lang=lang, store_tz=store_tz)

    if lang == "en":
        safe_title = html.escape(raw_title or "Flash Sale")
        lines = [
            f"⚡ <b>{safe_title} Is Now Live!</b>",
            "",
            f"🔥 Extra Discount: <b>{pct}% OFF</b> in Shop",
        ]
        if min_gb > 0:
            lines.append(f"📦 Eligible Plans: <code>{min_gb}+ GB</code>")
        if expiry_text:
            lines.append(f"⏳ Ends at: <code>{html.escape(expiry_text)}</code>")
        lines.extend(["", "Tap the button below to view discounted plans and purchase instantly:"])
        return "\n".join(lines)

    title_part = f"«{html.escape(raw_title)}» " if raw_title else ""
    lines = [
        f"⚡ <b>فروش ویژه {title_part}فعال شد!</b>",
        "",
        f"🔥 تخفیف اضافه: <b>{pct}%</b> روی خرید از فروشگاه",
    ]
    if min_gb > 0:
        lines.append(f"📦 حداقل حجم مجاز: بالای <code>{ltr_frag(f'{min_gb} GB')}</code>")
    if expiry_text:
        lines.append(f"⏳ مهلت استفاده: تا <code>{html.escape(expiry_text)}</code>")
    lines.extend(["", "برای مشاهده قیمت‌های با تخفیف و خرید آنی، وارد فروشگاه شوید:"])
    return "\n".join(lines)


async def auto_disable_expired_promotions(
    session: Any,
    *,
    cache: Any = None,
    now: datetime | None = None,
) -> dict[str, bool]:
    """Persistently flip enabled flags off once Flash Sale or Wallet Happy Hour end timestamps elapse."""
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.app_settings import get_store_settings

    result = {"wallet_bonus_disabled": False, "flash_sale_disabled": False}
    store = await get_store_settings(session)
    tz_name = str(getattr(store, "timezone", "Asia/Tehran") or "Asia/Tehran")
    current_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    updates: dict[str, str] = {}

    if bool(getattr(store, "wallet_bonus_enabled", False)):
        wb_end = _parse_flash_end(getattr(store, "wallet_bonus_ends_at", ""), tz_name)
        if wb_end is not None and (wb_end - current_utc).total_seconds() <= 0:
            updates["wallet_bonus_enabled"] = "0"
            updates["wallet_bonus_ends_at"] = ""
            result["wallet_bonus_disabled"] = True

    if bool(getattr(store, "flash_sale_enabled", False)):
        fs_end = _parse_flash_end(getattr(store, "flash_sale_ends_at", ""), tz_name)
        if fs_end is not None and (fs_end - current_utc).total_seconds() <= 0:
            updates["flash_sale_enabled"] = "0"
            updates["flash_sale_ends_at"] = ""
            result["flash_sale_disabled"] = True

    if updates:
        await AppSettingRepository(session).set_many(updates)
        await session.commit()
        if cache is not None and hasattr(cache, "delete"):
            with contextlib.suppress(Exception):
                await cache.delete("store_settings")
                await cache.delete("tma:admin:overview")
                await cache.delete("tma:user")
    return result


async def _broadcast_telegram_messages(
    bot: Any,
    rows: list[tuple[Any, ...]],
    msg_parts_fn: Any,
    *,
    label: str,
    cache: Any = None,
    clean_key_prefix: str | None = None,
    clean_scope: str | None = None,
) -> dict[str, int]:
    """Send localized HTML Telegram notices sequentially with FloodWait, Forbidden & optional clean-reports guards."""
    from types import SimpleNamespace

    from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter

    from bot.services.menu import is_clean_scope_enabled, send_clean_user_notice

    stats = {"sent": 0, "failed": 0, "total": len(rows)}
    effective_cache = cache if cache is not None else getattr(bot, "__dict__", {}).get("cache")

    async def _deliver(target_id: int, text: str, markup: Any, ckey: str | None) -> None:
        if ckey and effective_cache is not None:
            await send_clean_user_notice(
                bot,
                target_id,
                text,
                reply_markup=markup,
                cache=effective_cache,
                cache_key=ckey,
                clean_enabled=True,
                parse_mode="HTML",
            )
        else:
            await bot.send_message(target_id, text, reply_markup=markup, parse_mode="HTML")

    for row in rows:
        tid = row[0]
        u_lang = row[1]
        raw_clean = row[2] if len(row) > 2 else True
        raw_scopes = row[3] if len(row) > 3 else None
        if clean_scope:
            rep_stub = SimpleNamespace(
                clean_reports=(True if raw_clean is None else bool(raw_clean)),
                clean_scopes_json=raw_scopes,
            )
            user_clean = is_clean_scope_enabled(rep_stub, clean_scope)
        else:
            user_clean = True if raw_clean is None else bool(raw_clean)
        try:
            tg_id = int(tid)
        except (TypeError, ValueError):
            continue
        if tg_id <= 0:
            continue
        msg_text, reply_kb = msg_parts_fn(u_lang)
        clean_key = f"{clean_key_prefix}:{tg_id}" if (clean_key_prefix and user_clean) else None

        try:
            await _deliver(tg_id, msg_text, reply_kb, clean_key)
            stats["sent"] += 1
        except TelegramRetryAfter as retry_exc:
            wait_s = min(30.0, max(1.0, float(getattr(retry_exc, "retry_after", 2) or 2)))
            await asyncio.sleep(wait_s)
            try:
                await _deliver(tg_id, msg_text, reply_kb, clean_key)
                stats["sent"] += 1
            except Exception:
                stats["failed"] += 1
        except TelegramForbiddenError:
            stats["failed"] += 1
        except Exception:
            stats["failed"] += 1
        await asyncio.sleep(0.04)

    logger.info("%s Telegram notification completed: %s", label, stats)
    return stats


async def notify_flash_sale_to_users(
    bot: Any,
    session_factory: Any,
    flash_sale: dict[str, Any],
    *,
    web_app_url: str = "",
    store_tz: str = "Asia/Tehran",
) -> dict[str, int]:
    """Broadcast a Flash Sale activation notice in Telegram to non-banned users safely."""
    stats = {"sent": 0, "failed": 0, "total": 0}
    if not bot or not session_factory or not flash_sale or not flash_sale.get("active"):
        return stats

    try:
        from bot.db.models import ReportSettings

        async with session_factory() as session:
            rows = (
                await session.execute(
                    select(
                        User.telegram_id,
                        User.language,
                        ReportSettings.clean_reports,
                        ReportSettings.clean_scopes_json,
                    )
                    .outerjoin(ReportSettings, ReportSettings.telegram_id == User.telegram_id)
                    .where(User.is_banned.is_(False))
                )
            ).all()
    except Exception as exc:
        logger.warning("Failed loading recipients for flash sale alert: %s", exc)
        return stats

    if not rows:
        return stats

    from aiogram.types import WebAppInfo
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    shop_tma_url = ""
    if web_app_url:
        with contextlib.suppress(Exception):
            from bot.web.server import build_versioned_tma_url
            base = build_versioned_tma_url(web_app_url, "/app")
            if base:
                shop_tma_url = f"{base}&tab=shop" if "?" in base else f"{base}?tab=shop"

    markup_cache: dict[str, Any] = {}
    text_cache: dict[str, str] = {}

    def _msg_parts(user_lang: str) -> tuple[str, Any]:
        norm = "en" if str(user_lang or "").lower() == "en" else "fa"
        if norm not in text_cache:
            text_cache[norm] = format_flash_sale_telegram_notification(flash_sale, lang=norm, store_tz=store_tz)
            kb = InlineKeyboardBuilder()
            btn_text = "🛍️ Open Shop & Claim Discount" if norm == "en" else "🛍️ ورود به فروشگاه و استفاده از تخفیف"
            if shop_tma_url:
                kb.button(text=btn_text, web_app=WebAppInfo(url=shop_tma_url))
            else:
                kb.button(text=btn_text, callback_data="menu:services")
            markup_cache[norm] = kb.as_markup()
        return text_cache[norm], markup_cache[norm]

    return await _broadcast_telegram_messages(
        bot,
        list(rows),
        _msg_parts,
        label="Flash sale",
        clean_key_prefix="clean:flash_sale",
        clean_scope="promotions",
    )


def get_active_wallet_bonus(store_settings: Any, *, now: datetime | None = None) -> dict[str, Any]:
    """Return active Wallet Happy Hour deposit bonus metadata."""
    enabled = bool(getattr(store_settings, "wallet_bonus_enabled", False))
    pct = min(max(int(getattr(store_settings, "wallet_bonus_percent", 0) or 0), 0), 50)
    min_amount = max(0, int(getattr(store_settings, "wallet_bonus_min_amount", 0) or 0))
    tz_name = str(getattr(store_settings, "timezone", "Asia/Tehran") or "Asia/Tehran")
    ends_raw = str(getattr(store_settings, "wallet_bonus_ends_at", "") or "").strip()

    empty = {
        "active": False,
        "percent": 0,
        "min_amount": min_amount,
        "ends_at": None,
        "seconds_left": None,
    }
    if not enabled or pct <= 0:
        return empty

    current_utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    ends_dt = _parse_flash_end(ends_raw, tz_name)
    seconds_left: int | None = None
    if ends_dt is not None:
        diff = int((ends_dt - current_utc).total_seconds())
        if diff <= 0:
            return empty
        seconds_left = diff

    return {
        "active": True,
        "percent": pct,
        "min_amount": min_amount,
        "ends_at": ends_dt.isoformat() if ends_dt else None,
        "seconds_left": seconds_left,
    }


def compute_wallet_happy_hour_bonus(
    base_amount: int,
    store_settings: Any,
    *,
    now: datetime | None = None,
) -> tuple[int, int, dict[str, Any]]:
    """Compute (bonus_amount, effective_credit, active_bonus_info) for a deposit."""
    base = max(0, int(base_amount or 0))
    info = get_active_wallet_bonus(store_settings, now=now)
    if not info["active"] or base <= 0 or base < int(info["min_amount"] or 0):
        return 0, base, info
    bonus = int((base * int(info["percent"])) // 100)
    return max(0, bonus), base + max(0, bonus), info


async def credit_topup_with_happy_hour(
    session: Any,
    wallet_repo: Any,
    telegram_id: int,
    base_amount: int,
    *,
    tz_name: str = "Asia/Tehran",
    store_settings: Any | None = None,
    reason: str = "topup_credit",
    reference: str | None = None,
) -> tuple[int, int]:
    """Credit deposit + active Happy Hour bonus and record weekly quest + ledger entries atomically."""
    bonus = 0
    if store_settings is None:
        try:
            from bot.services.app_settings import get_store_settings
            store_settings = await get_store_settings(session)
        except Exception:
            store_settings = None
    base_amt = max(0, int(base_amount or 0))
    if store_settings is not None:
        bonus, effective_credit, _ = compute_wallet_happy_hour_bonus(base_amt, store_settings)
    else:
        effective_credit = base_amt

    if base_amt > 0 and bonus > 0:
        await wallet_repo.add_balance_atomic(telegram_id, base_amt, reason=reason, reference=reference)
        new_balance = await wallet_repo.add_balance_atomic(
            telegram_id,
            bonus,
            reason="happy_hour_bonus",
            reference=reference or f"base:{base_amt}",
        )
    else:
        new_balance = await wallet_repo.add_balance_atomic(
            telegram_id,
            effective_credit,
            reason=reason,
            reference=reference,
        )
    from bot.services.engagement_service import safe_record_weekly_quest_event

    await safe_record_weekly_quest_event(
        session,
        telegram_id,
        "wallet_topup",
        tz_name=tz_name,
        increment=int(base_amount or 0),
    )
    return new_balance, bonus


def parse_squad_maintenance_config(raw: Any) -> dict[str, Any] | None:
    """Parse and normalize squad_maintenance_json payload when valid and enabled."""
    import json

    if isinstance(raw, dict):
        parsed = raw
    else:
        txt = str(raw or "").strip()
        if not txt:
            return None
        try:
            parsed = json.loads(txt)
        except Exception:
            return None

    if not isinstance(parsed, dict) or not bool(parsed.get("enabled")):
        return None

    message = str(parsed.get("message") or "").strip()[:300]
    raw_targets = parsed.get("squad_uuids") or []
    if isinstance(raw_targets, str):
        raw_targets = [x.strip() for x in raw_targets.split(",") if x.strip()]
    if not message or not isinstance(raw_targets, list) or not raw_targets:
        return None

    norm_targets = [str(x).strip().lower() for x in raw_targets if str(x or "").strip()]
    if not norm_targets:
        return None

    return {
        "enabled": True,
        "message": message,
        "squad_uuids": norm_targets,
        "is_global": "*" in norm_targets or "all" in norm_targets,
    }


def resolve_squad_maintenance_notice(
    accounts: list[dict[str, Any]] | None,
    store_settings: Any,
    *,
    squads_map: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Return Squad Maintenance banner only when at least one user account uses an affected squad."""
    from bot.services.app_settings import extract_account_squad_uuids

    cfg = parse_squad_maintenance_config(getattr(store_settings, "squad_maintenance_json", ""))
    if not cfg:
        return None

    is_global = bool(cfg["is_global"])
    norm_targets = cfg["squad_uuids"]
    user_squads: set[str] = set()
    for acc in (accounts or []):
        if isinstance(acc, dict) and str(acc.get("status") or "").upper() != "DELETED":
            user_squads |= extract_account_squad_uuids(acc)

    matched = ["*"] if is_global else [sq for sq in norm_targets if sq in user_squads]
    if not matched:
        return None

    names: list[str] = []
    if squads_map and not is_global:
        for sq in matched:
            if squads_map.get(sq):
                names.append(squads_map[sq])

    return {
        "enabled": True,
        "message": cfg["message"],
        "squad_uuids": matched,
        "squad_names": names,
        "is_global": is_global,
    }


def format_squad_maintenance_telegram_notification(
    message: str,
    *,
    squad_names: list[str] | None = None,
    is_global: bool = False,
    lang: str = "fa",
) -> str:
    """Build localized Telegram HTML message for Server Status Maintenance Notice without exposing squad names."""
    del squad_names, is_global
    safe_msg = html.escape(str(message or "").strip())
    if lang == "en":
        lines = ["🛠 <b>Server Status Announcement</b>", "", safe_msg, "", "You can check full details anytime in your account dashboard."]
        return "\n".join(lines)

    lines = ["🛠 <b>اطلاعیه وضعیت سرورها</b>", "", safe_msg, "", "در صورت نیاز جزئیات بیشتر را می‌توانید از مینی‌اپ نیز مشاهده کنید."]
    return "\n".join(lines)


async def notify_squad_maintenance_to_users(
    bot: Any,
    session_factory: Any,
    notice_cfg: dict[str, Any] | str | None,
    *,
    remnawave: Any = None,
    web_app_url: str = "",
    cache: Any = None,
) -> dict[str, int]:
    """Deliver active Squad Maintenance notice via Telegram Bot to affected (or all) non-banned users."""
    stats = {"sent": 0, "failed": 0, "total": 0}
    cfg = parse_squad_maintenance_config(notice_cfg)
    if not bot or not session_factory or not cfg:
        return stats

    is_global = bool(cfg["is_global"])
    target_uuids = set(cfg["squad_uuids"])
    affected_tids: set[int] | None = None
    squad_names: list[str] = []

    if not is_global and remnawave is not None:
        from bot.services.app_settings import extract_account_squad_uuids

        with contextlib.suppress(Exception):
            all_squads = await remnawave.get_internal_squads()
            smap = {
                str(s.get("uuid") or "").strip().lower(): str(s.get("name") or "").strip()
                for s in (all_squads or [])
                if isinstance(s, dict) and s.get("uuid")
            }
            squad_names = [smap[u] for u in cfg["squad_uuids"] if smap.get(u)]

        with contextlib.suppress(Exception):
            panel_users = await remnawave.get_all_panel_users()
            if isinstance(panel_users, list):
                matched_ids: set[int] = set()
                for acc in panel_users:
                    if not isinstance(acc, dict) or str(acc.get("status") or "").upper() == "DELETED":
                        continue
                    raw_tid = acc.get("telegramId")
                    if raw_tid is None:
                        continue
                    try:
                        tid = int(raw_tid)
                    except (TypeError, ValueError):
                        continue
                    if extract_account_squad_uuids(acc) & target_uuids:
                        matched_ids.add(tid)
                affected_tids = matched_ids

    if affected_tids is not None and not affected_tids:
        return stats

    try:
        from bot.db.models import ReportSettings

        async with session_factory() as session:
            stmt = (
                select(
                    User.telegram_id,
                    User.language,
                    ReportSettings.clean_reports,
                    ReportSettings.clean_scopes_json,
                )
                .outerjoin(ReportSettings, ReportSettings.telegram_id == User.telegram_id)
                .where(User.is_banned.is_(False))
            )
            if affected_tids is not None:
                stmt = stmt.where(User.telegram_id.in_(list(affected_tids)))
            rows = (await session.execute(stmt)).all()
    except Exception as exc:
        logger.warning("Failed loading recipients for squad maintenance alert: %s", exc)
        return stats

    if not rows:
        return stats

    from aiogram.types import WebAppInfo
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    tma_url = ""
    if web_app_url:
        with contextlib.suppress(Exception):
            from bot.web.server import build_versioned_tma_url
            tma_url = build_versioned_tma_url(web_app_url, "/app")

    markup_cache: dict[str, Any] = {}
    text_cache: dict[str, str] = {}

    def _msg_parts(user_lang: str) -> tuple[str, Any]:
        norm = "en" if str(user_lang or "").lower() == "en" else "fa"
        if norm not in text_cache:
            text_cache[norm] = format_squad_maintenance_telegram_notification(
                cfg["message"],
                squad_names=squad_names,
                is_global=is_global,
                lang=norm,
            )
            kb = InlineKeyboardBuilder()
            btn_text = "📱 Open Dashboard" if norm == "en" else "📱 مشاهده در مینی‌اپ"
            if tma_url:
                kb.button(text=btn_text, web_app=WebAppInfo(url=tma_url))
            else:
                kb.button(text=btn_text, callback_data="menu:account")
            markup_cache[norm] = kb.as_markup()
        return text_cache[norm], markup_cache[norm]

    return await _broadcast_telegram_messages(
        bot,
        list(rows),
        _msg_parts,
        label="Squad maintenance",
        cache=cache,
        clean_key_prefix="clean:squad_maint",
        clean_scope="maintenance",
    )
