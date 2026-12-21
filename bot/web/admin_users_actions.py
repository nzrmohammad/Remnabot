"""Admin User Modification, Ban, Wallet, Profile, and Subscription Actions."""
import logging
import re
from datetime import datetime, timedelta, timezone
from html import escape

import jdatetime
from aiohttp import web
from sqlalchemy import delete, func, or_, select, update

from bot.common.helpers import get_limit_bytes
from bot.db.models import (
    AccountAutoRenew,
    AdminLog,
    AlertSettings,
    AlertState,
    BankSmsLog,
    CardAutoInvoice,
    Coupon,
    CouponUsage,
    CryptoInvoice,
    ExpiryState,
    GiftCard,
    KnownDevice,
    Order,
    RedPacket,
    RedPacketClaim,
    ReferralReward,
    ReportSettings,
    RetentionState,
    SupportChatMessage,
    SupportMessage,
    Topup,
    User,
    Wallet,
    WalletTransfer,
    WeeklyQuestProgress,
)
from bot.db.repositories.user_repo import UserRepository, normalize_email_address
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.formatting import ltr_frag
from bot.web.admin_common import _check_admin, db_session
from bot.web.cache import FastCache, invalidate_user_cache

_DIGIT_TRANS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

logger = logging.getLogger(__name__)


def _parse_telegram_id(raw_id: object) -> tuple[int | None, web.Response | None]:
    """Validate and coerce an incoming telegram_id payload field to positive int."""
    if raw_id is None or raw_id == "":
        return None, web.json_response({"ok": False, "error": "شناسه کاربر الزامی است."}, status=400)
    if isinstance(raw_id, bool):
        return None, web.json_response({"ok": False, "error": "شناسه کاربر نامعتبر است."}, status=400)
    try:
        tid = int(raw_id)
    except (ValueError, TypeError):
        return None, web.json_response({"ok": False, "error": "شناسه کاربر نامعتبر است."}, status=400)
    if tid <= 0:
        return None, web.json_response({"ok": False, "error": "شناسه کاربر نامعتبر است."}, status=400)
    return tid, None


def _parse_bool_flag(raw: object) -> bool:
    """Safely parse boolean flags that may arrive as strings like 'false' or '0'."""
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return bool(raw)
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _pick_panel_user(
    panel_users: list[dict],
    panel_user_id: object = None,
) -> tuple[dict | None, web.Response | None]:
    """Select an explicit panel account by id/uuid among a user's panel accounts, defaulting to primary."""
    if panel_user_id is not None and str(panel_user_id).strip():
        wanted = str(panel_user_id).strip()
        for pu in panel_users:
            if str(pu.get("id") or "") == wanted or str(pu.get("uuid") or "") == wanted:
                return pu, None
        return None, web.json_response({"ok": False, "error": "اکانت انتخاب‌شده در پنل یافت نشد."}, status=404)
    return panel_users[0], None


