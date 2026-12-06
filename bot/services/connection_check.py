"""Automated user connection diagnostics for instant self-service troubleshooting."""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from html import escape
from typing import Any

from bot.services.formatting import format_date, human_bytes, now_tz, parse_iso
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)


async def diagnose_user_connection(
    remnawave: RemnawaveClient,
    telegram_id: int,
    *,
    lang: str = "fa",
    tz_name: str = "Asia/Tehran",
    now: datetime | None = None,
) -> dict[str, Any]:
    """Inspect user accounts, quotas, HWID slots, and cluster nodes to explain connection issues."""
    is_en = str(lang or "fa").lower().startswith("en")
    curr_now = now or now_tz(tz_name)

    try:
        accounts = await remnawave.get_users_by_telegram_id(telegram_id)
    except Exception as exc:
        logger.warning("Diagnostics failed fetching accounts for %s: %s", telegram_id, exc)
        accounts = None

    if accounts is None:
        return {
            "ok": False,
            "has_account": False,
            "needs_renew": False,
            "needs_devices": False,
            "primary_account_id": None,
            "text": (
                "⚠️ <b>Panel temporarily unreachable</b>\n\nPlease try again in a few minutes or message support."
                if is_en
                else "⚠️ <b>امکان بررسی لحظه‌ای پنل وجود ندارد</b>\n\nلطفاً چند دقیقه دیگر دوباره تلاش کنید یا به پشتیبانی پیام دهید."
            ),
        }

    if not accounts:
        return {
            "ok": True,
            "has_account": False,
            "needs_renew": True,
            "needs_devices": False,
            "primary_account_id": None,
            "text": (
                "🩺 <b>Connection Diagnostics</b>\n\n"
                "❌ No active or registered VPN account was found for your Telegram ID.\n"
                "👉 Tap <b>Services</b> below to purchase or request a service."
                if is_en
                else "🩺 <b>نتیجه عیب‌یابی اتصال</b>\n\n"
                "❌ هیچ اکانت ثبت‌شده‌ای برای حساب تلگرام شما یافت نشد.\n"
                "👉 از دکمه <b>سرویس‌ها</b> برای خرید یا دریافت سرویس استفاده کنید."
            ),
        }

    try:
        nodes = await remnawave.get_nodes() or []
    except Exception:
        nodes = []

    active_nodes = [n for n in nodes if isinstance(n, dict) and not n.get("isDisabled")]
    online_nodes = [
        n
        for n in active_nodes
        if n.get("isConnected") or str(n.get("status") or "").upper() in ("CONNECTED", "ONLINE")
    ]

    lines: list[str] = [
        "🩺 <b>Connection Diagnostics</b>" if is_en else "🩺 <b>نتیجه عیب‌یابی خودکار اتصال</b>",
        "──────────────────",
    ]

    needs_renew = False
    needs_devices = False
    primary_account_id = accounts[0].get("id")
    device_account_id: Any = None
    renew_account_id: Any = None

    for acc in accounts[:5]:
        acc_id = acc.get("id")
        uname = escape(str(acc.get("username") or "—"))
        status = str(acc.get("status") or "ACTIVE").upper()
        limit = int(acc.get("trafficLimitBytes") or 0)
        traffic = acc.get("userTraffic") or {}
        used = int(traffic.get("usedTrafficBytes") or acc.get("usedTrafficBytes") or 0)
        expire_at = parse_iso(acc.get("expireAt"))
        hwid_limit = int(acc.get("hwidDeviceLimit") or 0)

        issues: list[str] = []
        if status == "DISABLED":
            issues.append("⛔️ اکانت غیرفعال (Disabled) است" if not is_en else "⛔️ Account is Disabled")
            needs_renew = True
            renew_account_id = renew_account_id or acc_id
        elif status == "EXPIRED":
            issues.append("⏳ اعتبار زمانی اشتراک به پایان رسیده است" if not is_en else "⏳ Subscription expired")
            needs_renew = True
            renew_account_id = renew_account_id or acc_id
        elif status == "LIMITED":
            issues.append("📊 حجم مجاز این اکانت به پایان رسیده است" if not is_en else "📊 Traffic limit reached")
            needs_renew = True
            renew_account_id = renew_account_id or acc_id

        if expire_at is not None:
            exp_cmp = expire_at.replace(tzinfo=timezone.utc) if expire_at.tzinfo is None else expire_at
            if exp_cmp <= curr_now and status != "EXPIRED":
                issues.append(
                    f"⏳ منقضی‌شده در تاریخ {format_date(exp_cmp.astimezone(curr_now.tzinfo), lang)}"
                    if not is_en
                    else f"⏳ Expired on {format_date(exp_cmp.astimezone(curr_now.tzinfo), lang)}"
                )
                needs_renew = True
                renew_account_id = renew_account_id or acc_id

        if limit > 0 and used >= limit and status != "LIMITED":
            issues.append("📊 حجم ترافیک تمام شده است" if not is_en else "📊 Data quota exhausted")
            needs_renew = True
            renew_account_id = renew_account_id or acc_id

        if hwid_limit > 0 and acc_id is not None and hasattr(remnawave, "get_user_hwid_devices"):
            try:
                devices = await remnawave.get_user_hwid_devices(int(acc_id)) or []
                if len(devices) >= hwid_limit:
                    issues.append(
                        f"📱 سقف دستگاه‌ها پر شده ({len(devices)} از {hwid_limit})"
                        if not is_en
                        else f"📱 Device limit reached ({len(devices)}/{hwid_limit})"
                    )
                    needs_devices = True
                    device_account_id = device_account_id or acc_id
            except Exception:
                pass

        if issues:
            lines.append(f"👤 <code>{uname}</code>")
            lines.extend(f"   • {item}" for item in issues)
        else:
            rem_str = human_bytes(max(0, limit - used)) if limit > 0 else ("نامحدود" if not is_en else "Unlimited")
            lines.append(
                f"👤 <code>{uname}</code> — ✅ {'سالم' if not is_en else 'Healthy'} ({'باقی‌مانده' if not is_en else 'Remaining'}: {rem_str})"
            )

    if active_nodes:
        if len(online_nodes) == 0:
            lines.append("")
            lines.append(
                "🚨 <b>وضعیت سرورها:</b> هم‌اکنون سرورها در حال بروزرسانی موقت هستند."
                if not is_en
                else "🚨 <b>Servers:</b> Nodes are undergoing temporary maintenance."
            )
        else:
            lines.append("")
            lines.append(
                f"🌐 <b>سرورها:</b> {len(online_nodes)} از {len(active_nodes)} نود آنلاین است."
                if not is_en
                else f"🌐 <b>Servers:</b> {len(online_nodes)} of {len(active_nodes)} nodes online."
            )

    lines.append("")
    if needs_renew or needs_devices:
        lines.append(
            "💡 از دکمه‌های زیر می‌توانید سریع مشکل را برطرف کنید، یا در صورت نیاز به پشتیبانی پیام دهید:"
            if not is_en
            else "💡 Resolve the issue quickly below, or message support if it persists:"
        )
    else:
        lines.append(
            "💡 وضعیت اکانت شما سالم است! اگر باز هم وصل نمی‌شوید:\n"
            "1️⃣ در اپ خود لینک اشتراک را یک بار <b>به‌روزرسانی (Update Subscription)</b> کنید.\n"
            "2️⃣ لوکیشن/سرور دیگری را تست کنید یا از «دریافت کانفیگ» / «تعویض لینک» کمک بگیرید."
            if not is_en
            else "💡 Your account looks healthy! If you still cannot connect:\n"
            "1️⃣ Update your subscription inside your client app.\n"
            "2️⃣ Switch location/node or try «Get Configs» / «Revoke Link» below."
        )

    return {
        "ok": True,
        "has_account": True,
        "needs_renew": needs_renew,
        "needs_devices": needs_devices,
        "primary_account_id": primary_account_id,
        "renew_account_id": renew_account_id or primary_account_id,
        "device_account_id": device_account_id or primary_account_id,
        "text": "\n".join(lines),
    }
