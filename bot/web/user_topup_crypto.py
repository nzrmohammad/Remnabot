"""TMA TON, TON Connect, and active crypto invoice endpoints."""
from __future__ import annotations

import base64
import ipaddress
import logging
import math
import struct
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

from aiohttp import web

from bot.services.crypto.ton import fetch_ton_transactions

logger = logging.getLogger(__name__)

_DEFAULT_TON_WALLETS: list[dict[str, object]] = [
    {
        "app_name": "telegram",
        "name": "Telegram",
        "image": "https://telegram.org/img/t_logo_2x.png",
        "about_url": "https://telegram.org",
        "universal_url": "https://t.me/sendgrams",
        "deepLink": "tg://sendgrams",
        "bridge": [
            {"type": "js", "key": "telegram"},
            {"type": "sse", "url": "https://tonbridge.telegram.org"},
        ],
        "platforms": ["ios", "android", "chrome", "firefox", "macos", "windows", "linux"],
        "features": [
            {"name": "SendTransaction", "maxMessages": 255, "extraCurrencySupported": False},
            {"name": "SignData", "types": ["text", "binary", "cell"]},
        ],
    },
    {
        "app_name": "gramwallet",
        "name": "Gram Wallet",
        "image": "https://config.ton.org/assets/gramwallet.png",
        "about_url": "https://gramwallet.io",
        "universal_url": "https://connect.gramwallet.io",
        "deepLink": "gramwallet-tc://",
        "bridge": [
            {"type": "js", "key": "gramwallet"},
            {"type": "sse", "url": "https://tonconnectbridge.mytonwallet.org/bridge/"},
        ],
        "platforms": ["ios", "android"],
    },
    {
        "app_name": "telegram-wallet",
        "name": "Wallet in Telegram",
        "image": "https://wallet.tg/images/logo-288.png",
        "about_url": "https://walt.io/",
        "universal_url": "https://t.me/walt?attach=wallet",
        "bridge": [{"type": "sse", "url": "https://walletbot.me/tonconnect-bridge/bridge"}],
        "platforms": ["ios", "android", "macos", "windows", "linux"],
    },
    {
        "app_name": "tonkeeper",
        "name": "Tonkeeper",
        "image": "https://tonkeeper.com/assets/tonconnect-icon.png",
        "about_url": "https://tonkeeper.com",
        "universal_url": "https://app.tonkeeper.com/ton-connect",
        "deepLink": "tonkeeper-tc://",
        "bridge": [
            {"type": "sse", "url": "https://bridge.tonapi.io/bridge"},
            {"type": "js", "key": "tonkeeper"},
        ],
        "platforms": ["ios", "android", "chrome", "firefox", "macos", "windows", "linux"],
    },
    {
        "app_name": "mytonwallet",
        "name": "MyTonWallet",
        "image": "https://static.mywallet.io/mywallet/icon-288.png",
        "about_url": "https://mywallet.io/",
        "universal_url": "https://connect.mytonwallet.org",
        "deepLink": "mytonwallet-tc://",
        "bridge": [
            {"type": "js", "key": "mytonwallet"},
            {"type": "sse", "url": "https://tonconnectbridge.mytonwallet.org/bridge/"},
        ],
        "platforms": ["chrome", "windows", "macos", "linux", "ios", "android", "firefox"],
    },
]


