"""TMA TRX (Tron) and POL (Polygon) invoice, verification, and TronLink bridge endpoints."""
from __future__ import annotations

import html
import json
import logging
import math
import re
import time
import urllib.parse
from typing import Any

from aiohttp import web

logger = logging.getLogger(__name__)


def _topup():
    from bot.web import user_topup
    return user_topup


async def post_user_topup_trx(request: web.Request) -> web.Response:
    """Create a TRX (Tron) invoice for authenticated user."""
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
        if not (getattr(store, "trx_enabled", False) and getattr(store, "trx_wallet_address", "") and store.trx_wallet_address.strip()):
            return web.json_response({"ok": False, "message": "پرداخت با ترون (TRX) در حال حاضر غیرفعال است."}, status=400)

        pre_err = await tp._validate_amount_and_active_invoice_mutex(session, telegram_id, amount, store)
        if pre_err:
            return pre_err

        from bot.services.crypto.trx import fetch_trx_rate
        trx_rate = getattr(store, "trx_rate_toman", 0)
        if trx_rate <= 0:
            trx_rate = await fetch_trx_rate(0)
        if trx_rate <= 0:
            return web.json_response(
                {"ok": False, "message": "نرخ ترون در حال حاضر در دسترس نیست. لطفاً دقایقی دیگر تلاش کنید یا از روش‌های دیگر پرداخت استفاده نمایید."},
                status=503,
            )

        crypto_repo = tp.CryptoRepository(session)
        base_suns = max(1_000_000, math.ceil((amount / trx_rate) * 100) * 10_000)
        suns = await crypto_repo.allocate_unique_crypto_units(base_suns, 100, "TRX", max_steps=99)
        trx_amount_str = f"{suns / 1_000_000:.4f}"

        invoice = await crypto_repo.create_invoice(
            telegram_id=telegram_id,
            amount_toman=amount,
            amount_ton=trx_amount_str,
            nanotons=suns,
            pay_address=store.trx_wallet_address.strip(),
            expires_minutes=60,
            currency="TRX",
        )
        await session.commit()
        logger.info("Created TRX invoice: id=%s tg_id=%s amount_toman=%s trx_amount=%s trx_rate=%s", invoice.id, telegram_id, amount, trx_amount_str, trx_rate)

        return web.json_response({
            "ok": True,
            "invoice": {
                "id": invoice.id,
                "amount_toman": invoice.amount_toman,
                "amount_trx": trx_amount_str,
                "suns": suns,
                "trx_rate_toman": trx_rate,
                "pay_address": invoice.pay_address,
                "comment": invoice.comment,
                "currency": "TRX",
                "expires_minutes": 60,
            },
        })


async def _verify_chain_invoice(
    request: web.Request,
    *,
    verify_fn: Any,
    notify_fn: Any,
    empty_hash_msg: str,
) -> web.Response:
    """Shared TxID/TxHash verification flow for TRX and POL invoices."""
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
    tx_hash = (body.get("tx_hash") or "").strip()
    if not invoice_id:
        return web.json_response({"ok": False, "message": "شناسه فاکتور الزامی است."}, status=400)
    if not tx_hash:
        return web.json_response({"ok": False, "message": empty_hash_msg}, status=400)

    try:
        inv_id_int = int(invoice_id)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "شناسه فاکتور نامعتبر است."}, status=400)

    telegram_id = int(user_auth["id"])
    cache = request.app.get("cache")

    async with tp.db_session(request) as session:
        inv = await tp.CryptoRepository(session).get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "فاکتور یافت نشد."}, status=404)

        if inv.status == "paid":
            w = await tp.WalletRepository(session).get_wallet(telegram_id)
            return web.json_response({
                "ok": True,
                "paid": True,
                "new_balance": (w.balance if w else 0),
                "message": "این فاکتور قبلاً تسویه شده است.",
            })

        ok, new_bal, msg = await verify_fn(
            session=session, invoice=inv, tx_hash=tx_hash, bot=request.app.get("bot"), notify=False
        )
        if ok:
            await session.commit()
            await notify_fn(request.app.get("bot"), session, inv, new_bal, tx_hash)
            await tp._invalidate_user_caches(cache, telegram_id)
            return web.json_response({"ok": True, "paid": True, "new_balance": new_bal, "message": msg})

        return web.json_response({"ok": True, "paid": False, "message": msg})


async def post_user_topup_trx_verify(request: web.Request) -> web.Response:
    """Verify on-chain TxID for a TRX invoice submitted by user."""
    from bot.services.crypto.trx import notify_trx_credit, verify_and_credit_trx_invoice
    return await _verify_chain_invoice(
        request,
        verify_fn=verify_and_credit_trx_invoice,
        notify_fn=notify_trx_credit,
        empty_hash_msg="لطفاً شناسه تراکنش (TxID) را وارد نمایید.",
    )


