"""TON blockchain watcher and automated payment processor."""
import asyncio
import base64
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import aiohttp

from bot.common import admin_thread_kwargs
from bot.config import get_settings
from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.locales.texts import t
from bot.services.app_settings import get_store_settings
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)


def _extract_comment(in_msg: dict) -> str:
    """Extract memo/comment from a TON transaction in_msg."""
    # 1. Direct message field
    msg = in_msg.get("message")
    if msg and isinstance(msg, str) and msg.strip():
        return msg.strip()

    # 2. Check msg_data
    msg_data = in_msg.get("msg_data") or {}
    if isinstance(msg_data, dict):
        text = msg_data.get("text")
        if text and isinstance(text, str):
            try:
                decoded = base64.b64decode(text).decode("utf-8", errors="ignore").strip()
                if decoded:
                    return decoded
            except Exception as exc:
                logger.warning("Failed to decode base64 ton comment text: %s", exc)

    return ""


async def fetch_ton_transactions(address: str, limit: int = 100, max_pages: int = 5) -> list[dict]:
    """Fetch recent incoming transactions for a TON address from TonCenter public API (with pagination)."""
    if not address or not address.strip():
        return []

    clean_addr = address.strip()
    headers = {"User-Agent": "Remnabot/1.0"}
    try:
        api_key = str(getattr(get_settings(), "TONCENTER_API_KEY", "") or "").strip()
        if api_key:
            headers["X-API-Key"] = api_key
    except Exception:
        pass
    timeout = aiohttp.ClientTimeout(total=10)
    parsed: list[dict] = []
    seen_hashes: set[str] = set()
    cursor_lt: str | None = None
    cursor_hash: str | None = None

    try:
        async with shared_http_session(timeout=timeout) as session:
            for _ in range(max(1, int(max_pages))):
                url = f"https://toncenter.com/api/v2/getTransactions?address={quote(clean_addr, safe='')}&limit={limit}"
                if cursor_lt and cursor_hash:
                    url += f"&lt={quote(cursor_lt, safe='')}&hash={quote(cursor_hash, safe='')}"
                async with session.get(url, headers=headers) as resp:
                    if resp.status != 200:
                        logger.warning(
                            "TonCenter API returned HTTP %s for %s%s",
                            resp.status,
                            clean_addr[:12],
                            " (rate limit — consider setting TONCENTER_API_KEY)" if resp.status == 429 else "",
                        )
                        break
                    data = await resp.json()
                    if not data.get("ok"):
                        logger.warning("TonCenter API error response for %s: %s", clean_addr[:12], data.get("error"))
                        break
                    raw_txs = data.get("result", [])
                    if not raw_txs:
                        break
                    for tx in raw_txs:
                        in_msg = tx.get("in_msg") or {}
                        if in_msg.get("bounced"):
                            continue
                        val_str = in_msg.get("value", "0")
                        try:
                            nanotons = int(val_str)
                        except (ValueError, TypeError):
                            nanotons = 0

                        comment = _extract_comment(in_msg)
                        tx_id = tx.get("transaction_id") or {}
                        tx_hash = (tx_id.get("hash") or "").strip()
                        utime = tx.get("utime", 0)
                        dest = (in_msg.get("destination") or "").strip()

                        if nanotons > 0 and comment and (not tx_hash or tx_hash not in seen_hashes):
                            if tx_hash:
                                seen_hashes.add(tx_hash)
                            parsed.append({
                                "nanotons": nanotons,
                                "comment": comment,
                                "tx_hash": tx_hash,
                                "utime": utime,
                                "destination": dest,
                            })
                    if len(raw_txs) < limit:
                        break
                    last_tx_id = (raw_txs[-1].get("transaction_id") or {})
                    next_lt = last_tx_id.get("lt")
                    next_hash = last_tx_id.get("hash")
                    if not next_lt or not next_hash or (str(next_lt) == cursor_lt and str(next_hash) == cursor_hash):
                        break
                    cursor_lt = str(next_lt)
                    cursor_hash = str(next_hash)
    except Exception as e:
        logger.warning("Failed to query TonCenter API: %s", e)

    return parsed


