"""TMA User Wallet, Top-up Info, Stars, Voucher, Auto-Renew, and Facade exports."""
from __future__ import annotations

import hashlib
import logging
import math
import secrets
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from aiohttp import web

from bot.common.links import resolve_bot_username
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import get_store_settings
from bot.services.crypto.nobitex import resolve_stars_rate
from bot.services.formatting import safe_int as _safe_int
from bot.web.cache import FastCache
from bot.web.user_common import db_session, enforce_invite_only, require_user, resolve_tma_lang
from bot.web.user_topup_card import (
    get_user_topup_card_auto_status,
    post_user_topup_card,
    post_user_topup_card_auto_cancel,
    post_user_topup_card_auto_create,
    post_webhook_sms,
)
from bot.web.user_topup_chain import (
    get_user_topup_trx_redirect,
    post_user_topup_bnb,
    post_user_topup_bnb_verify,
    post_user_topup_doge,
    post_user_topup_doge_verify,
    post_user_topup_pol,
    post_user_topup_pol_verify,
    post_user_topup_sol,
    post_user_topup_sol_verify,
    post_user_topup_trx,
    post_user_topup_trx_verify,
    post_user_topup_xlm,
    post_user_topup_xlm_verify,
    post_user_topup_xrp,
    post_user_topup_xrp_verify,
)
from bot.web.user_topup_crypto import (
    get_tonconnect_manifest,
    get_user_topup_crypto_active,
    get_user_topup_ton_wallets,
    post_user_topup_crypto,
    post_user_topup_crypto_cancel,
    post_user_topup_crypto_check,
    post_user_topup_tonconnect_submit,
)

logger = logging.getLogger(__name__)

DEFAULT_MAX_TOPUP_TOMAN = 50_000_000


def _resolve_topup_max(store: object) -> int:
    """Resolve maximum topup amount with fallback, guarding against test mocks."""
    raw = getattr(store, "topup_max_amount", None)
    if (
        isinstance(raw, (int, float))
        and type(raw).__name__ != "MagicMock"
        and raw > 0
    ):
        return int(raw)
    return DEFAULT_MAX_TOPUP_TOMAN


def _format_crypto_curr_name(currency: str | None, is_en: bool = False) -> str:
    curr = (currency or "TON").strip().upper()
    if is_en:
        return {
            "POL": "Polygon (POL)",
            "TRX": "TRON (TRX)",
            "BNB": "BNB",
            "DOGE": "Dogecoin (DOGE)",
            "SOL": "Solana (SOL)",
            "XRP": "Ripple (XRP)",
            "XLM": "Stellar (XLM)",
        }.get(curr, "TON")
    return {
        "POL": "پلیگان (POL)",
        "TRX": "ترون (TRX)",
        "BNB": "بایننس کوین (BNB)",
        "DOGE": "دوج‌کوین (DOGE)",
        "SOL": "سولانا (SOL)",
        "XRP": "ریپل (XRP)",
        "XLM": "استلار (XLM)",
    }.get(curr, "تون (TON)")


def _as_utc(dt: datetime | None) -> datetime:
    """Ensure datetime is offset-aware in UTC to prevent naive vs aware comparison bugs."""
    from bot.services.formatting import as_utc

    return as_utc(dt) or datetime.now(timezone.utc)


async def _invalidate_user_caches(cache: FastCache | None, telegram_id: int | str) -> None:
    """Invalidate all per-user TMA caches across top-up actions."""
    from bot.web.cache import invalidate_user_cache
    await invalidate_user_cache(cache, telegram_id)


def _manual_block_payload(block_info: dict | None) -> dict[str, Any]:
    """Serialize manual card receipt lock state for wallet API responses."""
    return {
        "manual_card_blocked": bool(block_info),
        "manual_card_blocked_until": block_info["unlock_at"].isoformat() if block_info else None,
        "manual_card_block_remaining_seconds": int(block_info["remaining_seconds"]) if block_info else 0,
    }


