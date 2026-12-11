"""Admin Topups, Payment Approvals, and Card Receipt Verification API endpoints."""
import asyncio
import contextlib
import inspect
import logging
from html import escape
from pathlib import Path

# Bot instance resolved dynamically from request.app["bot"]
from aiohttp import web
from sqlalchemy import select

from bot.common import admin_thread_kwargs
from bot.db.models import CryptoInvoice, User
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.app_settings import get_store_settings
from bot.services.system_health import collect_financial_diagnostics
from bot.services.topups import decide_topup
from bot.web.admin_common import _check_admin, db_session

logger = logging.getLogger(__name__)


def _find_existing_receipt_ids(receipts_dir: Path, topup_ids: list[int]) -> set[int]:
    """Check receipt image existence in a worker thread to keep the async event loop unblocked."""
    return {tid for tid in topup_ids if (receipts_dir / f"receipt_{tid}.jpg").is_file()}


async def get_admin_topups(request: web.Request) -> web.Response:
    """Return paginated pending card-to-card topups with non-blocking file existence checks."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        try:
            page = max(1, int(request.query.get("page", 1)))
            limit = min(200, max(1, int(request.query.get("limit", 50))))
        except (TypeError, ValueError):
            page, limit = 1, 50
        offset = (page - 1) * limit

        async with db_session(request) as session:
            wallet_repo = WalletRepository(session)
            user_repo = UserRepository(session)
            total = await wallet_repo.count_pending_topups()
            pending = await wallet_repo.list_pending_topups(limit=limit, offset=offset)

            # Batch fetch all related users to eliminate N+1 queries
            tids = list({t.telegram_id for t in pending})
            user_map = {}
            if tids:
                u_stmt = select(User).where(User.telegram_id.in_(tids))
                u_res = await session.execute(u_stmt)
                user_map = {u.telegram_id: u for u in u_res.scalars().all()}

            receipts_dir = Path("data/receipts")
            disk_check_ids = [
                t.id for t in pending
                if not getattr(t, "receipt_photo_id", None)
                and not (getattr(t, "receipt_hash", "") or "").startswith(("img:", "photo:"))
            ]
            disk_existing = (
                await asyncio.to_thread(_find_existing_receipt_ids, receipts_dir, disk_check_ids)
                if disk_check_ids
                else set()
            )

            items = []
            for t in pending:
                u = user_map.get(t.telegram_id) or await user_repo.get_by_telegram_id(t.telegram_id)
                u_full_name = getattr(u, "full_name", None)
                if not u_full_name:
                    u_full_name = f"@{u.username}" if (u and u.username) else f"کاربر {t.telegram_id}"
                r_hash = getattr(t, "receipt_hash", "") or ""
                photo_id = getattr(t, "receipt_photo_id", None)
                has_photo = bool(
                    photo_id
                    or (t.id in disk_existing)
                    or r_hash.startswith("img:")
                    or r_hash.startswith("photo:")
                )
                items.append({
                    "id": t.id,
                    "telegram_id": t.telegram_id,
                    "username": u.username if u else None,
                    "full_name": u_full_name,
                    "avatar_url": f"/api/user/avatar?user_id={t.telegram_id}",
                    "amount": t.amount,
                    "status": t.status,
                    "created_at": t.created_at.isoformat() if t.created_at else None,
                    "receipt_hash": getattr(t, "receipt_hash", None),
                    "receipt_photo_id": photo_id,
                    "has_photo": has_photo,
                    "photo_url": f"/api/admin/topup/photo?id={t.id}" if has_photo else None,
                })
            diagnostics = await collect_financial_diagnostics(
                session,
                request.app.get("settings"),
                check_xrp_network=False,
            )
            return web.json_response({
                "ok": True,
                "topups": items,
                "total": total,
                "page": page,
                "limit": limit,
                "diagnostics": diagnostics,
            })
    except Exception as exc:
        logger.exception("Error in get_admin_topups: %s", exc)
        return web.json_response({"ok": False, "error": "خطا در پردازش لیست فیش‌ها"}, status=500)


async def post_admin_topup_action(request: web.Request) -> web.Response:
    """Approve or reject a pending card-to-card topup."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    topup_id = body.get("topup_id")
    raw_approved = body.get("approved") if "approved" in body else body.get("approve")
    if raw_approved is None:
        return web.json_response({"ok": False, "error": "تعیین وضعیت تایید یا رد فیش الزامی است."}, status=400)
    if isinstance(raw_approved, bool):
        approved = raw_approved
    elif isinstance(raw_approved, str):
        approved = raw_approved.strip().lower() in {"1", "true", "yes", "ok"}
    else:
        approved = bool(raw_approved)

    if topup_id is None:
        return web.json_response({"ok": False, "error": "شناسه فیش الزامی است."}, status=400)

    try:
        topup_id_int = int(topup_id)
    except (TypeError, ValueError):
        return web.json_response({"ok": False, "error": "شناسه فیش نامعتبر است."}, status=400)

    bot = request.app.get("bot")
    cache = request.app.get("cache")
    admin_id = admin.get("id")

    async with db_session(request) as session:
        wallet_repo = WalletRepository(session)
        topup = await wallet_repo.get_topup(topup_id_int)
        if not topup:
            return web.json_response({"ok": False, "error": "فیش یافت نشد."}, status=404)
        if topup.status != "pending":
            return web.json_response({"ok": False, "error": "این فیش قبلاً تعیین وضعیت شده است."}, status=400)

        admin_msg_id = topup.admin_message_id
        topup_amount = topup.amount
        topup_tg_id = topup.telegram_id
        topup_photo_id = str(getattr(topup, "receipt_photo_id", None) or "")

        changed, note = await decide_topup(
            bot=bot,
            session=session,
            topup_id=topup_id_int,
            approved=approved,
            admin_id=admin_id,
            cache=cache,
        )
        if not changed:
            return web.json_response({"ok": False, "error": note}, status=400)

        store = None
        settings = request.app.get("settings")
        admin_chat_id = settings.ADMIN_CHAT_ID if settings else None
        if admin_chat_id and bot:
            try:
                store = await get_store_settings(session)
            except Exception:
                pass

        await session.commit()

        # Sync status with admin supergroup / topic strictly AFTER commit
        if admin_chat_id and bot:
            # 1. Remove pending inline buttons from the original receipt prompt
            if admin_msg_id:
                try:
                    await bot.edit_message_reply_markup(
                        chat_id=admin_chat_id,
                        message_id=admin_msg_id,
                        reply_markup=None,
                    )
                except Exception as exc:
                    logger.debug("Could not remove reply markup for topup %s: %s", topup_id_int, exc)

            # 2. Announce resolution into the admin supergroup topic
            thread_kwargs = admin_thread_kwargs(store, settings, kind="topups") if store and settings else {}
            status_badge = "✅ تایید شد (از طریق پنل ادمین)" if approved else "❌ رد شد (از طریق پنل ادمین)"
            admin_name = admin.get("first_name") or admin.get("username") or str(admin.get("id"))
            admin_id_str = f" (<code>{admin_id}</code>)" if admin_id else ""
            notice_text = (
                f"📌 <b>تعیین وضعیت فیش {topup_id_int}</b>\n"
                f"👤 کاربر: <code>{topup_tg_id}</code>\n"
                f"💰 مبلغ: <b>{topup_amount:,}</b> تومان\n"
                f"📊 وضعیت: <b>{status_badge}</b>\n"
                f"👮 توسط ادمین: <b>{escape(str(admin_name))}</b>{admin_id_str}"
            )
            try:
                kwargs = dict(thread_kwargs)
                if admin_msg_id:
                    kwargs["reply_to_message_id"] = admin_msg_id
                await bot.send_message(
                    chat_id=admin_chat_id,
                    text=notice_text,
                    parse_mode="HTML",
                    **kwargs,
                )
            except Exception:
                try:
                    await bot.send_message(
                        chat_id=admin_chat_id,
                        text=notice_text,
                        parse_mode="HTML",
                        **thread_kwargs,
                    )
                except Exception as exc:
                    logger.warning("Could not send admin topic sync notice for topup %s: %s", topup_id_int, exc)

    # Delete local receipt file once resolved if Telegram already holds file_id
    if topup_photo_id and not topup_photo_id.startswith("local:"):
        local_file = Path("data/receipts") / f"receipt_{topup_id_int}.jpg"
        try:
            await asyncio.to_thread(local_file.unlink, missing_ok=True)
        except Exception:
            pass

    return web.json_response({
        "ok": True,
        "message": "فیش با موفقیت تایید شد." if approved else "فیش با موفقیت رد شد.",
    })