async def post_admin_modify_user(request: web.Request) -> web.Response:
    """Add traffic (GB) and/or extend days for a user in a unified action."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    target_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert target_id is not None
    action = body.get("action")
    traffic_gb = 0.0
    days = 0

    if "traffic_gb" in body or "days" in body:
        try:
            traffic_gb = max(0.0, float(body.get("traffic_gb") or 0))
        except (ValueError, TypeError):
            traffic_gb = 0.0
        try:
            days = max(0, int(body.get("days") or 0))
        except (ValueError, TypeError):
            days = 0
    elif action == "traffic":
        try:
            traffic_gb = max(0.0, float(body.get("amount") or 0))
        except (ValueError, TypeError):
            traffic_gb = 0.0
    elif action == "days":
        try:
            days = max(0, int(body.get("amount") or 0))
        except (ValueError, TypeError):
            days = 0

    if traffic_gb <= 0 and days <= 0:
        return web.json_response({"ok": False, "error": "حداقل یکی از مقادیر حجم یا روز را وارد کنید."}, status=400)

    remnawave = request.app["remnawave"]
    panel_users = await remnawave.get_users_by_telegram_id(target_id)
    if not panel_users:
        return web.json_response({"ok": False, "error": "اکانتی در پنل برای این کاربر یافت نشد."}, status=404)

    puser, pick_err = _pick_panel_user(
        panel_users,
        body.get("panel_user_id") or body.get("account_id") or body.get("panel_uuid"),
    )
    if pick_err:
        return pick_err
    assert puser is not None
    primary_id = puser.get("id") or puser.get("uuid")
    cur_limit = get_limit_bytes(puser)
    cur_exp_str = puser.get("expireAt")
    now = datetime.now(timezone.utc)

    new_limit = cur_limit + int(traffic_gb * 1024 * 1024 * 1024) if traffic_gb > 0 else cur_limit
    new_exp_iso = cur_exp_str
    if days > 0:
        base_dt = now
        if cur_exp_str:
            try:
                dt = datetime.fromisoformat(str(cur_exp_str).replace("Z", "+00:00"))
                if dt > now:
                    base_dt = dt
            except Exception:
                pass
        new_exp_iso = (base_dt + timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    elif not new_exp_iso and traffic_gb > 0:
        new_exp_iso = (now + timedelta(days=36500)).strftime("%Y-%m-%dT%H:%M:%SZ")

    res = await remnawave.update_user_subscription(
        primary_id,
        expire_at_iso=new_exp_iso,
        traffic_limit_bytes=new_limit,
        status="ACTIVE",
    )
    if not res:
        return web.json_response({"ok": False, "error": "خطا در اعمال تغییرات در پنل رمناویو."}, status=502)

    parts = []
    if traffic_gb > 0:
        parts.append(f"افزایش {ltr_frag(f'{traffic_gb:g} GB')} ترافیک")
    if days > 0:
        parts.append(f"تمدید {days} روز اشتراک")
    log_detail = f"{' و '.join(parts)} کاربر {target_id}"

    async with db_session(request) as session:
        session.add(AdminLog(admin_id=admin["id"], action="modify_user_subscription", detail=log_detail))
        await session.commit()

    cache: FastCache = request.app["cache"]
    await invalidate_user_cache(cache, target_id)
    await cache.delete("tma:admin:overview")

    return web.json_response({"ok": True, "message": log_detail})


async def post_admin_kill_sessions(request: web.Request) -> web.Response:
    """Disconnect all active HWID devices for a user."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    target_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert target_id is not None

    remnawave = request.app["remnawave"]
    panel_users = await remnawave.get_users_by_telegram_id(target_id)
    if not panel_users:
        return web.json_response({"ok": False, "error": "اکانتی در پنل یافت نشد."}, status=404)

    explicit_pid = body.get("panel_user_id") or body.get("account_id") or body.get("panel_uuid")
    if explicit_pid is not None and str(explicit_pid).strip():
        puser, pick_err = _pick_panel_user(panel_users, explicit_pid)
        if pick_err:
            return pick_err
        assert puser is not None
        targets = [puser]
    else:
        targets = [pu for pu in panel_users if str(pu.get("status") or "").upper() != "DELETED"] or [panel_users[0]]

    killed = 0
    for target_acc in targets:
        primary_id = target_acc.get("id") or target_acc.get("uuid")
        if not primary_id:
            continue
        devices = await remnawave.get_user_hwid_devices(primary_id)
        for dev in devices:
            hwid = dev.get("hwid")
            if hwid and await remnawave.delete_hwid_device(primary_id, hwid):
                killed += 1

    return web.json_response({"ok": True, "killed_devices": killed})


async def post_admin_toggle_ban(request: web.Request) -> web.Response:
    """Ban or unban a user in bot DB and Remnawave panel."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    tid, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert tid is not None

    ban_state = _parse_bool_flag(body.get("ban", True))
    remnawave = request.app["remnawave"]

    async with db_session(request) as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(tid)
        if not user:
            user = await user_repo.get_or_create(tid)
        user.is_banned = ban_state
        await session.commit()

    try:
        panel_users = await remnawave.get_users_by_telegram_id(tid)
        if panel_users:
            for p_acc in panel_users:
                pid = p_acc.get("id") or p_acc.get("uuid")
                if pid:
                    await remnawave.set_user_status(pid, "disabled" if ban_state else "active")
    except Exception as panel_err:
        logger.warning("Error syncing ban status to Remnawave for user %s: %s", tid, panel_err)

    cache: FastCache = request.app["cache"]
    await cache.delete(f"tma:ban:{tid}")
    await cache.delete(f"user:ban:{tid}")
    await invalidate_user_cache(cache, tid)

    return web.json_response({"ok": True, "banned": ban_state})


async def post_admin_reset_trial(request: web.Request) -> web.Response:
    """Reset trial status so user can claim a test service again."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    target_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert target_id is not None

    async with db_session(request) as session:
        user_repo = UserRepository(session)
        await user_repo.set_claimed_trial(target_id, claimed=False)
        session.add(AdminLog(admin_id=admin["id"], action="reset_trial", detail=f"فعال‌سازی مجدد تست برای کاربر {target_id}"))
        await session.commit()

    cache: FastCache = request.app["cache"]
    await invalidate_user_cache(cache, target_id)
    return web.json_response({"ok": True, "message": "قابلیت دریافت اشتراک تست برای این کاربر با موفقیت فعال شد."})


