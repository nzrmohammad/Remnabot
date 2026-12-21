"""Admin Users Detail, Sessions, SRH, and HWID Device Management."""
import logging
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from aiohttp import web
from sqlalchemy import func, select

from bot.db.models import (
    CardAutoInvoice,
    CryptoInvoice,
    Order,
    OrderStatus,
    ReferralReward,
    Topup,
    User,
    Wallet,
    WalletLedger,
)
from bot.web.admin_common import _check_admin, db_session

try:
    import jdatetime
except ImportError:
    jdatetime = None

logger = logging.getLogger(__name__)


def _parse_client_app(ua: str) -> dict[str, str]:
    """Identify VPN client name, icon, and OS tag from user-agent string."""
    ua_str = (ua or "").strip()
    ua_lower = ua_str.lower()

    # Determine underlying OS first
    os_name = "دستگاه"
    os_icon = "📱"
    if "windows" in ua_lower or "win64" in ua_lower or "win32" in ua_lower or "wow64" in ua_lower:
        os_name = "ویندوز"
        os_icon = "💻"
    elif "android" in ua_lower:
        os_name = "اندروید"
        os_icon = "🤖"
    elif "iphone" in ua_lower or "ipad" in ua_lower or "ios" in ua_lower or "cfnetwork" in ua_lower:
        os_name = "iOS"
        os_icon = "🍏"
    elif "macintosh" in ua_lower or "mac os" in ua_lower or "darwin" in ua_lower:
        os_name = "macOS"
        os_icon = "🍎"
    elif "linux" in ua_lower:
        os_name = "لینوکس"
        os_icon = "🐧"

    # Specific client applications
    if "incy" in ua_lower:
        return {"name": "Incy", "icon": os_icon, "tag": os_name}
    if "v2raytun" in ua_lower:
        return {"name": "v2RayTun", "icon": "🛡️", "tag": os_name if os_name != "دستگاه" else "Multi"}
    if "pattng" in ua_lower:
        return {"name": "PattNG", "icon": "⚡", "tag": "اندروید"}
    if "pattn" in ua_lower:
        return {"name": "PattN", "icon": "⚡", "tag": os_name if os_name != "دستگاه" else "Desktop"}
    if "zedsecure" in ua_lower:
        return {"name": "Zedsecure", "icon": "🛡️", "tag": os_name if os_name != "دستگاه" else "Multi"}
    if "v2rayng" in ua_lower:
        return {"name": "v2rayNG", "icon": "🤖", "tag": "اندروید"}
    if "v2rayn" in ua_lower:
        return {"name": "v2rayN", "icon": "💻", "tag": "ویندوز"}
    if "streisand" in ua_lower:
        return {"name": "Streisand", "icon": "🛡️", "tag": "iOS"}
    if "sing-box" in ua_lower or "singbox" in ua_lower:
        return {"name": "Sing-box", "icon": "📦", "tag": os_name if os_name != "دستگاه" else "Multi"}
    if "happ" in ua_lower:
        return {"name": "Happ Proxy", "icon": "⚡", "tag": os_name if os_name != "دستگاه" else "iOS / Android"}
    if "nekoray" in ua_lower:
        return {"name": "NekoRay", "icon": "🐱", "tag": os_name if os_name != "دستگاه" else "ویندوز"}
    if "nekobox" in ua_lower:
        return {"name": "NekoBox", "icon": "🐱", "tag": os_name if os_name != "دستگاه" else "اندروید"}
    if "clash" in ua_lower or "meta" in ua_lower or "mihomo" in ua_lower:
        return {"name": "Clash Meta", "icon": "🐱", "tag": os_name if os_name != "دستگاه" else "Multi"}
    if "shadowrocket" in ua_lower:
        return {"name": "Shadowrocket", "icon": "🚀", "tag": "iOS"}
    if "v2box" in ua_lower:
        return {"name": "V2Box", "icon": "📦", "tag": "iOS / Mac"}
    if "foxray" in ua_lower:
        return {"name": "FoXray", "icon": "🦊", "tag": "iOS"}
    if "karing" in ua_lower:
        return {"name": "Karing", "icon": "🚗", "tag": os_name if os_name != "دستگاه" else "Multi"}
    if "hiddify" in ua_lower:
        return {"name": "Hiddify", "icon": "✨", "tag": os_name if os_name != "دستگاه" else "Multi"}
    if "curl" in ua_lower or "wget" in ua_lower or "python" in ua_lower:
        return {"name": "Script / Bot", "icon": "🤖", "tag": "Bot"}

    # Fallback: if OS was recognized, present it gracefully instead of generic "Client"
    if os_name != "دستگاه":
        clean_ua = ua_str.split("/")[0] if "/" in ua_str else ua_str[:20]
        display_name = clean_ua if clean_ua and len(clean_ua) <= 15 else os_name
        return {"name": display_name, "icon": os_icon, "tag": os_name}

    return {"name": ua_str[:25] if ua_str else "دستگاه متصل", "icon": "🌐", "tag": "دستگاه"}


