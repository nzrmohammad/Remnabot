"""Telegram Mini App (TMA) Authentication module.

Validates Telegram.WebApp.initData using HMAC-SHA256 as specified in official
Telegram Bot API guidelines:
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""
import base64
import hashlib
import hmac
import json
import logging
import time
from typing import Any
from urllib.parse import parse_qsl, quote

from aiohttp import web

logger = logging.getLogger(__name__)


def validate_telegram_init_data(
    init_data_raw: str,
    bot_token: str,
    max_age_seconds: int = 14400,
) -> dict[str, Any] | None:
    """Validate raw initData string received from Telegram WebApp.

    Returns the parsed user dictionary if signature is valid and not expired,
    otherwise returns None.
    """
    if not init_data_raw or not bot_token:
        return None

    try:
        parsed = dict(parse_qsl(init_data_raw, keep_blank_values=True))
        received_hash = parsed.pop("hash", None)
        if not received_hash:
            return None

        # Build data check string: key=value sorted alphabetically
        data_check_string = "\n".join(f"{k}={v}" for k, v in sorted(parsed.items()))

        # Secret key is HMAC-SHA256 of bot token with key "WebAppData"
        secret_key = hmac.new(b"WebAppData", bot_token.encode("utf-8"), hashlib.sha256).digest()

        # Calculated HMAC-SHA256 of data_check_string with secret_key
        calculated_hash = hmac.new(
            secret_key, data_check_string.encode("utf-8"), hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, received_hash):
            logger.warning("Telegram initData HMAC verification failed.")
            return None

        # Expiry & clock-skew check (reject auth_date > 300s in the future or older than max_age_seconds)
        auth_date = int(parsed.get("auth_date", 0))
        now_ts = time.time()
        if auth_date > now_ts + 300:
            logger.warning("Telegram initData auth_date is in the future (auth_date=%s, now=%s).", auth_date, now_ts)
            return None
        if max_age_seconds > 0 and (now_ts - auth_date > max_age_seconds):
            logger.warning("Telegram initData expired (auth_date=%s).", auth_date)
            return None

        user_raw = parsed.get("user")
        if not user_raw:
            return None

        user_data = json.loads(user_raw)
        return user_data

    except Exception as exc:
        logger.warning("Failed to validate telegram initData: %s", exc)
        return None


def sign_session_token(
    user_data: dict[str, Any],
    bot_token: str,
    ttl_seconds: int = 14400,
) -> tuple[str, int]:
    """Mint a short-lived HMAC-signed ephemeral session token for TMA requests."""
    exp = int(time.time()) + max(60, int(ttl_seconds))
    claims = {
        "id": int(user_data["id"]),
        "first_name": str(user_data.get("first_name") or ""),
        "last_name": str(user_data.get("last_name") or ""),
        "username": user_data.get("username"),
        "photo_url": str(user_data.get("photo_url") or ""),
        "exp": exp,
    }
    raw_b64 = base64.urlsafe_b64encode(
        json.dumps(claims, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ).rstrip(b"=").decode("ascii")
    sig = hmac.new(
        bot_token.encode("utf-8"),
        f"SessionToken:{raw_b64}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return f"{raw_b64}.{sig}", exp


def verify_session_token(token: str | None, bot_token: str) -> dict[str, Any] | None:
    """Verify ephemeral `X-Session-Token` HMAC signature and expiration."""
    if not token or not bot_token or "." not in token:
        return None
    try:
        raw_b64, sig = token.split(".", 1)
        expected = hmac.new(
            bot_token.encode("utf-8"),
            f"SessionToken:{raw_b64}".encode(),
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(expected, sig):
            return None
        pad = "=" * (-len(raw_b64) % 4)
        claims = json.loads(base64.urlsafe_b64decode(raw_b64 + pad).decode("utf-8"))
        exp = int(claims.get("exp") or 0)
        if exp < int(time.time()):
            return None
        uid = int(claims.get("id") or 0)
        if uid <= 0:
            return None
        return {
            "id": uid,
            "first_name": str(claims.get("first_name") or ""),
            "last_name": str(claims.get("last_name") or ""),
            "username": claims.get("username"),
            "photo_url": str(claims.get("photo_url") or ""),
        }
    except Exception:
        return None


async def consume_init_data_nonce(
    cache: Any,
    init_data_raw: str,
    ttl_seconds: int = 14400,
) -> bool:
    """Consume an initData payload once in Redis/L1 (`SET NX`) to block replay during session exchange."""
    if not cache or not hasattr(cache, "set_nx"):
        return True
    digest = hashlib.sha256(init_data_raw.encode("utf-8")).hexdigest()
    return bool(await cache.set_nx(f"tma:init_nonce:{digest}", 1, ttl_seconds=ttl_seconds))


def get_authenticated_user(request: web.Request) -> dict[str, Any] | None:
    """Extract and authenticate user from session token, initData headers, or dev fallback."""
    bot_token = request.app.get("bot_token", "")
    admin_ids = request.app.get("admin_ids", [])
    is_dev = request.app.get("is_dev", False)

    session_token = request.headers.get("X-Session-Token") or ""
    user = verify_session_token(session_token, bot_token) if session_token else None

    init_data = request.headers.get("X-Telegram-Init-Data") or ""
    # In dev mode ONLY, permit query param for convenient browser debugging
    if not user and not init_data and is_dev:
        init_data = request.query.get("initData") or ""

    if not user and init_data:
        user = validate_telegram_init_data(init_data, bot_token)

    # Browser preview fallback ONLY when explicitly in dev mode (is_dev=True)
    if not user and is_dev:
        dev_id = request.query.get("dev_id") or request.query.get("user_id")
        if dev_id and dev_id.isdigit():
            user = {
                "id": int(dev_id),
                "first_name": "کاربر توسعه",
                "username": f"dev_{dev_id}",
                "is_dev": True,
                "is_preview": False,
            }
        elif (not init_data or request.headers.get("X-Dev-Mode") == "1" or request.query.get("dev_admin") == "1") and admin_ids:
            primary_admin = admin_ids[0]
            user = {
                "id": primary_admin,
                "first_name": "مدیر سیستم (توسعه)",
                "username": "dev_admin",
                "is_dev": True,
                "is_preview": False,
            }

    if user:
        # Administrative rights require explicit telegram_id in admin_ids
        user["is_admin"] = int(user.get("id", 0)) in admin_ids

    return user


async def post_auth_session(request: web.Request) -> web.Response:
    """Exchange single-use Telegram initData for an ephemeral HMAC-signed session token."""
    bot_token = request.app.get("bot_token", "")
    init_data = (request.headers.get("X-Telegram-Init-Data") or "").strip()
    if not init_data and request.can_read_body:
        try:
            body = await request.json()
            if isinstance(body, dict):
                init_data = str(body.get("init_data") or "").strip()
        except Exception:
            init_data = ""

    user = validate_telegram_init_data(init_data, bot_token) if init_data else None
    if not user or not user.get("id"):
        return web.json_response(
            {"ok": False, "error": "Unauthorized: invalid or expired Telegram initData"},
            status=401,
        )

    cache = request.app.get("cache")
    if not await consume_init_data_nonce(cache, init_data):
        return web.json_response(
            {"ok": False, "error": "Replay rejected: initData already exchanged"},
            status=401,
        )

    token, exp = sign_session_token(user, bot_token)
    return web.json_response(
        {
            "ok": True,
            "session_token": token,
            "expires_at": exp,
        }
    )


def sign_qr_token(text: str, bot_token: str, ttl_seconds: int = 86400) -> tuple[int, str]:
    """Sign a short-lived HMAC token authorizing public QR fetch (used by shareToStory URLs)."""
    exp = int(time.time()) + max(60, int(ttl_seconds))
    msg = f"qr:{exp}:{text}".encode()
    sig = hmac.new(bot_token.encode(), msg, hashlib.sha256).hexdigest()
    return exp, sig


def verify_qr_token(
    text: str,
    exp_raw: str | int | None,
    sig: str | None,
    bot_token: str,
) -> bool:
    """Verify HMAC signature and expiry for signed QR endpoint URLs."""
    if not text or not sig or not bot_token or exp_raw is None:
        return False
    try:
        exp = int(exp_raw)
    except (ValueError, TypeError):
        return False
    if exp < int(time.time()):
        return False
    expected = hmac.new(
        bot_token.encode(),
        f"qr:{exp}:{text}".encode(),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, str(sig))


def build_signed_qr_url(text: str, bot_token: str, ttl_seconds: int = 86400) -> str:
    """Build a relative signed `/api/user/qr` URL safe for direct image / Telegram shareToStory use."""
    exp, sig = sign_qr_token(text, bot_token, ttl_seconds=ttl_seconds)
    return f"/api/user/qr?text={quote(text, safe='')}&exp={exp}&sig={sig}"


def resolve_cached_auth(
    request: web.Request,
    fetcher=None,
) -> dict[str, Any] | None:
    """Resolve authenticated user once per request lifecycle without repeating HMAC checks."""
    cached_user = request.get("user") if hasattr(request, "get") else None
    if isinstance(cached_user, dict):
        return cached_user
    fn = fetcher or get_authenticated_user
    user = fn(request)
    if user and isinstance(user, dict):
        try:
            request["user"] = user
        except Exception:
            pass
    return user


def require_auth(handler):
    """Decorator to enforce Telegram authentication on endpoint."""
    async def wrapper(request: web.Request):
        user = get_authenticated_user(request)
        if not user:
            return web.json_response(
                {"ok": False, "error": "Unauthorized: invalid or missing Telegram initData"},
                status=401,
            )
        request["user"] = user
        return await handler(request)

    return wrapper


def require_admin(handler):
    """Decorator to enforce Admin privileges on endpoint."""
    async def wrapper(request: web.Request):
        user = get_authenticated_user(request)
        if not user or not user.get("is_admin") or user.get("is_preview"):
            return web.json_response(
                {"ok": False, "error": "Forbidden: admin privileges required"},
                status=403,
            )
        request["user"] = user
        return await handler(request)

    return wrapper


import ipaddress

CLOUDFLARE_IPV4_NETWORKS = (
    ipaddress.ip_network("173.245.48.0/20"),
    ipaddress.ip_network("103.21.244.0/22"),
    ipaddress.ip_network("103.22.200.0/22"),
    ipaddress.ip_network("103.31.4.0/22"),
    ipaddress.ip_network("141.101.64.0/18"),
    ipaddress.ip_network("108.162.192.0/18"),
    ipaddress.ip_network("190.93.240.0/20"),
    ipaddress.ip_network("188.114.96.0/20"),
    ipaddress.ip_network("197.234.240.0/22"),
    ipaddress.ip_network("198.41.128.0/17"),
    ipaddress.ip_network("162.158.0.0/15"),
    ipaddress.ip_network("104.16.0.0/13"),
    ipaddress.ip_network("104.24.0.0/14"),
    ipaddress.ip_network("172.64.0.0/13"),
    ipaddress.ip_network("131.0.72.0/22"),
)

CLOUDFLARE_IPV6_NETWORKS = (
    ipaddress.ip_network("2400:cb00::/32"),
    ipaddress.ip_network("2606:4700::/32"),
    ipaddress.ip_network("2803:f800::/32"),
    ipaddress.ip_network("2405:b500::/32"),
    ipaddress.ip_network("2405:8100::/32"),
    ipaddress.ip_network("2a06:98c0::/29"),
    ipaddress.ip_network("2c0f:f248::/32"),
)

CLOUDFLARE_NETWORKS = CLOUDFLARE_IPV4_NETWORKS + CLOUDFLARE_IPV6_NETWORKS


def _normalize_ip(ip_str: str | None) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    if not ip_str:
        return None
    try:
        ip = ipaddress.ip_address(ip_str.strip())
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            return ip.ipv4_mapped
        return ip
    except ValueError:
        return None


def _parse_trusted_proxy_networks(
    raw_value: str | None,
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, ...]:
    """Parse optional comma-separated `TRUSTED_PROXY_IPS` entries into IP networks."""
    if not raw_value or not isinstance(raw_value, str):
        return ()
    nets: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for part in str(raw_value).split(","):
        clean = part.strip()
        if not clean:
            continue
        try:
            nets.append(ipaddress.ip_network(clean, strict=False))
        except ValueError:
            logger.warning("Ignoring invalid TRUSTED_PROXY_IPS entry: %r", clean)
    return tuple(nets)


def _is_trusted_proxy(
    ip_str: str | None,
    *,
    configured_proxies: str | None = None,
) -> bool:
    ip = _normalize_ip(ip_str)
    if ip is None:
        return False
    if ip.is_loopback or any(ip in net for net in CLOUDFLARE_NETWORKS):
        return True
    explicit_nets = _parse_trusted_proxy_networks(configured_proxies)
    if explicit_nets:
        return any(ip in net for net in explicit_nets)
    return ip.is_private


def get_client_ip(request: web.Request) -> str:
    """Extract public client IP prioritizing Cloudflare, X-Real-IP, X-Forwarded-For when behind a trusted proxy."""
    remote = request.remote or "127.0.0.1"
    settings = request.app.get("settings") if hasattr(request, "app") and hasattr(request.app, "get") else None
    configured_proxies = getattr(settings, "TRUSTED_PROXY_IPS", None) if settings is not None else None
    if _is_trusted_proxy(remote, configured_proxies=configured_proxies):
        remote_ip = _normalize_ip(remote)
        is_cf = bool(remote_ip is not None and any(remote_ip in net for net in CLOUDFLARE_NETWORKS))

        headers_order = ("CF-Connecting-IP", "X-Real-IP") if is_cf else ("X-Real-IP", "CF-Connecting-IP")
        for header in headers_order:
            val = request.headers.get(header)
            if val and val.strip():
                candidate = val.strip()
                try:
                    ipaddress.ip_address(candidate)
                    return candidate
                except ValueError:
                    pass
        xff = request.headers.get("X-Forwarded-For")
        if xff:
            for candidate in reversed(xff.split(",")):
                clean = candidate.strip()
                ip_obj = _normalize_ip(clean)
                if ip_obj is None:
                    continue
                if not _is_trusted_proxy(clean, configured_proxies=configured_proxies):
                    return str(ip_obj)
            # All hops in XFF are trusted proxies/private; fall back to leftmost valid IP
            for candidate in xff.split(","):
                clean = candidate.strip()
                ip_obj = _normalize_ip(clean)
                if ip_obj is not None:
                    return str(ip_obj)
    return remote
