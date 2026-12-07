"""TMA Chain Gateway (TRX, POL, BNB, DOGE, SOL, XRP, XLM) invoice, verification, and TronLink bridge endpoints."""
from __future__ import annotations

import html
import json
import logging
import re
import time
import urllib.parse
from typing import Any

from aiohttp import web

from bot.services.crypto.chains import CHAIN_GATEWAY_SPECS, allocate_chain_invoice_amount

logger = logging.getLogger(__name__)


def _topup():
    from bot.web import user_topup
    return user_topup


def _get_chain_handlers(currency: str) -> tuple[Any, Any, Any]:
    """Lazy-import (fetch_rate_fn, verify_invoice_fn, notify_fn) for a chain currency."""
    if currency == "TRX":
        from bot.services.crypto.trx import (
            fetch_trx_rate,
            notify_trx_credit,
            verify_and_credit_trx_invoice,
        )
        return fetch_trx_rate, verify_and_credit_trx_invoice, notify_trx_credit
    if currency == "POL":
        from bot.services.crypto.pol import (
            fetch_pol_rate,
            notify_pol_credit,
            verify_and_credit_pol_invoice,
        )
        return fetch_pol_rate, verify_and_credit_pol_invoice, notify_pol_credit
    if currency == "BNB":
        from bot.services.crypto.bnb import (
            fetch_bnb_rate,
            notify_bnb_credit,
            verify_and_credit_bnb_invoice,
        )
        return fetch_bnb_rate, verify_and_credit_bnb_invoice, notify_bnb_credit
    if currency == "DOGE":
        from bot.services.crypto.doge import (
            fetch_doge_rate,
            notify_doge_credit,
            verify_and_credit_doge_invoice,
        )
        return fetch_doge_rate, verify_and_credit_doge_invoice, notify_doge_credit
    if currency == "SOL":
        from bot.services.crypto.sol import (
            fetch_sol_rate,
            notify_sol_credit,
            verify_and_credit_sol_invoice,
        )
        return fetch_sol_rate, verify_and_credit_sol_invoice, notify_sol_credit
    if currency == "XRP":
        from bot.services.crypto.xrp import (
            fetch_xrp_rate,
            notify_xrp_credit,
            verify_and_credit_xrp_invoice,
        )
        return fetch_xrp_rate, verify_and_credit_xrp_invoice, notify_xrp_credit
    from bot.services.crypto.xlm import (
        fetch_xlm_rate,
        notify_xlm_credit,
        verify_and_credit_xlm_invoice,
    )
    return fetch_xlm_rate, verify_and_credit_xlm_invoice, notify_xlm_credit