def _parse_srh_timestamp(created_at_raw: Any, now_utc: datetime) -> tuple[str, str, str]:
    """Parse raw timestamp into relative time, formatted date, and time strings."""
    if not created_at_raw:
        return "—", "—", "—"
    try:
        if isinstance(created_at_raw, str) and created_at_raw.strip().isdigit():
            created_at_raw = int(created_at_raw.strip())

        if isinstance(created_at_raw, (int, float)):
            divisor = 1000 if created_at_raw > 1e11 else 1
            parsed_dt = datetime.fromtimestamp(created_at_raw / divisor, tz=timezone.utc)
        else:
            s = str(created_at_raw).strip()
            if s.endswith("Z"):
                s = s[:-1] + "+00:00"
            if "." in s:
                parts = s.split(".")
                tail = parts[1]
                tz_part = ""
                if "+" in tail:
                    tail_sub, tz_part = tail.split("+", 1)
                    tz_part = "+" + tz_part
                elif "-" in tail:
                    tail_sub, tz_part = tail.split("-", 1)
                    tz_part = "-" + tz_part
                else:
                    tail_sub = tail
                s = f"{parts[0]}.{tail_sub[:6]}{tz_part}"
            parsed_dt = datetime.fromisoformat(s)
            if parsed_dt.tzinfo is None:
                parsed_dt = parsed_dt.replace(tzinfo=timezone.utc)

        parsed_utc = parsed_dt.astimezone(timezone.utc)
        total_sec = (now_utc - parsed_utc).total_seconds()
        if -15000 <= total_sec <= -60:
            parsed_utc = parsed_utc - timedelta(hours=3, minutes=30)
            total_sec = (now_utc - parsed_utc).total_seconds()

        diff_sec = max(0, int(total_sec))
        if diff_sec < 60:
            rel_time = "لحظاتی پیش"
        elif diff_sec < 3600:
            rel_time = f"{diff_sec // 60} دقیقه پیش"
        elif diff_sec < 86400:
            rel_time = f"{diff_sec // 3600} ساعت پیش"
        else:
            rel_time = f"{diff_sec // 86400} روز پیش"

        tehran_tz = ZoneInfo("Asia/Tehran")
        dt_tehran = parsed_utc.astimezone(tehran_tz)
        time_str = dt_tehran.strftime("%H:%M")

        if jdatetime:
            try:
                p_j = jdatetime.datetime.fromgregorian(datetime=dt_tehran)
                date_str = f"{p_j.year}/{p_j.month:02d}/{p_j.day:02d} {p_j.hour:02d}:{p_j.minute:02d}"
                time_str = f"{p_j.hour:02d}:{p_j.minute:02d}"
            except Exception:
                date_str = dt_tehran.strftime("%Y/%m/%d %H:%M")
        else:
            date_str = dt_tehran.strftime("%Y/%m/%d %H:%M")

        return rel_time, date_str, time_str
    except Exception:
        return "ثبت‌شده", str(created_at_raw)[:19], "—"


