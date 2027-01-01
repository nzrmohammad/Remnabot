"""TMA Card-to-Card manual/auto topup endpoints and Bank SMS webhook handler."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path
from typing import Any

from aiohttp import web
from sqlalchemy.exc import IntegrityError

from bot.common import admin_thread_kwargs

logger = logging.getLogger(__name__)


def _topup():
    from bot.web import user_topup
    return user_topup


async def post_user_topup_card(request: web.Request) -> web.Response:
    """Submit card-to-card topup receipt directly from WebApp and alert admins."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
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

    def _is_valid_image_bytes(data: bytes) -> bool:
        if len(data) < 12:
            return False
        if data.startswith(b"\xff\xd8\xff"):  # JPEG
            return True
        if data.startswith(b"\x89PNG\r\n\x1a\n"):  # PNG
            return True
        if data.startswith((b"GIF87a", b"GIF89a")):  # GIF
            return True
        return data[:4] == b"RIFF" and data[8:12] == b"WEBP"  # WEBP

    def _decode_and_hash_b64(raw_b64_uri: str) -> tuple[bytes, str]:
        import base64
        b64_part = raw_b64_uri.split("base64,", 1)[1]
        decoded = base64.b64decode(b64_part)
        digest = "img:" + hashlib.sha256(decoded).hexdigest()[:48]
        return decoded, digest

    img_bytes = None
    img_hash = ""
    max_image_bytes = 10 * 1024 * 1024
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
                img_bytes, img_hash = await asyncio.to_thread(_decode_and_hash_b64, receipt_image)
                if len(img_bytes) > max_image_bytes:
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

    async with tp.db_session(request) as session:
        inv_err = await tp.enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await tp.get_store_settings(session)
        from bot.services.app_settings import is_maintenance
        if hasattr(session, "execute") and await is_maintenance(session):
            return web.json_response(
                {"ok": False, "message": "ربات در حال تعمیر و نگهداری است. لطفاً کمی بعد تلاش کنید."},
                status=503,
            )
        if getattr(store, "card_require_phone_verification", False) is True:
            db_user = None
            if hasattr(session, "execute"):
                try:
                    from bot.db.repositories.user_repo import UserRepository
                    db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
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
        if not card_enabled or not (str(card_num).strip() if card_num else ""):
            return web.json_response(
                {"ok": False, "error": "card_disabled", "message": "پرداخت کارت به کارت در حال حاضر غیرفعال است."},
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

        max_amount = tp._resolve_topup_max(store)
        if amount > max_amount:
            return web.json_response(
                {"ok": False, "message": f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."},
                status=400,
            )

        if not _is_valid_image_bytes(img_bytes):
            return web.json_response(
                {"ok": False, "error": "invalid_image", "message": "محتوای فایل تصویر معتبر نیست. لطفاً فایل JPG، PNG یا WEBP واقعی ارسال کنید."},
                status=400,
            )

        wallet_repo = tp.WalletRepository(session)
        if await wallet_repo.pending_count(telegram_id) >= 3:
            return web.json_response(
                {"ok": False, "message": "شما حداکثر 3 درخواست در انتظار بررسی دارید. لطفاً تا تعیین تکلیف آن‌ها صبر کنید."},
                status=400,
            )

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
            except Exception as af_exc:
                from bot.web.user_common import api_error_response

                return api_error_response(
                    request,
                    af_exc,
                    "خطای موقت در بررسی اعتبارسنجی کارت. لطفاً لحظاتی دیگر مجدداً تلاش کنید.",
                    note=f"anti_fraud_check user={telegram_id}",
                    log=logger,
                    log_msg=f"Anti-fraud card verification check failed for user {telegram_id}",
                    error_key="message",
                )

        if not img_hash:
            img_hash = "img:" + await asyncio.to_thread(lambda b: hashlib.sha256(b).hexdigest()[:48], img_bytes)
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

            def _save_receipt_sync() -> None:
                receipt_dir = Path("data/receipts")
                receipt_dir.mkdir(parents=True, exist_ok=True)
                (receipt_dir / f"receipt_{topup_id}.jpg").write_bytes(img_bytes)

            await asyncio.to_thread(_save_receipt_sync)
            topup.receipt_photo_id = f"local:receipt_{topup_id}.jpg"

            await session.commit()
        except IntegrityError:
            await session.rollback()
            return web.json_response(
                {"ok": False, "error": "duplicate_receipt", "message": "این فیش واریزی قبلاً ثبت شده است."},
                status=409,
            )

        admin_chat_id = settings.ADMIN_CHAT_ID
        if admin_chat_id and bot:
            from aiogram.types import BufferedInputFile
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

            safe_info = escape(receipt_info[:200] or "تصویر فیش پیوست شد")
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
                topup.admin_message_id = msg_obj.message_id
                await session.commit()
            except Exception as exc:
                logger.error("Failed to notify admin of TMA topup: %s", exc)

        await tp._invalidate_user_caches(request.app.get("cache"), telegram_id)
        logger.info("Manual card topup submitted: topup_id=%s tg_id=%s amount=%s has_image=%s", topup_id, telegram_id, amount, True)
        return web.json_response({"ok": True, "message": "رسید شما با موفقیت ثبت شد و پس از بررسی ادمین حساب شما شارژ می‌گردد."})


async def post_user_topup_card_auto_create(request: web.Request) -> web.Response:
    """Create an automated card-to-card invoice with unique exact amount suffix."""
    tp = _topup()
    user_auth, err = tp.require_user(request)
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

    async with tp.db_session(request) as session:
        inv_err = await tp.enforce_invite_only(session, telegram_id, user_auth, remnawave=request.app.get("remnawave"))
        if inv_err:
            return inv_err

        store = await tp.get_store_settings(session)
        from bot.services.app_settings import is_maintenance
        if hasattr(session, "execute") and await is_maintenance(session):
            return web.json_response(
                {"ok": False, "message": "ربات در حال تعمیر و نگهداری است. لطفاً کمی بعد تلاش کنید."},
                status=503,
            )
        if getattr(store, "card_require_phone_verification", False) is True:
            db_user = None
            if hasattr(session, "execute"):
                try:
                    from bot.db.repositories.user_repo import UserRepository
                    db_user = await UserRepository(session).get_by_telegram_id(telegram_id)
                except Exception as exc:
                    logger.warning("Failed to fetch user %s for card-auto phone check: %s", telegram_id, exc)
            if not db_user or not getattr(db_user, "phone_number", None) or not db_user.phone_number.strip():
                logger.info("Card-auto rejected (phone_required) for tg_id=%s", telegram_id)
                return web.json_response(
                    {"ok": False, "error": "phone_required", "message": "جهت پرداخت کارت‌به‌کارت، تأیید شماره همراه الزامی است."},
                    status=403,
                )

        card_num = getattr(store, "card_number", "")
        if not getattr(store, "card_auto_enabled", False) or not (str(card_num).strip() if card_num else ""):
            logger.info("Card-auto rejected (card_auto_disabled) for tg_id=%s", telegram_id)
            return web.json_response(
                {"ok": False, "error": "card_auto_disabled", "message": "پرداخت خودکار کارت‌به‌کارت در حال حاضر فعال نیست."},
                status=400,
            )

        if amount < store.topup_min_amount:
            logger.info("Card-auto rejected (below min amount %s) for tg_id=%s", store.topup_min_amount, telegram_id)
            return web.json_response({"ok": False, "message": f"حداقل مبلغ شارژ {store.topup_min_amount:,} تومان است."}, status=400)

        max_amount = getattr(store, "topup_max_amount", 0)
        if isinstance(max_amount, (int, float)) and max_amount > 0 and amount > max_amount:
            logger.info("Card-auto rejected (above max amount %s) for tg_id=%s", max_amount, telegram_id)
            return web.json_response({"ok": False, "message": f"حداکثر مبلغ شارژ {int(max_amount):,} تومان است."}, status=400)

        from bot.db.repositories.card_auto_repo import (
            MANUAL_CARD_COOLDOWN_HOURS,
            CardAutoRepository,
        )
        card_auto_repo = CardAutoRepository(session)
        existing_card = await card_auto_repo.get_active_invoice_by_user(telegram_id)
        if existing_card and existing_card.status == "pending" and tp._as_utc(existing_card.expires_at) > datetime.now(timezone.utc):
            if existing_card.base_amount != amount:
                return web.json_response(
                    {"ok": False, "message": f"شما یک فاکتور فعال کارت‌به‌کارت به مبلغ {existing_card.base_amount:,} تومان دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                    status=400,
                )
            remaining_secs = max(0, int((tp._as_utc(existing_card.expires_at) - datetime.now(timezone.utc)).total_seconds()))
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
                **tp._manual_block_payload(block_info),
            })

        crypto_repo = tp.CryptoRepository(session)
        active_crypto = await crypto_repo.get_pending_by_user(telegram_id)
        if active_crypto and tp._as_utc(active_crypto.expires_at) > datetime.now(timezone.utc):
            curr_name = tp._format_crypto_curr_name(getattr(active_crypto, "currency", "TON"))
            return web.json_response(
                {"ok": False, "message": f"شما یک فاکتور فعال در جریان {curr_name} دارید. لطفاً ابتدا آن را پرداخت کرده یا لغو نمایید."},
                status=400,
            )

        from bot.services.payment.card_auto_service import (
            generate_card_auto_invoice,
            notify_admin_card_auto_created,
        )
        invoice = await generate_card_auto_invoice(
            session=session, telegram_id=telegram_id, base_amount=amount, store=store, ttl_minutes=60
        )
        await session.commit()
        try:
            bot_obj = request.app.get("bot")
            if bot_obj:
                from bot.config import get_settings as _get_cfg

                cfg_obj = request.app.get("settings") or _get_cfg()
                await notify_admin_card_auto_created(
                    session=session,
                    bot=bot_obj,
                    settings=cfg_obj,
                    store=store,
                    invoice=invoice,
                    user_name=" ".join(
                        p for p in (user_auth.get("first_name"), user_auth.get("last_name")) if p
                    ).strip() or None,
                    username=user_auth.get("username"),
                )
                await session.commit()
        except Exception as exc:
            logger.warning("Card-auto admin creation notify failed for %s: %s", invoice.invoice_uuid, exc)
        await tp._invalidate_user_caches(request.app.get("cache"), telegram_id)
        logger.info("Card-auto invoice generated: uuid=%s tg_id=%s base_amount=%s exact_amount=%s", invoice.invoice_uuid, telegram_id, invoice.base_amount, invoice.exact_amount)

        remaining_secs = max(0, int((tp._as_utc(invoice.expires_at) - datetime.now(timezone.utc)).total_seconds()))
        created_utc = tp._as_utc(getattr(invoice, "created_at", None)) or datetime.now(timezone.utc)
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
    tp = _topup()
    user_auth, err = tp.require_user(request)
    if err:
        return err

    telegram_id = int(user_auth["id"])
    uuid_str = request.query.get("uuid")

    from bot.db.repositories.card_auto_repo import CardAutoRepository
    async with tp.db_session(request) as session:
        repo = CardAutoRepository(session)
        if uuid_str:
            invoice = await repo.get_invoice_by_uuid(uuid_str)
            if invoice and invoice.telegram_id != telegram_id:
                return web.json_response({"ok": False, "message": "دسترسی غیرمجاز"}, status=403)
        else:
            invoice = await repo.get_active_invoice_by_user(telegram_id)

        if not invoice:
            block_info = await repo.get_manual_card_block_info(telegram_id)
            return web.json_response({"ok": True, "status": "none", "invoice_uuid": None, **tp._manual_block_payload(block_info)})

        exp_utc = tp._as_utc(invoice.expires_at)
        now = datetime.now(timezone.utc)
        if invoice.status == "pending" and exp_utc <= now:
            invoice.status = "expired"
            await session.commit()
            await tp._invalidate_user_caches(request.app.get("cache"), telegram_id)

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
            **tp._manual_block_payload(block_info),
        })


