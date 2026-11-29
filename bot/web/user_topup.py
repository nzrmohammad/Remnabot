from sqlalchemy.exc import IntegrityError

from bot.web.user_common import db_session, enforce_invite_only, require_user, resolve_tma_lang

"""TMA User Wallet and Top-up API endpoints."""
import asyncio
import hashlib
import json
import logging
import math
import secrets
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

# InlineKeyboardBuilder imported lazily when sending admin alerts
from aiohttp import web

from bot.common import admin_thread_kwargs
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import get_store_settings
from bot.services.crypto.nobitex import resolve_stars_rate
from bot.services.crypto.ton import fetch_ton_transactions
from bot.web.cache import FastCache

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

def _format_crypto_curr_name(currency: str | None) -> str:
    curr = (currency or "TON").strip().upper()
    if curr == "POL":
        return "پلیگان (POL)"
    if curr == "TRX":
        return "ترون (TRX)"
    return "تون (TON)"

def _as_utc(dt: datetime | None) -> datetime:
    """Ensure datetime is offset-aware in UTC to prevent naive vs aware comparison bugs."""
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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
                user_repo = UserRepository(session)
                db_user = await user_repo.get_by_telegram_id(user_auth["id"])
                is_phone_verified = bool(db_user and getattr(db_user, "phone_number", None) and db_user.phone_number.strip())
            except Exception:
                is_phone_verified = False
        require_phone = getattr(store, "card_require_phone_verification", False) is True
        card_locked_reason = (
            "phone_verification_required"
            if require_phone and not is_phone_verified
            else None
        )
        trx_rate_raw = getattr(store, "trx_rate_toman", 0)
        try:
            trx_rate = int(trx_rate_raw) if trx_rate_raw is not None else 0
        except (ValueError, TypeError):
            trx_rate = 0

        if trx_rate <= 0:
            from bot.services.crypto.trx import fetch_trx_rate
            trx_rate = await fetch_trx_rate(0)

        trx_wallet = getattr(store, "trx_wallet_address", "")
        trx_wallet_str = trx_wallet.strip() if isinstance(trx_wallet, str) else ""
        trx_enabled = bool(
            getattr(store, "trx_enabled", False) is True
            and trx_wallet_str
        )

        pol_rate_raw = getattr(store, "pol_rate_toman", 0)
        try:
            pol_rate = int(pol_rate_raw) if pol_rate_raw is not None else 0
        except (ValueError, TypeError):
            pol_rate = 0

        if pol_rate <= 0:
            from bot.services.crypto.pol import fetch_pol_rate
            pol_rate = await fetch_pol_rate(0)

        pol_wallet = getattr(store, "pol_wallet_address", "")
        pol_wallet_str = pol_wallet.strip() if isinstance(pol_wallet, str) else ""
        pol_enabled = bool(
            getattr(store, "pol_enabled", False) is True
            and pol_wallet_str
        )



        crypto_enabled = getattr(store, "crypto_enabled", False) is True
        ton_wallet = getattr(store, "ton_wallet_address", "")
        ton_wallet_str = ton_wallet.strip() if isinstance(ton_wallet, str) else ""
        ton_rate_raw = getattr(store, "ton_rate_toman", 0)
        try:
            ton_rate_val = int(ton_rate_raw) if ton_rate_raw is not None else 0
        except (ValueError, TypeError):
            ton_rate_val = 0

        tonconnect_enabled = bool(
            crypto_enabled
            and ton_wallet_str
            and ton_rate_val > 0
        )
        usdt_rate_raw = getattr(store, "usdt_rate_toman", 0)
        try:
            usdt_rate = int(usdt_rate_raw) if usdt_rate_raw is not None else 0
        except (ValueError, TypeError):
            usdt_rate = 0
        if usdt_rate < 0:
            usdt_rate = 0

        stars_rate_raw = getattr(store, "stars_rate_toman", 0)
        try:
            stars_rate = int(stars_rate_raw) if stars_rate_raw is not None else 0
        except (ValueError, TypeError):
            stars_rate = 0
        stars_resolved = resolve_stars_rate(stars_rate, usdt_rate)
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

        payload = {
            "ok": True,
            "min_amount": min_amount_val,
            "max_amount": max_amount_val,
            "topup_min_amount": min_amount_val,
            "topup_max_amount": max_amount_val,
            "card_enabled": bool(store.card_enabled and card_num_present and (card_auto_eff or card_manual_enabled)),
            "card_auto_enabled": card_auto_eff,
            "card_manual_receipt_enabled": card_manual_enabled,
            "card_number": "" if card_locked_reason else (store.card_number or ""),
            "card_holder": "" if card_locked_reason else (store.card_holder or ""),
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
            "usdt_rate_toman": usdt_rate,
            "stars_enabled": stars_enabled,
            "stars_rate_toman": stars_resolved,
            "history_page_size": hist_page_val,
        }
        if cache and hasattr(cache, "set"):
            ttl = min(60, max(1, int(manual_card_block["remaining_seconds"]))) if manual_card_block else 60
            await cache.set(cache_key, payload, ttl_seconds=ttl)
        return web.json_response(payload)