async def post_admin_user_wallet(request: web.Request) -> web.Response:
    """Charge or deduct user wallet balance in Toman."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    target_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert target_id is not None
    try:
        amount = int(body.get("amount", 0))
    except (ValueError, TypeError):
        amount = 0

    reason = str(body.get("reason") or "شارژ دستی توسط مدیریت").strip()
    if amount == 0:
        return web.json_response({"ok": False, "error": "مقدار مبلغ و کاربر نامعتبر است."}, status=400)

    async with db_session(request) as session:
        wallet_repo = WalletRepository(session)
        wallet = await wallet_repo.get_wallet(target_id)
        old_balance = int(wallet.balance if wallet else 0)
        if amount < 0:
            new_balance = await wallet_repo.debit_atomic(
                target_id,
                abs(amount),
                reason="admin_adjust",
                reference=f"admin:{admin['id']}",
                note=reason,
            )
            if new_balance is None:
                return web.json_response(
                    {
                        "ok": False,
                        "error": f"موجودی کیف پول کاربر کافی نیست (موجودی فعلی: {old_balance:,} تومان).",
                    },
                    status=400,
                )
        else:
            new_balance = await wallet_repo.add_balance_atomic(
                target_id,
                amount,
                reason="admin_adjust",
                reference=f"admin:{admin['id']}",
                note=reason,
            )

        actual_diff = abs(new_balance - old_balance) if amount < 0 else amount
        action_name = "wallet_charge" if amount > 0 else "wallet_deduct"
        detail_msg = (
            f"{'افزایش' if amount > 0 else 'کسر'} {actual_diff:,} تومان موجودی کاربر {target_id} "
            f"({'درخواست کسر: ' + f'{abs(amount):,} | ' if amount < 0 and actual_diff != abs(amount) else ''}{reason})"
        )
        session.add(AdminLog(admin_id=admin["id"], action=action_name, detail=detail_msg, target_user_id=target_id))
        await session.commit()

    cache: FastCache = request.app["cache"]
    await invalidate_user_cache(cache, target_id)
    await cache.delete("tma:admin:overview")

    bot = request.app.get("bot")
    if bot:
        sign = "+" if amount > 0 else "-"
        effective_amount = actual_diff
        notif = (
            f"🔔 <b>تغییر موجودی کیف پول</b>\n\n"
            f"مبلغ: <b>{sign}{effective_amount:,} تومان</b>\n"
            f"موجودی جدید: <b>{new_balance:,} تومان</b>\n"
            f"توضیحات: {escape(reason)}"
        )
        try:
            await bot.send_message(chat_id=target_id, text=notif, parse_mode="HTML")
        except Exception:
            pass

    return web.json_response({
        "ok": True,
        "old_balance": old_balance,
        "new_balance": new_balance,
        "delta": amount,
        "message": f"موجودی کاربر با موفقیت به‌روزرسانی شد: {new_balance:,} تومان",
    })


async def post_admin_user_revoke_sub(request: web.Request) -> web.Response:
    """Revoke existing subscription URL and regenerate a new one via Remnawave."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    target_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert target_id is not None

    remnawave = request.app["remnawave"]
    panel_users = await remnawave.get_users_by_telegram_id(target_id)
    if not panel_users:
        return web.json_response({"ok": False, "error": "اکانتی در پنل برای این کاربر یافت نشد."}, status=404)

    target_user, pick_err = _pick_panel_user(
        panel_users,
        body.get("panel_user_id") or body.get("account_id") or body.get("panel_uuid"),
    )
    if pick_err:
        return pick_err
    assert target_user is not None
    primary_id = target_user.get("id") or target_user.get("uuid")
    user_uuid = target_user.get("uuid")
    if user_uuid:
        revoked = await remnawave.revoke_user_subscription(primary_id, user_uuid=user_uuid)
    else:
        revoked = await remnawave.revoke_user_subscription(primary_id)
    if not revoked:
        return web.json_response({"ok": False, "error": "خطا در برقراری ارتباط با پنل رمناویو."}, status=502)

    async with db_session(request) as session:
        session.add(AdminLog(admin_id=admin["id"], action="revoke_sub", detail=f"تولید مجدد لینک سابسکریپشن کاربر {target_id}"))
        await session.commit()

    cache: FastCache = request.app["cache"]
    await invalidate_user_cache(cache, target_id)

    new_sub = revoked.get("subscriptionUrl") or revoked.get("subscription_url") or ""
    return web.json_response({
        "ok": True,
        "subscription_url": new_sub,
        "message": "لینک سابسکریپشن کاربر با موفقیت باطل و مجدداً ایجاد شد.",
    })


