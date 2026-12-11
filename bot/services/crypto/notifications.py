"""Shared Telegram notification helper for on-chain crypto wallet credits and expirations."""
import inspect
import logging
from typing import Any

logger = logging.getLogger(__name__)


async def _safe_send(send_fn: Any, *args: Any, **kwargs: Any) -> None:
    if not callable(send_fn):
        return
    res = send_fn(*args, **kwargs)
    if inspect.isawaitable(res):
        await res


async def notify_crypto_expired(
    bot: Any,
    session: Any,
    invoices: list[Any],
) -> None:
    """Notify users once when their pending crypto invoice expires without on-chain confirmation."""
    send_fn = getattr(bot, "send_message", None) if bot else None
    if not callable(send_fn) or not invoices:
        return
    try:
        from bot.db.repositories.user_repo import UserRepository

        user_repo = UserRepository(session)
        lang_cache: dict[int, str] = {}
        for inv in invoices:
            tg_id = int(getattr(inv, "telegram_id", 0) or 0)
            if tg_id <= 0:
                continue
            if tg_id not in lang_cache:
                u = await user_repo.get_by_telegram_id(tg_id)
                lang_cache[tg_id] = getattr(u, "language", "fa") or "fa"
            is_en = lang_cache[tg_id] == "en"
            curr = str(getattr(inv, "currency", "TON") or "TON").upper()
            amt = getattr(inv, "amount_ton", "") or ""
            toman = int(getattr(inv, "amount_toman", 0) or 0)
            if is_en:
                msg = (
                    f"⏰ <b>Crypto Invoice Expired ({curr})</b>\n\n"
                    f"Your top-up invoice for <code>{amt} {curr}</code> ({toman:,} Toman) expired "
                    f"because no matching confirmed transfer was detected on-chain within the time window.\n\n"
                    f"💡 If you have already sent the funds, please check the TxID/network or contact support with your transaction hash."
                )
            else:
                msg = (
                    f"⏰ <b>انقضای مهلت فاکتور ارز دیجیتال ({curr})</b>\n\n"
                    f"مهلت فاکتور شارژ <code>{amt} {curr}</code> ({toman:,} تومان) بدون تأیید واریز در شبکه به پایان رسید.\n\n"
                    f"💡 در صورتی که تراکنش را ارسال کرده‌اید ولی تأیید نشده است، شناسه تراکنش (TxID) و شبکه انتقال را بررسی کرده یا به پشتیبانی پیام دهید."
                )
            try:
                await _safe_send(send_fn, tg_id, msg)
            except Exception as send_err:
                logger.debug("Failed sending crypto expiry notice to %s: %s", tg_id, send_err)
    except Exception as exc:
        logger.debug("notify_crypto_expired skipped: %s", exc)


async def notify_crypto_credit(
    bot: Any,
    session: Any,
    invoice: Any,
    new_bal: int,
    *,
    currency_code: str,
    currency_fa: str,
    emoji: str,
    explorer_label: str,
    tx_url: str,
    send_user: bool = True,
) -> None:
    """Send Telegram notifications to user and admin topic AFTER DB commit."""
    if not bot:
        return
    amount_crypto = getattr(invoice, "amount_ton", "") or ""
    amount_toman = int(getattr(invoice, "amount_toman", 0) or 0)
    try:
        from bot.common import admin_thread_kwargs
        from bot.config import get_settings
        from bot.services.app_settings import get_store_settings

        settings = get_settings()
        store = await get_store_settings(session)

        if send_user:
            from bot.services.menu import build_tma_open_markup

            user_msg = (
                f"✅ <b>شارژ موفق حساب با {currency_fa} ({currency_code})</b>\n\n"
                f"{emoji} مقدار واریزی: <code>{amount_crypto} {currency_code}</code>\n"
                f"💰 مبلغ شارژ: <b>{amount_toman:,} تومان</b>\n"
                f"👛 موجودی جدید: <b>{new_bal:,} تومان</b>"
            )
            tma_kb = build_tma_open_markup("fa", path="/app?tab=wallet")
            await bot.send_message(
                invoice.telegram_id,
                user_msg,
                **({"reply_markup": tma_kb} if tma_kb is not None else {}),
            )

        if settings.ADMIN_CHAT_ID:
            topic_id = (
                getattr(store, "topic_crypto", None)
                or settings.ADMIN_TOPIC_CRYPTO
                or getattr(store, "topic_topups", None)
                or settings.ADMIN_TOPIC_TOPUPS
            )
            thread_kwargs = admin_thread_kwargs(topic_id=topic_id)
            admin_msg = (
                f"{emoji} <b>واریز جدید با ارز {currency_fa} ({currency_code})</b>\n"
                f"──────────────────\n"
                f"👤 کاربر: <code>{invoice.telegram_id}</code>\n"
                f"💰 مبلغ تومانی: <b>{amount_toman:,} تومان</b>\n"
                f"{emoji} مقدار دریافتی: <code>{amount_crypto} {currency_code}</code>\n"
                f"🔗 <a href=\"{tx_url}\">مشاهده در {explorer_label}</a>\n\n"
                f"👛 موجودی جدید: <b>{new_bal:,} تومان</b>"
            )
            await bot.send_message(settings.ADMIN_CHAT_ID, admin_msg, **thread_kwargs)
    except Exception as n_err:
        logger.warning("Failed notifying user/admin of %s topup: %s", currency_code, n_err)