async def post_user_topup_pol(request: web.Request) -> web.Response:
    """Create a POL (Polygon) invoice for authenticated user."""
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
        if not (getattr(store, "pol_enabled", False) and getattr(store, "pol_wallet_address", "") and store.pol_wallet_address.strip()):
            return web.json_response({"ok": False, "message": "پرداخت با پلیگان (POL) در حال حاضر غیرفعال است."}, status=400)

        pre_err = await tp._validate_amount_and_active_invoice_mutex(session, telegram_id, amount, store)
        if pre_err:
            return pre_err

        from bot.services.crypto.pol import fetch_pol_rate
        pol_rate = getattr(store, "pol_rate_toman", 0)
        if pol_rate <= 0:
            pol_rate = await fetch_pol_rate(0)
        if pol_rate <= 0:
            return web.json_response(
                {"ok": False, "message": "نرخ پلیگان در حال حاضر در دسترس نیست. لطفاً دقایقی دیگر تلاش کنید یا از روش‌های دیگر پرداخت استفاده نمایید."},
                status=503,
            )

        crypto_repo = tp.CryptoRepository(session)
        base_wei = max(10_000_000_000_000_000, math.ceil((amount / pol_rate) * 1000) * 1_000_000_000_000_000)
        wei = await crypto_repo.allocate_unique_crypto_units(base_wei, 100_000_000_000_000, "POL", max_steps=99)
        pol_amount_str = f"{wei / 1e18:.4f}"

        invoice = await crypto_repo.create_invoice(
            telegram_id=telegram_id,
            amount_toman=amount,
            amount_ton=pol_amount_str,
            nanotons=wei,
            pay_address=store.pol_wallet_address.strip(),
            expires_minutes=60,
            currency="POL",
        )
        await session.commit()
        logger.info("Created POL invoice: id=%s tg_id=%s amount_toman=%s pol_amount=%s pol_rate=%s", invoice.id, telegram_id, amount, pol_amount_str, pol_rate)

        return web.json_response({
            "ok": True,
            "invoice": {
                "id": invoice.id,
                "amount_toman": invoice.amount_toman,
                "amount_pol": pol_amount_str,
                "wei": str(wei),
                "pol_rate_toman": pol_rate,
                "pay_address": invoice.pay_address,
                "comment": invoice.comment,
                "currency": "POL",
                "expires_minutes": 60,
            },
        })


async def post_user_topup_pol_verify(request: web.Request) -> web.Response:
    """Verify on-chain TxID/TxHash for a POL invoice submitted by user."""
    from bot.services.crypto.pol import notify_pol_credit, verify_and_credit_pol_invoice
    return await _verify_chain_invoice(
        request,
        verify_fn=verify_and_credit_pol_invoice,
        notify_fn=notify_pol_credit,
        empty_hash_msg="لطفاً شناسه تراکنش یا هش (TxHash) را وارد نمایید.",
    )


async def get_user_topup_trx_redirect(request: web.Request) -> web.Response:
    """Intermediary redirect page for launching TronLink and other Tron wallets safely outside TMA."""
    address = (request.query.get("address") or "").strip()
    amount_raw = (request.query.get("amount") or "0").strip()

    if not (re.match(r"^T[1-9A-HJ-NP-Za-km-z]{33}$", address) or re.match(r"^41[0-9a-fA-F]{40}$", address)):
        return web.Response(text="آدرس کیف پول ترون نامعتبر است.", status=400)

    try:
        amt_float = float(amount_raw)
        if amt_float <= 0 or amt_float > 10_000_000:
            raise ValueError
        amount = f"{amt_float:.6f}".rstrip("0").rstrip(".")
        _ = int(round(amt_float * 1_000_000))
    except (ValueError, TypeError):
        return web.Response(text="مبلغ ترون نامعتبر است.", status=400)

    action_id = str(int(time.time() * 1000))
    param_obj = {
        "url": str(request.url),
        "callbackUrl": str(request.url),
        "action": "transfer",
        "actionId": action_id,
        "protocol": "TronLink",
        "version": "1.0",
        "chainId": "0x2b6653dc",
        "dappName": "Remnabot Cloud",
        "dappIcon": f"{request.scheme}://{request.host}/static/img/apps/v2rayng.png",
        "to": address,
        "amount": str(amount),
        "tokenId": "0",
        "contract": "",
    }
    encoded_param = urllib.parse.quote(json.dumps(param_obj))
    tronlink_url = f"tronlinkoutside://pull.activity?param={encoded_param}"
    tron_uri = f"tron:{address}?amount={amount}"

    safe_tronlink_url = html.escape(tronlink_url)
    safe_tron_uri = html.escape(tron_uri)
    safe_addr = html.escape(address)
    safe_amt = html.escape(amount)
    from bot.web.server import build_bridge_asset_tags

    is_dev = bool(request.app.get("is_dev", False)) if getattr(request, "app", None) is not None else False
    asset_tags = build_bridge_asset_tags(is_dev=is_dev)

    page_html = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>انتقال با کیف پول ترون</title>
  {asset_tags}
</head>
<body data-auto-open-url="{safe_tronlink_url}" data-auto-open-delay="120">
  <div class="card card-tron">
    <div class="bridge-icon">⚡️</div>
    <h2 class="bridge-title">انتقال مستقیم با کیف پول ترون</h2>
    <p class="bridge-desc bridge-desc-muted">در حال هدایت به کیف پول ترون... اگر به صورت خودکار باز نشد، دکمه زیر را لمس فرمایید:</p>
    <a href="{safe_tronlink_url}" data-fallback="{safe_tron_uri}" class="btn btn-tronlink">⚡️ باز کردن مستقیم در ترون‌لینک (TronLink)</a>
    <a href="{safe_tron_uri}" class="btn btn-secondary-wallet">باز کردن در Trust Wallet / سایر کیف پول‌ها</a>
    <button type="button" class="btn btn-secondary btn-copy-bridge" data-copy-text="{safe_addr}" data-copied-msg="آدرس کیف پول ترون کپی شد.">📋 کپی آدرس ترون</button>
    <div class="info-box">
      <div>مبلغ دقیق: <b class="amt-highlight">{safe_amt} TRX</b></div>
      <div class="addr-line">{safe_addr}</div>
    </div>
  </div>
</body>
</html>"""
    return web.Response(text=page_html, content_type="text/html", charset="utf-8")