async def post_admin_create_user(request: web.Request) -> web.Response:
    """Create a new panel user directly linked to a customer's Telegram ID with validation and compensation rollback."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "فرمت داده نامعتبر است."}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "فرمت داده نامعتبر است."}, status=400)

    telegram_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert telegram_id is not None

    username = (body.get("username") or "").strip()
    if not username:
        username = f"user_{telegram_id}"

    import re
    if not re.match(r"^[a-zA-Z0-9_-]{3,32}$", username):
        return web.json_response({"ok": False, "error": "نام کاربری باید شامل 3 تا 32 کاراکتر انگلیسی، اعداد یا _ و - باشد."}, status=400)

    remnawave = request.app.get("remnawave")
    if not remnawave:
        return web.json_response({"ok": False, "error": "ارتباط با پنل رمناویو برقرار نشد."}, status=503)

    # Pre-check: Ensure username is not already taken in Remnawave
    existing_panel_user = await remnawave.get_user_by_username(username)
    if existing_panel_user:
        return web.json_response({"ok": False, "error": f"نام کاربری '{username}' قبلاً در پنل رمناویو ثبت شده است."}, status=400)

    try:
        traffic_gb = max(0, int(float(body.get("traffic_gb") or 0)))
    except (ValueError, TypeError):
        traffic_gb = 0

    try:
        duration_days = max(1, int(body.get("duration_days") or 30))
    except (ValueError, TypeError):
        duration_days = 30

    hwid_limit = None
    if body.get("hwid_limit") is not None and str(body.get("hwid_limit")).strip() != "":
        try:
            hwid_limit = max(1, int(body.get("hwid_limit")))
        except (ValueError, TypeError):
            hwid_limit = None

    squad_uuids = body.get("squad_uuids")
    if isinstance(squad_uuids, str) and squad_uuids.strip():
        squad_uuids = [squad_uuids.strip()]
    elif not isinstance(squad_uuids, list):
        squad_uuids = None

    created_user = await remnawave.create_user(
        username=username,
        expire_days=duration_days,
        traffic_gb=traffic_gb,
        telegram_id=telegram_id,
        hwid_device_limit=hwid_limit,
        squad_uuids=squad_uuids,
    )

    if not created_user:
        from bot.services.error_reporter import attach_request_error

        attach_request_error(
            request,
            f"remnawave.create_user returned falsy for username={username} telegram_id={telegram_id}",
        )
        return web.json_response(
            {"ok": False, "error": "خطا در ایجاد کاربر در پنل رمناویو."},
            status=500,
        )

    # Step 2: Atomic DB registration with compensation rollback
    try:
        async with db_session(request) as session:
            user_repo = UserRepository(session)
            db_user = await user_repo.get_or_create(telegram_id, username=username)
            db_user.is_verified = True

            log_detail = f"ایجاد کاربر {username} (شناسه: {telegram_id}) با حجم {traffic_gb} گیگابایت و مدت {duration_days} روز"
            if hwid_limit:
                log_detail += f" (محدودیت دستگاه: {hwid_limit})"
            session.add(AdminLog(admin_id=admin["id"], action="create_user", target_user_id=telegram_id, detail=log_detail))
            await session.commit()
    except Exception:
        logger.exception("DB error after creating panel user %s. Triggering compensation rollback.", username)
        try:
            p_uid = created_user.get("id")
            if p_uid:
                await remnawave.delete_user(p_uid)
        except Exception as del_exc:
            logger.error("Failed to delete orphaned panel user %s: %s", username, del_exc)
        return web.json_response({"ok": False, "error": "خطا در ثبت کاربر در پایگاه داده ربات. عملیات بازگردانده شد."}, status=500)

    cache: FastCache | None = request.app.get("cache")
    await invalidate_user_cache(cache, telegram_id)

    return web.json_response({
        "ok": True,
        "message": f"کاربر {username} با موفقیت در پنل رمناویو ایجاد شد.",
        "user": created_user,
    })

async def get_admin_check_username(request: web.Request) -> web.Response:
    """Check if a username is available in Remnawave."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    username = (request.query.get("username") or "").strip()
    if not username:
        return web.json_response({"ok": True, "available": True})

    import re
    if not re.match(r"^[a-zA-Z0-9_-]{3,32}$", username):
        return web.json_response({
            "ok": True,
            "available": False,
            "error": "نام کاربری باید شامل 3 تا 32 کاراکتر انگلیسی، اعداد یا _ و - باشد.",
        })

    remnawave = request.app.get("remnawave")
    if not remnawave:
        return web.json_response({"ok": False, "error": "ارتباط با پنل رمناویو برقرار نشد."}, status=503)

    user = await remnawave.get_user_by_username(username)
    return web.json_response({"ok": True, "available": user is None})


