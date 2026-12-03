"""Subscription configuration endpoints for Telegram Mini App."""
import asyncio
import logging
import urllib.parse

from aiohttp import web

from bot.services.configs import parse_subscription_text
from bot.services.formatting import country_name as fmt_country_name
from bot.web.cache import FastCache, user_action_lock
from bot.web.user_common import require_user, resolve_tma_lang

logger = logging.getLogger(__name__)

def _classify_config_entry(proto: str, uri: str, name: str, *, is_en: bool = False) -> tuple[str, str, str]:
    """Return (category, badge_label, operator_hint) for smart config filtering."""
    p = (proto or "").lower()
    raw_lower = f"{uri} {name}".lower()
    if p == "vless" and "security=reality" in raw_lower:
        return (
            "reality",
            "VLESS Reality",
            "Best for MCI & Irancell mobile" if is_en else "مناسب همراه اول و ایرانسل",
        )
    if p in ("hysteria2", "hy2"):
        return (
            "hysteria2",
            "Hysteria2",
            "Low ping (ADSL / Fiber / Gaming)" if is_en else "پینگ پایین / اینترنت ثابت",
        )
    if p == "vless":
        if "type=ws" in raw_lower or "cdn" in raw_lower:
            return (
                "vless",
                "VLESS WS/CDN",
                "Stable fallback under heavy filtering" if is_en else "عبور پایدار در محدودیت شدید",
            )
        return ("vless", "VLESS", "Fast general connection" if is_en else "اتصال سریع و استاندارد")
    if p == "vmess":
        return (
            "vmess",
            "VMess",
            "High compatibility across carriers" if is_en else "سازگار با همه اپراتورها",
        )
    if p == "tuic":
        return ("tuic", "TUIC v5", "Fast UDP / low latency" if is_en else "پینگ پایین / UDP سریع")
    if p == "trojan":
        return ("trojan", "Trojan", "TLS encrypted tunnel" if is_en else "تونل رمزنگاری TLS")
    if p in ("wg", "wireguard"):
        return ("wg", "WireGuard", "High throughput kernel tunnel" if is_en else "سرعت بالا / دانلود حجیم")
    return ("other", (p or "VPN").upper(), "")


COUNTRY_MAP = [
    ("🇩🇪", "آلمان", "Germany", ["de", "germany", "frankfurt", "berlin"]),
    ("🇳🇱", "هلند", "Netherlands", ["nl", "netherlands", "amsterdam"]),
    ("🇫🇮", "فنلاند", "Finland", ["fi", "finland", "helsinki"]),
    ("🇫🇷", "فرانسه", "France", ["fr", "france", "paris"]),
    ("🇺🇸", "آمریکا", "United States", ["us", "usa", "america", "united states", "los angeles", "new york"]),
    ("🇬🇧", "انگلیس", "United Kingdom", ["gb", "uk", "england", "london", "britain"]),
    ("🇹🇷", "ترکیه", "Turkey", ["tr", "turkey", "istanbul"]),
    ("🇨🇦", "کانادا", "Canada", ["ca", "canada", "toronto"]),
    ("🇸🇪", "سوئد", "Sweden", ["se", "sweden", "stockholm"]),
    ("🇵🇱", "لهستان", "Poland", ["pl", "poland", "warsaw"]),
    ("🇨🇭", "سوئیس", "Switzerland", ["ch", "switzerland", "zurich"]),
    ("🇦🇪", "امارات", "UAE", ["ae", "uae", "dubai"]),
    ("🇸🇬", "سنگاپور", "Singapore", ["sg", "singapore"]),
    ("🇮🇷", "ایران", "Iran", ["ir", "iran", "tehran"]),
]