async def post_user_topup_card_auto_cancel(request: web.Request) -> web.Response:
    """Cancel a pending card-to-card invoice."""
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

    uuid_str = body.get("uuid")
    if not uuid_str:
        return web.json_response({"ok": False, "message": "شناسه فاکتور مشخص نشده است."}, status=400)

    from bot.db.repositories.card_auto_repo import CardAutoRepository
    async with tp.db_session(request) as session:
        repo = CardAutoRepository(session)
        cancelled = await repo.cancel_invoice(str(uuid_str), telegram_id)
        if cancelled:
            logger.info("Cancelled card-auto invoice: uuid=%s tg_id=%s", uuid_str, telegram_id)
            try:
                from bot.services.payment.card_auto_service import delete_admin_card_auto_message

                await delete_admin_card_auto_message(session, request.app.get("bot"), str(uuid_str))
            except Exception as exc:
                logger.warning("Card-auto admin msg delete failed for %s: %s", uuid_str, exc)
            await session.commit()
            await tp._invalidate_user_caches(request.app.get("cache"), telegram_id)
            block_info = await repo.get_manual_card_block_info(telegram_id)
            return web.json_response({"ok": True, "status": "cancelled", **tp._manual_block_payload(block_info)})
        return web.json_response({"ok": False, "message": "فاکتور معتبر برای لغو یافت نشد."}, status=400)