async def verify_and_credit_ton_invoice(
    session: Any,
    inv: Any,
    txs: list[dict],
    allow_expired: bool = True,
    bot: Any = None,
    polled_address: str | None = None,
) -> tuple[bool, int, str]:
    """Verify on-chain transactions for an invoice, check destination/timing & prevent replay (SSOT).

    Returns:
        (is_paid, new_balance, tx_hash)
    """
    if getattr(inv, "currency", "TON") != "TON":
        logger.warning(
            "verify_and_credit_ton_invoice called with non-TON invoice #%s (currency=%s)",
            inv.id,
            getattr(inv, "currency", None),
        )
        return False, 0, ""

    inv_pay_addr = (getattr(inv, "pay_address", "") or "").strip()
    if polled_address and inv_pay_addr and polled_address.strip() != inv_pay_addr:
        logger.warning(
            "TON invoice #%s pay_address mismatch: expected=%s polled=%s",
            inv.id, inv_pay_addr, polled_address.strip(),
        )
        return False, 0, ""

    if inv.status == "paid":
        w = await WalletRepository(session).get_wallet(inv.telegram_id)
        return True, (w.balance if w else 0), getattr(inv, "tx_hash", "") or ""

    if inv.status == "cancelled":
        return False, 0, ""

    now = datetime.now(timezone.utc)
    inv_created = inv.created_at if (inv.created_at and inv.created_at.tzinfo) else (inv.created_at.replace(tzinfo=timezone.utc) if inv.created_at else now)
    inv_created_ts = int(inv_created.timestamp()) if inv_created else 0

    inv_exp = getattr(inv, "expires_at", None)
    inv_exp_ts = 0
    if inv_exp is not None:
        exp_utc = inv_exp if inv_exp.tzinfo else inv_exp.replace(tzinfo=timezone.utc)
        inv_exp_ts = int(exp_utc.timestamp())
        if (inv.status == "expired" or exp_utc < now) and (now - exp_utc) > timedelta(hours=2):
            return False, 0, ""

    crypto_repo = CryptoRepository(session)
    wallet_repo = WalletRepository(session)

    for tx in txs:
        if tx.get("comment") == inv.comment and tx.get("nanotons", 0) < inv.nanotons:
            logger.warning(
                "TON deposit underpaid for invoice #%s (tg_id=%s): expected_nano=%s, received_nano=%s, tx=%s",
                inv.id, inv.telegram_id, inv.nanotons, tx.get("nanotons", 0), tx.get("tx_hash"),
            )
        if tx.get("comment") != inv.comment or tx.get("nanotons", 0) < inv.nanotons:
            continue
        # Timing checks: tx must be after invoice creation AND before invoice expiry (+60s clock skew)
        tx_utime = tx.get("utime", 0)
        if inv_created_ts and tx_utime and tx_utime < (inv_created_ts - 60):
            continue
        if inv_exp_ts and tx_utime and tx_utime > (inv_exp_ts + 60):
            continue
        tx_hash = (tx.get("tx_hash") or "").strip()
        # Prevent replay: verify tx_hash not claimed by another invoice
        if tx_hash:
            existing = await crypto_repo.get_by_tx_hash(tx_hash)
            if existing and existing.id != inv.id:
                logger.warning(
                    "TON tx_hash %s already claimed by invoice %s, rejecting replay for invoice %s",
                    tx_hash, existing.id, inv.id,
                )
                continue

        paid_inv = await crypto_repo.mark_paid(inv.id, tx_hash, allow_expired=allow_expired, max_expired_grace_minutes=120)
        if not paid_inv:
            fresh_inv = await crypto_repo.get_by_id(inv.id)
            if fresh_inv and fresh_inv.status == "paid":
                w = await wallet_repo.get_wallet(fresh_inv.telegram_id)
                return True, (w.balance if w else 0), getattr(fresh_inv, "tx_hash", "") or ""
            continue

        try:
            from bot.services.promotions import credit_topup_with_happy_hour

            new_bal, bonus_amt = await credit_topup_with_happy_hour(
                session,
                wallet_repo,
                inv.telegram_id,
                int(inv.amount_toman or 0),
                reason="topup_crypto",
                reference=f"crypto:{inv.id}",
            )
            inv._credited_bonus_toman = bonus_amt
            logger.info(
                "TON invoice paid and credited: invoice_id=%s tg_id=%s tx_hash=%s amount_toman=%s bonus=%s new_balance=%s",
                inv.id, inv.telegram_id, tx_hash, inv.amount_toman, bonus_amt, new_bal,
            )
        except Exception as exc:
            logger.error("Failed to credit wallet for TON invoice %s: %s", inv.id, exc, exc_info=True)
            if bot:
                try:
                    from bot.services.error_reporter import report_error
                    await report_error(
                        bot,
                        session=session,
                        exc=exc,
                        context=f"Failed to credit wallet for TON invoice #{inv.id} amount={inv.amount_toman}",
                        user_id=inv.telegram_id,
                    )
                except Exception as rep_err:
                    logger.warning("Failed reporting TON credit error to admin topic: %s", rep_err)
            raise
        return True, new_bal, tx_hash

    return False, 0, ""