async def _resolve_panel_user(
    remnawave, target_id: Any, panel_user_id: Any = None
) -> tuple[Any, str | None]:
    """Resolve target_id and optional explicit panel_user_id/uuid to (primary_id, primary_uuid)."""
    if not target_id and not panel_user_id:
        return None, None
    target_str = str(target_id).strip() if target_id else ""
    wanted_panel = str(panel_user_id).strip() if panel_user_id is not None else ""
    if wanted_panel.lower() in ("none", "null", "undefined"):
        wanted_panel = ""

    if target_str.lower() in ("none", "null", "undefined"):
        target_str = ""

    panel_users = None
    if target_str.isdigit():
        try:
            panel_users = await remnawave.get_users_by_telegram_id(int(target_str))
        except Exception:
            panel_users = None

    if wanted_panel and panel_users:
        for pu in panel_users:
            if str(pu.get("id") or "") == wanted_panel or str(pu.get("uuid") or "") == wanted_panel:
                return pu.get("id"), pu.get("uuid")

    lookup_id = wanted_panel or target_str
    if not lookup_id:
        return None, None

    if not panel_users or wanted_panel:
        try:
            p_user = await remnawave.get_panel_user_by_id(int(lookup_id) if lookup_id.isdigit() else lookup_id)
            if p_user:
                panel_users = [p_user]
        except Exception:
            pass

    if (not panel_users or wanted_panel) and not lookup_id.isdigit():
        try:
            p_user = await remnawave.get_user_by_username(lookup_id)
            if p_user:
                panel_users = [p_user]
        except Exception:
            pass

    if panel_users and len(panel_users) > 0:
        return panel_users[0].get("id"), panel_users[0].get("uuid")

    # If target is explicitly formatted as UUID, preserve it
    if "-" in lookup_id and len(lookup_id) >= 32:
        return None, lookup_id

    return None, None

async def get_admin_user_hwid_devices(request: web.Request) -> web.Response:
    """Fetch all active connected HWID devices for a specific user."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    target_id = request.query.get("telegram_id") or request.query.get("id") or request.query.get("target_id") or request.query.get("user_id")
    explicit_pid = request.query.get("panel_user_id") or request.query.get("account_id")
    if not target_id and not explicit_pid:
        return web.json_response({"ok": False, "error": "شناسه کاربر الزامی است."}, status=400)

    remnawave = request.app["remnawave"]
    primary_id, primary_uuid = await _resolve_panel_user(remnawave, target_id, panel_user_id=explicit_pid)
    if not primary_id and not primary_uuid:
        return web.json_response({"ok": False, "error": "کاربر مورد نظر در پنل یافت نشد."}, status=404)

    devices = await remnawave.get_user_hwid_devices(primary_id, user_uuid=primary_uuid)
    return web.json_response({"ok": True, "devices": devices or []})


async def post_admin_user_delete_hwid(request: web.Request) -> web.Response:
    """Disconnect/delete a single specific HWID device for a user."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    target_id = body.get("telegram_id") or body.get("id") or body.get("target_id")
    explicit_pid = body.get("panel_user_id") or body.get("account_id") or body.get("panel_uuid") or (
        body.get("user_id") if target_id else None
    )
    hwid = body.get("hwid")
    if (not target_id and not explicit_pid) or not hwid:
        return web.json_response({"ok": False, "error": "شناسه کاربر و شناسه سخت‌افزار (HWID) الزامی است."}, status=400)

    remnawave = request.app["remnawave"]
    primary_id, _ = await _resolve_panel_user(remnawave, target_id, panel_user_id=explicit_pid)
    if not primary_id:
        return web.json_response({"ok": False, "error": "کاربر مورد نظر در پنل یافت نشد."}, status=404)

    success = await remnawave.delete_hwid_device(primary_id, hwid)
    if not success:
        return web.json_response({"ok": False, "error": "خطا در حذف دستگاه از پنل."}, status=502)

    return web.json_response({"ok": True, "message": "دستگاه با موفقیت قطع اتصال و حذف شد."})