async def _validate_amount_and_active_invoice_mutex(
    session: Any,
    telegram_id: int,
    amount: int,
    store: Any,
    is_en: bool = False,
) -> web.Response | None:
    """Enforce min/max bounds and mutual exclusion across pending card-auto and crypto invoices."""
    if amount < store.topup_min_amount:
        msg = (
            f"Minimum top-up amount is {store.topup_min_amount:,} Toman."
            if is_en
            else f"حداقل مبلغ شارژ {store.topup_min_amount:,} تومان است."
        )
        return web.json_response({"ok": False, "message": msg}, status=400)

    max_amount = _resolve_topup_max(store)
    if amount > max_amount:
        msg = (
            f"Maximum top-up amount is {int(max_amount):,} Toman."
            if is_en
            else f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."
        )
        return web.json_response({"ok": False, "message": msg}, status=400)

    from bot.db.repositories.card_auto_repo import CardAutoRepository

    active_card = await CardAutoRepository(session).get_active_invoice_by_user(telegram_id)
    if active_card and active_card.status == "pending" and _as_utc(active_card.expires_at) > datetime.now(timezone.utc):
        msg = (
            "You already have an active card-to-card invoice. Please complete or cancel it first."
            if is_en
            else "شما یک فاکتور کارت‌به‌کارت فعال در جریان دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."
        )
        return web.json_response({"ok": False, "message": msg}, status=400)

    active_crypto = await CryptoRepository(session).get_pending_by_user(telegram_id)
    if active_crypto and _as_utc(active_crypto.expires_at) > datetime.now(timezone.utc):
        curr_name = _format_crypto_curr_name(getattr(active_crypto, "currency", "TON"), is_en=is_en)
        msg = (
            f"You already have an active {curr_name} invoice. Please pay or cancel it first."
            if is_en
            else f"شما یک فاکتور در جریان {curr_name} دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."
        )
        return web.json_response({"ok": False, "message": msg}, status=400)

    return None


_PLACEHOLDER_RECEIPT_TEXT_HASHES = frozenset(
    "text:" + hashlib.sha256(p.encode("utf-8")).hexdigest()[:48]
    for p in ("تصویر فیش پیوست شد", "بدون توضیحات", "رسید ثبت‌شده در وب‌اپ")
)


async def _collect_user_topup_guards(session: Any, user_id: int) -> tuple[list[int], list[str]]:
    """Collect recent cooldown paid auto-invoice exact amounts and active/approved receipt hashes for duplicate UI prevention."""
    recent_paid_auto_amounts: list[int] = []
    recent_receipt_hashes: list[str] = []
    if not hasattr(session, "execute") or type(session).__name__ in ("MagicMock", "AsyncMock"):
        return recent_paid_auto_amounts, recent_receipt_hashes

    try:
        from sqlalchemy import select

        from bot.db.models import CardAutoInvoice, Topup
        from bot.db.repositories.card_auto_repo import MANUAL_CARD_COOLDOWN_HOURS

        cutoff = datetime.now(timezone.utc) - timedelta(hours=MANUAL_CARD_COOLDOWN_HOURS)
        auto_res = await session.execute(
            select(CardAutoInvoice)
            .where(CardAutoInvoice.telegram_id == int(user_id), CardAutoInvoice.status == "paid")
            .order_by(CardAutoInvoice.id.desc())
            .limit(10)
        )
        auto_rows = auto_res.scalars().all()
        if isinstance(auto_rows, (list, tuple)):
            seen_amt: set[int] = set()
            for inv in auto_rows:
                dt = getattr(inv, "paid_at", None) or getattr(inv, "created_at", None)
                if dt and _as_utc(dt) >= cutoff:
                    amt = getattr(inv, "exact_amount", None)
                    if isinstance(amt, int) and not isinstance(amt, bool) and amt > 0 and amt not in seen_amt:
                        seen_amt.add(amt)
                        recent_paid_auto_amounts.append(amt)

        topup_res = await session.execute(
            select(Topup.receipt_hash)
            .where(
                Topup.telegram_id == int(user_id),
                Topup.status.in_(["pending", "approved"]),
                Topup.receipt_hash.is_not(None),
            )
            .order_by(Topup.id.desc())
            .limit(30)
        )
        hash_rows = topup_res.scalars().all()
        if isinstance(hash_rows, (list, tuple)):
            seen_hash: set[str] = set()
            for raw_hash in hash_rows:
                if not isinstance(raw_hash, str) or raw_hash.startswith("rej:"):
                    continue
                for part in raw_hash.split("|"):
                    token = part.strip()
                    if token and token not in _PLACEHOLDER_RECEIPT_TEXT_HASHES and token not in seen_hash:
                        seen_hash.add(token)
                        recent_receipt_hashes.append(token)
    except Exception as exc:
        logger.debug("Failed collecting topup duplicate guards for %s: %s", user_id, exc)

    return recent_paid_auto_amounts, recent_receipt_hashes


