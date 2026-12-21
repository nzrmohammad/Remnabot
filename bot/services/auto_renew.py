"""Auto-Renew Background Service.

Periodically inspects users with auto_renew=True whose subscriptions are
about to expire or exhausted, and auto-renews them using their wallet balance.
"""
import asyncio
import logging
from datetime import datetime, timezone
from html import escape
from types import SimpleNamespace

from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from bot.common.helpers import get_used_bytes
from bot.db.models import AccountAutoRenew, Order, User
from bot.db.repositories.service_repo import ServiceRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.locales.texts import t
from bot.services.purchases import execute_purchase
from bot.services.remnawave import RemnawaveClient
from bot.web.cache import FastCache

logger = logging.getLogger(__name__)


async def process_auto_renewals(
    bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
    cache: FastCache | None = None,
) -> int:
    """Process all eligible auto-renewals in a single pass. Returns count of renewed users."""
    renewed_count = 0
    # 1. Fetch eligible user IDs (either global auto_renew=True or explicit per-account override enabled)
    async with session_factory() as session:
        user_stmt = select(User.telegram_id, User.auto_renew).where(User.is_banned.is_(False))
        res = await session.execute(user_stmt)
        user_global_map = {int(tid): bool(ar) for tid, ar in res.all()}
        explicit_tids = await UserRepository(session).get_explicit_auto_renew_user_ids()
        acc_override_res = await session.execute(select(AccountAutoRenew))
        overrides_by_tid: dict[int, dict[str, bool]] = {}
        for ov in acc_override_res.scalars().all():
            overrides_by_tid.setdefault(int(ov.telegram_id), {})[str(ov.panel_account_id)] = bool(ov.enabled)

    user_ids = [
        tid for tid, global_on in user_global_map.items()
        if global_on or tid in explicit_tids
    ]

    bulk_by_tid: dict[int, list[dict]] = {}
    if len(user_ids) > 1:
        raw_bulk: list[dict] | None = None
        if cache and hasattr(cache, "get"):
            try:
                cached_users = await cache.get("tma:all_panel_users")
                if isinstance(cached_users, list) and cached_users:
                    raw_bulk = cached_users
                else:
                    snap = await cache.get("snapshot:remnawave:cluster")
                    if isinstance(snap, dict) and isinstance(snap.get("panel_users"), list) and snap["panel_users"]:
                        raw_bulk = snap["panel_users"]
            except Exception as exc:
                logger.debug("auto_renew bulk panel cache read failed: %s", exc)
        if raw_bulk is None and hasattr(remnawave, "get_all_panel_users"):
            try:
                fetched = await remnawave.get_all_panel_users(size=1000)
                if isinstance(fetched, list) and fetched:
                    raw_bulk = fetched
                    if cache and hasattr(cache, "set"):
                        await cache.set("tma:all_panel_users", fetched, ttl_seconds=120)
            except Exception:
                raw_bulk = None
        if isinstance(raw_bulk, list):
            for pu in raw_bulk:
                if not isinstance(pu, dict):
                    continue
                raw_tid = pu.get("telegramId") or pu.get("telegram_id")
                if not raw_tid:
                    uname = str(pu.get("username") or "").lower()
                    if uname.startswith("tg_") and uname[3:].isdigit():
                        raw_tid = uname[3:]
                if raw_tid and str(raw_tid).isdigit():
                    bulk_by_tid.setdefault(int(raw_tid), []).append(pu)

    now_utc = datetime.now(timezone.utc)
    for tid in user_ids:
        try:
            panel_users = bulk_by_tid.get(tid) if tid in bulk_by_tid else (await remnawave.get_users_by_telegram_id(tid) or [])
            if not panel_users:
                continue

            # Multi-account support: respect per-account override falling back to global auto_renew
            tid_overrides = overrides_by_tid.get(int(tid), {})
            user_default_on = user_global_map.get(int(tid), False)
            for acc in panel_users:
                acc_status = str(acc.get("status") or "").upper()
                if acc_status in {"DELETED", "DISABLED"}:
                    continue
                acc_id_key = str(acc.get("id") or "")
                if not tid_overrides.get(acc_id_key, user_default_on):
                    continue

                expire_str = acc.get("expireAt")
                days_left = 999.0
                if expire_str:
                    try:
                        exp_dt = datetime.fromisoformat(str(expire_str).replace("Z", "+00:00"))
                        days_left = (exp_dt - now_utc).total_seconds() / 86400.0
                    except Exception as exc:
                        logger.debug("auto_renew expireAt parse failed for %s: %s", expire_str, exc)

                used_bytes = get_used_bytes(acc)
                limit_bytes = int(acc.get("trafficLimitBytes") or 0)
                traffic_exhausted = (limit_bytes > 0 and used_bytes >= limit_bytes)
                expiring_soon = (days_left <= 1.0 or traffic_exhausted)

                if not expiring_soon:
                    continue

                acc_id = acc.get("id")
                dedup_key = f"auto_renew_attempt:{tid}:{acc_id}"
                if cache and await cache.get(dedup_key):
                    continue

                # Each renewal attempt runs in its own session to guarantee safe transaction boundary
                async with session_factory() as session:
                    from bot.db.models import Service
                    from bot.services.app_settings import get_store_settings
                    from bot.web.user_shop import compute_custom_plan_price

                    # Find full base plan for THIS specific panel account (never fall back across distinct accounts)
                    base_filters = (
                        Order.telegram_id == tid,
                        Order.status == "paid",
                        Order.duration_days > 0,
                        Order.traffic_gb > 0,
                        (Order.service_id.is_(None)) | (Service.badge.is_(None)) | (Service.badge != "time"),
                    )
                    acc_id_int = int(acc_id) if (acc_id and str(acc_id).isdigit()) else None
                    last_order = None
                    if acc_id_int is not None:
                        stmt = (
                            select(Order)
                            .outerjoin(Service, Order.service_id == Service.id)
                            .where(*base_filters, Order.panel_user_id == acc_id_int)
                            .order_by(Order.id.desc())
                            .limit(1)
                        )
                        last_order = (await session.execute(stmt)).scalar_one_or_none()
                    if not last_order and len(panel_users) == 1:
                        # Legacy single-account fallback only for orders created before panel_user_id tracking
                        gen_stmt = (
                            select(Order)
                            .outerjoin(Service, Order.service_id == Service.id)
                            .where(*base_filters, Order.panel_user_id.is_(None))
                            .order_by(Order.id.desc())
                            .limit(1)
                        )
                        last_order = (await session.execute(gen_stmt)).scalar_one_or_none()

                    if not last_order:
                        continue

                    if last_order.service_id:
                        service_repo = ServiceRepository(session)
                        service = await service_repo.get(last_order.service_id)
                    else:
                        store_settings = await get_store_settings(session)
                        if not store_settings.custom_plan_enabled:
                            service = None
                        else:
                            raw_hwid = acc.get("hwidDeviceLimit")
                            hwid_lim = max(1, int(raw_hwid)) if isinstance(raw_hwid, (int, float)) and raw_hwid > 0 else 1
                            _, _, custom_price = compute_custom_plan_price(
                                last_order.traffic_gb,
                                last_order.duration_days,
                                store_settings,
                                hwid_limit=hwid_lim,
                            )
                            if custom_price <= 0:
                                service = None
                            else:
                                acc_squad = None
                                for sq in (acc.get("activeInternalSquads") or acc.get("internalSquads") or acc.get("squads") or []):
                                    if isinstance(sq, dict):
                                        acc_squad = sq.get("uuid") or sq.get("id")
                                    elif sq:
                                        acc_squad = str(sq)
                                    if acc_squad:
                                        break
                                service = SimpleNamespace(
                                    id=None,
                                    name=last_order.service_name or "بسته دلخواه",
                                    price=custom_price,
                                    duration_days=last_order.duration_days,
                                    traffic_gb=last_order.traffic_gb,
                                    hwid_limit=hwid_lim,
                                    squad_uuid=acc_squad or store_settings.default_squad_uuid or None,
                                    badge="custom",
                                    traffic_strategy="NO_RESET",
                                    max_purchases=None,
                                    purchases_count=0,
                                )

                    if not service or (last_order.service_id and not getattr(service, "is_active", False)):
                        discontinued_dedup = f"auto_renew_discontinued:{tid}:{acc_id}"
                        if cache and not await cache.get(discontinued_dedup):
                            await cache.set(discontinued_dedup, "1", ttl_seconds=86400)
                            if bot:
                                try:
                                    from bot.db.repositories.report_repo import ReportRepository
                                    from bot.services.menu import (
                                        build_tma_open_markup,
                                        is_clean_scope_enabled,
                                        send_clean_user_notice,
                                    )

                                    rep_p = await ReportRepository(session).get_settings(tid)
                                    await send_clean_user_notice(
                                        bot,
                                        tid,
                                        "⚠️ <b>اطلاعیه تمدید خودکار اشتراک</b>\n\n"
                                        "اعتبار سرویس شما رو به اتمام است، اما بسته قبلی شما در حال حاضر در فروشگاه فعال نمی‌باشد.\n\n"
                                        "موجودی کیف پول شما دست‌نخورده باقی مانده است. جهت تمدید سرویس، لطفاً وارد مینی‌اپ شده و یک پلن جدید انتخاب فرمایید.",
                                        reply_markup=build_tma_open_markup("fa", path="/app?tab=shop"),
                                        cache=cache,
                                        cache_key=f"clean:auto_renew:{tid}:{acc_id}",
                                        clean_enabled=is_clean_scope_enabled(rep_p, "alerts"),
                                    )
                                except Exception as exc:
                                    logger.debug("auto_renew missing-plan DM failed for %s: %s", tid, exc)
                        continue

                    from bot.services.loyalty import apply_loyalty_discount, get_user_loyalty
                    loyalty = await get_user_loyalty(session, tid, cache=cache)
                    loyalty_pct = loyalty.get("discount_percent", 0)
                    loyalty_disc_amt, final_price = apply_loyalty_discount(service.price, loyalty_pct)

                    wallet_repo = WalletRepository(session)
                    wallet = await wallet_repo.get_wallet(tid)
                    balance = wallet.balance if wallet else 0

                    if balance >= final_price:
                        pur_res = await execute_purchase(
                            remnawave=remnawave,
                            session=session,
                            service=service,
                            telegram_id=tid,
                            chosen_account=acc,
                            discount_amount=loyalty_disc_amt,
                            bot=bot,
                            session_factory=session_factory,
                            cache=cache,
                        )
                        if pur_res.ok:
                            await session.commit()
                            renewed_count += 1
                            if cache:
                                await cache.set(dedup_key, "1", ttl_seconds=86400)
                            if bot:
                                try:
                                    from bot.db.repositories.report_repo import ReportRepository
                                    from bot.services.menu import (
                                        build_tma_open_markup,
                                        is_clean_scope_enabled,
                                        send_clean_user_notice,
                                    )

                                    rep_p = await ReportRepository(session).get_settings(tid)
                                    await send_clean_user_notice(
                                        bot,
                                        tid,
                                        f"🔄 <b>تمدید خودکار اشتراک شما با موفقیت انجام شد!</b>\n\n"
                                        f"📦 پلن: <b>{escape(str(service.name))}</b>\n"
                                        f"💳 مبلغ پرداختی: <b>{final_price:,} تومان</b>\n"
                                        f"👛 موجودی باقیمانده: <b>{pur_res.new_balance:,} تومان</b>\n\n"
                                        f"از همراهی و اعتماد شما سپاسگزاریم.",
                                        reply_markup=build_tma_open_markup("fa", path="/app"),
                                        cache=cache,
                                        cache_key=f"clean:auto_renew:{tid}:{acc_id}",
                                        clean_enabled=is_clean_scope_enabled(rep_p, "alerts"),
                                    )
                                except Exception as exc:
                                    logger.debug("auto_renew success DM failed for %s: %s", tid, exc)
                                if bot:
                                    try:
                                        from bot.services.purchases import notify_admin

                                        db_user = (
                                            await session.execute(select(User).where(User.telegram_id == tid))
                                        ).scalar_one_or_none()
                                        user_obj = db_user or SimpleNamespace(
                                            telegram_id=tid, username=None, full_name=None
                                        )
                                        await notify_admin(
                                            bot,
                                            user_obj,
                                            service,
                                            pur_res,
                                            session,
                                            loyalty_discount_amount=loyalty_disc_amt,
                                            full_name=getattr(user_obj, "full_name", None),
                                        )
                                    except Exception as exc:
                                        logger.debug("auto_renew admin notify failed for %s: %s", tid, exc)
                        else:
                            await session.rollback()
                    else:
                        # Insufficient balance: allow retry after 1h if topped up, limit warning DM to once per 24h
                        if cache:
                            await cache.set(dedup_key, "1", ttl_seconds=3600)
                        low_bal_key = f"auto_renew_low_bal:{tid}:{acc_id}"
                        already_warned = bool(cache and await cache.get(low_bal_key))
                        if not already_warned and bot:
                            from bot.db.repositories.app_setting_repo import AppSettingRepository

                            pref_val = await AppSettingRepository(session).get(
                                f"user_pref:{tid}:auto_renew_shortage_notify"
                            )
                            if pref_val == "0":
                                continue
                            if cache:
                                await cache.set(low_bal_key, "1", ttl_seconds=86400)
                            try:
                                shortage = final_price - balance
                                db_user = (
                                    await session.execute(select(User).where(User.telegram_id == tid))
                                ).scalar_one_or_none()
                                lang = (db_user.language if db_user else None) or "fa"
                                kb_short = InlineKeyboardBuilder()
                                topup_label = (
                                    f"💳 شارژ فوری کسری ({shortage:,} تومان)"
                                    if lang == "fa"
                                    else f"💳 Quick Top-Up ({shortage:,} Toman)"
                                )
                                kb_short.button(text=topup_label, callback_data=f"wallet:short:{shortage}")
                                kb_short.button(text=t(lang, "btn_wallet"), callback_data="alert:goto:wallet")
                                from bot.db.repositories.report_repo import ReportRepository
                                from bot.services.menu import (
                                    append_tma_open_button,
                                    is_clean_scope_enabled,
                                    send_clean_user_notice,
                                )

                                append_tma_open_button(kb_short, lang, path=f"/app?tab=wallet&topup={shortage}")
                                kb_short.adjust(1)

                                rep_p = await ReportRepository(session).get_settings(tid)
                                acc_label = escape(str(acc.get("username") or acc_id or "—"))
                                dm_text = (
                                    f"⏳ <b>برای تمدید خودکار فردا {shortage:,} تومان کم دارید</b>\n\n"
                                    f"👤 سرویس: <code>{acc_label}</code>\n"
                                    f"📦 پلن مورد نیاز: <b>{escape(str(service.name))}</b> ({final_price:,} تومان)\n"
                                    f"👛 موجودی فعلی: <b>{balance:,} تومان</b>\n\n"
                                    f"👇 همین حالا مابه‌التفاوت را شارژ کنید تا سرویس بدون قطعی تمدید شود:"
                                    if lang == "fa"
                                    else (
                                        f"⏳ <b>You need {shortage:,} more Toman for tomorrow's auto-renewal</b>\n\n"
                                        f"👤 Account: <code>{acc_label}</code>\n"
                                        f"📦 Plan: <b>{escape(str(service.name))}</b> ({final_price:,} Toman)\n"
                                        f"👛 Current balance: <b>{balance:,} Toman</b>\n\n"
                                        f"👇 Top up the difference now to prevent interruption:"
                                    )
                                )
                                await send_clean_user_notice(
                                    bot,
                                    tid,
                                    dm_text,
                                    reply_markup=kb_short.as_markup(),
                                    cache=cache,
                                    cache_key=f"clean:expiry:{tid}:{acc_id}",
                                    clean_enabled=is_clean_scope_enabled(rep_p, "alerts"),
                                )
                            except Exception as exc:
                                logger.debug("auto_renew shortage DM failed for %s: %s", tid, exc)
        except Exception as u_exc:
            logger.warning("Error checking auto_renew for telegram_id %s: %s", tid, u_exc)

    return renewed_count


async def auto_renew_sweep_loop(
    bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
    cache: FastCache | None = None,
) -> None:
    """Runs every 6 hours to automatically renew expiring subscriptions."""
    logger.info("Starting auto-renew background service")
    while True:
        try:
            await asyncio.sleep(60)  # Initial delay after bot start
            await process_auto_renewals(
                bot=bot,
                session_factory=session_factory,
                remnawave=remnawave,
                cache=cache,
            )
            await asyncio.sleep(21600)  # Check every 6 hours
        except asyncio.CancelledError:
            break
        except Exception as loop_err:
            logger.exception("Error in auto_renew_sweep_loop: %s", loop_err)
            await asyncio.sleep(300)
