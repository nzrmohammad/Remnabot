"""TMA TON, TON Connect, and active crypto invoice endpoints."""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone

from aiohttp import web

from bot.services.crypto.ton import fetch_ton_transactions

logger = logging.getLogger(__name__)


def _topup():
    from bot.web import user_topup
    return user_topup


async def post_user_topup_crypto(request: web.Request) -> web.Response:
    """Create a TON crypto invoice for authenticated user."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    try:
        amount = int(body.get("amount") or 0)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "مبلغ نامعتبر است."}, status=400)

    telegram_id = int(user_auth["id"])
    async with tp.db_session(request) as session:
        inv_err = await tp.enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await tp.get_store_settings(session)
        if not (store.crypto_enabled and store.ton_wallet_address and store.ton_rate_toman > 0):
            return web.json_response({"ok": False, "message": "پرداخت ارز دیجیتال در حال حاضر غیرفعال است."}, status=400)

        pre_err = await tp._validate_amount_and_active_invoice_mutex(session, telegram_id, amount, store)
        if pre_err:
            return pre_err

        crypto_repo = tp.CryptoRepository(session)
        ton_amount = math.ceil((amount / store.ton_rate_toman) * 10_000) / 10_000
        nanotons = int(round(ton_amount * 1_000_000_000))
        invoice = await crypto_repo.create_invoice(
            telegram_id=telegram_id,
            amount_toman=amount,
            amount_ton=f"{ton_amount:.4f}",
            nanotons=nanotons,
            pay_address=store.ton_wallet_address,
            expires_minutes=60,
        )
        await session.commit()
        logger.info("Created TON invoice: id=%s tg_id=%s amount_toman=%s ton_amount=%s ton_rate=%s", invoice.id, telegram_id, amount, ton_amount, store.ton_rate_toman)

        deep_link = f"ton://transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={invoice.comment}"
        universal_link = f"https://app.tonkeeper.com/transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={invoice.comment}"
        return web.json_response({
            "ok": True,
            "invoice": {
                "id": invoice.id,
                "amount_toman": invoice.amount_toman,
                "amount_ton": invoice.amount_ton,
                "nanotons": invoice.nanotons,
                "ton_rate_toman": store.ton_rate_toman,
                "pay_address": invoice.pay_address,
                "comment": invoice.comment,
                "deep_link": deep_link,
                "universal_link": universal_link,
                "expires_minutes": 60,
            },
        })


async def get_user_topup_crypto_active(request: web.Request) -> web.Response:
    """Return active pending crypto invoice (TON, TRX, or POL) for the user."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    async with tp.db_session(request) as session:
        crypto_repo = tp.CryptoRepository(session)
        invoice = await crypto_repo.get_pending_by_user(telegram_id)
        if not invoice:
            return web.json_response({"ok": True, "has_active": False})

        exp_utc = tp._as_utc(invoice.expires_at)
        now = datetime.now(timezone.utc)
        if exp_utc <= now:
            invoice.status = "expired"
            await session.commit()
            return web.json_response({"ok": True, "has_active": False})

        remaining_secs = max(0, int((exp_utc - now).total_seconds()))
        currency = getattr(invoice, "currency", "TON") or "TON"
        deep_link = f"ton://transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={invoice.comment}" if currency == "TON" else None
        universal_link = f"https://app.tonkeeper.com/transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={invoice.comment}" if currency == "TON" else None

        return web.json_response({
            "ok": True,
            "has_active": True,
            "invoice": {
                "id": invoice.id,
                "amount_toman": invoice.amount_toman,
                "amount_ton": invoice.amount_ton,
                "amount_trx": invoice.amount_ton,
                "amount_pol": invoice.amount_ton,
                "currency": currency,
                "nanotons": int(invoice.nanotons or 0),
                "suns": int(invoice.nanotons or 0),
                "wei": str(invoice.nanotons or 0),
                "pay_address": invoice.pay_address,
                "comment": invoice.comment,
                "deep_link": deep_link,
                "universal_link": universal_link,
                "remaining_seconds": remaining_secs,
            },
        })