async def get_admin_user_sessions(request: web.Request) -> web.Response:
    """Fetch real-time active connections and sessions for a single user."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    target_id = request.query.get("telegram_id") or request.query.get("id") or request.query.get("target_id") or request.query.get("user_id")
    explicit_pid = request.query.get("panel_user_id") or request.query.get("account_id")
    if not target_id and not explicit_pid:
        return web.json_response({"ok": False, "error": "شناسه کاربر الزامی است."}, status=400)

    remnawave = request.app["remnawave"]
    try:
        primary_id, _ = await _resolve_panel_user(remnawave, target_id, panel_user_id=explicit_pid)
        if not primary_id:
            return web.json_response({"ok": False, "error": "کاربر مورد نظر در پنل یافت نشد."}, status=404)
        user_sessions = await remnawave.get_user_live_sessions(primary_id)
        return web.json_response({"ok": True, "data": user_sessions})
    except Exception as exc:
        from bot.services.error_reporter import attach_request_error

        logger.exception("Error fetching user live sessions for target_id=%s: %s", target_id, exc)
        attach_request_error(request, exc, note=f"target_id={target_id}")
        return web.json_response({"ok": False, "error": "خطا در دریافت نشست‌های زنده کاربر."}, status=500)


async def get_admin_sessions_explorer(request: web.Request) -> web.Response:
    """Scan and fetch real-time active connections across all nodes."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    remnawave = request.app["remnawave"]
    try:
        data = await remnawave.get_live_sessions_explorer()
        if data and isinstance(data, dict):
            for u in data.get("all_online_users", []):
                if "uniqueIps" in u and isinstance(u["uniqueIps"], set):
                    u["uniqueIps"] = sorted(list(u["uniqueIps"]))
            for u in data.get("multi_ip_users", []):
                if "uniqueIps" in u and isinstance(u["uniqueIps"], set):
                    u["uniqueIps"] = sorted(list(u["uniqueIps"]))
        return web.json_response({"ok": True, "data": data})
    except Exception as exc:
        from bot.services.error_reporter import attach_request_error

        logger.exception("Error fetching sessions explorer data: %s", exc)
        attach_request_error(request, exc, note="sessions_explorer")
        return web.json_response({"ok": False, "error": "خطا در دریافت لیست اتصالات زنده."}, status=500)


def _clean_query_ident(val: str | None) -> str | None:
    if not val:
        return None
    s = str(val).strip()
    if not s or s.lower() in ("none", "null", "undefined"):
        return None
    return s


