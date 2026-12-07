"""Admin Order Detail View, Refund Processing, and Panel Subscription Reversion."""
import logging
from datetime import datetime, timezone
from html import escape
from typing import Any

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR, _back_admin, authorize_callback, fmt, is_admin, parse_int
from bot.db.models import OrderStatus
from bot.db.repositories.admin_log_repo import AdminLogRepository
from bot.db.repositories.order_repo import OrderRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.locales.texts import t
from bot.services.formatting import format_datetime
from bot.services.menu import render_menu
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)
router = Router(name="admin_orders_detail")

_is_admin = is_admin
_safe_int = parse_int
GB = 1024 ** 3

PLATFORM_EMOJI = {
    "android": "🤖",
    "ios": "🍏",
    "windows": "🖥",
    "macos": "💻",
    "linux": "🐧",
}


async def _revert_panel_subscription(remnawave: RemnawaveClient, order) -> dict[str, Any]:
    """Roll back what the purchase granted: subtract duration/traffic.

    Raises RuntimeError if the panel is unavailable, account is missing, or update fails,
    and returns the pre-revert panel state snapshot so callers can compensate if DB credit fails.
    """
    accounts = await remnawave.get_users_by_telegram_id(order.telegram_id)
    if accounts is None:
        raise RuntimeError("panel_unavailable")
    if not accounts:
        raise RuntimeError("panel_account_missing")
    acc = next(
        (a for a in accounts if str(a.get("id")) == str(order.panel_user_id)), None
    )
    if acc is None:
        raise RuntimeError("panel_account_missing")
    try:
        current_limit = int(acc.get("trafficLimitBytes") or 0)
    except (ValueError, TypeError):
        current_limit = 0
    orig_status = str(acc.get("status") or "ACTIVE")
    new_limit = current_limit
    should_disable = not getattr(order, "is_renewal", False)
    if (order.traffic_gb or 0) > 0 and current_limit > 0:
        subtracted = current_limit - int(order.traffic_gb) * GB
        if subtracted <= 0:
            # Never turn 0 bytes into an ACTIVE unlimited-traffic account on refund
            should_disable = True
            new_limit = 1
        else:
            new_limit = subtracted
    expire_iso = acc.get("expireAt")
    new_expire_iso = expire_iso
    if (order.duration_days or 0) > 0 and expire_iso:
        try:
            from datetime import timedelta
            cur = datetime.fromisoformat(str(expire_iso).replace("Z", "+00:00"))
            new_expire_iso = (cur - timedelta(days=int(order.duration_days))).astimezone(
                timezone.utc
            ).strftime("%Y-%m-%dT%H:%M:%SZ")
        except (ValueError, TypeError):
            new_expire_iso = expire_iso
    updated = await remnawave.update_user_subscription(
        int(order.panel_user_id),
        str(new_expire_iso),
        int(new_limit),
        status="DISABLED" if should_disable else None,
    )
    if updated is None or updated is False:
        raise RuntimeError("panel_update_failed")
    return {
        "panel_user_id": int(order.panel_user_id),
        "expire_iso": str(expire_iso or new_expire_iso or ""),
        "traffic_bytes": int(current_limit),
        "status": orig_status,
    }


async def _render_order_detail(
    bot: Bot,
    user,
    user_repo: UserRepository,
    session: AsyncSession,
    order_id: int,
    toast: str | None = None,
    status: str = "all",
    page: int = 0,
) -> None:

    lang = user.language or "fa"
    order = await OrderRepository(session).get(order_id)
    if order is None:
        await render_menu(
            bot,
            user,
            user_repo,
            t(lang, "acc_error"),
            _back_admin(lang).as_markup(),
        )
        return

    status_key = "ord_status_paid" if order.status == "paid" else "ord_status_refunded"
    lines = [
        f"🧾 <b>{t(lang, 'ord_title')} #{order.id}</b>",
        SEPARATOR,
        f"📦 {escape(order.service_name)}",
        f"💰 {fmt(order.amount)} {t(lang, 'svc_currency')}",
        f"📌 {t(lang, 'ord_status')} : <b>{t(lang, status_key)}</b>",
        f"👤 <code>{order.telegram_id}</code>",
        f"🔑 <code>{escape(str(order.panel_username or '—'))}</code>",
        f"🕒 {format_datetime(order.created_at, lang)}",
    ]
    if order.subscription_url:
        lines.append(f"\n🔗 <code>{escape(order.subscription_url)}</code>")
    if toast:
        lines.insert(2, toast)

    kb = InlineKeyboardBuilder()
    if order.status == "paid":
        kb.button(
            text=t(lang, "btn_refund"),
            callback_data=f"adm:ord:ref:{order.id}:{status}:{page}",
        )
        kb.adjust(1)
    kb.button(text=t(lang, "btn_back"), callback_data=f"adm:orders:{status}:{page}")
    kb.adjust(1)
    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())