def _encode_ton_comment_boc(comment: str) -> str:
    """Encode UTF-8 invoice comment into standard single-cell Base64 TON BoC payload."""
    raw_comment = str(comment or "").strip().encode("utf-8")[:123]
    if not raw_comment:
        return ""
    payload = b"\x00\x00\x00\x00" + raw_comment
    cell = bytes([0, len(payload) * 2]) + payload
    body = b"\xb5\xee\x9c\x72\x41\x01\x01\x01\x00" + bytes([len(cell)]) + b"\x00" + cell
    crc = 0xFFFFFFFF
    for byte_val in body:
        crc ^= byte_val
        for _ in range(8):
            crc = (crc >> 1) ^ 0x82F63B78 if (crc & 1) else (crc >> 1)
    crc ^= 0xFFFFFFFF
    return base64.b64encode(body + struct.pack("<I", crc)).decode("ascii")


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
        ton_addr = (store.ton_wallet_address or "").strip()
        if not (store.crypto_enabled and ton_addr and store.ton_rate_toman > 0):
            return web.json_response(
                {"ok": False, "message": "Crypto payment is currently disabled." if is_en else "پرداخت ارز دیجیتال در حال حاضر غیرفعال است."},
                status=400,
            )

        pre_err = await tp._validate_amount_and_active_invoice_mutex(session, telegram_id, amount, store, is_en=is_en)
        if pre_err:
            return pre_err

        crypto_repo = tp.CryptoRepository(session)
        ton_amount = max(0.01, math.ceil((amount / store.ton_rate_toman) * 10_000) / 10_000)
        nanotons = int(round(ton_amount * 1_000_000_000))
        invoice = await crypto_repo.create_invoice(
            telegram_id=telegram_id,
            amount_toman=amount,
            amount_ton=f"{ton_amount:.4f}",
            nanotons=nanotons,
            pay_address=ton_addr,
            expires_minutes=60,
        )
        await session.commit()
        logger.info("Created TON invoice: id=%s tg_id=%s amount_toman=%s ton_amount=%s ton_rate=%s", invoice.id, telegram_id, amount, ton_amount, store.ton_rate_toman)

        q_comment = quote(str(invoice.comment or ""), safe="")
        deep_link = f"ton://transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={q_comment}"
        universal_link = f"https://app.tonkeeper.com/transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={q_comment}"
        comment_boc = _encode_ton_comment_boc(invoice.comment or "")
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
                "comment_boc": comment_boc,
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
            recent_closed_status = None
            recent_closed_currency = None
            try:
                from sqlalchemy import select

                from bot.db.models import CryptoInvoice

                cutoff = datetime.now(timezone.utc) - timedelta(minutes=15)
                res_last = await session.execute(
                    select(CryptoInvoice)
                    .where(
                        CryptoInvoice.telegram_id == telegram_id,
                        CryptoInvoice.status.in_(("paid", "expired")),
                    )
                    .order_by(CryptoInvoice.id.desc())
                    .limit(1)
                )
                last_inv = res_last.scalars().first()
                if last_inv is not None:
                    ref_dt = getattr(last_inv, "paid_at", None) or getattr(last_inv, "expires_at", None)
                    if ref_dt and tp._as_utc(ref_dt) >= cutoff:
                        recent_closed_status = last_inv.status
                        recent_closed_currency = getattr(last_inv, "currency", None)
            except Exception:
                pass
            return web.json_response({
                "ok": True,
                "has_active": False,
                "last_closed_status": recent_closed_status,
                "last_closed_currency": recent_closed_currency,
            })

        exp_utc = tp._as_utc(invoice.expires_at)
        now = datetime.now(timezone.utc)
        if exp_utc <= now:
            await crypto_repo.mark_expired_if_overdue(invoice.id)
            await session.commit()
            return web.json_response({
                "ok": True,
                "has_active": False,
                "last_closed_status": "expired",
                "last_closed_currency": getattr(invoice, "currency", None),
            })

        remaining_secs = max(0, int((exp_utc - now).total_seconds()))
        currency = getattr(invoice, "currency", "TON") or "TON"
        if currency == "TON":
            q_comment = quote(str(invoice.comment or ""), safe="")
            deep_link = f"ton://transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={q_comment}"
        elif currency == "SOL":
            deep_link = f"solana:{invoice.pay_address}?amount={invoice.amount_ton}"
        else:
            deep_link = None
        universal_link = (
            f"https://app.tonkeeper.com/transfer/{invoice.pay_address}?amount={invoice.nanotons}&text={quote(str(invoice.comment or ''), safe='')}"
            if currency == "TON"
            else None
        )
        comment_boc = _encode_ton_comment_boc(invoice.comment or "") if currency == "TON" else None

        units_int = int(invoice.nanotons or 0)
        return web.json_response({
            "ok": True,
            "has_active": True,
            "invoice": {
                "id": invoice.id,
                "amount_toman": invoice.amount_toman,
                "amount_ton": invoice.amount_ton,
                "amount_trx": invoice.amount_ton,
                "amount_pol": invoice.amount_ton,
                "amount_bnb": invoice.amount_ton,
                "amount_doge": invoice.amount_ton,
                "amount_sol": invoice.amount_ton,
                "amount_xrp": invoice.amount_ton,
                "amount_xlm": invoice.amount_ton,
                "currency": currency,
                "nanotons": units_int,
                "suns": units_int,
                "wei": str(units_int),
                "koinu": units_int,
                "lamports": units_int,
                "drops": units_int,
                "stroops": units_int,
                "pay_address": invoice.pay_address,
                "comment": invoice.comment,
                "comment_boc": comment_boc,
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

    is_en = tp.resolve_tma_lang(request) == "en"
    invoice_id = body.get("invoice_id")
    if not invoice_id:
        return web.json_response({"ok": False, "message": "Invoice ID is required." if is_en else "شناسه فاکتور الزامی است."}, status=400)
    try:
        inv_id_int = int(invoice_id)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "Invalid invoice ID." if is_en else "شناسه فاکتور نامعتبر است."}, status=400)

    cache = request.app.get("cache")
    telegram_id = int(user_auth["id"])

    async with tp.db_session(request) as session:
        inv = await tp.CryptoRepository(session).get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "Invoice not found." if is_en else "فاکتور یافت نشد."}, status=404)

        if getattr(inv, "currency", "TON") != "TON":
            return web.json_response(
                {"ok": False, "message": "This invoice does not belong to the TON network." if is_en else "این فاکتور مربوط به شبکه تون (TON) نمی‌باشد."},
                status=400,
            )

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
            return web.json_response(
                {"ok": False, "message": "This invoice has expired or been cancelled." if is_en else "فاکتور منقضی یا لغو شده است."},
                status=400,
            )

        store = await tp.get_store_settings(session)
        target_ton_addr = (getattr(inv, "pay_address", None) or "").strip() or (store.ton_wallet_address or "").strip()
        txs = await fetch_ton_transactions(target_ton_addr)
        from bot.services.crypto.ton import notify_ton_payment_admin, verify_and_credit_ton_invoice

        matched, new_bal, tx_hash = await verify_and_credit_ton_invoice(
            session,
            inv,
            txs,
            allow_expired=True,
            bot=request.app.get("bot"),
            polled_address=target_ton_addr,
        )
        if matched:
            await session.commit()
            await tp._invalidate_user_caches(cache, telegram_id)
            await notify_ton_payment_admin(request.app.get("bot"), session, inv, new_bal, tx_hash, store=store)
            return web.json_response({"ok": True, "paid": True, "new_balance": new_bal, "message": success_msg})

        return web.json_response({"ok": True, "paid": False, "message": pending_msg})