async def get_admin_user_srh(request: web.Request) -> web.Response:
    """Fetch Subscription Request History (SRH) for a specific user."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    target_id = _clean_query_ident(
        request.query.get("telegram_id")
        or request.query.get("id")
        or request.query.get("target_id")
        or request.query.get("user_id")
    )
    panel_user_id = _clean_query_ident(request.query.get("user_id") or request.query.get("panel_user_id"))
    panel_user_uuid = _clean_query_ident(request.query.get("uuid"))
    remnawave = request.app["remnawave"]

    if target_id and (not panel_user_id or not panel_user_uuid):
        try:
            resolved_id, resolved_uuid = await _resolve_panel_user(remnawave, target_id)
            if resolved_id or resolved_uuid:
                panel_user_id = panel_user_id or (str(resolved_id) if resolved_id is not None else None)
                panel_user_uuid = panel_user_uuid or resolved_uuid
        except Exception as resolve_exc:
            logger.warning("Failed to resolve user for SRH: %s", resolve_exc)

    if not panel_user_id and not panel_user_uuid and target_id:
        panel_user_id = target_id

    if not panel_user_id and not panel_user_uuid:
        return web.json_response({"ok": False, "error": "شناسه کاربر الزامی است."}, status=400)

    raw_records = await remnawave.get_user_srh(panel_user_id or panel_user_uuid, user_uuid=panel_user_uuid, size=50) or []
    formatted = []
    now_utc = datetime.now(timezone.utc)
    for r in raw_records:
        ip = r.get("ip") or r.get("clientIp") or r.get("requestIp") or "—"
        ua = r.get("userAgent") or r.get("user_agent") or r.get("clientApp") or ""
        status_code = r.get("responseStatus") or r.get("status") or r.get("statusCode") or 200
        rule_name = r.get("srrRuleName") or r.get("ruleName") or ""
        client_info = _parse_client_app(ua)
        if rule_name and client_info["name"] == "کلاینت ناشناس":
            client_info["name"] = rule_name

        created_at_raw = None
        for k in (
            "requestAt",
            "request_at",
            "requestDate",
            "requestedAt",
            "request_date",
            "requested_at",
            "createdAt",
            "created_at",
            "timestamp",
            "lastActivity",
        ):
            if r.get(k):
                created_at_raw = r[k]
                break

        rel_time, date_str, time_str = _parse_srh_timestamp(created_at_raw, now_utc)
        formatted.append({
            "ip": ip,
            "user_agent": ua,
            "client_name": client_info["name"],
            "client_icon": client_info["icon"],
            "client_tag": client_info["tag"],
            "status_code": status_code,
            "is_success": str(status_code) in ("200", "201", "304", "OK"),
            "request_at": created_at_raw,
            "relative_time": rel_time,
            "date_str": date_str,
            "time_str": time_str,
        })

    return web.json_response({"ok": True, "data": formatted, "count": len(formatted)})


async def get_admin_user_referrals(request: web.Request) -> web.Response:
    """Return inviter attribution and invited referrals summary for a user in Admin Inspector."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    raw_tid = _clean_query_ident(
        request.query.get("telegram_id") or request.query.get("id") or request.query.get("user_id")
    )
    if not raw_tid or not str(raw_tid).isdigit():
        return web.json_response({"ok": False, "error": "شناسه کاربر نامعتبر است."}, status=400)
    tid = int(raw_tid)

    async with db_session(request) as session:
        user_obj = (
            await session.execute(select(User).where(User.telegram_id == tid))
        ).scalar_one_or_none()
        if not user_obj:
            return web.json_response({"ok": False, "error": "کاربر یافت نشد."}, status=404)

        referred_by = None
        if getattr(user_obj, "referred_by_id", None):
            inviter_id = int(user_obj.referred_by_id)
            inviter = (
                await session.execute(select(User).where(User.telegram_id == inviter_id))
            ).scalar_one_or_none()
            referred_by = {
                "telegram_id": inviter_id,
                "username": getattr(inviter, "username", None) or "",
                "full_name": getattr(inviter, "full_name", None) or f"کاربر {inviter_id}",
            }

        referees_res = await session.execute(
            select(User)
            .where(User.referred_by_id == tid)
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(15)
        )
        referees = list(referees_res.scalars().all())

        total_invites = int(
            (
                await session.execute(
                    select(func.count(User.id)).where(User.referred_by_id == tid)
                )
            ).scalar_one()
            or 0
        )

        rtids = [int(r.telegram_id) for r in referees]
        sales_map: dict[int, int] = {}
        comm_map: dict[int, int] = {}
        if rtids:
            ord_rows = (
                await session.execute(
                    select(Order.telegram_id, func.coalesce(func.sum(Order.amount), 0))
                    .where(
                        Order.telegram_id.in_(rtids),
                        Order.status == OrderStatus.PAID.value,
                    )
                    .group_by(Order.telegram_id)
                )
            ).all()
            sales_map = {int(uid): int(tot or 0) for uid, tot in ord_rows}

            rw_rows = (
                await session.execute(
                    select(ReferralReward.referee_id, func.coalesce(func.sum(ReferralReward.commission_toman), 0))
                    .where(
                        ReferralReward.inviter_id == tid,
                        ReferralReward.referee_id.in_(rtids),
                    )
                    .group_by(ReferralReward.referee_id)
                )
            ).all()
            comm_map = {int(rid): int(c_sum or 0) for rid, c_sum in rw_rows}

        total_sales = int(
            (
                await session.execute(
                    select(func.coalesce(func.sum(Order.amount), 0))
                    .join(User, User.telegram_id == Order.telegram_id)
                    .where(
                        User.referred_by_id == tid,
                        Order.status == OrderStatus.PAID.value,
                    )
                )
            ).scalar_one()
            or 0
        )
        total_commission = int(
            (
                await session.execute(
                    select(func.coalesce(func.sum(ReferralReward.commission_toman), 0)).where(
                        ReferralReward.inviter_id == tid
                    )
                )
            ).scalar_one()
            or 0
        )

        items = []
        for r in referees:
            r_tid = int(r.telegram_id)
            spent = sales_map.get(r_tid, 0)
            items.append({
                "telegram_id": r_tid,
                "username": getattr(r, "username", None) or "",
                "full_name": getattr(r, "full_name", None) or (f"@{r.username}" if getattr(r, "username", None) else f"کاربر {r_tid}"),
                "paid_total": spent,
                "commission_earned": comm_map.get(r_tid, 0),
                "is_paying": spent > 0,
            })

        return web.json_response({
            "ok": True,
            "referred_by": referred_by,
            "total_invites": total_invites,
            "total_sales_toman": total_sales,
            "total_commission_toman": total_commission,
            "referrals": items,
        })