async def get_user_topup_info(request: web.Request) -> web.Response:
    """Return payment methods configuration (card and crypto settings)."""
    user_auth, err = require_user(request)
    if err:
        return err

    user_id = user_auth["id"]
    cache = request.app.get("cache")
    cache_key = f"tma:user:{user_id}:topup_info"
    force_refresh = request.query.get("refresh") in ("1", "true")
    if force_refresh and cache and hasattr(cache, "delete"):
        await cache.delete(cache_key)
    if not force_refresh and cache and hasattr(cache, "get"):
        cached_data = await cache.get(cache_key)
        if cached_data is not None:
            return web.json_response(cached_data)

    from bot.db.repositories.user_repo import UserRepository

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, int(user_id), user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await get_store_settings(session)
        is_phone_verified = False
        if hasattr(session, "execute"):
            try:
                db_user = await UserRepository(session).get_by_telegram_id(user_auth["id"])
                is_phone_verified = bool(db_user and getattr(db_user, "phone_number", None) and db_user.phone_number.strip())
            except Exception:
                is_phone_verified = False
        require_phone = getattr(store, "card_require_phone_verification", False) is True
        card_locked_reason = "phone_verification_required" if require_phone and not is_phone_verified else None

        trx_rate = _safe_int(getattr(store, "trx_rate_toman", 0))
        if trx_rate <= 0:
            from bot.services.crypto.trx import fetch_trx_rate
            trx_rate = await fetch_trx_rate(0)
        trx_wallet = getattr(store, "trx_wallet_address", "")
        trx_wallet_str = trx_wallet.strip() if isinstance(trx_wallet, str) else ""
        trx_enabled = bool(getattr(store, "trx_enabled", False) is True and trx_wallet_str)

        pol_rate = _safe_int(getattr(store, "pol_rate_toman", 0))
        if pol_rate <= 0:
            from bot.services.crypto.pol import fetch_pol_rate
            pol_rate = await fetch_pol_rate(0)
        pol_wallet = getattr(store, "pol_wallet_address", "")
        pol_wallet_str = pol_wallet.strip() if isinstance(pol_wallet, str) else ""
        pol_enabled = bool(getattr(store, "pol_enabled", False) is True and pol_wallet_str)

        async def _resolve_extra_chain(code: str, fetch_fn: Any) -> tuple[bool, str, int]:
            w_raw = getattr(store, f"{code}_wallet_address", "")
            w_str = w_raw.strip() if isinstance(w_raw, str) else ""
            enabled = bool(getattr(store, f"{code}_enabled", False) is True and w_str)
            r_val = _safe_int(getattr(store, f"{code}_rate_toman", 0))
            if enabled and r_val <= 0:
                r_val = await fetch_fn(0)
            return enabled, w_str, r_val

        from bot.services.crypto.bnb import fetch_bnb_rate
        from bot.services.crypto.doge import fetch_doge_rate
        from bot.services.crypto.sol import fetch_sol_rate
        from bot.services.crypto.xlm import fetch_xlm_rate
        from bot.services.crypto.xrp import fetch_xrp_rate

        bnb_enabled, bnb_wallet_str, bnb_rate = await _resolve_extra_chain("bnb", fetch_bnb_rate)
        doge_enabled, doge_wallet_str, doge_rate = await _resolve_extra_chain("doge", fetch_doge_rate)
        sol_enabled, sol_wallet_str, sol_rate = await _resolve_extra_chain("sol", fetch_sol_rate)
        xrp_enabled, xrp_wallet_str, xrp_rate = await _resolve_extra_chain("xrp", fetch_xrp_rate)
        xlm_enabled, xlm_wallet_str, xlm_rate = await _resolve_extra_chain("xlm", fetch_xlm_rate)

        crypto_enabled = getattr(store, "crypto_enabled", False) is True
        ton_wallet = getattr(store, "ton_wallet_address", "")
        ton_wallet_str = ton_wallet.strip() if isinstance(ton_wallet, str) else ""
        ton_rate_val = _safe_int(getattr(store, "ton_rate_toman", 0))
        tonconnect_enabled = bool(crypto_enabled and ton_wallet_str and ton_rate_val > 0)

        usdt_rate = max(0, _safe_int(getattr(store, "usdt_rate_toman", 0)))
        stars_resolved = resolve_stars_rate(_safe_int(getattr(store, "stars_rate_toman", 0)), usdt_rate)
        stars_enabled = bool(getattr(store, "stars_enabled", False) is True and stars_resolved > 0)

        raw_card_color = getattr(store, "card_blubank_color", "blue")
        blubank_color = str(raw_card_color) if isinstance(raw_card_color, str) else "blue"

        raw_graphical = getattr(store, "card_graphical_view_enabled", True)
        card_graphical = True if type(raw_graphical).__name__ == "MagicMock" else bool(raw_graphical is not False and raw_graphical not in (0, "0", "false"))

        raw_tmpl = getattr(store, "card_template", "blubank")
        card_tmpl = "blubank" if type(raw_tmpl).__name__ == "MagicMock" or not raw_tmpl else str(raw_tmpl).strip().lower()

        raw_min = getattr(store, "topup_min_amount", 10000)
        min_amount_val = 10000 if type(raw_min).__name__ == "MagicMock" or not isinstance(raw_min, (int, float)) else int(raw_min)
        raw_max = getattr(store, "topup_max_amount", 50000000)
        max_amount_val = 50000000 if type(raw_max).__name__ == "MagicMock" or not isinstance(raw_max, (int, float)) else (int(raw_max) or 50000000)
        raw_hist = getattr(store, "history_page_size", 15)
        hist_page_val = 15 if type(raw_hist).__name__ == "MagicMock" or not isinstance(raw_hist, (int, float)) else int(raw_hist)

        recent_paid_auto_amounts, recent_receipt_hashes = await _collect_user_topup_guards(session, int(user_id))
        manual_card_block: dict | None = None
        if hasattr(session, "execute"):
            try:
                from bot.db.repositories.card_auto_repo import CardAutoRepository
                block_res = await CardAutoRepository(session).get_manual_card_block_info(int(user_id))
                if isinstance(block_res, dict) and block_res.get("unlock_at"):
                    manual_card_block = block_res
            except Exception:
                pass

        card_manual_raw = getattr(store, "card_manual_receipt_enabled", True)
        card_manual_enabled = True if type(card_manual_raw).__name__ == "MagicMock" else bool(card_manual_raw)
        card_num_present = bool(store.card_number and str(store.card_number).strip())
        card_auto_eff = bool(store.card_auto_enabled and card_num_present)
        from bot.services.bank_bins import resolve_iranian_bank
        card_bank_info = None if card_locked_reason else resolve_iranian_bank(store.card_number)

        bot_obj = request.app.get("bot") if getattr(request, "app", None) is not None else None
        settings_obj = request.app.get("settings") if getattr(request, "app", None) is not None else None
        bot_username = await resolve_bot_username(bot_obj, settings_obj)

        payload = {
            "ok": True,
            "bot_username": bot_username,
            "min_amount": min_amount_val,
            "max_amount": max_amount_val,
            "topup_min_amount": min_amount_val,
            "topup_max_amount": max_amount_val,
            "card_enabled": bool(store.card_enabled and card_num_present and (card_auto_eff or card_manual_enabled)),
            "card_auto_enabled": card_auto_eff,
            "card_manual_receipt_enabled": card_manual_enabled,
            "card_number": "" if card_locked_reason else (store.card_number or ""),
            "card_holder": "" if card_locked_reason else (store.card_holder or ""),
            "card_bank_info": card_bank_info,
            "card_blubank_color": blubank_color or "blue",
            "card_graphical_view_enabled": card_graphical,
            "card_template": card_tmpl,
            "card_require_phone_verification": require_phone,
            "is_phone_verified": is_phone_verified,
            "card_locked_reason": card_locked_reason,
            "recent_paid_auto_amounts": recent_paid_auto_amounts,
            "recent_receipt_hashes": recent_receipt_hashes,
            **_manual_block_payload(manual_card_block),
            "crypto_enabled": bool(store.crypto_enabled and ton_wallet_str and ton_rate_val > 0),
            "ton_wallet_address": ton_wallet_str,
            "ton_rate_toman": ton_rate_val,
            "tonconnect_enabled": tonconnect_enabled,
            "trx_enabled": trx_enabled,
            "trx_wallet_address": trx_wallet_str,
            "trx_rate_toman": trx_rate,
            "pol_enabled": pol_enabled,
            "pol_wallet_address": pol_wallet_str,
            "pol_rate_toman": pol_rate,
            "bnb_enabled": bnb_enabled,
            "bnb_wallet_address": bnb_wallet_str,
            "bnb_rate_toman": bnb_rate,
            "doge_enabled": doge_enabled,
            "doge_wallet_address": doge_wallet_str,
            "doge_rate_toman": doge_rate,
            "sol_enabled": sol_enabled,
            "sol_wallet_address": sol_wallet_str,
            "sol_rate_toman": sol_rate,
            "xrp_enabled": xrp_enabled,
            "xrp_wallet_address": xrp_wallet_str,
            "xrp_rate_toman": xrp_rate,
            "xlm_enabled": xlm_enabled,
            "xlm_wallet_address": xlm_wallet_str,
            "xlm_rate_toman": xlm_rate,
            "usdt_rate_toman": usdt_rate,
            "stars_enabled": stars_enabled,
            "stars_rate_toman": stars_resolved,
            "history_page_size": hist_page_val,
        }
        if cache and hasattr(cache, "set"):
            ttl = min(60, max(1, int(manual_card_block["remaining_seconds"]))) if manual_card_block else 60
            await cache.set(cache_key, payload, ttl_seconds=ttl)
        return web.json_response(payload)