async def get_user_subscription_configs(request: web.Request) -> web.Response:
    """Fetch parsed individual configs directly via Remnawave API."""
    user_auth, err = require_user(request)
    if err:
        return err

    req_lang = resolve_tma_lang(request)
    is_en = req_lang == "en"
    telegram_id = user_auth.get("id")
    account_id_param = request.query.get("account_id")
    if account_id_param and str(account_id_param).strip().lower() in ("null", "undefined", "none", ""):
        account_id_param = None

    cache: FastCache = request.app["cache"]
    cache_key = f"tma:user:{telegram_id}:configs:{account_id_param or 'def'}"
    lang_cache_key = cache_key if req_lang == "fa" else f"{cache_key}:{req_lang}"
    cached = await cache.get(lang_cache_key)
    if cached is not None:
        return web.json_response({"ok": True, "configs": cached, "cached": True})

    remnawave = request.app.get("remnawave")
    if not remnawave:
        return web.json_response(
            {"ok": False, "error": "Server service unavailable." if is_en else "سرویس سرور در دسترس نیست."},
            status=503,
        )

    # 1. Fetch user accounts directly from Remnawave API with bounded timeout
    panel_fetch_failed = False
    panel_users = []
    try:
        panel_users_raw = await asyncio.wait_for(
            remnawave.get_users_by_telegram_id(telegram_id),
            timeout=6.0,
        )
        if panel_users_raw is None:
            panel_fetch_failed = True
        else:
            # Strictly filter by telegramId to prevent cross-account leakage
            panel_users = [
                u for u in panel_users_raw
                if str(u.get("telegramId") or u.get("telegram_id") or "") == str(telegram_id)
            ]
    except TimeoutError:
        logger.warning("Timeout fetching panel users for configs (telegram_id=%s)", telegram_id)
        panel_fetch_failed = True
    except Exception as exc:
        logger.warning("Error fetching panel users for configs %s: %s", telegram_id, exc)
        panel_fetch_failed = True

    if panel_fetch_failed:
        return web.json_response({
            "ok": False,
            "error": (
                "Could not reach panel server temporarily. Please try again shortly."
                if is_en
                else "ارتباط با پنل سرور موقتاً برقرار نشد. لطفاً چند لحظه دیگر تلاش فرمایید."
            ),
        }, status=503)

    target = None
    if account_id_param:
        for pu in panel_users:
            pu_short = pu.get("shortUuid") or pu.get("shortId")
            pu_vless = pu.get("vlessUuid") or pu.get("uuid")
            if (
                str(pu.get("id")) == str(account_id_param)
                or (pu_short and str(pu_short) == str(account_id_param))
                or (pu_vless and str(pu_vless) == str(account_id_param))
            ):
                target = pu
                break

    if not target and panel_users:
        target = panel_users[0]

    if not target:
        return web.json_response({
            "ok": True,
            "configs": [],
            "message": "No active subscription found for this account." if is_en else "اشتراک فعالی برای این حساب در پنل یافت نشد.",
        })

    # Strict check: ensure target matches telegram_id
    target_tid = target.get("telegramId") or target.get("telegram_id")
    if str(target_tid or "") != str(telegram_id):
        return web.json_response({
            "ok": True,
            "configs": [],
            "message": "No active subscription found for this account." if is_en else "اشتراک فعالی برای این حساب در پنل یافت نشد.",
        })

    # 2. Extract user identifiers for direct Remnawave API
    user_id = target.get("id")
    short_uuid = str(target.get("shortUuid") or target.get("shortId") or target.get("vlessUuid") or "").strip()
    user_uuid = str(target.get("uuid") or "").strip()

    if not short_uuid:
        sub_url = target.get("subscriptionUrl") or target.get("subscription_url") or ""
        if sub_url and "/api/sub/" in sub_url:
            short_uuid = sub_url.split("/api/sub/")[-1].split("?")[0].strip("/")
        elif sub_url and "/" in sub_url:
            path_segments = [p for p in urllib.parse.urlparse(sub_url).path.split("/") if p]
            if path_segments:
                short_uuid = path_segments[-1]

    # 3. Direct Remnawave API call ONLY (bounded timeout, no external scraping)
    raw_configs = []
    candidate_ids = [cid for cid in (user_id, user_uuid) if cid is not None and str(cid).strip()]
    for cid in candidate_ids:
        try:
            conn_keys = await asyncio.wait_for(
                remnawave.get_user_connection_keys(
                    user_id=cid,
                    short_uuid=short_uuid or None,
                    user_uuid=user_uuid or None,
                ),
                timeout=4.0,
            )
            if conn_keys:
                for k in conn_keys:
                    raw_configs.extend(parse_subscription_text(k))
                if raw_configs:
                    logger.info("Direct Remnawave API returned %d configs for user %s", len(raw_configs), cid)
                    break
        except TimeoutError:
            logger.warning("Timeout calling Remnawave connection keys (user_id=%s)", cid)
        except Exception as ck_err:
            logger.warning("Direct Remnawave API connection keys failed (user_id=%s): %s", cid, ck_err)

    configs = []
    for idx, cfg in enumerate(raw_configs, start=1):
        name = cfg.get("name", "").strip()
        proto = cfg.get("protocol", "").lower()
        uri = cfg.get("uri", "")

        flag = "🌐"
        c_label = "Server" if is_en else "سرور"
        name_lower = name.lower()

        # Check existing emoji in name
        for f, c_fa, c_en, _keywords in COUNTRY_MAP:
            if f in name:
                flag = f
                c_label = c_en if is_en else c_fa
                break
        if flag == "🌐":
            for f, c_fa, c_en, keywords in COUNTRY_MAP:
                if any(kw in name_lower for kw in keywords):
                    flag = f
                    c_label = c_en if is_en else c_fa
                    break
        if flag != "🌐" and c_label in ("Server", "سرور"):
            c_label = fmt_country_name(name, default=c_label, lang=req_lang)

        cat, badge, op_hint = _classify_config_entry(proto, uri, name, is_en=is_en)
        configs.append({
            "id": idx,
            "name": name or f"Config #{idx}",
            "protocol": proto,
            "category": cat,
            "badge": badge,
            "operator_hint": op_hint,
            "flag": flag,
            "country_name": c_label,
            "uri": uri,
        })

    # Cache for 120 seconds
    if configs:
        await cache.set(lang_cache_key, configs, ttl_seconds=120)
        return web.json_response({"ok": True, "configs": configs})

    return web.json_response({
        "ok": True,
        "configs": [],
        "message": "No configs found in Remnawave panel." if is_en else "کانفیگی در پنل رمنانو یافت نشد.",
    })