def _sniff_image_mime(data: bytes) -> str | None:
    """Detect common raster image MIME types from magic bytes."""
    if not data or len(data) < 8:
        return None
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"BM"):
        return "image/bmp"
    return None


async def get_admin_topup_photo(request: web.Request) -> web.Response:
    """Stream receipt photo for a topup request from Telegram servers."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    topup_id_raw = request.query.get("id")
    if not topup_id_raw:
        return web.json_response({"ok": False, "error": "شناسه فیش الزامی است."}, status=400)

    try:
        topup_id = int(topup_id_raw)
    except (TypeError, ValueError):
        return web.json_response({"ok": False, "error": "شناسه فیش نامعتبر است."}, status=400)

    bot = request.app.get("bot")

    # 1. Fast local disk check (validate image bytes so corrupt caches fall back cleanly)
    local_file = Path("data/receipts") / f"receipt_{topup_id}.jpg"
    if local_file.exists():
        content = await asyncio.to_thread(local_file.read_bytes)
        mime = _sniff_image_mime(content)
        if mime:
            return web.Response(
                body=content,
                content_type=mime,
                headers={"Cache-Control": "private, max-age=86400"},
            )
        with contextlib.suppress(Exception):
            await asyncio.to_thread(local_file.unlink, missing_ok=True)

    try:
        async with db_session(request) as session:
            wallet_repo = WalletRepository(session)
            topup = await wallet_repo.get_topup(topup_id)
            if not topup:
                return web.Response(text="فیش مورد نظر یافت نشد", status=404)

            photo_id = getattr(topup, "receipt_photo_id", None)
            if photo_id and photo_id.startswith("local:"):
                raw_target = photo_id.split("local:", 1)[1]
                target_name = Path(raw_target).name
                base_dir = Path("data/receipts").resolve()
                target_path = (base_dir / target_name).resolve()
                if target_path.is_file() and target_path.is_relative_to(base_dir):
                    content = await asyncio.to_thread(target_path.read_bytes)
                    mime = _sniff_image_mime(content)
                    if mime:
                        return web.Response(
                            body=content,
                            content_type=mime,
                            headers={"Cache-Control": "private, max-age=86400"},
                        )

            if not photo_id or str(photo_id).startswith("local:"):
                return web.Response(text="تصویری برای این فیش یافت نشد", status=404)

            if not bot:
                return web.Response(text="Bot not available", status=503)

            try:
                file_info = await asyncio.wait_for(bot.get_file(photo_id), timeout=15.0)
            except TimeoutError:
                return web.Response(text="زمان دریافت اطلاعات فایل از سرور تلگرام به پایان رسید", status=504)
            if not file_info or not file_info.file_path:
                return web.Response(text="فایل تصویر در سرور تلگرام یافت نشد", status=404)

            try:
                file_bio = await asyncio.wait_for(bot.download_file(file_info.file_path), timeout=20.0)
                if inspect.iscoroutine(file_bio):
                    file_bio = await asyncio.wait_for(file_bio, timeout=20.0)
            except TimeoutError:
                return web.Response(text="زمان دانلود تصویر رسید از سرور تلگرام به پایان رسید", status=504)
            if isinstance(file_bio, bytes):
                content = file_bio
            elif hasattr(file_bio, "getvalue"):
                content = file_bio.getvalue()
            elif hasattr(file_bio, "read"):
                content = file_bio.read()
                if inspect.iscoroutine(content):
                    content = await asyncio.wait_for(content, timeout=15.0)
            else:
                content = bytes(file_bio)

            if not content:
                return web.Response(text="تصویر فیش خالی دریافت شد", status=502)
            mime = _sniff_image_mime(content) or "image/jpeg"

            # Cache locally to disk for instant subsequent loads
            try:
                local_file.parent.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(local_file.write_bytes, content)
            except Exception as cache_err:
                logger.debug("Could not cache receipt photo locally: %s", cache_err)

            return web.Response(
                body=content,
                content_type=mime,
                headers={
                    "Cache-Control": "private, max-age=86400",
                },
            )
    except Exception as exc:
        logger.exception("Error serving topup photo for #%s: %s", topup_id, exc)
        return web.Response(text="خطا در دریافت تصویر فیش", status=500)


async def post_admin_verify_crypto_tx(request: web.Request) -> web.Response:
    """Inspect a user-submitted blockchain TxID / Hash and check Store Wallet match & replay history."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    tx_id = str(body.get("tx_id") or "").strip()
    network = str(body.get("network") or "auto").strip()
    if not tx_id:
        return web.json_response({"ok": False, "error": "لطفاً شناسه تراکنش (TxID / Hash) را وارد کنید."}, status=400)

    from bot.services.crypto.tx_inspector import (
        _ton_hash_candidates,
        extract_tx_id_from_input,
        inspect_blockchain_transaction,
    )

    async with db_session(request) as session:
        store_settings = await get_store_settings(session)
        store_wallets = {
            "TON": str(getattr(store_settings, "ton_wallet_address", "") or "").strip(),
            "TRX": str(getattr(store_settings, "trx_wallet_address", "") or "").strip(),
            "POL": str(getattr(store_settings, "pol_wallet_address", "") or "").strip(),
            "BNB": str(getattr(store_settings, "bnb_wallet_address", "") or "").strip(),
            "DOGE": str(getattr(store_settings, "doge_wallet_address", "") or "").strip(),
            "SOL": str(getattr(store_settings, "sol_wallet_address", "") or "").strip(),
            "XRP": str(getattr(store_settings, "xrp_wallet_address", "") or "").strip(),
            "XLM": str(getattr(store_settings, "xlm_wallet_address", "") or "").strip(),
        }
        rates_toman = {
            "TON": int(getattr(store_settings, "ton_rate_toman", 0) or 0),
            "TRX": int(getattr(store_settings, "trx_rate_toman", 0) or 0),
            "POL": int(getattr(store_settings, "pol_rate_toman", 0) or 0),
            "BNB": int(getattr(store_settings, "bnb_rate_toman", 0) or 0),
            "DOGE": int(getattr(store_settings, "doge_rate_toman", 0) or 0),
            "SOL": int(getattr(store_settings, "sol_rate_toman", 0) or 0),
            "XRP": int(getattr(store_settings, "xrp_rate_toman", 0) or 0),
            "XLM": int(getattr(store_settings, "xlm_rate_toman", 0) or 0),
        }

        inspect_res = await inspect_blockchain_transaction(
            tx_id=tx_id,
            network=network,
            store_wallets=store_wallets,
            rates_toman=rates_toman,
        )
        if not inspect_res.get("ok"):
            return web.json_response(inspect_res, status=400)

        # Build candidate hash forms to catch any DB replay regardless of 0x / case / TON hex vs base64
        clean_tx_id, _ = extract_tx_id_from_input(tx_id)
        candidates = {tx_id, clean_tx_id, clean_tx_id.lower()}
        stripped = clean_tx_id[2:] if clean_tx_id.lower().startswith("0x") else clean_tx_id
        candidates.update({stripped, stripped.lower(), f"0x{stripped.lower()}"})
        candidates.update(_ton_hash_candidates(clean_tx_id))
        res_hash = str(inspect_res.get("tx_hash") or "").strip()
        if res_hash:
            candidates.update(_ton_hash_candidates(res_hash))

        inv_stmt = (
            select(CryptoInvoice, User)
            .outerjoin(User, User.telegram_id == CryptoInvoice.telegram_id)
            .where(CryptoInvoice.tx_hash.in_([c for c in candidates if c]))
            .limit(1)
        )
        row = (await session.execute(inv_stmt)).first()
        used_invoice = None
        if row:
            inv_obj, user_obj = row
            used_invoice = {
                "invoice_id": inv_obj.id,
                "telegram_id": inv_obj.telegram_id,
                "full_name": getattr(user_obj, "full_name", None) or "",
                "username": getattr(user_obj, "username", None) or "",
                "amount_toman": int(getattr(inv_obj, "amount_toman", 0) or 0),
                "currency": getattr(inv_obj, "currency", "TON"),
                "status": getattr(inv_obj, "status", ""),
                "paid_at": inv_obj.paid_at.isoformat() if getattr(inv_obj, "paid_at", None) else None,
            }

        inspect_res["already_used"] = bool(used_invoice)
        inspect_res["used_invoice"] = used_invoice
        return web.json_response(inspect_res)