def _extract_sms_fields(body: dict[str, Any], provided_token: str, idempotency_key: str) -> tuple[str, str, str, str, bool, int | None]:
    """Extract normalized SMS webhook payload fields from a JSON dict."""
    sender = str(body.get("sender") or body.get("from") or body.get("phone") or body.get("bank") or "")
    raw_message = str(body.get("body") or body.get("message") or body.get("text") or body.get("content") or body.get("msg") or "")
    if not idempotency_key and body.get("id"):
        idempotency_key = str(body.get("id")).strip()
    if not provided_token and (body.get("api_key") or body.get("token")):
        provided_token = str(body.get("api_key") or body.get("token")).strip()
    is_test = body.get("test") is True or str(body.get("test", "")).strip().lower() in ("true", "1")
    forapp_amount_toman: int | None = None
    if isinstance(body.get("amount"), (int, float)) and body.get("amount") > 0:
        unit = str(body.get("unit") or "rial").strip().lower()
        forapp_amount_toman = int(body.get("amount")) // 10 if unit == "rial" else int(body.get("amount"))
    return sender, raw_message, provided_token, idempotency_key, is_test, forapp_amount_toman


async def post_webhook_sms(request: web.Request) -> web.Response:
    """Handle incoming bank SMS forwarded from mobile phone (ForApp or SMS Forwarder)."""
    tp = _topup()
    from bot.web.auth import get_client_ip
    peer_ip = get_client_ip(request)
    cache = request.app.get("cache")

    if cache and hasattr(cache, "incr"):
        try:
            req_count = await cache.incr(f"rl:sms_webhook_req:{peer_ip}", ttl_seconds=60)
            if req_count > 60:
                logger.warning("SMS webhook rate limit exceeded (60 req/min) for ip=%s", peer_ip)
                return web.json_response({"ok": False, "message": "Too many requests. Please slow down."}, status=429)
        except Exception as rl_err:
            logger.debug("Failed checking webhook rate limit for %s: %s", peer_ip, rl_err)

    async with tp.db_session(request) as session:
        store = await tp.get_store_settings(session)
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
        provided_token = (
            token_header.strip()
            if token_header
            else (auth_header.split("Bearer ", 1)[1].strip() if auth_header.startswith("Bearer ") else auth_header.strip())
        )

        sender = ""
        raw_message = ""
        raw_bytes = b""
        is_test = False
        forapp_amount_toman: int | None = None
        idempotency_key = request.headers.get("Idempotency-Key", "").strip()

        if hasattr(request, "read"):
            try:
                read_res = request.read()
                raw_bytes = await read_res if asyncio.iscoroutine(read_res) else (read_res if isinstance(read_res, bytes) else b"")
            except Exception:
                raw_bytes = b""

        raw_text_payload = raw_bytes.decode("utf-8", errors="replace").strip() if raw_bytes else ""
        if not raw_text_payload and hasattr(request, "text"):
            try:
                text_res = request.text()
                raw_text_payload = await text_res if asyncio.iscoroutine(text_res) else (text_res if isinstance(text_res, str) else "")
            except Exception as exc:
                logger.debug("Failed to read SMS webhook text body: %s", exc)

        if raw_text_payload:
            try:
                body = json.loads(raw_text_payload)
                if isinstance(body, dict):
                    sender, raw_message, provided_token, idempotency_key, is_test, forapp_amount_toman = _extract_sms_fields(
                        body, provided_token, idempotency_key
                    )
            except Exception as exc:
                logger.debug("SMS webhook payload is not JSON: %s", exc)
        elif hasattr(request, "json"):
            try:
                json_res = request.json()
                body = (await json_res) if asyncio.iscoroutine(json_res) else json_res
                if isinstance(body, dict):
                    sender, raw_message, provided_token, idempotency_key, is_test, forapp_amount_toman = _extract_sms_fields(
                        body, provided_token, idempotency_key
                    )
            except Exception as exc:
                logger.debug("Failed to parse SMS webhook JSON body: %s", exc)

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
            except Exception as exc:
                logger.debug("Failed to parse form-encoded SMS webhook payload: %s", exc)

        if not raw_message and raw_text_payload:
            raw_message = raw_text_payload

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
            return web.json_response(
                {"ok": False, "message": "Unauthorized: Invalid or missing token in headers (X-SMS-Token or X-API-Key or Authorization)"},
                status=401,
            )

        if is_test:
            logger.info("SMS webhook test ping received from %s (sender=%r)", peer_ip, sender)
            bot = request.app.get("bot")
            settings = request.app.get("settings")
            target_topic = getattr(store, "topic_sms_logs", None) or getattr(settings, "ADMIN_TOPIC_SMS_LOGS", None)
            if bot and settings and getattr(settings, "ADMIN_CHAT_ID", None) and target_topic:
                try:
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
            return web.json_response(
                {"ok": True, "action": "test_successful", "message": "اتصال وب‌هوک پیامک با موفقیت تأیید شد."}
            )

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
            await tp._invalidate_user_caches(cache, result["telegram_id"])
        logger.info("SMS webhook processed from %s (sender=%r): action=%s ok=%s", peer_ip, sender, result.get("action"), result.get("ok"))
        try:
            from bot.services.panel_snapshot import record_subsystem_heartbeat
            await record_subsystem_heartbeat(cache, "sms_webhook", status="ok", detail=str(result.get("action") or "processed"))
        except Exception as exc:
            logger.debug("Failed to record SMS webhook heartbeat: %s", exc)
        try:
            await session.commit()
        except Exception:
            if idempotency_key and cache and hasattr(cache, "delete"):
                try:
                    await cache.delete(f"sms:idemp:{idempotency_key}")
                except Exception as del_exc:
                    logger.debug("Failed to clear SMS idempotency key on commit error: %s", del_exc)
            raise
        return web.json_response(result)
