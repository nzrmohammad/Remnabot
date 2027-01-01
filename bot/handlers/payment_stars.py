"""Telegram Stars (XTR) native payment handling."""
import logging
import time
from datetime import datetime, timezone
from html import escape

from aiogram import Bot, F, Router
from aiogram.types import Message, PreCheckoutQuery
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import admin_thread_kwargs
from bot.db.models import Topup, TopupStatus
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import get_store_settings

logger = logging.getLogger(__name__)
router = Router(name="payment_stars")


@router.pre_checkout_query()
async def stars_pre_checkout_handler(pre_checkout_query: PreCheckoutQuery, bot: Bot):
    """Validate and confirm Telegram Stars pre-checkout inquiry."""
    payload = str(pre_checkout_query.invoice_payload or "")
    if not payload.startswith("stars_topup:"):
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="شناسه فاکتور نامعتبر است."
        )
        return

    parts = payload.split(":")
    if len(parts) < 4:
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="اطلاعات فاکتور مخدوش است."
        )
        return

    try:
        user_tid = int(parts[1])
        amount_toman = int(parts[2])
        stars_count = int(parts[3])
        exp_ts = int(parts[4]) if len(parts) >= 5 else None
    except (ValueError, TypeError):
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="مقادیر فاکتور نامعتبر است."
        )
        return

    if amount_toman <= 0 or stars_count <= 0:
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="مبلغ فاکتور نامعتبر است."
        )
        return

    if exp_ts is not None and int(time.time()) > exp_ts:
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="مهلت پرداخت این فاکتور استارز به پایان رسیده است."
        )
        return

    if pre_checkout_query.from_user.id != user_tid:
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="این فاکتور متعلق به حساب کاربری شما نیست."
        )
        return

    if pre_checkout_query.currency != "XTR":
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="نوع ارز پرداخت نامعتبر است."
        )
        return

    if pre_checkout_query.total_amount < stars_count:
        await bot.answer_pre_checkout_query(
            pre_checkout_query.id, ok=False, error_message="مبلغ پرداختی کمتر از مبلغ فاکتور است."
        )
        return
    try:
        await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)
    except Exception as exc:
        logger.exception("Failed to answer stars pre-checkout query: %s", exc)
        try:
            await bot.answer_pre_checkout_query(
                pre_checkout_query.id, ok=False, error_message="خطا در اعتبارسنجی پرداخت با استارز."
            )
        except Exception as ans_exc:
            logger.debug("Failed to send fallback pre_checkout rejection: %s", ans_exc)


def _mask_stars_payload(payload: str) -> str:
    """Mask nonce and sensitive tokens in stars payload for safe logging."""
    if not payload:
        return ""
    parts = payload.split(":")
    if len(parts) > 5:
        nonce_val = parts[5].strip()
        parts[5] = f"{nonce_val[:4]}***" if len(nonce_val) > 4 else "***"
    return ":".join(parts)