async def notify_ton_payment_admin(
    bot: Any,
    session: Any,
    live_inv: Any,
    new_balance: int,
    tx_hash: str,
    *,
    store: Any = None,
    settings: Any = None,
) -> None:
    """Send TON settlement report to the configured Crypto/Topups admin topic (SSOT)."""
    if not bot:
        return
    eff_settings = settings or get_settings()
    admin_chat_id = getattr(eff_settings, "ADMIN_CHAT_ID", None)
    if not admin_chat_id:
        return
    try:
        eff_store = store or await get_store_settings(session)
        topic_id = (
            eff_store.topic_crypto
            or eff_settings.ADMIN_TOPIC_CRYPTO
            or eff_store.topic_topups
            or eff_settings.ADMIN_TOPIC_TOPUPS
        )
        thread_kwargs = admin_thread_kwargs(topic_id=topic_id)
        bonus_amt = int(getattr(live_inv, "_credited_bonus_toman", 0) or 0)
        admin_bonus_line = f"🎁 پاداش ساعت طلایی : <b>+{bonus_amt:,}</b> تومان\n" if bonus_amt > 0 else ""
        tx_line = (
            f"🌐 <a href=\"https://tonviewer.com/transaction/{quote(tx_hash, safe='')}\">مشاهده تراکنش در Tonviewer</a>\n\n"
            if tx_hash
            else "\n"
        )
        admin_msg = (
            f"💎 <b>شارژ خودکار کیف پول با تون (TON)</b>\n"
            f"──────────────────\n"
            f"👤 کاربر : <code>{live_inv.telegram_id}</code>\n"
            f"💰 مبلغ شارژ : <b>{live_inv.amount_toman:,}</b> تومان\n"
            f"{admin_bonus_line}"
            f"💎 مقدار دریافتی : <code>{live_inv.amount_ton} TON</code>\n"
            f"🏷 شناسه پیگیری (Comment) : <code>{live_inv.comment}</code>\n"
            f"{tx_line}"
            f"👛 موجودی جدید : <b>{new_balance:,}</b> تومان"
        )
        await bot.send_message(admin_chat_id, admin_msg, **thread_kwargs)
    except Exception as exc:
        logger.warning("Failed to notify admin chat of TON topup: %s", exc)