async def post_user_topup_crypto_check(request: web.Request) -> web.Response:
    """Verify on-chain payment for a TON invoice."""
    is_en = _topup().resolve_tma_lang(request) == "en"
    return await _verify_ton_submission(
        request,
        already_paid_key="balance",
        already_paid_msg=None,
        success_msg="Payment confirmed and wallet credited!" if is_en else "پرداخت با موفقیت تایید شد و کیف پول شارژ گردید!",
        pending_msg=(
            "Transaction not detected on the TON network yet. Please wait a moment and check again."
            if is_en
            else "تراکنش هنوز در شبکه تون شناسایی نشده است. لطفاً چند لحظه بعد دوباره بررسی کنید."
        ),
    )


async def post_user_topup_tonconnect_submit(request: web.Request) -> web.Response:
    """Submit transaction hash from TON Connect 2.0 wallet transaction."""
    is_en = _topup().resolve_tma_lang(request) == "en"
    return await _verify_ton_submission(
        request,
        already_paid_key="new_balance",
        already_paid_msg="Payment has already been completed." if is_en else "پرداخت قبلاً انجام شده است.",
        success_msg="Payment confirmed via Telegram Wallet!" if is_en else "پرداخت با والت رسمی تلگرام با موفقیت تأیید شد!",
        pending_msg=(
            "Transaction submitted and is being confirmed on the TON network. Your balance will update shortly."
            if is_en
            else "تراکنش ثبت شد و در حال پردازش در شبکه تون است. تا لحظاتی دیگر حساب شما شارژ می‌شود."
        ),
    )