_DEDUP_TX_REASONS = frozenset({
    "topup_card_auto",
    "topup_card_auto_manual",
    "topup_approved",
    "topup_manual",
    "topup_crypto",
    "crypto_topup",
})


def _fmt_admin_tx_time(dt: datetime | None, tz: ZoneInfo) -> tuple[float, str]:
    if not dt:
        return 0.0, "—"
    dt_utc = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    dt_local = dt_utc.astimezone(tz)
    ts = dt_utc.timestamp()
    if jdatetime:
        jdt = jdatetime.datetime.fromgregorian(datetime=dt_local)
        return ts, jdt.strftime("%Y/%m/%d - %H:%M")
    return ts, dt_local.strftime("%Y/%m/%d - %H:%M")


async def get_admin_user_wallet_history(request: web.Request) -> web.Response:
    """Return recent card-auto invoices, manual topups, crypto topups, and wallet ledger entries for Admin Profile."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    raw_tid = _clean_query_ident(
        request.query.get("telegram_id") or request.query.get("id") or request.query.get("user_id")
    )
    if not raw_tid or not str(raw_tid).isdigit():
        return web.json_response({"ok": False, "error": "شناسه کاربر نامعتبر است."}, status=400)
    tid = int(raw_tid)

    tz = ZoneInfo("Asia/Tehran")
    async with db_session(request) as session:
        wallet_row = (
            await session.execute(select(Wallet).where(Wallet.telegram_id == tid))
        ).scalar_one_or_none()
        balance = int(getattr(wallet_row, "balance", 0) or 0)

        c2c_rows = list(
            (
                await session.execute(
                    select(CardAutoInvoice)
                    .where(CardAutoInvoice.telegram_id == tid)
                    .order_by(CardAutoInvoice.id.desc())
                    .limit(12)
                )
            ).scalars().all()
        )
        topup_rows = list(
            (
                await session.execute(
                    select(Topup)
                    .where(Topup.telegram_id == tid)
                    .order_by(Topup.id.desc())
                    .limit(12)
                )
            ).scalars().all()
        )
        crypto_rows = list(
            (
                await session.execute(
                    select(CryptoInvoice)
                    .where(CryptoInvoice.telegram_id == tid)
                    .order_by(CryptoInvoice.id.desc())
                    .limit(12)
                )
            ).scalars().all()
        )
        wtx_rows = list(
            (
                await session.execute(
                    select(WalletLedger)
                    .where(WalletLedger.telegram_id == tid)
                    .order_by(WalletLedger.id.desc())
                    .limit(16)
                )
            ).scalars().all()
        )

        entries: list[dict[str, Any]] = []
        paid_count = 0
        pending_count = 0

        c2c_status_map = {
            "paid": ("paid", "تأیید شده"),
            "pending": ("pending", "در انتظار پیامک"),
            "expired": ("expired", "منقضی"),
            "cancelled": ("cancelled", "لغو شده"),
        }
        for inv in c2c_rows:
            st_key, st_lbl = c2c_status_map.get(str(inv.status or "").lower(), ("neutral", str(inv.status or "—")))
            if st_key == "paid":
                paid_count += 1
            elif st_key == "pending":
                pending_count += 1
            ts, time_str = _fmt_admin_tx_time(getattr(inv, "paid_at", None) or getattr(inv, "created_at", None), tz)
            entries.append({
                "ts": ts,
                "kind": "card_auto",
                "label": "کارت‌به‌کارت آنی",
                "amount": int(inv.exact_amount or 0),
                "is_credit": True,
                "status": st_key,
                "status_label": st_lbl,
                "ref": str(inv.invoice_uuid or ""),
                "time_str": time_str,
            })

        topup_status_map = {
            "approved": ("paid", "تأیید شده"),
            "pending": ("pending", "در انتظار تأیید"),
            "rejected": ("cancelled", "رد شده"),
        }
        for tp in topup_rows:
            st_key, st_lbl = topup_status_map.get(str(tp.status or "").lower(), ("neutral", str(tp.status or "—")))
            if st_key == "paid":
                paid_count += 1
            elif st_key == "pending":
                pending_count += 1
            ts, time_str = _fmt_admin_tx_time(getattr(tp, "created_at", None), tz)
            entries.append({
                "ts": ts,
                "kind": "topup",
                "label": "فیش دستی",
                "amount": int(tp.amount or 0),
                "is_credit": True,
                "status": st_key,
                "status_label": st_lbl,
                "ref": f"#{tp.id}",
                "time_str": time_str,
            })

        crypto_status_map = {
            "paid": ("paid", "پرداخت شده"),
            "pending": ("pending", "در انتظار"),
            "expired": ("expired", "منقضی"),
            "cancelled": ("cancelled", "لغو شده"),
        }
        for ci in crypto_rows:
            st_key, st_lbl = crypto_status_map.get(str(ci.status or "").lower(), ("neutral", str(ci.status or "—")))
            if st_key == "paid":
                paid_count += 1
            elif st_key == "pending":
                pending_count += 1
            curr = str(getattr(ci, "currency", "CRYPTO") or "CRYPTO").upper()
            ts, time_str = _fmt_admin_tx_time(getattr(ci, "paid_at", None) or getattr(ci, "created_at", None), tz)
            entries.append({
                "ts": ts,
                "kind": "crypto",
                "label": f"رمزارز {curr}",
                "amount": int(ci.amount_toman or 0),
                "is_credit": True,
                "status": st_key,
                "status_label": st_lbl,
                "ref": f"#{ci.id}",
                "time_str": time_str,
            })

        for tx in wtx_rows:
            reason = str(getattr(tx, "reason", "") or "").strip()
            if reason.lower() in _DEDUP_TX_REASONS:
                continue
            amt = int(tx.amount or 0)
            is_credit = amt >= 0
            if is_credit:
                paid_count += 1
            ts, time_str = _fmt_admin_tx_time(getattr(tx, "created_at", None), tz)
            note_txt = str(getattr(tx, "note", "") or "").strip()
            label = (note_txt or reason)[:44] or ("شارژ کیف پول" if is_credit else "کسر از کیف پول")
            entries.append({
                "ts": ts,
                "kind": "ledger",
                "label": label,
                "amount": abs(amt),
                "is_credit": is_credit,
                "status": "paid" if is_credit else "debit",
                "status_label": "واریز" if is_credit else "برداشت",
                "ref": str(getattr(tx, "reference", "") or ""),
                "time_str": time_str,
            })

        entries.sort(key=lambda item: item["ts"], reverse=True)
        trimmed = [{k: v for k, v in item.items() if k != "ts"} for item in entries[:20]]

        return web.json_response({
            "ok": True,
            "balance": balance,
            "paid_count": paid_count,
            "pending_count": pending_count,
            "items": trimmed,
        })