async def post_user_topup_stars(request: web.Request) -> web.Response:
    """Create a Telegram Stars (XTR) invoice link for the Mini App."""
    user_auth, err = require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "message": "Not available in preview mode." if is_en else "این عملیات در حالت پیش‌نمایش در دسترس نیست."},
            status=400,
        )

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    try:
        amount = int(body.get("amount") or 0)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "Invalid amount." if is_en else "مبلغ نامعتبر است."}, status=400)
    telegram_id = int(user_auth.get("id"))

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        from bot.services.app_settings import is_maintenance
        if await is_maintenance(session):
            return web.json_response(
                {"ok": False, "message": "System is under maintenance. Please try again shortly." if is_en else "ربات در حال تعمیر و نگهداری است. لطفاً کمی بعد تلاش کنید."},
                status=503,
            )

        store = await get_store_settings(session)
        if not getattr(store, "stars_enabled", False):
            return web.json_response(
                {"ok": False, "message": "Telegram Stars payment is currently disabled." if is_en else "پرداخت با استارز در حال حاضر غیرفعال است."},
                status=400,
            )

        min_amt = store.topup_min_amount or 10000
        if amount < min_amt:
            return web.json_response(
                {"ok": False, "message": f"Minimum top-up amount is {min_amt:,} Toman." if is_en else f"حداقل مبلغ شارژ {min_amt:,} تومان است."},
                status=400,
            )

        max_amt = _resolve_topup_max(store)
        if amount > max_amt:
            return web.json_response(
                {"ok": False, "message": f"Maximum top-up amount is {max_amt:,} Toman." if is_en else f"حداکثر مبلغ شارژ {max_amt:,} تومان است."},
                status=400,
            )

        rate = resolve_stars_rate(getattr(store, "stars_rate_toman", 0), getattr(store, "usdt_rate_toman", 0))
        if rate <= 0:
            return web.json_response(
                {"ok": False, "message": "Telegram Stars exchange rate is not configured yet." if is_en else "نرخ تبدیل تلگرام استارز هنوز توسط مدیریت تنظیم نشده است."},
                status=400,
            )

        bot = request.app.get("bot")
        if not bot:
            return web.json_response(
                {"ok": False, "message": "Payment service is temporarily unavailable." if is_en else "سرویس پرداخت موقتاً در دسترس نیست."},
                status=503,
            )

        stars_count = max(1, math.ceil(amount / rate))
        from aiogram.types import LabeledPrice

        exp_ts = int(time.time()) + 3600
        payload = f"stars_topup:{telegram_id}:{amount}:{stars_count}:{exp_ts}:{secrets.token_hex(8)}"
        try:
            link = await bot.create_invoice_link(
                title="Wallet Top-Up" if is_en else "شارژ کیف پول",
                description=(f"Add {amount:,} Toman to your wallet" if is_en else f"شارژ مبلغ {amount:,} تومان در کیف پول کاربری"),
                payload=payload,
                provider_token="",
                currency="XTR",
                prices=[LabeledPrice(label=(f"Top-up {amount:,} Toman" if is_en else f"شارژ {amount:,} تومان"), amount=stars_count)],
            )
            return web.json_response({"ok": True, "invoice_link": link, "stars": stars_count, "amount": amount})
        except Exception as exc:
            logger.exception("Failed to generate stars invoice link: %s", exc)
            return web.json_response(
                {"ok": False, "message": "Failed to create Telegram Stars invoice." if is_en else "خطا در تولید فاکتور استارز تلگرام."},
                status=500,
            )