async def post_user_freeze_subscription(request: web.Request) -> web.Response:
    """Pause (freeze) or resume an active user subscription, preserving remaining days."""
    user_auth, err = require_user(request)
    if err:
        return err

    is_en = resolve_tma_lang(request) == "en"
    if user_auth.get("is_preview"):
        return web.json_response(
            {"ok": False, "error": "This action is only available inside Telegram." if is_en else "این عملیات فقط در محیط رسمی تلگرام امکان‌پذیر است."},
            status=400,
        )

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    telegram_id = int(user_auth["id"])
    action = str(body.get("action") or "toggle").strip().lower()
    if action not in ("pause", "resume", "toggle"):
        return web.json_response(
            {"ok": False, "error": "Invalid freeze action." if is_en else "عملیات توقف اشتراک نامعتبر است."},
            status=400,
        )

    remnawave = request.app.get("remnawave")
    if not remnawave:
        return web.json_response(
            {"ok": False, "error": "Panel service unavailable." if is_en else "سرویس سرور در دسترس نیست."},
            status=503,
        )
    cache: FastCache = request.app["cache"]

    from bot.services.freeze import get_freeze_status_map, pause_subscription, resume_subscription
    from bot.web.user_common import db_session
    from bot.web.user_shop import _select_panel_account

    async with user_action_lock(
        cache, telegram_id, "freeze", ttl_seconds=15
    ) as acquired:
        if not acquired:
            return web.json_response(
                {"ok": False, "error": "Please wait a moment and try again." if is_en else "لطفاً چند لحظه صبر کرده و دوباره تلاش کنید."},
                status=429,
            )

        panel_users = await remnawave.get_users_by_telegram_id(telegram_id)
        if not panel_users:
            return web.json_response(
                {"ok": False, "error": "No subscription found." if is_en else "اشتراکی یافت نشد."},
                status=404,
            )

        account_id = body.get("account_id") or body.get("panel_user_id")
        target = _select_panel_account(panel_users, account_id)
        if target is None:
            return web.json_response(
                {"ok": False, "error": "Selected account not found." if is_en else "اکانت انتخاب‌شده یافت نشد."},
                status=404,
            )

        async with db_session(request) as session:
            if action == "toggle":
                fmap = await get_freeze_status_map(session, telegram_id)
                cur_state = fmap.get(str(target.get("id") or ""), {})
                action = "resume" if cur_state.get("is_paused") else "pause"

            if action == "pause":
                ok, code, state = await pause_subscription(session, remnawave, telegram_id, target, cache=cache)
            else:
                ok, code, state = await resume_subscription(session, remnawave, telegram_id, target, cache=cache)

        if not ok:
            msg_map = (
                {
                    "freeze_disabled": "Subscription freeze is currently disabled by administrator.",
                    "already_paused": "This subscription is already paused.",
                    "not_paused": "This subscription is not currently paused.",
                    "not_active": "Only ACTIVE subscriptions can be frozen.",
                    "unlimited_no_freeze": "Unlimited-duration plans cannot be frozen.",
                    "too_close_to_expiry": "Less than 1 hour left; freeze requires at least 1 hour remaining.",
                    "monthly_limit_reached": "Total freeze limit reached for this subscription.",
                    "panel_error": "Failed to sync freeze state with the VPN panel.",
                }
                if is_en
                else {
                    "freeze_disabled": "قابلیت توقف موقت اشتراک توسط مدیریت غیرفعال شده است.",
                    "already_paused": "این اشتراک هم‌اکنون در حالت توقف موقت است.",
                    "not_paused": "این اشتراک در حال حاضر متوقف نیست.",
                    "not_active": "تنها اشتراک‌های فعال قابل توقف موقت هستند.",
                    "unlimited_no_freeze": "اشتراک‌های بدون محدودیت زمانی قابل توقف نیستند.",
                    "too_close_to_expiry": "کمتر از 1 ساعت از اشتراک باقی مانده و امکان فریز وجود ندارد.",
                    "monthly_limit_reached": "سقف مجاز دفعات فریز این اشتراک تکمیل شده است.",
                    "panel_error": "خطا در همگام‌سازی وضعیت توقف با سرور.",
                }
            )
            status_code = 502 if code == "panel_error" else 400
            return web.json_response(
                {"ok": False, "code": code, "error": msg_map.get(code, code), "freeze": state},
                status=status_code,
            )

        message = (
            ("Subscription resumed and expiry extended." if code == "resumed" else "Subscription paused; remaining time saved.")
            if is_en
            else ("اشتراک مجدداً فعال شد و زمان باقی‌مانده به تاریخ انقضا اضافه گردید." if code == "resumed" else "اشتراک متوقف شد و روزهای باقی‌مانده ذخیره گردید.")
        )
        return web.json_response({"ok": True, "code": code, "message": message, "freeze": state})