async def _verify_ton_submission(
    request: web.Request,
    *,
    already_paid_key: str,
    already_paid_msg: str | None,
    success_msg: str,
    pending_msg: str,
) -> web.Response:
    """Shared verification flow for TON manual check and TON Connect submit."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    invoice_id = body.get("invoice_id")
    if not invoice_id:
        return web.json_response({"ok": False, "message": "شناسه فاکتور الزامی است."}, status=400)
    try:
        inv_id_int = int(invoice_id)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "شناسه فاکتور نامعتبر است."}, status=400)

    cache = request.app.get("cache")
    telegram_id = int(user_auth["id"])

    async with tp.db_session(request) as session:
        inv = await tp.CryptoRepository(session).get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "فاکتور یافت نشد."}, status=404)

        if getattr(inv, "currency", "TON") != "TON":
            return web.json_response({"ok": False, "message": "این فاکتور مربوط به شبکه تون (TON) نمی‌باشد."}, status=400)

        if inv.status == "paid":
            w = await tp.WalletRepository(session).get_wallet(telegram_id)
            resp: dict[str, object] = {"ok": True, "paid": True, already_paid_key: (w.balance if w else 0)}
            if already_paid_msg:
                resp["message"] = already_paid_msg
            return web.json_response(resp)

        now = datetime.now(timezone.utc)
        inv_exp = getattr(inv, "expires_at", None)
        exp_utc = (inv_exp if inv_exp.tzinfo else inv_exp.replace(tzinfo=timezone.utc)) if inv_exp else now
        is_recently_expired = inv.status == "expired" and (now - exp_utc) <= timedelta(hours=2)
        if inv.status in ("expired", "cancelled") and not is_recently_expired:
            return web.json_response({"ok": False, "message": "فاکتور منقضی یا لغو شده است."}, status=400)

        store = await tp.get_store_settings(session)
        txs = await fetch_ton_transactions(store.ton_wallet_address)
        from bot.services.crypto.ton import verify_and_credit_ton_invoice

        matched, new_bal, _ = await verify_and_credit_ton_invoice(
            session, inv, txs, allow_expired=True, bot=request.app.get("bot")
        )
        if matched:
            await session.commit()
            await tp._invalidate_user_caches(cache, telegram_id)
            return web.json_response({"ok": True, "paid": True, "new_balance": new_bal, "message": success_msg})

        return web.json_response({"ok": True, "paid": False, "message": pending_msg})


async def post_user_topup_crypto_check(request: web.Request) -> web.Response:
    """Verify on-chain payment for a TON invoice."""
    return await _verify_ton_submission(
        request,
        already_paid_key="balance",
        already_paid_msg=None,
        success_msg="پرداخت با موفقیت تایید شد و کیف پول شارژ گردید!",
        pending_msg="تراکنش هنوز در شبکه تون شناسایی نشده است. لطفاً چند لحظه بعد دوباره بررسی کنید.",
    )


async def post_user_topup_tonconnect_submit(request: web.Request) -> web.Response:
    """Submit transaction hash from TON Connect 2.0 wallet transaction."""
    return await _verify_ton_submission(
        request,
        already_paid_key="new_balance",
        already_paid_msg="پرداخت قبلاً انجام شده است.",
        success_msg="پرداخت با والت رسمی تلگرام با موفقیت تأیید شد!",
        pending_msg="تراکنش ثبت شد و در حال پردازش در شبکه تون است. تا لحظاتی دیگر حساب شما شارژ می‌شود.",
    )


async def post_user_topup_crypto_cancel(request: web.Request) -> web.Response:
    """Cancel an active pending crypto invoice (TON, TRX, or POL)."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    invoice_id = body.get("invoice_id")
    async with tp.db_session(request) as session:
        crypto_repo = tp.CryptoRepository(session)
        if invoice_id:
            try:
                inv = await crypto_repo.get_by_id(int(invoice_id))
            except (ValueError, TypeError):
                inv = None
        else:
            inv = await crypto_repo.get_pending_by_user(telegram_id)

        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "فاکتور یافت نشد."}, status=404)
        if inv.status != "pending":
            return web.json_response({"ok": False, "message": "فقط فاکتورهای در انتظار پرداخت قابل لغو هستند."}, status=400)

        inv.status = "cancelled"
        logger.info("Cancelled crypto invoice: id=%s tg_id=%s currency=%s", inv.id, telegram_id, getattr(inv, "currency", "TON"))
        await session.commit()
        return web.json_response({"ok": True, "status": "cancelled", "message": "فاکتور با موفقیت لغو شد."})