async def post_user_topup_crypto_cancel(request: web.Request) -> web.Response:
    """Cancel an active pending crypto invoice (TON, TRX, or POL)."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    is_en = tp.resolve_tma_lang(request) == "en"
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
            return web.json_response({"ok": False, "message": "Invoice not found." if is_en else "فاکتور یافت نشد."}, status=404)
        if inv.status != "pending":
            return web.json_response(
                {"ok": False, "message": "Only pending invoices can be cancelled." if is_en else "فقط فاکتورهای در انتظار پرداخت قابل لغو هستند."},
                status=400,
            )

        cancelled = await crypto_repo.mark_cancelled(inv.id, telegram_id)
        if not cancelled:
            return web.json_response(
                {"ok": False, "message": "Only pending invoices can be cancelled." if is_en else "فقط فاکتورهای در انتظار پرداخت قابل لغو هستند."},
                status=400,
            )
        logger.info("Cancelled crypto invoice: id=%s tg_id=%s currency=%s", inv.id, telegram_id, getattr(inv, "currency", "TON"))
        await session.commit()
        return web.json_response(
            {"ok": True, "status": "cancelled", "message": "Invoice cancelled successfully." if is_en else "فاکتور با موفقیت لغو شد."}
        )


def _is_local_manifest_host(raw_host: str) -> bool:
    """Return True if request Host refers to localhost or an unspecified/loopback IP."""
    host = str(raw_host or "").strip().lower()
    if not host:
        return True
    if host.startswith("["):
        hostname = host[1:].split("]", 1)[0]
    elif host.count(":") == 1:
        hostname = host.split(":", 1)[0]
    else:
        hostname = host
    if hostname == "localhost" or hostname.endswith(".localhost"):
        return True
    try:
        ip_obj = ipaddress.ip_address(hostname)
        return bool(ip_obj.is_loopback or ip_obj.is_unspecified)
    except ValueError:
        return False


async def get_tonconnect_manifest(request: web.Request) -> web.Response:
    """Serve dynamic TON Connect 2.0 app manifest with permissive CORS for wallet apps."""
    proto = (request.headers.get("X-Forwarded-Proto") or request.scheme or "https").split(",")[0].strip().lower()
    host = (request.headers.get("X-Forwarded-Host") or request.host or "localhost").split(",")[0].strip()
    if proto != "https" and not _is_local_manifest_host(host):
        proto = "https"
    base_url = f"{proto}://{host}"
    app_name = "Remnabot Store"
    icon_url = f"{base_url}/static/img/tonconnect-icon.png"

    try:
        tp = _topup()
        async with tp.db_session(request) as session:
            store = await tp.get_store_settings(session)
            raw_name = (
                getattr(store, "invoice_company_name", "")
                or getattr(store, "bot_name", "")
                or ""
            ).strip()
            if raw_name:
                app_name = raw_name
            raw_logo = (getattr(store, "store_logo_url", "") or "").strip()
            logo_clean = raw_logo.split("?", 1)[0].lower()
            is_raster = logo_clean.endswith((".png", ".jpg", ".jpeg", ".webp", ".gif"))
            if is_raster and raw_logo.startswith(("https://", "http://")):
                icon_url = ("https://" + raw_logo[7:]) if (raw_logo.startswith("http://") and proto == "https") else raw_logo
            elif is_raster and raw_logo.startswith("/"):
                icon_url = f"{base_url}{raw_logo.split('?', 1)[0]}"
    except Exception:
        pass

    return web.json_response(
        {"url": base_url, "name": app_name, "iconUrl": icon_url},
        headers={
            "Access-Control-Allow-Origin": "*",
            "Cache-Control": "public, max-age=300",
        },
    )


async def get_user_topup_ton_wallets(request: web.Request) -> web.Response:
    """Serve TON Connect wallets registry from local origin with remote refresh and built-in fallback."""
    cache = request.app.get("cache") if getattr(request, "app", None) is not None else None
    cache_key = "tonconnect:wallets_v3"
    if cache and hasattr(cache, "get"):
        try:
            cached = await cache.get(cache_key)
            if isinstance(cached, list) and cached:
                return web.json_response(cached, headers={"Cache-Control": "public, max-age=1800"})
        except Exception:
            pass

    wallets = _DEFAULT_TON_WALLETS
    try:
        from bot.services.http_client import shared_http_session
        async with shared_http_session() as http_sess:
            for src_url in (
                "https://config.ton.org/wallets-v2.json",
                "https://raw.githubusercontent.com/ton-blockchain/wallets-list/main/wallets-v2.json",
            ):
                try:
                    async with http_sess.get(src_url, timeout=4) as resp:
                        if resp.status == 200:
                            payload = await resp.json(content_type=None)
                            if isinstance(payload, list) and payload:
                                wallets = payload
                                break
                except Exception:
                    continue
    except Exception:
        pass

    if cache and hasattr(cache, "set") and wallets is not _DEFAULT_TON_WALLETS:
        try:
            await cache.set(cache_key, wallets, ttl_seconds=21600)
        except Exception:
            pass

    return web.json_response(wallets, headers={"Cache-Control": "public, max-age=1800"})