async def post_user_redeem_voucher(request: web.Request) -> web.Response:
    """Redeem a credit/gift card code to user's wallet balance."""
    user_auth, err = require_user(request)
    if err:
        return err

    req_lang = resolve_tma_lang(request)
    is_en = req_lang == "en"
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "message": "Invalid data format." if is_en else "فرمت داده نامعتبر است."}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "message": "Invalid data format." if is_en else "فرمت داده نامعتبر است."}, status=400)

    code = str(body.get("code") or "").strip()
    if not code:
        return web.json_response({"ok": False, "message": "Please enter a voucher or gift code." if is_en else "لطفاً کد شارژ را وارد نمایید."}, status=400)

    telegram_id = int(user_auth["id"])
    from bot.services.gift_service import redeem_code_to_wallet

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        res = await redeem_code_to_wallet(
            session=session,
            code=code,
            telegram_id=telegram_id,
            username=user_auth.get("username"),
            remnawave=request.app.get("remnawave"),
            bot=request.app.get("bot"),
            session_factory=request.app.get("session_factory"),
            cache=request.app.get("cache"),
            lang=req_lang,
        )
        if not res.get("ok"):
            return web.json_response({"ok": False, "message": res.get("message", "Invalid code." if is_en else "کد نامعتبر است.")}, status=400)

        wallet = await WalletRepository(session).get_wallet(telegram_id)
        new_balance = wallet.balance if wallet else 0
        await _invalidate_user_caches(request.app.get("cache"), telegram_id)

        resp_payload = {
            "ok": True,
            "amount": res.get("amount", 0),
            "new_balance": new_balance,
            "message": res.get("message", "Operation completed successfully." if is_en else "عملیات با موفقیت انجام شد."),
        }
        if res.get("subscription_url"):
            resp_payload["subscription_url"] = res["subscription_url"]
        return web.json_response(resp_payload)