async def _create_chain_invoice(request: web.Request, currency: str) -> web.Response:
    """Shared invoice creation pipeline across supported chain gateways."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    spec = CHAIN_GATEWAY_SPECS[currency]
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    is_en = tp.resolve_tma_lang(request) == "en"
    try:
        amount = int(body.get("amount") or 0)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "Invalid amount." if is_en else "مبلغ نامعتبر است."}, status=400)

    telegram_id = int(user_auth["id"])
    async with tp.db_session(request) as session:
        inv_err = await tp.enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await tp.get_store_settings(session)
        wallet_addr = str(getattr(store, spec.wallet_field, "") or "").strip()
        if not (getattr(store, spec.enabled_field, False) and wallet_addr):
            msg = (
                f"{spec.name_en} ({spec.code}) payment is currently disabled."
                if is_en
                else f"پرداخت با {spec.name_fa} ({spec.code}) در حال حاضر غیرفعال است."
            )
            return web.json_response({"ok": False, "message": msg}, status=400)

        pre_err = await tp._validate_amount_and_active_invoice_mutex(session, telegram_id, amount, store, is_en=is_en)
        if pre_err:
            return pre_err

        fetch_rate_fn, _, _ = _get_chain_handlers(currency)
        rate_val = int(getattr(store, spec.rate_field, 0) or 0)
        if rate_val <= 0:
            rate_val = await fetch_rate_fn(0)
        if rate_val <= 0:
            msg = (
                f"{spec.name_en} ({spec.code}) exchange rate is temporarily unavailable. Please try again shortly or choose another payment method."
                if is_en
                else f"نرخ {spec.name_fa} در حال حاضر در دسترس نیست. لطفاً دقایقی دیگر تلاش کنید یا از روش‌های دیگر پرداخت استفاده نمایید."
            )
            return web.json_response({"ok": False, "message": msg}, status=503)

        crypto_repo = tp.CryptoRepository(session)
        units, amt_str = await allocate_chain_invoice_amount(crypto_repo, spec, amount, rate_val)

        invoice = await crypto_repo.create_invoice(
            telegram_id=telegram_id,
            amount_toman=amount,
            amount_ton=amt_str,
            nanotons=units,
            pay_address=wallet_addr,
            expires_minutes=60,
            currency=spec.code,
        )
        await session.commit()
        logger.info(
            "Created %s invoice: id=%s tg_id=%s amount_toman=%s amt=%s rate=%s",
            spec.code,
            invoice.id,
            telegram_id,
            amount,
            amt_str,
            rate_val,
        )

        unit_val: int | str = str(units) if spec.unit_key == "wei" else int(units)
        inv_payload: dict[str, Any] = {
            "id": invoice.id,
            "amount_toman": invoice.amount_toman,
            spec.amount_field: amt_str,
            spec.unit_key: unit_val,
            spec.rate_field: rate_val,
            "pay_address": invoice.pay_address,
            "comment": invoice.comment,
            "currency": spec.code,
            "expires_minutes": 60,
        }
        if spec.code == "SOL":
            inv_payload["deep_link"] = f"solana:{invoice.pay_address}?amount={amt_str}"

        return web.json_response({"ok": True, "invoice": inv_payload})


async def _verify_chain_invoice(request: web.Request, currency: str) -> web.Response:
    """Shared TxID/TxHash verification flow across supported chain gateway invoices."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    spec = CHAIN_GATEWAY_SPECS[currency]
    _, verify_fn, notify_fn = _get_chain_handlers(currency)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    from bot.services.crypto.chains import translate_chain_message

    is_en = tp.resolve_tma_lang(request) == "en"
    lang_code = "en" if is_en else "fa"
    invoice_id = body.get("invoice_id")
    tx_hash = (body.get("tx_hash") or "").strip()
    if not invoice_id:
        return web.json_response({"ok": False, "message": "Invoice ID is required." if is_en else "شناسه فاکتور الزامی است."}, status=400)
    if not tx_hash:
        return web.json_response(
            {"ok": False, "message": f"Please enter your {spec.code} transaction hash/ID." if is_en else f"لطفاً {spec.hash_label_fa} را وارد نمایید."},
            status=400,
        )

    try:
        inv_id_int = int(invoice_id)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "Invalid invoice ID." if is_en else "شناسه فاکتور نامعتبر است."}, status=400)

    telegram_id = int(user_auth["id"])
    cache = request.app.get("cache")

    async with tp.db_session(request) as session:
        inv = await tp.CryptoRepository(session).get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "Invoice not found." if is_en else "فاکتور یافت نشد."}, status=404)

        if inv.status == "paid":
            w = await tp.WalletRepository(session).get_wallet(telegram_id)
            return web.json_response({
                "ok": True,
                "paid": True,
                "new_balance": (w.balance if w else 0),
                "message": "This invoice has already been paid and settled." if is_en else "این فاکتور قبلاً تسویه شده است.",
            })

        ok, new_bal, msg = await verify_fn(
            session=session, invoice=inv, tx_hash=tx_hash, bot=request.app.get("bot"), notify=False
        )
        localized_msg = translate_chain_message(msg, currency_code=spec.code, currency_en=spec.name_en, lang=lang_code)
        if ok:
            already_settled = "قبلاً پرداخت و تسویه شده" in str(msg or "") or "قبلاً تسویه شده" in str(msg or "")
            if not already_settled:
                await session.commit()
                await notify_fn(request.app.get("bot"), session, inv, new_bal, tx_hash)
                await tp._invalidate_user_caches(cache, telegram_id)
            return web.json_response({"ok": True, "paid": True, "new_balance": new_bal, "message": localized_msg})

        return web.json_response({"ok": True, "paid": False, "message": localized_msg})


async def post_user_topup_trx(request: web.Request) -> web.Response:
    return await _create_chain_invoice(request, "TRX")


async def post_user_topup_trx_verify(request: web.Request) -> web.Response:
    return await _verify_chain_invoice(request, "TRX")


async def post_user_topup_pol(request: web.Request) -> web.Response:
    return await _create_chain_invoice(request, "POL")


async def post_user_topup_pol_verify(request: web.Request) -> web.Response:
    return await _verify_chain_invoice(request, "POL")


async def post_user_topup_bnb(request: web.Request) -> web.Response:
    return await _create_chain_invoice(request, "BNB")


async def post_user_topup_bnb_verify(request: web.Request) -> web.Response:
    return await _verify_chain_invoice(request, "BNB")


async def post_user_topup_doge(request: web.Request) -> web.Response:
    return await _create_chain_invoice(request, "DOGE")


async def post_user_topup_doge_verify(request: web.Request) -> web.Response:
    return await _verify_chain_invoice(request, "DOGE")


async def post_user_topup_sol(request: web.Request) -> web.Response:
    return await _create_chain_invoice(request, "SOL")


async def post_user_topup_sol_verify(request: web.Request) -> web.Response:
    return await _verify_chain_invoice(request, "SOL")


async def post_user_topup_xrp(request: web.Request) -> web.Response:
    return await _create_chain_invoice(request, "XRP")


async def post_user_topup_xrp_verify(request: web.Request) -> web.Response:
    return await _verify_chain_invoice(request, "XRP")


async def post_user_topup_xlm(request: web.Request) -> web.Response:
    return await _create_chain_invoice(request, "XLM")


async def post_user_topup_xlm_verify(request: web.Request) -> web.Response:
    return await _verify_chain_invoice(request, "XLM")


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