async def verify_and_process_payments(bot: Any, session_factory: Any) -> int:
    """Check pending invoices against TON blockchain and process payments."""
    async with session_factory() as session:
        crypto_repo = CryptoRepository(session)
        pending_invoices = await crypto_repo.get_all_pending(currency="TON")
        if not pending_invoices:
            return 0

        store = await get_store_settings(session)
        default_wallet_address = (store.ton_wallet_address or "").strip()

        now = datetime.now(timezone.utc)
        # Check and expire overdue invoices; group active invoice IDs by their bound pay_address
        active_by_address: dict[str, list[int]] = {}
        newly_expired: list[Any] = []
        for pending_inv in pending_invoices:
            if getattr(pending_inv, "currency", "TON") != "TON":
                continue
            exp = pending_inv.expires_at
            if exp and exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            in_grace = True
            if exp and exp < now:
                if await crypto_repo.mark_expired(pending_inv.id):
                    newly_expired.append(pending_inv)
                in_grace = (now - exp) <= timedelta(hours=2)
            if in_grace:
                target_addr = (getattr(pending_inv, "pay_address", "") or default_wallet_address).strip()
                if target_addr:
                    active_by_address.setdefault(target_addr, []).append(pending_inv.id)

        if not active_by_address:
            await session.commit()
            if newly_expired:
                from bot.services.crypto.notifications import notify_crypto_expired

                await notify_crypto_expired(bot, session, newly_expired)
            return 0
        await session.commit()
        if newly_expired:
            from bot.services.crypto.notifications import notify_crypto_expired

            await notify_crypto_expired(bot, session, newly_expired)

    # Fetch on-chain incoming transactions per bound pay_address (supports rotated wallets cleanly)
    txs_by_address: dict[str, list[dict]] = {}
    for addr in active_by_address:
        addr_txs = await fetch_ton_transactions(addr)
        if addr_txs:
            txs_by_address[addr] = addr_txs

    if not txs_by_address:
        return 0

    processed_count = 0
    settings = get_settings()

    async with session_factory() as session:
        crypto_repo = CryptoRepository(session)
        user_repo = UserRepository(session)
        store = await get_store_settings(session)

        for target_addr, inv_ids in active_by_address.items():
            addr_txs = txs_by_address.get(target_addr)
            if not addr_txs:
                continue
            for inv_id in inv_ids:
                live_inv = await crypto_repo.get_by_id(inv_id)
                if not live_inv:
                    continue
                matched, new_balance, tx_hash = await verify_and_credit_ton_invoice(
                    session=session,
                    inv=live_inv,
                    txs=addr_txs,
                    allow_expired=True,
                    bot=bot,
                    polled_address=target_addr,
                )
                if matched:
                    # Commit DB state BEFORE dispatching Telegram notifications so notifications never outrun persistence
                    await session.commit()
                    processed_count += 1

                    if hasattr(bot, "cache") and bot.cache:
                        try:
                            if hasattr(bot.cache, "invalidate_user"):
                                await bot.cache.invalidate_user(live_inv.telegram_id)
                            else:
                                await bot.cache.delete(f"tma:user:{live_inv.telegram_id}")
                            await bot.cache.delete("tma:admin:overview")
                        except Exception as exc:
                            logger.debug("Failed invalidating cache after TON payment: %s", exc)

                    # Send user notification
                    try:
                        user = await user_repo.get_by_telegram_id(live_inv.telegram_id)
                        lang = user.language if user else "fa"
                        from aiogram.utils.keyboard import InlineKeyboardBuilder

                        from bot.services.menu import append_tma_open_button

                        kb = InlineKeyboardBuilder()
                        buy_text = "🛍 خرید سرویس" if lang == "fa" else "🛍 Buy Service"
                        kb.button(text=buy_text, callback_data="menu:services")
                        append_tma_open_button(kb, lang, path="/app?tab=wallet")
                        kb.button(
                            text=t(lang, "btn_back_to_menu") if lang == "fa" else "🏠 Main Menu",
                            callback_data="nav:main_menu",
                        )
                        kb.adjust(1)

                        bonus_amt = int(getattr(live_inv, "_credited_bonus_toman", 0) or 0)
                        if lang == "fa":
                            bonus_line = f"🎁 پاداش ساعت طلایی : <b>+{bonus_amt:,}</b> تومان\n" if bonus_amt > 0 else ""
                            user_msg = (
                                f"🎉 <b>کیف پول شما با موفقیت شارژ شد!</b>\n"
                                f"──────────────────\n"
                                f"💎 مقدار دریافتی : <code>{live_inv.amount_ton} TON</code>\n"
                                f"💰 مبلغ شارژ : <b>{live_inv.amount_toman:,}</b> تومان\n"
                                f"{bonus_line}"
                                f"👛 موجودی جدید کیف پول : <b>{new_balance:,}</b> تومان\n\n"
                                f"💡 اکنون می‌توانید با انتخاب دکمه زیر، پلن مورد نظر خود را خریداری کنید."
                            )
                        else:
                            bonus_line = f"🎁 Happy Hour Bonus : <b>+{bonus_amt:,}</b> Toman\n" if bonus_amt > 0 else ""
                            user_msg = (
                                f"🎉 <b>Wallet Top-up Successful!</b>\n"
                                f"──────────────────\n"
                                f"💎 Received : <code>{live_inv.amount_ton} TON</code>\n"
                                f"💰 Credited : <b>{live_inv.amount_toman:,}</b> Toman\n"
                                f"{bonus_line}"
                                f"👛 New Balance : <b>{new_balance:,}</b> Toman"
                            )
                        await bot.send_message(live_inv.telegram_id, user_msg, reply_markup=kb.as_markup())
                    except Exception as exc:
                        logger.warning("Failed to notify user %d of TON topup: %s", live_inv.telegram_id, exc)

                    # Send admin notification
                    await notify_ton_payment_admin(
                        bot, session, live_inv, new_balance, tx_hash, store=store, settings=settings
                    )

    return processed_count


async def ton_watcher_loop(bot: Any, session_factory: Any) -> None:
    """Background polling loop watching for incoming TON payments."""
    logger.info("Starting TON blockchain watcher loop")
    await asyncio.sleep(15)  # startup grace period

    while True:
        try:
            await verify_and_process_payments(bot, session_factory)
            try:
                from bot.services.panel_snapshot import record_subsystem_heartbeat
                await record_subsystem_heartbeat(getattr(bot, "cache", None), "ton_watcher", status="ok")
            except Exception:
                pass
        except Exception as exc:
            logger.error("Error in TON payment watcher: %s", exc)
            try:
                from bot.services.panel_snapshot import record_subsystem_heartbeat
                await record_subsystem_heartbeat(
                    getattr(bot, "cache", None), "ton_watcher", status="error", detail=str(exc)
                )
            except Exception:
                pass

        await asyncio.sleep(25)