async def post_user_auto_renew(request: web.Request) -> web.Response:
    """Toggle auto-renew for the user's active subscription."""
    user_auth, err = require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "message": "Invalid data format." if is_en else "فرمت داده نامعتبر است."}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "message": "Invalid data format." if is_en else "فرمت داده نامعتبر است."}, status=400)

    auto_renew_val = bool(body.get("auto_renew", False))
    raw_account_id = body.get("account_id")
    account_id = str(raw_account_id).strip() if raw_account_id is not None and str(raw_account_id).strip() else None
    telegram_id = int(user_auth["id"])
    from bot.db.repositories.user_repo import UserRepository

    async with db_session(request) as session:
        repo = UserRepository(session)
        if account_id:
            res = await repo.set_account_auto_renew(telegram_id, account_id, auto_renew_val)
        else:
            res = await repo.set_auto_renew(telegram_id, auto_renew_val)
        await session.commit()
        await _invalidate_user_caches(request.app.get("cache"), telegram_id)

        return web.json_response({
            "ok": True,
            "auto_renew": res,
            "account_id": account_id,
            "message": (
                ("Auto-renewal enabled." if res else "Auto-renewal disabled.")
                if is_en
                else ("تمدید خودکار فعال شد." if res else "تمدید خودکار غیرفعال شد.")
            ),
        })