@router.message(F.successful_payment)
async def stars_successful_payment_handler(
    message: Message, bot: Bot, session: AsyncSession, cache=None,
):
    """Credit wallet upon successful Stars payment."""
    sp = message.successful_payment
    if not sp:
        return

    payload = str(sp.invoice_payload or "")
    safe_payload = _mask_stars_payload(payload)
    # Format: stars_topup:{telegram_id}:{amount_toman}:{stars_count}
    parts = payload.split(":")
    if len(parts) < 4 or parts[0] != "stars_topup":
        logger.error("Unrecognized successful_payment payload: %s", safe_payload)
        try:
            from bot.services.error_reporter import report_error
            await report_error(
                bot,
                session=session,
                exc=f"Unrecognized Stars payment payload: {safe_payload}",
                context=f"Stars payment amount={sp.total_amount} XTR",
                user_id=message.from_user.id if message.from_user else None,
            )
        except Exception as rep_exc:
            logger.debug("Failed to report unrecognized Stars payload: %s", rep_exc)
        return

    exp_ts = None
    nonce = None
    try:
        user_tid = int(parts[1])
        amount_toman = int(parts[2])
        stars_count = int(parts[3])
        if len(parts) > 4 and parts[4].isdigit():
            exp_ts = int(parts[4])
        if len(parts) > 5:
            nonce = parts[5].strip()
    except (ValueError, TypeError) as exc:
        logger.exception("Invalid payload numbers in %s", safe_payload)
        try:
            from bot.services.error_reporter import report_error
            await report_error(
                bot,
                session=session,
                exc=exc,
                context=f"Invalid payload numbers in Stars topup: {safe_payload}",
                user_id=message.from_user.id if message.from_user else None,
            )
        except Exception as rep_exc:
            logger.debug("Failed to report invalid Stars payload numbers: %s", rep_exc)
        return

    if amount_toman <= 0 or stars_count <= 0:
        logger.error("Non-positive Stars payload amounts in %s (amount=%s stars=%s)", safe_payload, amount_toman, stars_count)
        try:
            from bot.services.error_reporter import report_error
            await report_error(
                bot,
                session=session,
                exc=f"Non-positive Stars payload values: amount={amount_toman} stars={stars_count}",
                context=f"Stars topup payload={safe_payload}",
                user_id=message.from_user.id if message.from_user else None,
            )
        except Exception as rep_exc:
            logger.debug("Failed to report non-positive Stars payload: %s", rep_exc)
        return

    # 1. Validate expiration timestamp (refund user if payment settled right after deadline)
    if exp_ts and time.time() > exp_ts:
        actual_payer_id = message.from_user.id if message.from_user else user_tid
        if actual_payer_id != user_tid:
            logger.error(
                "Expired Stars payment user mismatch: from_user=%s != payload=%s (charge_id=%s)",
                actual_payer_id, user_tid, sp.telegram_payment_charge_id,
            )
            return
        logger.warning(
            "Expired Stars payment received for charge_id %s (exp_ts=%s, now=%s)",
            sp.telegram_payment_charge_id, exp_ts, int(time.time()),
        )
        paid_hash = f"stars:{sp.telegram_payment_charge_id}"
        refunded_hash = f"refunded_expired:{sp.telegram_payment_charge_id}"
        expired_hash = f"expired:{sp.telegram_payment_charge_id}"
        existing_exp = await session.execute(
            select(Topup).where(Topup.receipt_hash.in_([paid_hash, refunded_hash, expired_hash]))
        )
        if existing_exp.scalar_one_or_none():
            return

        refunded = False
        refund_err: Exception | None = None
        if hasattr(bot, "refund_star_payment") and sp.telegram_payment_charge_id:
            try:
                await bot.refund_star_payment(
                    user_id=user_tid,
                    telegram_payment_charge_id=sp.telegram_payment_charge_id,
                )
                refunded = True
            except Exception as exc:
                refund_err = exc
                logger.exception("Failed to refund expired Stars payment %s: %s", sp.telegram_payment_charge_id, exc)

        try:
            await UserRepository(session).ensure_exists(user_tid)
            exp_topup = Topup(
                telegram_id=user_tid,
                amount=amount_toman,
                status=TopupStatus.REJECTED.value,
                receipt_hash=refunded_hash if refunded else expired_hash,
                decided_at=datetime.now(timezone.utc) if refunded else None,
            )
            session.add(exp_topup)
            await session.commit()
        except Exception as rec_err:
            await session.rollback()
            logger.warning("Failed to record expired stars topup: %s", rec_err)

        try:
            if refunded:
                await bot.send_message(
                    chat_id=user_tid,
                    text=(
                        "⚠️ <b>مهلت پرداخت فاکتور استارز به پایان رسیده بود</b>\n\n"
                        f"⭐️ مبلغ <b>{sp.total_amount:,} XTR</b> به‌صورت خودکار به حساب استارز تلگرام شما بازگردانده شد.\n"
                        "لطفاً در صورت تمایل یک فاکتور جدید ایجاد نمایید."
                    ),
                )
            else:
                await bot.send_message(
                    chat_id=user_tid,
                    text=(
                        "⚠️ <b>مهلت پرداخت فاکتور استارز به پایان رسیده بود</b>\n\n"
                        "بازگشت خودکار استارز با خطا مواجه شد. لطفاً با ارسال شناسه زیر به پشتیبانی اطلاع دهید:\n"
                        f"<code>{escape(str(sp.telegram_payment_charge_id))}</code>"
                    ),
                )
        except Exception as msg_err:
            logger.warning("Failed notifying user %s about expired Stars payment: %s", user_tid, msg_err)

        if not refunded:
            try:
                from bot.services.error_reporter import report_error
                await report_error(
                    bot,
                    session=session,
                    exc=refund_err or f"Expired Stars payment without auto-refund: charge_id={sp.telegram_payment_charge_id}",
                    context=f"Expired Stars payment refund failed for user={user_tid} amount={amount_toman}",
                    user_id=user_tid,
                )
            except Exception as rep_exc:
                logger.debug("Failed to report expired Stars refund failure: %s", rep_exc)
        return

    # 2. Idempotency guard: prevent duplicate crediting via payload nonce or telegram charge ID
    nonce_key = f"stars:nonce:{nonce}" if nonce else None
    nonce_claimed_here = False
    if nonce_key and cache and hasattr(cache, "set_nx"):
        nonce_claimed = await cache.set_nx(nonce_key, "1", ttl_seconds=86400 * 30)
        if not nonce_claimed:
            masked_nonce = f"{nonce[:4]}***" if len(nonce) > 4 else "***"
            logger.warning("Stars payment nonce %s already consumed for charge_id %s, ignoring replay.", masked_nonce, sp.telegram_payment_charge_id)
            return
        nonce_claimed_here = True

    async def _release_nonce() -> None:
        if nonce_claimed_here and nonce_key and cache and hasattr(cache, "delete"):
            try:
                await cache.delete(nonce_key)
            except Exception as del_exc:
                logger.debug("Failed deleting Stars nonce %s: %s", nonce_key, del_exc)

    # Idempotency guard: prevent duplicate crediting if Telegram retries webhook
    receipt_hash = f"stars:{sp.telegram_payment_charge_id}"
    try:
        dup_res = await session.execute(
            select(Topup).where(Topup.receipt_hash == receipt_hash)
        )
    except Exception:
        await _release_nonce()
        raise
    if dup_res.scalar_one_or_none():
        logger.warning("Duplicate Stars payment received for charge_id %s, ignoring.", sp.telegram_payment_charge_id)
        return

    if message.from_user and message.from_user.id != user_tid:
        logger.error(
            "Stars payment from_user %s does not match payload user %s (charge_id=%s)",
            message.from_user.id,
            user_tid,
            sp.telegram_payment_charge_id,
        )
        try:
            await UserRepository(session).ensure_exists(message.from_user.id)
            mismatch_topup = Topup(
                telegram_id=message.from_user.id,
                amount=amount_toman,
                status="rejected",
                receipt_hash=f"mismatch:{sp.telegram_payment_charge_id}",
            )
            session.add(mismatch_topup)
            await session.commit()
        except Exception as rec_err:
            await session.rollback()
            logger.warning("Failed to record stars mismatch topup: %s", rec_err)

        try:
            from bot.services.error_reporter import report_error
            await report_error(
                bot,
                session=session,
                exc=f"Stars payment mismatch: from_user={message.from_user.id} != payload={user_tid}, charge_id={sp.telegram_payment_charge_id}, amount={amount_toman}",
                user_id=message.from_user.id,
            )
        except Exception as rep_exc:
            logger.debug("Failed to report Stars user mismatch: %s", rep_exc)
        return

    if sp.currency != "XTR" or sp.total_amount < stars_count:
        logger.error(
            "Stars payment currency or amount mismatch: currency=%s total=%s expected=%s",
            sp.currency, sp.total_amount, stars_count
        )
        try:
            from bot.services.error_reporter import report_error
            await report_error(
                bot,
                session=session,
                exc=f"Stars amount/currency mismatch: user={user_tid}, currency={sp.currency}, paid={sp.total_amount}, expected={stars_count}",
                user_id=message.from_user.id,
            )
            await message.answer("⚠️ مبلغ یا واحد پرداخت استارز با فاکتور مطابقت ندارد و به پشتیبانی گزارش شد.")
        except Exception as rep_exc:
            logger.debug("Failed to report/notify Stars amount mismatch: %s", rep_exc)
        return

    wallet_repo = WalletRepository(session)
    user_repo = UserRepository(session)

    # Credit the exact requested amount from payload to eliminate rounding errors and rate fluctuations
    credit_toman = amount_toman


    # Atomically credit wallet (including any active Happy Hour bonus) and record topup
    bonus_amt = 0
    try:
        from bot.services.promotions import credit_topup_with_happy_hour

        new_balance, bonus_amt = await credit_topup_with_happy_hour(
            session,
            wallet_repo,
            user_tid,
            int(credit_toman or 0),
            reason="topup_stars",
            reference=receipt_hash,
        )
        topup = Topup(
            telegram_id=user_tid,
            amount=credit_toman,
            status=TopupStatus.APPROVED.value,
            receipt_hash=receipt_hash,
            decided_at=datetime.now(timezone.utc),
        )
        session.add(topup)
        await session.commit()
        if cache and hasattr(cache, "delete"):
            if hasattr(cache, "invalidate_user"):
                await cache.invalidate_user(user_tid)
            else:
                await cache.delete(f"tma:user:{user_tid}")
    except IntegrityError:
        await session.rollback()
        logger.warning("Duplicate Stars payment race condition caught for %s, rolled back credit.", receipt_hash)
        return
    except Exception as exc:
        await session.rollback()
        await _release_nonce()
        logger.error("Failed to credit wallet for Stars topup: user=%s, amount=%s: %s", user_tid, amount_toman, exc)
        try:
            from bot.services.error_reporter import report_error
            await report_error(
                bot,
                session=session,
                exc=exc,
                context=f"Failed to credit wallet after Stars payment: {amount_toman} Toman",
                user_id=user_tid,
            )
        except Exception as rep_exc:
            logger.debug("Failed reporting Stars topup error for %s: %s", user_tid, rep_exc)
        raise

    user = await user_repo.get_by_telegram_id(user_tid)
    first_name = (
        user.full_name
        or (f"@{user.username}" if user.username else None)
        or f"کاربر {user_tid}"
    ) if user else f"کاربر {user_tid}"

    # Notify user
    bonus_line = (
        f"🎁 پاداش ساعت طلایی: <b>+{bonus_amt:,} تومان</b>\n"
        if bonus_amt > 0
        else ""
    )
    receipt_text = (
        f"⭐️ <b>پرداخت با استارز تلگرام با موفقیت انجام شد!</b>\n\n"
        f"💰 مبلغ شارژ شده: <b>{amount_toman:,} تومان</b>\n"
        f"{bonus_line}"
        f"⭐️ ستاره‌های پرداختی: <b>{sp.total_amount:,} XTR</b>\n"
        f"💳 موجودی جدید کیف پول: <b>{new_balance:,} تومان</b>\n\n"
        f"اکنون می‌توانید از موجودی کیف پول خود برای خرید یا تمدید اشتراک استفاده کنید."
    )
    try:
        from bot.db.repositories.report_repo import ReportRepository
        from bot.services.menu import is_clean_scope_enabled, send_clean_user_notice

        rep_prefs = await ReportRepository(session).get_settings(user_tid)
        clean_inv = is_clean_scope_enabled(rep_prefs, "invoices")
        eff_cache = cache or getattr(bot, "__dict__", {}).get("cache")
        await send_clean_user_notice(
            bot,
            user_tid,
            receipt_text,
            cache=eff_cache,
            cache_key=f"clean:invoice:{user_tid}",
            clean_enabled=clean_inv,
        )
    except Exception as exc:
        logger.warning("Failed to send stars confirmation to user %s: %s", user_tid, exc)

    # Sync with Admin Supergroup/Topic
    from bot.config import get_settings
    app_settings = get_settings()
    store_settings = await get_store_settings(session)
    topic_id = (
        store_settings.topic_topups
        or getattr(app_settings, "ADMIN_TOPIC_TOPUPS", None)
        or getattr(store_settings, "topic_crypto", None)
        or getattr(app_settings, "ADMIN_TOPIC_CRYPTO", None)
        or store_settings.topic_alerts
        or getattr(app_settings, "ADMIN_TOPIC_ALERTS", None)
    )
    admin_chat_id = app_settings.ADMIN_CHAT_ID
    if admin_chat_id and topic_id:
        admin_bonus_line = (
            f"🎁 پاداش ساعت طلایی: <b>+{bonus_amt:,} تومان</b>\n"
            if bonus_amt > 0
            else ""
        )
        admin_text = (
            f"⭐️ <b>شارژ موفق از طریق Telegram Stars</b>\n\n"
            f"👤 کاربر: <b>{escape(first_name)}</b> (<code>{user_tid}</code>)\n"
            f"💵 مبلغ: <b>{amount_toman:,} تومان</b>\n"
            f"{admin_bonus_line}"
            f"⭐️ تعداد ستاره: <b>{sp.total_amount:,} Stars</b>\n"
            f"🧾 شناسه تلگرام: <code>{sp.telegram_payment_charge_id}</code>"
        )
        try:
            kwargs = admin_thread_kwargs(topic_id=topic_id)
            await bot.send_message(chat_id=admin_chat_id, text=admin_text, **kwargs)
        except Exception as exc:
            logger.warning("Failed to notify admin of stars payment: %s", exc)