async def get_admin_internal_squads(request: web.Request) -> web.Response:
    """Fetch internal squads list from Remnawave for admin panel."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    remnawave = request.app.get("remnawave")
    if not remnawave:
        return web.json_response({"ok": False, "error": "ارتباط با پنل رمناویو برقرار نشد."}, status=503)

    try:
        squads = await remnawave.get_internal_squads()
        return web.json_response({"ok": True, "squads": squads or []})
    except Exception as exc:
        logger.error("Error fetching internal squads: %s", exc)
        return web.json_response({"ok": True, "squads": []})


async def post_admin_update_user_profile(request: web.Request) -> web.Response:
    """Update user's editable profile fields (full_name, phone_number, birth_date) from admin inspector."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    target_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert target_id is not None

    new_full_name: str | None = None
    has_full_name = "full_name" in body
    if has_full_name:
        raw_name = str(body.get("full_name") or "").strip()
        new_full_name = raw_name[:128] if raw_name else None

    new_phone: str | None = None
    has_phone = "phone_number" in body
    if has_phone:
        raw_phone = str(body.get("phone_number") or "").translate(_DIGIT_TRANS).strip()
        clean_phone = re.sub(r"[\s\-()]+", "", raw_phone)
        if clean_phone:
            if len(clean_phone) > 32 or not re.match(r"^\+?[0-9]{6,20}$", clean_phone):
                return web.json_response(
                    {"ok": False, "error": "فرمت شماره تماس نامعتبر است (مثال: 09123456789 یا +989123456789)."},
                    status=400,
                )
            new_phone = clean_phone

    new_birth_date: str | None = None
    has_birth_date = "birth_date" in body
    if has_birth_date:
        raw_bdate = str(body.get("birth_date") or "").translate(_DIGIT_TRANS).strip()
        if raw_bdate:
            clean_bdate = raw_bdate.replace("-", "/").replace(".", "/")
            parts = [p.strip() for p in clean_bdate.split("/")]
            if len(parts) != 3 or not all(p.isdigit() for p in parts):
                return web.json_response(
                    {"ok": False, "error": "فرمت تاریخ تولد نامعتبر است (مثال: 1375/07/22)."},
                    status=400,
                )
            year, month, day = int(parts[0]), int(parts[1]), int(parts[2])
            if year < 1300 or year > 1410 or month < 1 or month > 12 or day < 1 or day > 31:
                return web.json_response(
                    {"ok": False, "error": "تاریخ تولد وارد شده خارج از بازه مجاز است."},
                    status=400,
                )
            try:
                jdatetime.date(year, month, day)
            except (ValueError, TypeError):
                return web.json_response(
                    {"ok": False, "error": "روز وارد شده برای این ماه در تقویم خورشیدی وجود ندارد."},
                    status=400,
                )
            new_birth_date = f"{year:04d}/{month:02d}/{day:02d}"

    new_email: str | None = None
    has_email = "email" in body
    if has_email:
        new_email, email_valid = normalize_email_address(body.get("email"))
        if not email_valid:
            return web.json_response(
                {"ok": False, "error": "فرمت ایمیل نامعتبر است (مثال: name@example.com)."},
                status=400,
            )

    async with db_session(request) as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_by_telegram_id(target_id)
        if not user:
            return web.json_response({"ok": False, "error": "کاربر یافت نشد."}, status=404)

        if has_phone and new_phone:
            dup = (
                await session.execute(
                    select(User.telegram_id).where(
                        User.phone_number == new_phone,
                        User.telegram_id != target_id,
                    )
                )
            ).scalar_one_or_none()
            if dup is not None:
                return web.json_response(
                    {"ok": False, "error": "این شماره تماس قبلاً برای کاربر دیگری ثبت شده است."},
                    status=409,
                )

        if has_email and new_email:
            dup_email = (
                await session.execute(
                    select(User.telegram_id).where(
                        func.lower(User.email) == new_email,
                        User.telegram_id != target_id,
                    )
                )
            ).scalar_one_or_none()
            if dup_email is not None:
                return web.json_response(
                    {"ok": False, "error": "این ایمیل قبلاً برای کاربر دیگری ثبت شده است."},
                    status=409,
                )

        if has_full_name:
            user.full_name = new_full_name
        if has_phone:
            user.phone_number = new_phone
        if has_email:
            user.email = new_email
        if has_birth_date:
            user.birth_date = new_birth_date
        if "is_reseller" in body:
            user.is_reseller = _parse_bool_flag(body.get("is_reseller"))
        if "reseller_discount_pct" in body and body.get("reseller_discount_pct") is not None:
            try:
                user.reseller_discount_pct = max(0, min(50, int(body.get("reseller_discount_pct") or 0)))
            except (TypeError, ValueError):
                user.reseller_discount_pct = 0
        if "reseller_brand_name" in body:
            raw_brand = str(body.get("reseller_brand_name") or "").strip()
            user.reseller_brand_name = raw_brand[:64] if raw_brand else None

        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="edit_user_profile",
                target_user_id=target_id,
                detail=f"ویرایش مشخصات کاربر {target_id}",
            )
        )
        await session.commit()

        result_user = {
            "telegram_id": target_id,
            "full_name": user.full_name or f"کاربر {target_id}",
            "raw_full_name": user.full_name or "",
            "phone_number": user.phone_number or "",
            "email": getattr(user, "email", None) or "",
            "birth_date": user.birth_date or "",
            "is_reseller": bool(getattr(user, "is_reseller", False)),
            "reseller_discount_pct": int(getattr(user, "reseller_discount_pct", 0) or 0),
            "reseller_brand_name": getattr(user, "reseller_brand_name", None) or "",
        }

    cache: FastCache | None = request.app.get("cache")
    await invalidate_user_cache(cache, target_id)

    return web.json_response({
        "ok": True,
        "message": "مشخصات کاربر با موفقیت ذخیره شد.",
        "user": result_user,
    })


