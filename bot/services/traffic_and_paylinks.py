"""Self-service Account Traffic Transfer & Split-Pay (Pay-for-Me) checkout link services."""
from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta, timezone
from html import escape
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from bot.db.models import Order, OrderStatus, SharedPaymentLink, TrafficTransfer
from bot.db.repositories.service_repo import ServiceRepository
from bot.db.repositories.user_repo import UserRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.locales.texts import normalize_lang
from bot.services.app_settings import get_store_settings
from bot.services.formatting import ltr_frag
from bot.services.loyalty import get_user_loyalty
from bot.services.promotions import compute_effective_plan_pricing, get_active_flash_sale
from bot.services.purchases import filter_active_panel_users
from bot.web.cache import invalidate_user_cache

logger = logging.getLogger(__name__)
_GB = 1024**3


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _extract_used_bytes(account: dict[str, Any]) -> int:
    raw_nested = (account.get("userTraffic") or {}).get("usedTrafficBytes")
    return max(0, int(raw_nested if raw_nested is not None else (account.get("usedTrafficBytes") or 0)))


async def transfer_user_traffic(
    session: AsyncSession,
    remnawave: Any,
    *,
    telegram_id: int,
    from_account_id: str | int,
    to_account_id: str | int,
    transfer_gb: int,
    cache: Any = None,
    lang: str = "fa",
) -> dict[str, Any]:
    """Move GB traffic quota atomically between two panel accounts owned by the same user."""
    norm_lang = normalize_lang(lang)
    is_en = norm_lang == "en"
    src_id = str(from_account_id or "").strip()
    dst_id = str(to_account_id or "").strip()
    if not src_id or not dst_id or src_id == dst_id:
        return {"ok": False, "status_code": 400, "message": "Select two distinct accounts." if is_en else "لطفاً دو اشتراک متفاوت را انتخاب کنید."}

    try:
        gb = int(transfer_gb)
    except (TypeError, ValueError):
        gb = 0
    if not (1 <= gb <= 500):
        return {"ok": False, "status_code": 400, "message": "Transfer amount must be 1..500 GB." if is_en else "حجم انتقال باید بین 1 تا 500 گیگابایت باشد."}

    if remnawave is None:
        return {"ok": False, "status_code": 503, "message": "Panel unavailable." if is_en else "سرور پنل موقتاً در دسترس نیست."}

    raw_accounts = await remnawave.get_users_by_telegram_id(telegram_id) or []
    active_accounts = filter_active_panel_users(raw_accounts)
    by_id = {str(a.get("id")): a for a in active_accounts if a.get("id") is not None}

    src = by_id.get(src_id)
    dst = by_id.get(dst_id)
    if not src or not dst:
        return {"ok": False, "status_code": 404, "message": "One or both accounts were not found." if is_en else "یکی از اشتراک‌های انتخاب‌شده یافت نشد."}

    src_limit = int(src.get("trafficLimitBytes") or 0)
    dst_limit = int(dst.get("trafficLimitBytes") or 0)
    if src_limit <= 0 or dst_limit <= 0:
        return {"ok": False, "status_code": 400, "message": "Unlimited accounts cannot participate in traffic transfer." if is_en else "انتقال حجم فقط بین اشتراک‌های حجمی محدود امکان‌پذیر است."}

    src_used = _extract_used_bytes(src)
    src_remaining = max(0, src_limit - src_used)
    delta_bytes = gb * _GB
    min_keep_bytes = 1 * _GB
    if src_remaining < delta_bytes + min_keep_bytes:
        avail_gb = max(0, (src_remaining - min_keep_bytes) // _GB)
        return {
            "ok": False,
            "status_code": 400,
            "message": (
                f"Insufficient transferable quota (max {avail_gb} GB)."
                if is_en
                else f"حجم قابل انتقال از اشتراک مبدا کافی نیست (حداکثر {avail_gb} گیگابایت با حفظ 1 گیگ باقی‌مانده)."
            ),
        }

    src_new_limit = src_limit - delta_bytes
    dst_new_limit = dst_limit + delta_bytes

    res_src = await remnawave.update_user_subscription(
        int(src["id"]),
        traffic_limit_bytes=src_new_limit,
        status=str(src.get("status") or "ACTIVE").upper(),
    )
    if res_src is None:
        return {"ok": False, "status_code": 502, "message": "Failed updating source account." if is_en else "خطا در کسر حجم از اشتراک مبدا."}

    res_dst = await remnawave.update_user_subscription(
        int(dst["id"]),
        traffic_limit_bytes=dst_new_limit,
        status=str(dst.get("status") or "ACTIVE").upper(),
    )
    if res_dst is None:
        # Compensate source quota cleanly
        try:
            await remnawave.update_user_subscription(
                int(src["id"]),
                traffic_limit_bytes=src_limit,
                status=str(src.get("status") or "ACTIVE").upper(),
            )
        except Exception as rollback_err:
            logger.error("Traffic transfer rollback failed for user=%s acc=%s: %s", telegram_id, src_id, rollback_err)
        return {"ok": False, "status_code": 502, "message": "Failed crediting destination account; source restored." if is_en else "خطا در افزودن حجم به اشتراک مقصد؛ حجم مبدا بازگردانده شد."}

    await UserRepository(session).ensure_exists(int(telegram_id))
    rec = TrafficTransfer(
        telegram_id=int(telegram_id),
        from_account_id=src_id,
        from_username=str(src.get("username") or src_id)[:64],
        to_account_id=dst_id,
        to_username=str(dst.get("username") or dst_id)[:64],
        transfer_gb=gb,
    )
    session.add(rec)
    await session.commit()
    await invalidate_user_cache(cache, telegram_id)

    return {
        "ok": True,
        "transfer_gb": gb,
        "from_username": rec.from_username,
        "to_username": rec.to_username,
        "message": (
            f"Moved {gb} GB from {rec.from_username} to {rec.to_username}!"
            if is_en
            else f"{gb} گیگابایت با موفقیت از {rec.from_username} به {rec.to_username} منتقل شد!"
        ),
    }


def serialize_shared_payment_link(
    link: SharedPaymentLink,
    *,
    bot_username: str = "",
    creator_name: str = "",
    payer_name: str = "",
    payer_username: str = "",
) -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    exp = _as_utc(link.expires_at) or now
    created_at = _as_utc(getattr(link, "created_at", None))
    paid_at = _as_utc(getattr(link, "paid_at", None))
    effective_status = "expired" if link.status == "pending" and exp <= now else link.status
    clean_bot = str(bot_username or "").lstrip("@").strip()
    share_url = f"https://t.me/{clean_bot}?start=pay_{link.code}" if clean_bot else ""
    return {
        "id": int(link.id),
        "code": link.code,
        "creator_telegram_id": int(link.creator_telegram_id),
        "creator_name": creator_name,
        "service_id": link.service_id,
        "service_name": link.service_name,
        "target_account_id": link.target_account_id,
        "target_username": link.target_username,
        "amount": int(link.amount),
        "status": effective_status,
        "payer_telegram_id": link.payer_telegram_id,
        "payer_name": payer_name,
        "payer_username": payer_username,
        "order_id": link.order_id,
        "expires_at": exp.isoformat(),
        "paid_at": paid_at.isoformat() if paid_at else None,
        "created_at": created_at.isoformat() if created_at else None,
        "share_url": share_url,
    }


async def create_shared_payment_link(
    session: AsyncSession,
    *,
    creator_telegram_id: int,
    service_id: int,
    target_account_id: str | None = None,
    target_username: str | None = None,
    custom_username: str | None = None,
    bot_username: str = "",
    lang: str = "fa",
) -> dict[str, Any]:
    """Create a 24h Pay-for-Me link for an active service priced via SSOT."""
    norm_lang = normalize_lang(lang)
    is_en = norm_lang == "en"
    db_user = await UserRepository(session).get_by_telegram_id(creator_telegram_id)
    if not db_user or getattr(db_user, "is_banned", False):
        return {"ok": False, "status_code": 403, "message": "Account unavailable." if is_en else "حساب کاربری مجاز نیست."}

    service = await ServiceRepository(session).get_by_id(int(service_id))
    if not service or not getattr(service, "is_active", False):
        return {"ok": False, "status_code": 404, "message": "Service not found." if is_en else "سرویس مورد نظر یافت نشد."}

    store_settings = await get_store_settings(session)
    loyalty = await get_user_loyalty(session, creator_telegram_id)
    flash_sale = get_active_flash_sale(store_settings)
    pricing = compute_effective_plan_pricing(
        service.price,
        service.traffic_gb,
        int(loyalty.get("discount_percent") or 0),
        flash_sale=flash_sale,
    )
    final_amount = int(pricing["final_payable"])
    if final_amount <= 0:
        return {"ok": False, "status_code": 400, "message": "Zero-amount links cannot be created." if is_en else "امکان ساخت لینک پرداخت برای سرویس رایگان وجود ندارد."}

    code = f"PM{secrets.token_hex(5).upper()}"
    now = datetime.now(timezone.utc)
    link = SharedPaymentLink(
        code=code,
        creator_telegram_id=int(creator_telegram_id),
        service_id=int(service.id),
        service_name=str(service.name)[:128],
        target_account_id=str(target_account_id).strip() if target_account_id else None,
        target_username=str(target_username).strip()[:64] if target_username else None,
        custom_username=str(custom_username).strip()[:64] if custom_username else None,
        amount=final_amount,
        status="pending",
        expires_at=now + timedelta(hours=24),
    )
    session.add(link)
    await session.commit()
    await session.refresh(link)

    return {
        "ok": True,
        "link": serialize_shared_payment_link(
            link,
            bot_username=bot_username,
            creator_name=db_user.full_name or db_user.username or str(creator_telegram_id),
        ),
        "message": "Pay-for-Me link created!" if is_en else "لینک پرداخت اشتراکی ساخته شد!",
    }


async def get_shared_payment_link_info(
    session: AsyncSession,
    *,
    code: str,
    bot_username: str = "",
) -> dict[str, Any] | None:
    clean_code = str(code or "").strip().upper()
    if not clean_code:
        return None
    link = (await session.execute(select(SharedPaymentLink).where(SharedPaymentLink.code == clean_code))).scalar_one_or_none()
    if not link:
        return None
    creator = await UserRepository(session).get_by_telegram_id(link.creator_telegram_id)
    cname = (creator.full_name or creator.username or str(link.creator_telegram_id)) if creator else str(link.creator_telegram_id)
    return serialize_shared_payment_link(link, bot_username=bot_username, creator_name=cname)


async def pay_shared_payment_link(
    session: AsyncSession,
    remnawave: Any,
    *,
    code: str,
    payer_telegram_id: int,
    bot: Any = None,
    cache: Any = None,
    lang: str = "fa",
) -> dict[str, Any]:
    """Atomically settle a SharedPaymentLink from payer wallet and provision creator's service."""
    norm_lang = normalize_lang(lang)
    is_en = norm_lang == "en"
    clean_code = str(code or "").strip().upper()
    if not clean_code:
        return {"ok": False, "status_code": 400, "message": "Invalid link code." if is_en else "کد لینک پرداخت نامعتبر است."}

    payer = await UserRepository(session).get_by_telegram_id(payer_telegram_id)
    if not payer:
        payer = await UserRepository(session).ensure_exists(payer_telegram_id)
    if getattr(payer, "is_banned", False):
        return {"ok": False, "status_code": 403, "message": "Account is banned." if is_en else "حساب کاربری مسدود شده است."}

    now = datetime.now(timezone.utc)
    link = (await session.execute(select(SharedPaymentLink).where(SharedPaymentLink.code == clean_code))).scalar_one_or_none()
    if not link:
        return {"ok": False, "status_code": 404, "message": "Payment link not found." if is_en else "لینک پرداخت یافت نشد."}
    if link.status != "pending":
        return {"ok": False, "status_code": 400, "message": "This payment link has already been settled or closed." if is_en else "این لینک پرداخت قبلاً پرداخت یا بسته شده است."}
    exp = _as_utc(link.expires_at) or now
    if exp <= now:
        link.status = "expired"
        await session.commit()
        return {"ok": False, "status_code": 400, "message": "This payment link has expired." if is_en else "مهلت این لینک پرداخت به پایان رسیده است."}

    # Atomic claim lock prevents concurrent double-settlement
    claim_res = await session.execute(
        update(SharedPaymentLink)
        .where(SharedPaymentLink.id == link.id, SharedPaymentLink.status == "pending")
        .values(status="processing", payer_telegram_id=int(payer_telegram_id))
        .returning(SharedPaymentLink.id)
    )
    if claim_res.scalar_one_or_none() is None:
        return {"ok": False, "status_code": 409, "message": "Payment already in progress." if is_en else "پرداخت این لینک هم‌زمان در حال انجام است."}

    wallet_repo = WalletRepository(session)
    new_payer_bal = await wallet_repo.debit_atomic(
        int(payer_telegram_id),
        int(link.amount),
        reason="pay_link_debit",
        reference=f"pay_link:{link.id}",
    )
    if new_payer_bal is None:
        await session.execute(
            update(SharedPaymentLink)
            .where(SharedPaymentLink.id == link.id)
            .values(status="pending", payer_telegram_id=None)
        )
        await session.commit()
        return {"ok": False, "status_code": 400, "message": "Insufficient wallet balance." if is_en else "موجودی کیف پول شما برای پرداخت این لینک کافی نیست."}

    service = await ServiceRepository(session).get_by_id(int(link.service_id)) if link.service_id else None
    if not service or remnawave is None:
        await wallet_repo.add_balance_atomic(
            int(payer_telegram_id),
            int(link.amount),
            reason="pay_link_rollback",
            reference=f"pay_link:{link.id}",
        )
        await session.execute(
            update(SharedPaymentLink)
            .where(SharedPaymentLink.id == link.id)
            .values(status="pending", payer_telegram_id=None)
        )
        await session.commit()
        return {"ok": False, "status_code": 400, "message": "Service or panel temporarily unavailable." if is_en else "سرویس یا سرور پنل در دسترس نیست؛ مبلغی کسر نشد."}

    # Provision or renew creator's subscription on Remnawave
    provisioned_user = None
    try:
        store_settings = await get_store_settings(session)
        strategy = (getattr(service, "traffic_strategy", None) or "NO_RESET").upper()
        expire_dt = now + timedelta(days=max(1, int(service.duration_days or 30)))

        if link.target_account_id:
            raw_tid = str(link.target_account_id).strip()
            acc_id: int | str | None = int(raw_tid) if raw_tid.isdigit() else raw_tid
            existing_acc = await remnawave.get_panel_user_by_id(acc_id) if isinstance(acc_id, int) else None
            if existing_acc is None:
                creator_accounts = await remnawave.get_users_by_telegram_id(int(link.creator_telegram_id)) or []
                existing_acc = next(
                    (
                        u for u in creator_accounts
                        if str(u.get("id") or "") == raw_tid or str(u.get("uuid") or "") == raw_tid
                    ),
                    None,
                )
                if existing_acc and existing_acc.get("id") is not None:
                    acc_id = existing_acc.get("id")
            base_exp = now
            if existing_acc and existing_acc.get("expireAt"):
                try:
                    cur_exp = datetime.fromisoformat(str(existing_acc["expireAt"]).replace("Z", "+00:00"))
                    if cur_exp > now:
                        base_exp = cur_exp
                except Exception:
                    pass
            if int(service.traffic_gb or 0) > 0 and int(service.duration_days or 0) == 0:
                cur_bytes = int((existing_acc or {}).get("trafficLimitBytes") or 0)
                provisioned_user = await remnawave.update_user_subscription(
                    acc_id,
                    expire_at=(existing_acc or {}).get("expireAt"),
                    traffic_limit_bytes=cur_bytes + (int(service.traffic_gb) * _GB),
                    status="ACTIVE",
                )
            elif int(service.duration_days or 0) > 0 and int(service.traffic_gb or 0) == 0:
                provisioned_user = await remnawave.update_user_subscription(
                    acc_id,
                    expire_at=(base_exp + timedelta(days=int(service.duration_days))).isoformat(),
                    traffic_limit_bytes=int((existing_acc or {}).get("trafficLimitBytes") or 0),
                    status="ACTIVE",
                )
            else:
                cur_bytes = int((existing_acc or {}).get("trafficLimitBytes") or 0)
                provisioned_user = await remnawave.update_user_subscription(
                    acc_id,
                    expire_at=(base_exp + timedelta(days=int(service.duration_days or 30))).isoformat(),
                    traffic_limit_bytes=cur_bytes + (int(service.traffic_gb or 0) * _GB),
                    traffic_limit_strategy=strategy,
                    status="ACTIVE",
                )
        else:
            squads = [service.squad_uuid] if getattr(service, "squad_uuid", None) else ([store_settings.default_squad_uuid] if getattr(store_settings, "default_squad_uuid", None) else None)
            uname = link.custom_username or f"u{link.creator_telegram_id}_{secrets.token_hex(2)}"
            provisioned_user = await remnawave.create_user(
                username=uname,
                telegram_id=int(link.creator_telegram_id),
                traffic_gb=int(service.traffic_gb or 0),
                expire_at_iso=expire_dt.isoformat() if int(getattr(service, "duration_days", 0) or 0) > 0 else None,
                traffic_limit_strategy=strategy,
                squad_uuids=squads,
                hwid_device_limit=getattr(service, "hwid_limit", None),
            )
    except Exception as prov_exc:
        logger.error("SharedPaymentLink provisioning failed code=%s: %s", link.code, prov_exc)
        provisioned_user = None

    if provisioned_user is None:
        await wallet_repo.add_balance_atomic(
            int(payer_telegram_id),
            int(link.amount),
            reason="pay_link_rollback",
            reference=f"pay_link:{link.id}",
        )
        await session.execute(
            update(SharedPaymentLink)
            .where(SharedPaymentLink.id == link.id)
            .values(status="pending", payer_telegram_id=None)
        )
        await session.commit()
        return {"ok": False, "status_code": 502, "message": "Panel activation failed; your wallet was not charged." if is_en else "فعال‌سازی اشتراک ناموفق بود و مبلغی از حساب شما کسر نشد."}

    new_order = Order(
        telegram_id=int(link.creator_telegram_id),
        service_id=service.id,
        service_name=link.service_name,
        amount=int(link.amount),
        duration_days=int(getattr(service, "duration_days", 0) or 0),
        traffic_gb=int(getattr(service, "traffic_gb", 0) or 0),
        status=OrderStatus.PAID.value,
        panel_user_id=provisioned_user.get("id") if isinstance(provisioned_user, dict) else None,
        panel_username=provisioned_user.get("username") if isinstance(provisioned_user, dict) else None,
        subscription_url=provisioned_user.get("subscriptionUrl") if isinstance(provisioned_user, dict) else None,
        is_renewal=bool(link.target_account_id and str(link.target_account_id).isdigit()),
        snapshot_data=f"Paid via SharedLink #{link.code} by {payer_telegram_id}",
    )
    session.add(new_order)
    await session.flush()

    link.status = "paid"
    link.order_id = new_order.id
    link.paid_at = now
    await session.commit()

    await invalidate_user_cache(cache, int(payer_telegram_id))
    await invalidate_user_cache(cache, int(link.creator_telegram_id))

    if bot is not None and int(link.creator_telegram_id) != int(payer_telegram_id):
        try:
            payer_lbl = escape(payer.full_name or payer.username or str(payer_telegram_id))
            await bot.send_message(
                chat_id=int(link.creator_telegram_id),
                text=(
                    f"🤝 <b>لینک پرداخت اشتراکی شما پرداخت شد!</b>\n\n"
                    f"📦 سرویس: <b>{escape(link.service_name)}</b>\n"
                    f"💳 مبلغ: <b>{ltr_frag(f'{int(link.amount):,}')} تومان</b>\n"
                    f"👤 پرداخت‌کننده: <b>{payer_lbl}</b>\n\n"
                    "✨ اشتراک با موفقیت روی حساب شما فعال شد."
                ),
                parse_mode="HTML",
            )
        except Exception:
            pass

    return {
        "ok": True,
        "new_balance": new_payer_bal,
        "order_id": new_order.id,
        "service_name": link.service_name,
        "amount": int(link.amount),
        "message": "Payment completed and subscription activated!" if is_en else "پرداخت با موفقیت انجام شد و اشتراک برای گیرنده فعال گردید!",
    }


async def list_user_shared_payment_links(
    session: AsyncSession,
    *,
    creator_telegram_id: int,
    bot_username: str = "",
    limit: int = 15,
) -> list[dict[str, Any]]:
    """Return recent Pay-for-Me links created by a user (newest first)."""
    rows = (
        await session.execute(
            select(SharedPaymentLink)
            .where(SharedPaymentLink.creator_telegram_id == int(creator_telegram_id))
            .order_by(SharedPaymentLink.id.desc())
            .limit(max(1, min(int(limit), 50)))
        )
    ).scalars().all()
    creator = await UserRepository(session).get_by_telegram_id(int(creator_telegram_id))
    cname = (creator.full_name or creator.username or str(creator_telegram_id)) if creator else str(creator_telegram_id)
    payer_ids = sorted({int(r.payer_telegram_id) for r in rows if getattr(r, "payer_telegram_id", None)})
    payers_map: dict[int, tuple[str, str]] = {}
    if payer_ids:
        from bot.db.models import User as _UserModel

        p_rows = (
            await session.execute(select(_UserModel).where(_UserModel.telegram_id.in_(payer_ids)))
        ).scalars().all()
        for pu in p_rows:
            p_uname = str(getattr(pu, "username", "") or "").strip().lstrip("@")
            p_fname = str(getattr(pu, "full_name", "") or "").strip()
            payers_map[int(pu.telegram_id)] = (p_fname or (f"@{p_uname}" if p_uname else ""), p_uname)
    result_items = []
    for row in rows:
        ptid = int(row.payer_telegram_id) if getattr(row, "payer_telegram_id", None) else None
        p_name, p_uname = payers_map.get(ptid, ("", "")) if ptid else ("", "")
        result_items.append(
            serialize_shared_payment_link(
                row,
                bot_username=bot_username,
                creator_name=cname,
                payer_name=p_name,
                payer_username=p_uname,
            )
        )
    return result_items


async def cancel_shared_payment_link(
    session: AsyncSession,
    *,
    creator_telegram_id: int,
    code: str,
    lang: str = "fa",
) -> dict[str, Any]:
    """Cancel an active pending SharedPaymentLink created by the user."""
    is_en = normalize_lang(lang) == "en"
    clean_code = str(code or "").strip().upper()
    if not clean_code:
        return {"ok": False, "status_code": 400, "message": "Invalid link code." if is_en else "کد لینک نامعتبر است."}
    res = await session.execute(
        update(SharedPaymentLink)
        .where(
            SharedPaymentLink.code == clean_code,
            SharedPaymentLink.creator_telegram_id == int(creator_telegram_id),
            SharedPaymentLink.status == "pending",
        )
        .values(status="cancelled")
        .returning(SharedPaymentLink.id)
    )
    if res.scalar_one_or_none() is None:
        return {
            "ok": False,
            "status_code": 404,
            "message": "Link not found or no longer pending." if is_en else "لینک یافت نشد یا قابل لغو نیست.",
        }
    await session.commit()
    return {
        "ok": True,
        "code": clean_code,
        "message": "Payment link cancelled." if is_en else "لینک پرداخت لغو شد.",
    }