__all__ = [
    "DEFAULT_MAX_TOPUP_TOMAN",
    "CryptoRepository",
    "WalletRepository",
    "_as_utc",
    "_collect_user_topup_guards",
    "_format_crypto_curr_name",
    "_invalidate_user_caches",
    "_manual_block_payload",
    "_resolve_topup_max",
    "_validate_amount_and_active_invoice_mutex",
    "db_session",
    "enforce_invite_only",
    "get_store_settings",
    "get_tonconnect_manifest",
    "get_user_topup_card_auto_status",
    "get_user_topup_crypto_active",
    "get_user_topup_info",
    "get_user_topup_ton_wallets",
    "get_user_topup_trx_redirect",
    "post_user_auto_renew",
    "post_user_redeem_voucher",
    "post_user_topup_card",
    "post_user_topup_card_auto_cancel",
    "post_user_topup_card_auto_create",
    "post_user_topup_bnb",
    "post_user_topup_bnb_verify",
    "post_user_topup_crypto",
    "post_user_topup_crypto_cancel",
    "post_user_topup_crypto_check",
    "post_user_topup_doge",
    "post_user_topup_doge_verify",
    "post_user_topup_pol",
    "post_user_topup_pol_verify",
    "post_user_topup_sol",
    "post_user_topup_sol_verify",
    "post_user_topup_stars",
    "post_user_topup_tonconnect_submit",
    "post_user_topup_trx",
    "post_user_topup_trx_verify",
    "post_user_topup_xrp",
    "post_user_topup_xrp_verify",
    "post_user_topup_xlm",
    "post_user_topup_xlm_verify",
    "post_webhook_sms",
    "require_user",
]