async def _purge_user_db_records(session, target_id: int) -> bool:
    """Delete a user and dependent user-owned records across SQLite and PostgreSQL."""
    user = (
        await session.execute(select(User).where(User.telegram_id == target_id))
    ).scalar_one_or_none()

    # Clear optional foreign keys before removing referenced parent rows.
    await session.execute(
        update(Coupon).where(Coupon.bound_telegram_id == target_id).values(bound_telegram_id=None)
    )
    user_inv_ids = select(CardAutoInvoice.id).where(CardAutoInvoice.telegram_id == target_id)
    await session.execute(
        update(BankSmsLog).where(BankSmsLog.matched_invoice_id.in_(user_inv_ids)).values(matched_invoice_id=None)
    )

    user_packet_ids = select(RedPacket.id).where(RedPacket.sender_telegram_id == target_id)
    await session.execute(
        delete(RedPacketClaim).where(
            or_(RedPacketClaim.telegram_id == target_id, RedPacketClaim.packet_id.in_(user_packet_ids))
        )
    )
    await session.execute(delete(RedPacket).where(RedPacket.sender_telegram_id == target_id))
    await session.execute(delete(GiftCard).where(GiftCard.sender_telegram_id == target_id))
    await session.execute(
        update(GiftCard).where(GiftCard.receiver_telegram_id == target_id).values(receiver_telegram_id=None)
    )
    await session.execute(
        delete(WalletTransfer).where(
            or_(
                WalletTransfer.sender_telegram_id == target_id,
                WalletTransfer.receiver_telegram_id == target_id,
            )
        )
    )
    await session.execute(
        delete(ReferralReward).where(
            or_(ReferralReward.inviter_id == target_id, ReferralReward.referee_id == target_id)
        )
    )

    for model in (
        CouponUsage,
        AccountAutoRenew,
        AlertSettings,
        ReportSettings,
        AlertState,
        ExpiryState,
        KnownDevice,
        RetentionState,
        SupportChatMessage,
        SupportMessage,
        WeeklyQuestProgress,
        CardAutoInvoice,
        CryptoInvoice,
        Order,
        Topup,
        Wallet,
    ):
        await session.execute(delete(model).where(model.telegram_id == target_id))

    if user is not None:
        await session.delete(user)
        return True
    return False