@router.callback_query(F.data.startswith("adm:ord:"))
async def order_view_or_refund(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession,
    state: FSMContext,
    remnawave: RemnawaveClient | None = None,
    cache=None,
):
    """Dispatches: adm:ord:{id} | adm:ord:ref:{id} | adm:ord:refyes:{id}."""
    parts = call.data.split(":")
    if len(parts) >= 4 and parts[2] in ("ref", "refyes"):
        action = parts[2]
        order_id = _safe_int(parts[3])
        status = parts[4] if len(parts) > 4 else "all"
        page = _safe_int(parts[5]) if len(parts) > 5 else 0
    else:
        action = "view"
        order_id = _safe_int(parts[2])
        status = parts[3] if len(parts) > 3 else "all"
        page = _safe_int(parts[4]) if len(parts) > 4 else 0

    req_scope = "wallet" if action in ("ref", "refyes") else "users_read"
    if not await authorize_callback(call, req_scope, session=session, bot=bot, cache=cache, sync_check=_is_admin):
        return

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    if order_id is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    if page is None:
        page = 0


    order_repo = OrderRepository(session)
    order = await order_repo.get(order_id)
    if order is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return

    if action == "refyes":
        claimed = await order_repo.claim_refund(order_id)
        if claimed is None:
            await call.answer(t("fa", "acc_error"), show_alert=True)
            return
        order = claimed
        revert_snapshot: dict | None = None
        if order.panel_user_id is not None and remnawave is not None:
            try:
                revert_snapshot = await _revert_panel_subscription(remnawave, order)
            except Exception as rev_exc:
                logger.error("Failed to revert panel subscription for refunded order %s: %s", order.id, rev_exc)
                order.status = OrderStatus.PAID.value
                order.refunded_at = None
                await session.commit()
                await AdminLogRepository(session).log(
                    call.from_user.id,
                    "refund_failed",
                    detail=f"#{order.id} user={order.telegram_id} panel_reverted=False err={str(rev_exc)[:150]}",
                )
                err_txt = (
                    "❌ بازگردانی اشتراک در پنل ناموفق بود؛ مبلغی به کیف پول برنگشت (نیازمند بررسی دستی)."
                    if lang == "fa"
                    else "❌ Panel subscription revert failed; wallet refund aborted."
                )
                await call.answer(err_txt, show_alert=True)
                return
        try:
            new_balance = await WalletRepository(session).add_balance_atomic(
                order.telegram_id,
                order.amount,
                reason="order_refund",
                reference=f"order:{order.id}",
                idempotency_key=f"order_refund:{order.id}",
            )
            await AdminLogRepository(session).log(
                call.from_user.id,
                "refund",
                detail=f"#{order.id} user={order.telegram_id} amount={order.amount} panel_reverted={revert_snapshot is not None}",
            )
            await session.commit()
        except Exception as db_exc:
            logger.critical(
                "DB refund credit failed after panel revert for order %s: %s",
                order.id, db_exc, exc_info=True,
            )
            await session.rollback()
            if revert_snapshot and remnawave is not None and revert_snapshot.get("expire_iso"):
                try:
                    await remnawave.update_user_subscription(
                        revert_snapshot["panel_user_id"],
                        revert_snapshot["expire_iso"],
                        revert_snapshot["traffic_bytes"],
                        status=revert_snapshot.get("status"),
                    )
                except Exception as comp_exc:
                    logger.critical("Compensating panel restore also failed for order %s: %s", order.id, comp_exc)
            err_txt = (
                "❌ خطا در ثبت تراکنش بازگشت وجه؛ اشتراک بررسی شد و مبلغ ثبت نشد."
                if lang == "fa"
                else "❌ Wallet credit failed during refund; transaction rolled back."
            )
            await call.answer(err_txt, show_alert=True)
            return
        if cache and hasattr(cache, "delete"):
            if hasattr(cache, "invalidate_user"):
                await cache.invalidate_user(order.telegram_id)
            else:
                await cache.delete(f"tma:user:{order.telegram_id}")
            await cache.delete(f"loyalty:user:v2:{order.telegram_id}")
        target = await UserRepository(session).get_by_telegram_id(order.telegram_id)
        user_lang = (target.language if target else None) or "fa"
        try:
            await bot.send_message(
                order.telegram_id,
                t(
                    user_lang,
                    "refund_notice_user",
                    id=order.id,
                    amount=fmt(order.amount),
                ),
            )
        except Exception:
            pass
        await _render_order_detail(
            bot,
            user,
            user_repo,
            session,
            order_id,
            toast=t(
                lang,
                "ord_refunded",
                amount=fmt(order.amount),
                balance=fmt(new_balance),
            ),
            status=status,
            page=page,
        )
        await call.answer()
        return

    if action == "ref":
        kb = InlineKeyboardBuilder()
        kb.button(
            text=t(lang, "btn_yes_delete"),
            callback_data=f"adm:ord:refyes:{order.id}:{status}:{page}",
        )
        kb.button(
            text=t(lang, "btn_cancel"),
            callback_data=f"adm:ord:{order.id}:{status}:{page}",
        )
        kb.adjust(2)
        await render_menu(
            bot,
            user,
            user_repo,
            t(
                lang,
                "ord_refund_confirm",
                id=order.id,
                name=escape(order.service_name),
                amount=fmt(order.amount),
            ),
            kb.as_markup(),
        )
        await call.answer()
        return

    # plain detail view
    await state.clear()
    await _render_order_detail(bot, user, user_repo, session, order_id, status=status, page=page)
    await call.answer()