async def get_admin_accounting_export_csv(request: web.Request) -> web.StreamResponse:
    """Stream filtered orders/topups/crypto/card-auto ledger row-by-row as UTF-8 BOM CSV."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    from bot.services.accounting_export import iter_accounting_csv_chunks

    kind = str(request.query.get("kind") or "all").strip().lower()
    raw_days = request.query.get("days", "30")
    try:
        days = max(0, min(3650, int(raw_days)))
    except (TypeError, ValueError):
        days = 30

    safe_kind = kind if kind in {"all", "orders", "topups", "card_auto", "crypto", "ledger", "partners"} else "all"
    filename = f"remnabot_accounting_{safe_kind}_{days}d.csv"
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "Cache-Control": "no-store",
    }

    can_stream = hasattr(getattr(request, "app", None), "on_response_prepare")
    if can_stream:
        resp = web.StreamResponse(
            status=200,
            headers={"Content-Type": "text/csv; charset=utf-8", **headers},
        )
        await resp.prepare(request)
        async with db_session(request) as session:
            async for chunk_bytes, _ in iter_accounting_csv_chunks(session, kind=kind, days=days):
                if chunk_bytes:
                    await resp.write(chunk_bytes)
        await resp.write_eof()
        return resp

    buf = bytearray()
    async with db_session(request) as session:
        async for chunk_bytes, _ in iter_accounting_csv_chunks(session, kind=kind, days=days):
            buf.extend(chunk_bytes)
    return web.Response(body=bytes(buf), content_type="text/csv", headers=headers)