async def post_admin_user_delete(request: web.Request) -> web.Response:
    """Delete a user from the bot database and optionally from Remnawave panel."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    target_id, err_resp = _parse_telegram_id(body.get("telegram_id"))
    if err_resp:
        return err_resp
    assert target_id is not None

    delete_panel = _parse_bool_flag(body["delete_panel"]) if "delete_panel" in body else True

    actor_id = int(admin.get("telegram_id") or admin.get("id") or 0)
    protected_admins = {int(x) for x in (request.app.get("admin_ids") or ()) if str(x).isdigit()}
    if target_id == actor_id or target_id in protected_admins:
        return web.json_response(
            {"ok": False, "error": "امکان حذف حساب ادمین اصلی یا حساب خودتان وجود ندارد."},
            status=400,
        )

    remnawave = request.app.get("remnawave")
    panel_users: list[dict] = []
    deleted_panel = 0
    if delete_panel and remnawave:
        try:
            panel_users = await remnawave.get_users_by_telegram_id(target_id) or []
        except Exception as exc:
            logger.warning("Error querying Remnawave user %s before deletion: %s", target_id, exc)
            return web.json_response(
                {"ok": False, "error": "خطا در بررسی حساب کاربر در پنل رمناویو."},
                status=502,
            )

        active_panel = [
            pu for pu in panel_users if str(pu.get("status") or "").upper() != "DELETED"
        ]
        failed_panel = 0
        for pu in active_panel:
            pid = pu.get("id") or pu.get("uuid")
            if not pid:
                continue
            try:
                if await remnawave.delete_user(pid):
                    deleted_panel += 1
                else:
                    failed_panel += 1
            except Exception as exc:
                logger.warning("Failed deleting panel account %s for user %s: %s", pid, target_id, exc)
                failed_panel += 1
        if active_panel and deleted_panel == 0 and failed_panel > 0:
            return web.json_response(
                {"ok": False, "error": "خطا در حذف اکانت کاربر از پنل رمناویو."},
                status=502,
            )

    async with db_session(request) as session:
        existed_in_db = await _purge_user_db_records(session, target_id)
        if not existed_in_db and not panel_users:
            return web.json_response({"ok": False, "error": "کاربر در سیستم یافت نشد."}, status=404)

        log_detail = (
            f"حذف کامل کاربر {target_id} ({deleted_panel} اکانت پنل)"
            if delete_panel
            else f"حذف کاربر {target_id} از دیتابیس ربات (بدون حذف پنل)"
        )
        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="delete_user",
                target_user_id=target_id,
                detail=log_detail,
            )
        )
        await session.commit()

    cache: FastCache | None = request.app.get("cache")
    if cache is not None:
        await cache.delete(f"tma:ban:{target_id}")
        await cache.delete(f"user:ban:{target_id}")
        await cache.delete("tma:admin:overview")
        await invalidate_user_cache(cache, target_id)

    msg = (
        f"کاربر {target_id} و اشتراک‌های مرتبط با موفقیت حذف شدند."
        if delete_panel
        else f"سابقه کاربر {target_id} با موفقیت از ربات حذف شد."
    )
    return web.json_response({
        "ok": True,
        "deleted_panel_accounts": deleted_panel,
        "deleted_from_panel": bool(delete_panel),
        "message": msg,
    })