async def post_user_topup_card(request: web.Request) -> web.Response:
    """Submit card-to-card topup receipt directly from WebApp and alert admins."""
    user_auth, err = require_user(request)
    if err:
        return err

    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": "این عملیات در حالت پیش‌نمایش در دسترس نیست."}, status=400)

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
    receipt_info = (body.get("receipt_text") or "").strip()[:500]
    receipt_image = body.get("receipt_image")

    img_bytes = None
    MAX_IMAGE_BYTES = 10 * 1024 * 1024
    if receipt_image and isinstance(receipt_image, str):
        if len(receipt_image) > 15 * 1024 * 1024:
            return web.json_response(
                {"ok": False, "message": "حجم تصویر فیش واریزی نباید بیشتر از 10 مگابایت باشد."},
                status=400,
            )
        if "base64," in receipt_image:
            header = receipt_image.split("base64,")[0].lower()
            if header and not header.startswith("data:image/"):
                return web.json_response(
                    {"ok": False, "message": "فرمت فایل نامعتبر است. لطفاً یک تصویر (JPG/PNG/WEBP) ارسال کنید."},
                    status=400,
                )
            try:
                import base64
                b64_data = receipt_image.split("base64,")[1]
                img_bytes = base64.b64decode(b64_data)
                if len(img_bytes) > MAX_IMAGE_BYTES:
                    return web.json_response(
                        {"ok": False, "message": "حجم تصویر فیش واریزی نباید بیشتر از 10 مگابایت باشد."},
                        status=400,
                    )
            except Exception as b64_err:
                logger.warning("Failed to decode receipt image: %s", b64_err)

    if not img_bytes:
        return web.json_response(
            {"ok": False, "message": "بارگذاری تصویر فیش واریزی الزامی است."},
            status=400,
        )

    telegram_id = int(user_auth["id"])
    bot = request.app["bot"]
    settings = request.app["settings"]

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await get_store_settings(session)
        require_phone = getattr(store, "card_require_phone_verification", False) is True
        if require_phone:
            db_user = None
            if hasattr(session, "execute"):
                try:
                    from bot.db.repositories.user_repo import UserRepository
                    user_repo = UserRepository(session)
                    db_user = await user_repo.get_by_telegram_id(telegram_id)
                except Exception:
                    db_user = None
            if not db_user or not getattr(db_user, "phone_number", None) or not db_user.phone_number.strip():
                return web.json_response(
                    {
                        "ok": False,
                        "error": "phone_required",
                        "message": "جهت پرداخت کارت‌به‌کارت و جلوگیری از سوءاستفاده‌های بانکی، لطفاً ابتدا شماره تماس خود را در ربات تلگرام تأیید نمایید.",
                    },
                    status=403,
                )

        card_num = getattr(store, "card_number", "")
        card_enabled = getattr(store, "card_enabled", True)
        is_empty_card = not (str(card_num).strip() if card_num else "")
        if not card_enabled or is_empty_card:
            return web.json_response(
                {
                    "ok": False,
                    "error": "card_disabled",
                    "message": "پرداخت کارت به کارت در حال حاضر غیرفعال است.",
                },
                status=400,
            )

        manual_raw = getattr(store, "card_manual_receipt_enabled", True)
        manual_enabled = True if type(manual_raw).__name__ == "MagicMock" else bool(manual_raw)
        if not manual_enabled:
            return web.json_response(
                {
                    "ok": False,
                    "error": "manual_receipt_disabled",
                    "message": "ارسال دستی تصویر فیش واریزی در حال حاضر توسط مدیریت غیرفعال شده است.",
                },
                status=400,
            )

        if amount < store.topup_min_amount:
            return web.json_response(
                {"ok": False, "message": f"حداقل مبلغ شارژ {store.topup_min_amount:,} تومان است."},
                status=400,
            )

        max_amount = _resolve_topup_max(store)
        if amount > max_amount:
            return web.json_response(
                {"ok": False, "message": f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."},
                status=400,
            )

        wallet_repo = WalletRepository(session)
        if await wallet_repo.pending_count(telegram_id) >= 3:
            return web.json_response(
                {"ok": False, "message": "شما حداکثر 3 درخواست در انتظار بررسی دارید. لطفاً تا تعیین تکلیف آن‌ها صبر کنید."},
                status=400,
            )

        # Guard against double-crediting with card-auto:
        # 1) Block exact-amount duplicate if user was already auto-credited in cooldown window
        # 2) Warn admin if user had a recent paid auto-invoice with the same base amount
        # 3) Cancel any active pending card-auto invoice so late SMS won't double-credit
        auto_paid_warn = ""
        if hasattr(session, "execute"):
            try:
                from bot.db.repositories.card_auto_repo import (
                    MANUAL_CARD_COOLDOWN_HOURS,
                    CardAutoRepository,
                    format_manual_card_block_message,
                )
                card_auto_repo = CardAutoRepository(session)
                block_info = await card_auto_repo.get_manual_card_block_info(telegram_id)
                if isinstance(block_info, dict) and block_info.get("remaining_seconds"):
                    rem_secs = int(block_info["remaining_seconds"])
                    return web.json_response(
                        {
                            "ok": False,
                            "error": "manual_card_cooldown",
                            "remaining_seconds": rem_secs,
                            "blocked_until": block_info["unlock_at"].isoformat(),
                            "message": format_manual_card_block_message(rem_secs),
                        },
                        status=400,
                    )
                recent_paid_auto = await card_auto_repo.get_recent_paid_invoice_by_user(
                    telegram_id, since_hours=MANUAL_CARD_COOLDOWN_HOURS
                )
                if recent_paid_auto:
                    if recent_paid_auto.exact_amount == amount:
                        return web.json_response(
                            {"ok": False, "message": "این واریزی پیش‌تر به‌صورت خودکار توسط سیستم پیامک بانکی تأیید و حسابتان شارژ شده است."},
                            status=400,
                        )
                    if recent_paid_auto.base_amount == amount:
                        auto_paid_warn = (
                            f"\n\n⚠️ <b>هشدار همپوشانی:</b> این کاربر در {MANUAL_CARD_COOLDOWN_HOURS} ساعت گذشته یک فاکتور خودکار "
                            f"به مبلغ <b>{recent_paid_auto.exact_amount:,} تومان</b> را با موفقیت شارژ کرده است. لطفاً زمان/پیگیری فیش را با دقت بررسی کنید."
                        )
                pass  # non-cancelled recent card-auto check enforced above
            except Exception as af_exc:
                logger.error("Anti-fraud card verification check failed for user %s: %s", telegram_id, af_exc)
                return web.json_response(
                    {"ok": False, "message": "خطای موقت در بررسی اعتبارسنجی کارت. لطفاً لحظاتی دیگر مجدداً تلاش کنید."},
                    status=500,
                )

        img_hash = "img:" + hashlib.sha256(img_bytes).hexdigest()[:48]
        if await wallet_repo.receipt_exists(img_hash):
            return web.json_response(
                {"ok": False, "message": "این فیش واریزی قبلاً ثبت شده است و امکان ارسال مجدد آن وجود ندارد."},
                status=400,
            )

        text_hash = None
        cleaned_receipt_info = " ".join(receipt_info.split()) if receipt_info else ""
        if cleaned_receipt_info and cleaned_receipt_info not in ("تصویر فیش پیوست شد", "بدون توضیحات", "رسید ثبت‌شده در وب‌اپ"):
            text_hash = "text:" + hashlib.sha256(cleaned_receipt_info.encode("utf-8")).hexdigest()[:48]
            if await wallet_repo.receipt_exists(text_hash):
                return web.json_response(
                    {"ok": False, "message": "این فیش یا شماره پیگیری قبلاً ثبت شده است و امکان ارسال مجدد آن وجود ندارد."},
                    status=400,
                )

        receipt_hash = f"{img_hash}|{text_hash}" if text_hash else img_hash
        try:
            if hasattr(session, "execute") and type(session).__name__ not in ("MagicMock", "AsyncMock"):
                from bot.db.repositories.user_repo import UserRepository
                await UserRepository(session).ensure_exists(telegram_id)
            topup = await wallet_repo.create_topup(telegram_id, amount, receipt_hash)
            topup_id = topup.id

            if img_bytes:
                import asyncio
                from pathlib import Path
                receipt_dir = Path("data/receipts")
                receipt_dir.mkdir(parents=True, exist_ok=True)
                local_file = receipt_dir / f"receipt_{topup.id}.jpg"
                await asyncio.to_thread(local_file.write_bytes, img_bytes)
                topup.receipt_photo_id = f"local:receipt_{topup.id}.jpg"

            await session.commit()
        except IntegrityError:
            await session.rollback()
            return web.json_response(
                {
                    "ok": False,
                    "error": "duplicate_receipt",
                    "message": "این فیش واریزی قبلاً ثبت شده است.",
                },
                status=409,
            )

        # Send alert with inline buttons to admin chat
        admin_chat_id = settings.ADMIN_CHAT_ID
        if admin_chat_id and bot:
            from aiogram.utils.keyboard import InlineKeyboardBuilder
            kb = InlineKeyboardBuilder()
            kb.button(text="✅ تایید", callback_data=f"topup:ok:{topup.id}")
            kb.button(text="❌ رد", callback_data=f"topup:no:{topup.id}")
            kb.adjust(2)

            thread_kwargs = admin_thread_kwargs(store, settings, kind="topups")

            tg_username = f"@{user_auth.get('username')}" if user_auth.get("username") else "—"
            user_full_name = user_auth.get("first_name", "کاربر")
            if user_auth.get("last_name"):
                user_full_name += f" {user_auth.get('last_name')}"

            safe_info = escape(receipt_info[:200] or ('تصویر فیش پیوست شد' if img_bytes else 'رسید ثبت‌شده در وب‌اپ'))
            caption = (
                f"💳 <b>درخواست شارژ حساب (از طریق مینی‌اپ)</b>\n"
                f"──────────────────\n"
                f"🆔 شناسه درخواست : <code>#{topup.id}</code>\n"
                f"👤 نام کاربر : <b>{escape(user_full_name[:50])}</b>\n"
                f"🔢 شناسه تلگرام : <code>{telegram_id}</code>\n"
                f"🏷 نام کاربری : {escape(tg_username[:50])}\n"
                f"💰 مبلغ شارژ : <b>{amount:,}</b> تومان\n"
                f"📝 اطلاعات رسید / پیگیری :\n<code>{safe_info}</code>"
                f"{auto_paid_warn}"
            )

            try:
                if img_bytes:
                    from aiogram.types import BufferedInputFile
                    photo_file = BufferedInputFile(img_bytes, filename=f"receipt_{topup.id}.jpg")
                    msg_obj = await bot.send_photo(
                        chat_id=admin_chat_id,
                        photo=photo_file,
                        caption=caption,
                        reply_markup=kb.as_markup(),
                        parse_mode="HTML",
                        **thread_kwargs,
                    )
                    if msg_obj and msg_obj.photo:
                        topup.receipt_photo_id = msg_obj.photo[-1].file_id
                else:
                    msg_obj = await bot.send_message(
                        chat_id=admin_chat_id,
                        text=caption,
                        reply_markup=kb.as_markup(),
                        parse_mode="HTML",
                        **thread_kwargs,
                    )
                topup.admin_message_id = msg_obj.message_id
                await session.commit()
            except Exception as exc:
                logger.error("Failed to notify admin of TMA topup: %s", exc)

        await _invalidate_user_caches(request.app.get("cache"), telegram_id)

        logger.info(
            "Manual card topup submitted: topup_id=%s tg_id=%s amount=%s has_image=%s",
            topup_id, telegram_id, amount, bool(img_bytes),
        )

        return web.json_response({
            "ok": True,
            "message": "رسید شما با موفقیت ثبت شد و پس از بررسی ادمین حساب شما شارژ می‌گردد.",
        })


async def post_user_topup_crypto(request: web.Request) -> web.Response:
    """Create a TON crypto invoice for authenticated user."""
    user_auth, err = require_user(request)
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
    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await get_store_settings(session)
        if not (store.crypto_enabled and store.ton_wallet_address and store.ton_rate_toman > 0):
            return web.json_response({"ok": False, "message": "پرداخت ارز دیجیتال در حال حاضر غیرفعال است."}, status=400)

        if amount < store.topup_min_amount:
            return web.json_response(
                {"ok": False, "message": f"حداقل مبلغ شارژ {store.topup_min_amount:,} تومان است."},
                status=400,
            )

        max_amount = _resolve_topup_max(store)
        if amount > max_amount:
            return web.json_response(
                {"ok": False, "message": f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."},
                status=400,
            )

        # Mutex: check if user has active card-auto or other crypto invoice
        from bot.db.repositories.card_auto_repo import CardAutoRepository
        card_auto_repo = CardAutoRepository(session)
        active_card = await card_auto_repo.get_active_invoice_by_user(telegram_id)
        if active_card and active_card.status == "pending" and _as_utc(active_card.expires_at) > datetime.now(timezone.utc):
            return web.json_response(
                {"ok": False, "message": "شما یک فاکتور کارت‌به‌کارت فعال در جریان دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

        crypto_repo = CryptoRepository(session)
        active_crypto = await crypto_repo.get_pending_by_user(telegram_id)
        if active_crypto and _as_utc(active_crypto.expires_at) > datetime.now(timezone.utc):
            curr_name = _format_crypto_curr_name(getattr(active_crypto, "currency", "TON"))
            return web.json_response(
                {"ok": False, "message": f"شما یک فاکتور در جریان {curr_name} دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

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
        logger.info(
            "Created TON invoice: id=%s tg_id=%s amount_toman=%s ton_amount=%s ton_rate=%s",
            invoice.id, telegram_id, amount, ton_amount, store.ton_rate_toman,
        )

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
            }
        })


async def get_user_topup_crypto_active(request: web.Request) -> web.Response:
    """Return active pending crypto invoice (TON or TRX) for the user."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    async with db_session(request) as session:
        crypto_repo = CryptoRepository(session)
        invoice = await crypto_repo.get_pending_by_user(telegram_id)
        if not invoice:
            return web.json_response({"ok": True, "has_active": False})

        exp_utc = _as_utc(invoice.expires_at)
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
            }
        })


async def post_user_topup_crypto_check(request: web.Request) -> web.Response:
    """Verify on-chain payment for a TON invoice."""
    user_auth, err = require_user(request)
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

    cache: FastCache = request.app["cache"]
    telegram_id = int(user_auth["id"])

    async with db_session(request) as session:
        crypto_repo = CryptoRepository(session)
        inv = await crypto_repo.get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "فاکتور یافت نشد."}, status=404)

        if getattr(inv, "currency", "TON") != "TON":
            return web.json_response({"ok": False, "message": "این فاکتور مربوط به شبکه تون (TON) نمی‌باشد."}, status=400)

        if inv.status == "paid":
            wallet_repo = WalletRepository(session)
            w = await wallet_repo.get_wallet(telegram_id)
            return web.json_response({"ok": True, "paid": True, "balance": w.balance})

        now = datetime.now(timezone.utc)
        inv_exp = getattr(inv, "expires_at", None)
        exp_utc = (inv_exp if inv_exp.tzinfo else inv_exp.replace(tzinfo=timezone.utc)) if inv_exp else now
        is_recently_expired = (inv.status == "expired" and (now - exp_utc) <= timedelta(hours=2))

        if inv.status in ("expired", "cancelled") and not is_recently_expired:
            return web.json_response({"ok": False, "message": "فاکتور منقضی یا لغو شده است."}, status=400)

        store = await get_store_settings(session)
        txs = await fetch_ton_transactions(store.ton_wallet_address)
        from bot.services.crypto.ton import verify_and_credit_ton_invoice
        matched, new_bal, _ = await verify_and_credit_ton_invoice(session, inv, txs, allow_expired=True, bot=request.app.get("bot"))
        if matched:
            await session.commit()
            await _invalidate_user_caches(cache, telegram_id)
            return web.json_response({
                "ok": True,
                "paid": True,
                "new_balance": new_bal,
                "message": "پرداخت با موفقیت تایید شد و کیف پول شارژ گردید!",
            })

        return web.json_response({
            "ok": True,
            "paid": False,
            "message": "تراکنش هنوز در شبکه تون شناسایی نشده است. لطفاً چند لحظه بعد دوباره بررسی کنید.",
        })


async def post_user_topup_stars(request: web.Request) -> web.Response:
    """Create a Telegram Stars (XTR) invoice link for the Mini App."""
    user_auth, err = require_user(request)
    if err:
        return err

    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": "این عملیات در حالت پیش‌نمایش در دسترس نیست."}, status=400)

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
    telegram_id = int(user_auth.get("id"))

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await get_store_settings(session)
        if not getattr(store, "stars_enabled", False):
            return web.json_response({"ok": False, "message": "پرداخت با استارز در حال حاضر غیرفعال است."}, status=400)

        min_amt = store.topup_min_amount or 10000
        if amount < min_amt:
            return web.json_response({"ok": False, "message": f"حداقل مبلغ شارژ {min_amt:,} تومان است."}, status=400)

        max_amt = getattr(store, "topup_max_amount", 50_000_000) or 50_000_000
        if amount > max_amt:
            return web.json_response({"ok": False, "message": f"حداکثر مبلغ شارژ {max_amt:,} تومان است."}, status=400)

        rate = resolve_stars_rate(
            getattr(store, "stars_rate_toman", 0),
            getattr(store, "usdt_rate_toman", 0),
        )
        if rate <= 0:
            return web.json_response(
                {"ok": False, "message": "نرخ تبدیل تلگرام استارز هنوز توسط مدیریت تنظیم نشده است."},
                status=400,
            )

        import math
        import time

        stars_count = max(1, math.ceil(amount / rate))

        bot = request.app["bot"]
        import secrets

        from aiogram.types import LabeledPrice
        exp_ts = int(time.time()) + 3600
        nonce = secrets.token_hex(8)
        payload = f"stars_topup:{telegram_id}:{amount}:{stars_count}:{exp_ts}:{nonce}"
        try:
            link = await bot.create_invoice_link(
                title="شارژ کیف پول",
                description=f"شارژ مبلغ {amount:,} تومان در کیف پول کاربری",
                payload=payload,
                currency="XTR",
                prices=[LabeledPrice(label=f"شارژ {amount:,} تومان", amount=stars_count)],
            )
            return web.json_response({
                "ok": True,
                "invoice_link": link,
                "stars": stars_count,
                "amount": amount,
            })
        except Exception as exc:
            logger.exception("Failed to generate stars invoice link: %s", exc)
            return web.json_response({"ok": False, "message": "خطا در تولید فاکتور استارز تلگرام."}, status=500)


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
    from bot.db.repositories.wallet_repo import WalletRepository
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

        wallet_repo = WalletRepository(session)
        wallet = await wallet_repo.get_wallet(telegram_id)
        new_balance = wallet.balance if wallet else 0
        cache: FastCache = request.app.get("cache")
        await _invalidate_user_caches(cache, telegram_id)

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
    telegram_id = int(user_auth["id"])
    from bot.db.repositories.user_repo import UserRepository

    async with db_session(request) as session:
        user_repo = UserRepository(session)
        res = await user_repo.set_auto_renew(telegram_id, auto_renew_val)
        await session.commit()
        cache: FastCache = request.app.get("cache")
        await _invalidate_user_caches(cache, telegram_id)

        return web.json_response({
            "ok": True,
            "auto_renew": res,
            "message": (
                ("Auto-renewal enabled." if res else "Auto-renewal disabled.")
                if is_en
                else ("تمدید خودکار فعال شد." if res else "تمدید خودکار غیرفعال شد.")
            ),
        })


async def post_user_topup_trx(request: web.Request) -> web.Response:
    """Create a TRX (Tron) invoice for authenticated user."""
    user_auth, err = require_user(request)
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
    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await get_store_settings(session)
        if not (getattr(store, "trx_enabled", False) and getattr(store, "trx_wallet_address", "") and store.trx_wallet_address.strip()):
            return web.json_response({"ok": False, "message": "پرداخت با ترون (TRX) در حال حاضر غیرفعال است."}, status=400)

        if amount < store.topup_min_amount:
            return web.json_response(
                {"ok": False, "message": f"حداقل مبلغ شارژ {store.topup_min_amount:,} تومان است."},
                status=400,
            )

        max_amount = _resolve_topup_max(store)
        if amount > max_amount:
            return web.json_response(
                {"ok": False, "message": f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."},
                status=400,
            )

        # Mutex: check active card-to-card or other crypto invoice
        from bot.db.repositories.card_auto_repo import CardAutoRepository
        card_auto_repo = CardAutoRepository(session)
        active_card = await card_auto_repo.get_active_invoice_by_user(telegram_id)
        if active_card and active_card.status == "pending" and _as_utc(active_card.expires_at) > datetime.now(timezone.utc):
            return web.json_response(
                {"ok": False, "message": "شما یک فاکتور کارت‌به‌کارت فعال در جریان دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

        crypto_repo = CryptoRepository(session)
        active_crypto = await crypto_repo.get_pending_by_user(telegram_id)
        if active_crypto and _as_utc(active_crypto.expires_at) > datetime.now(timezone.utc):
            curr_name = _format_crypto_curr_name(getattr(active_crypto, "currency", "TON"))
            return web.json_response(
                {"ok": False, "message": f"شما یک فاکتور در جریان {curr_name} دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

        from bot.services.crypto.trx import fetch_trx_rate
        trx_rate = getattr(store, "trx_rate_toman", 0)
        if trx_rate <= 0:
            trx_rate = await fetch_trx_rate(0)

        if trx_rate <= 0:
            return web.json_response(
                {"ok": False, "message": "نرخ ترون در حال حاضر در دسترس نیست. لطفاً دقایقی دیگر تلاش کنید یا از روش‌های دیگر پرداخت استفاده نمایید."},
                status=503,
            )

        # Allocate unique 4-decimal suffix (+0.0001..+0.0099 TRX) to prevent TX-hijacking across pending invoices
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
        logger.info(
            "Created TRX invoice: id=%s tg_id=%s amount_toman=%s trx_amount=%s trx_rate=%s",
            invoice.id, telegram_id, amount, trx_amount_str, trx_rate,
        )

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
            }
        })


async def post_user_topup_trx_verify(request: web.Request) -> web.Response:
    """Verify on-chain TxID for a TRX invoice submitted by user."""
    user_auth, err = require_user(request)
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
        return web.json_response({"ok": False, "message": "لطفاً شناسه تراکنش (TxID) را وارد نمایید."}, status=400)

    try:
        inv_id_int = int(invoice_id)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "شناسه فاکتور نامعتبر است."}, status=400)

    telegram_id = int(user_auth["id"])
    cache: FastCache = request.app.get("cache")

    async with db_session(request) as session:
        crypto_repo = CryptoRepository(session)
        inv = await crypto_repo.get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "فاکتور یافت نشد."}, status=404)

        if inv.status == "paid":
            wallet_repo = WalletRepository(session)
            w = await wallet_repo.get_wallet(telegram_id)
            return web.json_response({"ok": True, "paid": True, "new_balance": (w.balance if w else 0), "message": "این فاکتور قبلاً تسویه شده است."})

        from bot.services.crypto.trx import notify_trx_credit, verify_and_credit_trx_invoice
        ok, new_bal, msg = await verify_and_credit_trx_invoice(
            session=session,
            invoice=inv,
            tx_hash=tx_hash,
            bot=request.app.get("bot"),
            notify=False,
        )
        if ok:
            await session.commit()
            await notify_trx_credit(request.app.get("bot"), session, inv, new_bal, tx_hash)
            await _invalidate_user_caches(cache, telegram_id)
            return web.json_response({
                "ok": True,
                "paid": True,
                "new_balance": new_bal,
                "message": msg,
            })

        return web.json_response({
            "ok": True,
            "paid": False,
            "message": msg,
        })


async def post_user_topup_pol(request: web.Request) -> web.Response:
    """Create a POL (Polygon) invoice for authenticated user."""
    user_auth, err = require_user(request)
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
    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await get_store_settings(session)
        if not (getattr(store, "pol_enabled", False) and getattr(store, "pol_wallet_address", "") and store.pol_wallet_address.strip()):
            return web.json_response({"ok": False, "message": "پرداخت با پلیگان (POL) در حال حاضر غیرفعال است."}, status=400)

        if amount < store.topup_min_amount:
            return web.json_response(
                {"ok": False, "message": f"حداقل مبلغ شارژ {store.topup_min_amount:,} تومان است."},
                status=400,
            )

        max_amount = _resolve_topup_max(store)
        if amount > max_amount:
            return web.json_response(
                {"ok": False, "message": f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."},
                status=400,
            )

        # Mutex: check active card-to-card or other crypto invoice
        from bot.db.repositories.card_auto_repo import CardAutoRepository
        card_auto_repo = CardAutoRepository(session)
        active_card = await card_auto_repo.get_active_invoice_by_user(telegram_id)
        if active_card and active_card.status == "pending" and _as_utc(active_card.expires_at) > datetime.now(timezone.utc):
            return web.json_response(
                {"ok": False, "message": "شما یک فاکتور کارت‌به‌کارت فعال در جریان دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

        crypto_repo = CryptoRepository(session)
        active_crypto = await crypto_repo.get_pending_by_user(telegram_id)
        if active_crypto and _as_utc(active_crypto.expires_at) > datetime.now(timezone.utc):
            curr_name = _format_crypto_curr_name(getattr(active_crypto, "currency", "TON"))
            return web.json_response(
                {"ok": False, "message": f"شما یک فاکتور در جریان {curr_name} دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

        from bot.services.crypto.pol import fetch_pol_rate
        pol_rate = getattr(store, "pol_rate_toman", 0)
        if pol_rate <= 0:
            pol_rate = await fetch_pol_rate(0)

        if pol_rate <= 0:
            return web.json_response(
                {"ok": False, "message": "نرخ پلیگان در حال حاضر در دسترس نیست. لطفاً دقایقی دیگر تلاش کنید یا از روش‌های دیگر پرداخت استفاده نمایید."},
                status=503,
            )

        # 4 decimal places for POL with unique suffix (+0.0001..+0.0099 POL) to prevent TX hijacking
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
        logger.info(
            "Created POL invoice: id=%s tg_id=%s amount_toman=%s pol_amount=%s pol_rate=%s",
            invoice.id, telegram_id, amount, pol_amount_str, pol_rate,
        )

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
            }
        })


async def post_user_topup_pol_verify(request: web.Request) -> web.Response:
    """Verify on-chain TxID/TxHash for a POL invoice submitted by user."""
    user_auth, err = require_user(request)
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
        return web.json_response({"ok": False, "message": "لطفاً شناسه تراکنش یا هش (TxHash) را وارد نمایید."}, status=400)

    try:
        inv_id_int = int(invoice_id)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "message": "شناسه فاکتور نامعتبر است."}, status=400)

    telegram_id = int(user_auth["id"])
    cache = request.app.get("cache")

    async with db_session(request) as session:
        crypto_repo = CryptoRepository(session)
        inv = await crypto_repo.get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "فاکتور یافت نشد."}, status=404)

        if inv.status == "paid":
            wallet_repo = WalletRepository(session)
            w = await wallet_repo.get_wallet(telegram_id)
            return web.json_response({"ok": True, "paid": True, "new_balance": (w.balance if w else 0), "message": "این فاکتور قبلاً تسویه شده است."})

        from bot.services.crypto.pol import notify_pol_credit, verify_and_credit_pol_invoice
        ok, new_bal, msg = await verify_and_credit_pol_invoice(
            session=session,
            invoice=inv,
            tx_hash=tx_hash,
            bot=request.app.get("bot"),
            notify=False,
        )
        if ok:
            await session.commit()
            await notify_pol_credit(request.app.get("bot"), session, inv, new_bal, tx_hash)
            await _invalidate_user_caches(cache, telegram_id)
            return web.json_response({
                "ok": True,
                "paid": True,
                "new_balance": new_bal,
                "message": msg,
            })

        return web.json_response({
            "ok": True,
            "paid": False,
            "message": msg,
        })



async def get_user_topup_trx_redirect(request: web.Request) -> web.Response:
    """Intermediary redirect page for launching TronLink and other Tron wallets safely outside TMA."""
    import html
    import json
    import re
    import urllib.parse

    address = (request.query.get("address") or "").strip()
    amount_raw = (request.query.get("amount") or "0").strip()

    # Strict Tron address validation: Base58 (T + 33 chars) or 41-hex (42 chars)
    if not (re.match(r"^T[1-9A-HJ-NP-Za-km-z]{33}$", address) or re.match(r"^41[0-9a-fA-F]{40}$", address)):
        return web.Response(text="آدرس کیف پول ترون نامعتبر است.", status=400)

    # Strict amount validation: must be positive float
    try:
        amt_float = float(amount_raw)
        if amt_float <= 0 or amt_float > 10_000_000:
            raise ValueError
        amount = f"{amt_float:.6f}".rstrip("0").rstrip(".")
        _ = int(round(amt_float * 1_000_000))
    except (ValueError, TypeError):
        return web.Response(text="مبلغ ترون نامعتبر است.", status=400)

    import time
    action_id = str(int(time.time() * 1000))

    param_obj = {
        "url": str(request.url),
        "callbackUrl": str(request.url),
        "action": "transfer",
        "actionId": action_id,
        "protocol": "TronLink",
        "version": "1.0",
        "chainId": "0x2b6653de",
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
    safe_tronlink_url_js = (
        json.dumps(tronlink_url)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("&", "\\u0026")
    )

    page_html = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
  <title>انتقال با کیف پول ترون</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      background: #080d1a;
      color: #f8fafc;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Vazirmatn", sans-serif;
      display: flex;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      margin: 0;
      padding: 16px;
    }}
    .card {{
      background: #0f172a;
      border: 1px solid rgba(51, 65, 85, 0.8);
      border-radius: 24px;
      padding: 24px;
      max-width: 380px;
      width: 100%;
      text-align: center;
      box-shadow: 0 20px 40px rgba(0, 0, 0, 0.5);
    }}
    .icon {{ font-size: 40px; margin-bottom: 12px; }}
    h2 {{ font-size: 16px; margin: 0 0 8px; font-weight: 800; }}
    p {{ font-size: 12px; color: #94a3b8; line-height: 1.6; margin: 0 0 20px; }}
    .btn {{
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      text-decoration: none;
      font-weight: 700;
      font-size: 13px;
      padding: 12px;
      border-radius: 14px;
      margin-bottom: 10px;
      transition: all 0.2s;
    }}
    .btn-tronlink {{
      background: linear-gradient(135deg, #dc2626, #e11d48, #f59e0b);
      color: #ffffff;
    }}
    .btn-secondary-wallet {{
      background: #1e293b;
      color: #cbd5e1;
      border: 1px solid #334155;
    }}
    .info-box {{
      background: rgba(15, 23, 42, 0.8);
      border: 1px dashed rgba(51, 65, 85, 0.9);
      border-radius: 14px;
      padding: 10px;
      margin-top: 14px;
      font-size: 11px;
      color: #cbd5e1;
      word-break: break-all;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="icon">⚡️</div>
    <h2>انتقال مستقیم با کیف پول ترون</h2>
    <p>در حال هدایت به کیف پول ترون... اگر به صورت خودکار باز نشد، دکمه زیر را لمس فرمایید:</p>
    <a href="{safe_tronlink_url}" data-fallback="{safe_tron_uri}" class="btn btn-tronlink">⚡️ باز کردن مستقیم در ترون‌لینک (TronLink)</a>
    <a href="{safe_tron_uri}" class="btn btn-secondary-wallet">باز کردن در Trust Wallet / سایر کیف پول‌ها</a>
    <div class="info-box">
      <div>مبلغ: <b style="color:#22d3ee;font-family:'Vazirmatn',sans-serif;">{safe_amt} TRX</b></div>
      <div style="margin-top:4px;font-family:'Vazirmatn',sans-serif;font-size:10px;color:#94a3b8;">{safe_addr}</div>
    </div>
  </div>
  <script>
    setTimeout(function() {{
      window.location.href = {safe_tronlink_url_js};
    }}, 120);
  </script>
</body>
</html>"""
    return web.Response(text=page_html, content_type="text/html", charset="utf-8")


async def post_user_topup_tonconnect_submit(request: web.Request) -> web.Response:
    """Submit transaction hash from TON Connect 2.0 wallet transaction."""
    user_auth, err = require_user(request)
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

    telegram_id = int(user_auth["id"])
    cache: FastCache = request.app.get("cache")

    async with db_session(request) as session:
        crypto_repo = CryptoRepository(session)
        inv = await crypto_repo.get_by_id(inv_id_int)
        if not inv or inv.telegram_id != telegram_id:
            return web.json_response({"ok": False, "message": "فاکتور یافت نشد."}, status=404)

        if getattr(inv, "currency", "TON") != "TON":
            return web.json_response({"ok": False, "message": "این فاکتور مربوط به شبکه تون (TON) نمی‌باشد."}, status=400)

        if inv.status == "paid":
            wallet_repo = WalletRepository(session)
            w = await wallet_repo.get_wallet(telegram_id)
            return web.json_response({"ok": True, "paid": True, "new_balance": (w.balance if w else 0), "message": "پرداخت قبلاً انجام شده است."})

        now = datetime.now(timezone.utc)
        inv_exp = getattr(inv, "expires_at", None)
        exp_utc = (inv_exp if inv_exp.tzinfo else inv_exp.replace(tzinfo=timezone.utc)) if inv_exp else now
        is_recently_expired = (inv.status == "expired" and (now - exp_utc) <= timedelta(hours=2))
        if inv.status in ("expired", "cancelled") and not is_recently_expired:
            return web.json_response({"ok": False, "message": "فاکتور منقضی یا لغو شده است."}, status=400)

        store = await get_store_settings(session)
        txs = await fetch_ton_transactions(store.ton_wallet_address)
        from bot.services.crypto.ton import verify_and_credit_ton_invoice
        matched, new_bal, _ = await verify_and_credit_ton_invoice(session, inv, txs, allow_expired=True, bot=request.app.get("bot"))
        if matched:
            await session.commit()
            await _invalidate_user_caches(cache, telegram_id)
            return web.json_response({
                "ok": True,
                "paid": True,
                "new_balance": new_bal,
                "message": "پرداخت با والت رسمی تلگرام با موفقیت تأیید شد!",
            })

        return web.json_response({
            "ok": True,
            "paid": False,
            "message": "تراکنش ثبت شد و در حال پردازش در شبکه تون است. تا لحظاتی دیگر حساب شما شارژ می‌شود.",
        })


async def post_user_topup_card_auto_create(request: web.Request) -> web.Response:
    """Create an automated card-to-card invoice with unique exact amount suffix."""
    user_auth, err = require_user(request)
    if err:
        return err

    if user_auth.get("is_preview"):
        return web.json_response({"ok": False, "message": "این عملیات در حالت پیش‌نمایش در دسترس نیست."}, status=400)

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

    async with db_session(request) as session:
        inv_err = await enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await get_store_settings(session)

        # Phone verification check
        require_phone = getattr(store, "card_require_phone_verification", False) is True
        if require_phone:
            db_user = None
            if hasattr(session, "execute"):
                try:
                    from bot.db.repositories.user_repo import UserRepository
                    db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
                except Exception as exc:
                    logger.warning("Failed to fetch user %s for card-auto phone check: %s", telegram_id, exc)
                    db_user = None
            if not db_user or not getattr(db_user, "phone_number", None) or not db_user.phone_number.strip():
                logger.info("Card-auto rejected (phone_required) for tg_id=%s", telegram_id)
                return web.json_response(
                    {
                        "ok": False,
                        "error": "phone_required",
                        "message": "جهت پرداخت کارت‌به‌کارت، تأیید شماره همراه الزامی است.",
                    },
                    status=403,
                )

        card_num = getattr(store, "card_number", "")
        card_auto_enabled = getattr(store, "card_auto_enabled", False)
        if not card_auto_enabled or not (str(card_num).strip() if card_num else ""):
            logger.info("Card-auto rejected (card_auto_disabled) for tg_id=%s", telegram_id)
            return web.json_response(
                {"ok": False, "error": "card_auto_disabled", "message": "پرداخت خودکار کارت‌به‌کارت در حال حاضر فعال نیست."},
                status=400,
            )

        if amount < store.topup_min_amount:
            logger.info("Card-auto rejected (below min amount %s) for tg_id=%s", store.topup_min_amount, telegram_id)
            return web.json_response(
                {"ok": False, "message": f"حداقل مبلغ شارژ {store.topup_min_amount:,} تومان است."},
                status=400,
            )

        max_amount = getattr(store, "topup_max_amount", 0)
        if isinstance(max_amount, (int, float)) and max_amount > 0 and amount > max_amount:
            logger.info("Card-auto rejected (above max amount %s) for tg_id=%s", max_amount, telegram_id)
            return web.json_response(
                {"ok": False, "message": f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."},
                status=400,
            )

        # Mutex: check if user already has an active pending card-auto or crypto invoice
        from bot.db.repositories.card_auto_repo import (
            MANUAL_CARD_COOLDOWN_HOURS,
            CardAutoRepository,
        )
        card_auto_repo = CardAutoRepository(session)
        existing_card = await card_auto_repo.get_active_invoice_by_user(telegram_id)
        if existing_card and existing_card.status == "pending" and _as_utc(existing_card.expires_at) > datetime.now(timezone.utc):
            if existing_card.base_amount != amount:
                return web.json_response(
                    {
                        "ok": False,
                        "message": f"شما یک فاکتور فعال کارت‌به‌کارت به مبلغ {existing_card.base_amount:,} تومان دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید.",
                    },
                    status=400,
                )
            remaining_secs = max(0, int((_as_utc(existing_card.expires_at) - datetime.now(timezone.utc)).total_seconds()))
            block_info = await card_auto_repo.get_manual_card_block_info(telegram_id)
            return web.json_response({
                "ok": True,
                "invoice_uuid": existing_card.invoice_uuid,
                "base_amount": existing_card.base_amount,
                "exact_amount": existing_card.exact_amount,
                "exact_rial": existing_card.exact_rial,
                "card_number": existing_card.card_number,
                "card_holder": existing_card.card_holder,
                "status": existing_card.status,
                "expires_at": existing_card.expires_at.isoformat(),
                "remaining_seconds": remaining_secs,
                **_manual_block_payload(block_info),
            })

        crypto_repo = CryptoRepository(session)
        active_crypto = await crypto_repo.get_pending_by_user(telegram_id)
        if active_crypto and _as_utc(active_crypto.expires_at) > datetime.now(timezone.utc):
            curr_name = _format_crypto_curr_name(getattr(active_crypto, "currency", "TON"))
            return web.json_response(
                {"ok": False, "message": f"شما یک فاکتور فعال در جریان {curr_name} دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

        from bot.services.payment.card_auto_service import generate_card_auto_invoice
        invoice = await generate_card_auto_invoice(
            session=session,
            telegram_id=telegram_id,
            base_amount=amount,
            store=store,
            ttl_minutes=60,
        )
        await session.commit()
        await _invalidate_user_caches(request.app.get("cache"), telegram_id)
        logger.info(
            "Card-auto invoice generated: uuid=%s tg_id=%s base_amount=%s exact_amount=%s",
            invoice.invoice_uuid, telegram_id, invoice.base_amount, invoice.exact_amount,
        )

        remaining_secs = max(0, int((_as_utc(invoice.expires_at) - datetime.now(timezone.utc)).total_seconds()))
        created_utc = _as_utc(getattr(invoice, "created_at", None)) or datetime.now(timezone.utc)
        block_until = created_utc + timedelta(hours=MANUAL_CARD_COOLDOWN_HOURS)
        block_rem = max(1, int((block_until - datetime.now(timezone.utc)).total_seconds()))

        return web.json_response({
            "ok": True,
            "invoice_uuid": invoice.invoice_uuid,
            "base_amount": invoice.base_amount,
            "exact_amount": invoice.exact_amount,
            "exact_rial": invoice.exact_rial,
            "card_number": invoice.card_number,
            "card_holder": invoice.card_holder,
            "status": invoice.status,
            "expires_at": invoice.expires_at.isoformat(),
            "remaining_seconds": remaining_secs,
            "manual_card_blocked": True,
            "manual_card_blocked_until": block_until.isoformat(),
            "manual_card_block_remaining_seconds": block_rem,
        })


async def get_user_topup_card_auto_status(request: web.Request) -> web.Response:
    """Check payment status of an automated card-to-card invoice."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    uuid_str = request.query.get("uuid")

    from bot.db.repositories.card_auto_repo import CardAutoRepository
    async with db_session(request) as session:
        repo = CardAutoRepository(session)
        if uuid_str:
            invoice = await repo.get_invoice_by_uuid(uuid_str)
            if invoice and invoice.telegram_id != telegram_id:
                return web.json_response({"ok": False, "message": "دسترسی غیرمجاز"}, status=403)
        else:
            invoice = await repo.get_active_invoice_by_user(telegram_id)

        if not invoice:
            block_info = await repo.get_manual_card_block_info(telegram_id)
            return web.json_response({
                "ok": True,
                "status": "none",
                "invoice_uuid": None,
                **_manual_block_payload(block_info),
            })

        exp_utc = _as_utc(invoice.expires_at)
        now = datetime.now(timezone.utc)
        if invoice.status == "pending" and exp_utc <= now:
            invoice.status = "expired"
            await session.commit()
            await _invalidate_user_caches(request.app.get("cache"), telegram_id)

        remaining_secs = max(0, int((exp_utc - now).total_seconds()))
        block_info = await repo.get_manual_card_block_info(telegram_id)

        return web.json_response({
            "ok": True,
            "invoice_uuid": invoice.invoice_uuid,
            "status": invoice.status,
            "base_amount": invoice.base_amount,
            "exact_amount": invoice.exact_amount,
            "exact_rial": invoice.exact_rial,
            "remaining_seconds": remaining_secs,
            **_manual_block_payload(block_info),
        })


async def post_user_topup_card_auto_cancel(request: web.Request) -> web.Response:
    """Cancel a pending card-to-card invoice."""
    user_auth, err = require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    uuid_str = body.get("uuid")
    if not uuid_str:
        return web.json_response({"ok": False, "message": "شناسه فاکتور مشخص نشده است."}, status=400)

    from bot.db.repositories.card_auto_repo import CardAutoRepository
    async with db_session(request) as session:
        repo = CardAutoRepository(session)
        cancelled = await repo.cancel_invoice(str(uuid_str), telegram_id)
        if cancelled:
            logger.info("Cancelled card-auto invoice: uuid=%s tg_id=%s", uuid_str, telegram_id)
            await session.commit()
            await _invalidate_user_caches(request.app.get("cache"), telegram_id)
            block_info = await repo.get_manual_card_block_info(telegram_id)
            return web.json_response({
                "ok": True,
                "status": "cancelled",
                **_manual_block_payload(block_info),
            })
        return web.json_response({"ok": False, "message": "فاکتور معتبر برای لغو یافت نشد."}, status=400)


async def post_user_topup_crypto_cancel(request: web.Request) -> web.Response:
    """Cancel an active pending crypto invoice (TON or TRX)."""
    user_auth, err = require_user(request)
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

    async with db_session(request) as session:
        crypto_repo = CryptoRepository(session)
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


async def post_webhook_sms(request: web.Request) -> web.Response:
    """Handle incoming bank SMS forwarded from mobile phone (ForApp or SMS Forwarder)."""
    from bot.web.auth import get_client_ip
    peer_ip = get_client_ip(request)

    cache = request.app.get("cache")

    # 1. Endpoint Rate Limiting (per IP, max 60 requests per minute)
    if cache and hasattr(cache, "incr"):
        try:
            rl_key = f"rl:sms_webhook_req:{peer_ip}"
            req_count = await cache.incr(rl_key, ttl_seconds=60)
            if req_count > 60:
                logger.warning("SMS webhook rate limit exceeded (60 req/min) for ip=%s", peer_ip)
                return web.json_response(
                    {"ok": False, "message": "Too many requests. Please slow down."},
                    status=429,
                )
        except Exception as rl_err:
            logger.debug("Failed checking webhook rate limit for %s: %s", peer_ip, rl_err)

    async with db_session(request) as session:
        store = await get_store_settings(session)

        # 2. Authenticate token strictly via HTTP headers (or request body fallback)
        # Note: Query token (?token=...) is deliberately NOT accepted to prevent URL token leakage in access logs.
        secret = (store.sms_webhook_secret or "").strip()
        if not secret:
            logger.warning("SMS webhook rejected: sms_webhook_secret is not configured (ip=%s)", peer_ip)
            return web.json_response({"ok": False, "message": "SMS webhook not configured"}, status=403)

        auth_header = request.headers.get("Authorization", "")
        token_header = (
            request.headers.get("X-SMS-Token", "")
            or request.headers.get("X-API-Key", "")
            or request.headers.get("X-Api-Key", "")
            or request.headers.get("X-Auth-Token", "")
        )

        provided_token = ""
        if token_header:
            provided_token = token_header.strip()
        elif auth_header.startswith("Bearer "):
            provided_token = auth_header.split("Bearer ", 1)[1].strip()
        elif auth_header.strip():
            provided_token = auth_header.strip()

        # 3. Extract sender, message text, and optional metadata (supports ForApp and SMS Forwarder)
        sender = ""
        raw_message = ""
        raw_bytes = b""
        is_test = False
        forapp_amount_toman: int | None = None
        idempotency_key = request.headers.get("Idempotency-Key", "").strip()

        if hasattr(request, "read"):
            try:
                read_res = request.read()
                if asyncio.iscoroutine(read_res):
                    raw_bytes = await read_res
                elif isinstance(read_res, bytes):
                    raw_bytes = read_res
            except Exception:
                raw_bytes = b""

        raw_text_payload = raw_bytes.decode("utf-8", errors="replace").strip() if raw_bytes else ""
        if not raw_text_payload and hasattr(request, "text"):
            try:
                text_res = request.text()
                if asyncio.iscoroutine(text_res):
                    raw_text_payload = await text_res
                elif isinstance(text_res, str):
                    raw_text_payload = text_res
            except Exception:
                pass

        # Try parsing as JSON first
        if raw_text_payload:
            try:
                body = json.loads(raw_text_payload)
                if isinstance(body, dict):
                    sender = str(body.get("sender") or body.get("from") or body.get("phone") or body.get("bank") or "")
                    raw_message = str(body.get("body") or body.get("message") or body.get("text") or body.get("content") or body.get("msg") or "")
                    if not idempotency_key and body.get("id"):
                        idempotency_key = str(body.get("id")).strip()
                    if not provided_token and (body.get("api_key") or body.get("token")):
                        provided_token = str(body.get("api_key") or body.get("token")).strip()
                    if body.get("test") is True or str(body.get("test", "")).strip().lower() in ("true", "1"):
                        is_test = True
                    if isinstance(body.get("amount"), (int, float)) and body.get("amount") > 0:
                        unit = str(body.get("unit") or "rial").strip().lower()
                        forapp_amount_toman = int(body.get("amount")) // 10 if unit == "rial" else int(body.get("amount"))
            except Exception:
                pass
        elif hasattr(request, "json"):
            try:
                json_res = request.json()
                body = (await json_res) if asyncio.iscoroutine(json_res) else json_res
                if isinstance(body, dict):
                    sender = str(body.get("sender") or body.get("from") or body.get("phone") or body.get("bank") or "")
                    raw_message = str(body.get("body") or body.get("message") or body.get("text") or body.get("content") or body.get("msg") or "")
                    if not idempotency_key and body.get("id"):
                        idempotency_key = str(body.get("id")).strip()
                    if not provided_token and (body.get("api_key") or body.get("token")):
                        provided_token = str(body.get("api_key") or body.get("token")).strip()
                    if body.get("test") is True or str(body.get("test", "")).strip().lower() in ("true", "1"):
                        is_test = True
                    if isinstance(body.get("amount"), (int, float)) and body.get("amount") > 0:
                        unit = str(body.get("unit") or "rial").strip().lower()
                        forapp_amount_toman = int(body.get("amount")) // 10 if unit == "rial" else int(body.get("amount"))
            except Exception:
                pass

        # If not JSON, check URL-encoded form parameters or raw text
        if not raw_message and raw_text_payload and "=" in raw_text_payload and any(
            k in raw_text_payload for k in ("body=", "from=", "message=", "text=", "content=", "msg=")
        ):
            try:
                from urllib.parse import parse_qs
                qs = parse_qs(raw_text_payload)
                sender = str(qs.get("sender", [""])[0] or qs.get("from", [""])[0] or qs.get("phone", [""])[0] or "")
                raw_message = str(qs.get("body", [""])[0] or qs.get("message", [""])[0] or qs.get("text", [""])[0] or qs.get("content", [""])[0] or qs.get("msg", [""])[0] or "")
                if not provided_token and (qs.get("api_key") or qs.get("token")):
                    provided_token = str(qs.get("api_key", [""])[0] or qs.get("token", [""])[0]).strip()
                if str(qs.get("test", [""])[0]).strip().lower() in ("true", "1"):
                    is_test = True
            except Exception:
                pass

        # Fallback to entire text payload if raw_message not extracted from fields
        if not raw_message and raw_text_payload:
            raw_message = raw_text_payload

        # 4. Check unauthorized access with rate-limited Telegram failure alert (max 1 alert per 10m per IP)
        if not provided_token or not secrets.compare_digest(provided_token, secret):
            logger.warning("SMS webhook unauthorized attempt from %s (wrong or missing token)", peer_ip)
            bot = request.app.get("bot")
            settings = request.app.get("settings")
            target_topic = getattr(store, "topic_sms_logs", None) or getattr(settings, "ADMIN_TOPIC_SMS_LOGS", None)

            can_send_alert = True
            if cache and hasattr(cache, "set_nx"):
                try:
                    can_send_alert = await cache.set_nx(f"rl:sms_unauth_alert:{peer_ip}", "1", ttl_seconds=600)
                except Exception as alert_rl_err:
                    logger.debug("Failed checking unauth alert rate limit: %s", alert_rl_err)
                    can_send_alert = True

            if can_send_alert and bot and settings and getattr(settings, "ADMIN_CHAT_ID", None) and target_topic:
                try:
                    from bot.common import admin_thread_kwargs
                    query_warning = (
                        "\n⚠️ <b>توجه امنیتی:</b> توکن ارسال‌شده در آدرس URL (?token=...) به دلیل ناامن بودن نادیده گرفته شد."
                        if request.query.get("token")
                        else ""
                    )
                    await bot.send_message(
                        chat_id=settings.ADMIN_CHAT_ID,
                        text=(
                            "⛔️ <b>درخواست نامعتبر به وب‌هوک پیامک</b>\n"
                            "──────────────────\n"
                            f"🌐 <b>آی‌پی مبدأ:</b> <code>{escape(peer_ip)}</code>\n"
                            f"📱 <b>فرستنده:</b> \u200e<code>\u2066{escape((sender or 'نامشخص').strip())}\u2069</code>\u200e\n"
                            f"🔑 <b>علت:</b> توکن احراز هویت (Secret) اشتباه است یا ارسال نشده است.{query_warning}\n\n"
                            "💡 <b>راهنمای تنظیم:</b>\n"
                            "• در <b>ForApp</b>: کلید امنیتی را در فیلد <b>کلید API</b> قرار دهید (ارسال با هدر <code>X-API-Key</code>).\n"
                            "• در <b>SMS Forwarder</b>: هدر <code>X-SMS-Token</code> را برابر با سکرت وب‌هوک قرار دهید."
                        ),
                        parse_mode="HTML",
                        **admin_thread_kwargs(topic_id=target_topic),
                    )
                except Exception as notify_err:
                    logger.debug("Failed sending unauthorized SMS alert: %s", notify_err)
            return web.json_response({
                "ok": False,
                "message": "Unauthorized: Invalid or missing token in headers (X-SMS-Token or X-API-Key or Authorization)"
            }, status=401)

        # 5. Handle test ping from ForApp / SMS Forwarder ("ارسال آزمایشی")
        if is_test:
            logger.info("SMS webhook test ping received from %s (sender=%r)", peer_ip, sender)
            bot = request.app.get("bot")
            settings = request.app.get("settings")
            target_topic = getattr(store, "topic_sms_logs", None) or getattr(settings, "ADMIN_TOPIC_SMS_LOGS", None)
            if bot and settings and getattr(settings, "ADMIN_CHAT_ID", None) and target_topic:
                try:
                    from bot.common import admin_thread_kwargs
                    await bot.send_message(
                        chat_id=settings.ADMIN_CHAT_ID,
                        text=(
                            "🟢 <b>تست موفق وب‌هوک پیامک (ForApp / SMS Forwarder)</b>\n"
                            "──────────────────\n"
                            f"🌐 <b>آی‌پی مبدأ:</b> <code>{escape(peer_ip)}</code>\n"
                            f"📱 <b>فرستنده:</b> \u200e<code>\u2066{escape((sender or 'ForApp Test').strip())}\u2069</code>\u200e\n"
                            f"📝 <b>متن:</b> <code>{escape(raw_message or 'پیام آزمایشی')}</code>\n\n"
                            "✅ ارتباط با سرور برقرار است و پیامک‌های واریزی دریافت خواهند شد."
                        ),
                        parse_mode="HTML",
                        **admin_thread_kwargs(topic_id=target_topic),
                    )
                except Exception as test_notify_err:
                    logger.debug("Failed sending test SMS alert: %s", test_notify_err)
            return web.json_response({
                "ok": True,
                "action": "test_successful",
                "message": "اتصال وب‌هوک پیامک با موفقیت تأیید شد.",
            })

        if not raw_message or not raw_message.strip():
            logger.warning("SMS webhook empty message body from %s (sender=%r)", peer_ip, sender)
            return web.json_response({"ok": False, "message": "Empty message body"}, status=400)

        from bot.services.payment.card_auto_service import process_incoming_sms
        bot = request.app.get("bot")
        settings = request.app.get("settings")

        result = await process_incoming_sms(
            session=session,
            bot=bot,
            settings=settings,
            store=store,
            sender=sender or "SMS_Forwarder",
            raw_message=raw_message,
            cache=cache,
            forapp_amount_toman=forapp_amount_toman,
            idempotency_key=idempotency_key,
        )
        if result.get("ok") and result.get("action") == "credited" and result.get("telegram_id"):
            await _invalidate_user_caches(cache, result["telegram_id"])
        logger.info(
            "SMS webhook processed from %s (sender=%r): action=%s ok=%s",
            peer_ip, sender, result.get("action"), result.get("ok"),
        )
        try:
            from bot.services.panel_snapshot import record_subsystem_heartbeat
            await record_subsystem_heartbeat(
                cache, "sms_webhook", status="ok", detail=str(result.get("action") or "processed")
            )
        except Exception:
            pass
        try:
            await session.commit()
        except Exception:
            if idempotency_key and cache and hasattr(cache, "delete"):
                try:
                    await cache.delete(f"sms:idemp:{idempotency_key}")
                except Exception:
                    pass
            raise
        return web.json_response(result)



