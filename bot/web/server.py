"""High-performance aiohttp web server for Telegram Mini App (TMA).

Integrates seamlessly into the same asyncio event loop as aiogram.
"""
import html
import logging
import re
import time
from collections import defaultdict, deque
from pathlib import Path

from aiohttp import web

from bot.web import routes_admin, routes_user
from bot.web.cache import FastCache

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).parent / "templates"
STATIC_DIR = Path(__file__).parent / "static"
UPLOADS_DIR = Path("data/uploads")

_PRECOMPRESSED_SUFFIXES = frozenset({
    ".woff2", ".woff", ".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico", ".gz", ".zip", ".br",
})
_UPLOAD_CONTENT_TYPES = {
    "png": "image/png",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
}


_API_WINDOW = 60.0
_API_MAX_GENERAL = 120  # 120 requests/min per IP
_API_MAX_SENSITIVE = 20 # 20 requests/min on sensitive financial/purchase endpoints
_API_MAX_COUPON = 20    # 20 requests/min dedicated bucket for coupon validation (prevents checkout DoS)
_api_buckets: dict[str, deque[float]] = defaultdict(deque)

DEFAULT_TRUSTED_ORIGINS = frozenset({"https://web.telegram.org", "https://telegram.org"})



@web.middleware
async def api_ban_check_middleware(request: web.Request, handler):
    """Enforce ban check on all /api/user/* endpoints in Telegram Mini App."""
    if not request.path.startswith("/api/user/"):
        return await handler(request)

    from bot.web.auth import resolve_cached_auth

    auth_user = resolve_cached_auth(request)
    if not auth_user or not auth_user.get("id"):
        return await handler(request)

    user_id = int(auth_user["id"])
    admin_ids = request.app.get("admin_ids", [])
    if user_id in admin_ids:
        return await handler(request)

    cache = request.app.get("cache")
    ban_cache_key = f"tma:ban:{user_id}"
    is_banned = None

    if cache and hasattr(cache, "get"):
        try:
            cached_val = await cache.get(ban_cache_key)
            if cached_val is not None:
                is_banned = bool(cached_val)
        except Exception:
            is_banned = None

    if is_banned is None:
        db_error = False
        session_factory = request.app.get("session_factory")
        if session_factory:
            try:
                from bot.db.repositories.user_repo import UserRepository
                async with session_factory() as session:
                    db_user = await UserRepository(session).get_by_telegram_id(user_id)
                    is_banned = bool(db_user and getattr(db_user, "is_banned", False))
            except Exception as exc:
                logger.warning("Ban check DB lookup failed for user %s: %s", user_id, exc)
                is_banned = False
                db_error = True

        if cache and hasattr(cache, "set") and is_banned is not None and not db_error:
            try:
                await cache.set(ban_cache_key, 1 if is_banned else 0, ttl_seconds=30)
            except Exception as exc:
                logger.warning("Ban check cache set error for %s: %s", user_id, exc)

    auth_user["is_banned"] = bool(is_banned)
    request["user"] = auth_user
    request["is_banned"] = bool(is_banned)

    if is_banned:
        logger.warning("Blocked TMA request to %s from banned user %s", request.path, user_id)
        payload: dict[str, object] = {
            "ok": False,
            "error": "banned",
            "is_banned": True,
            "message": "حساب کاربری شما مسدود شده است و امکان استفاده از خدمات را ندارید.",
        }
        if request.path == "/api/user/me":
            session_factory = request.app.get("session_factory")
            if session_factory:
                try:
                    from bot.services.app_settings import get_store_settings
                    from bot.web.user_common import format_support_link

                    async with session_factory() as session:
                        store = await get_store_settings(session)
                        raw_sup = (getattr(store, "support_contact", "") or "").strip()
                        payload["support_contact"] = raw_sup
                        payload["support_link"] = format_support_link(raw_sup)
                except Exception:
                    pass
        return web.json_response(payload, status=403)

    return await handler(request)


@web.middleware
async def api_rbac_middleware(request: web.Request, handler):
    """Resolve delegated Multi-Admin RBAC roles and enforce endpoint scopes on /api/admin/*."""
    if request.method == "OPTIONS":
        return await handler(request)
    is_admin_api = request.path.startswith("/api/admin/")
    is_profile_api = request.path == "/api/user/me"
    if not (is_admin_api or is_profile_api):
        return await handler(request)

    from bot.services.rbac import (
        VALID_ADMIN_ROLES,
        get_cached_admin_roles,
        has_admin_permission,
        permissions_for_role,
        required_scope_for_admin_path,
    )
    from bot.web.auth import resolve_cached_auth

    auth_user = resolve_cached_auth(request)
    if auth_user and auth_user.get("id") and not auth_user.get("is_preview"):
        if auth_user.get("is_admin"):
            auth_user["admin_role"] = "superadmin"
            auth_user["admin_permissions"] = permissions_for_role("superadmin")
        else:
            roles_map = await get_cached_admin_roles(
                request.app.get("session_factory"),
                request.app.get("cache"),
            )
            delegated_role = roles_map.get(str(int(auth_user["id"])))
            if delegated_role in VALID_ADMIN_ROLES and not auth_user.get("is_banned"):
                auth_user["is_admin"] = True
                auth_user["admin_role"] = delegated_role
                auth_user["admin_permissions"] = permissions_for_role(delegated_role)
            else:
                auth_user.setdefault("admin_role", None)
                auth_user.setdefault("admin_permissions", [])

        if is_admin_api and auth_user.get("is_admin"):
            needed_scope = required_scope_for_admin_path(request.path, request.method)
            if not has_admin_permission(auth_user.get("admin_role"), needed_scope):
                return web.json_response(
                    {
                        "ok": False,
                        "error": "Insufficient admin permissions",
                        "required_scope": needed_scope,
                    },
                    status=403,
                )

    return await handler(request)


@web.middleware
async def api_rate_limit_middleware(request: web.Request, handler):
    if request.app.get("is_dev", False) or request.method == "OPTIONS":
        return await handler(request)

    is_admin_path = request.path.startswith("/api/admin/")
    is_user_path = request.path.startswith("/api/user/") or request.path in ("/api/qr", "/api/auth/session")
    is_metrics_path = request.path == "/metrics"
    if not (is_admin_path or is_user_path or is_metrics_path):
        return await handler(request)

    from bot.web.auth import get_client_ip, resolve_cached_auth

    client_ip = get_client_ip(request)
    auth_user = resolve_cached_auth(request)
    subject_id = f"user:{auth_user['id']}" if auth_user and auth_user.get("id") else f"ip:{client_ip}"

    if is_admin_path:
        admin_sensitive_paths = {
            "/api/admin/broadcast",
            "/api/admin/backup/create",
            "/api/admin/backup/restore",
            "/api/admin/users/bulk-action",
        }
        is_sensitive = request.path in admin_sensitive_paths and request.method == "POST"
        max_reqs = 30 if is_sensitive else 150
        bucket_suffix = "sens" if is_sensitive else "gen"
    elif is_metrics_path:
        is_sensitive = False
        max_reqs = 60
        bucket_suffix = "metrics"
    elif request.path == "/api/user/validate_coupon" and request.method == "POST":
        is_sensitive = False
        max_reqs = _API_MAX_COUPON
        bucket_suffix = "coupon"
    else:
        sensitive_paths = {
            "/api/user/purchase",
            "/api/user/custom-plan/purchase",
            "/api/user/spin",
            "/api/user/profile-completion/claim",
            "/api/user/gift/claim",
            "/api/user/gift/create",
            "/api/user/quests/claim",
            "/api/user/giveaways/join",
            "/api/user/traffic/transfer",
            "/api/user/pay-link/create",
            "/api/user/pay-link/pay",
            "/api/user/wallet/transfer",
            "/api/user/red-packet/create",
            "/api/user/red-packet/claim",
            "/api/user/red-packet/refund",
            "/api/user/wallet/redeem",
            "/api/user/wallet/redeem-voucher",
            "/api/user/topup/card",
            "/api/user/topup/card-auto/create",
            "/api/user/topup/card-auto/cancel",
            "/api/user/topup/crypto",
            "/api/user/topup/crypto/cancel",
            "/api/user/topup/crypto/check",
            "/api/user/topup/crypto/tonconnect_submit",
            "/api/user/topup/trx",
            "/api/user/topup/trx/verify",
            "/api/user/topup/pol",
            "/api/user/topup/pol/verify",
            "/api/user/topup/bnb",
            "/api/user/topup/bnb/verify",
            "/api/user/topup/doge",
            "/api/user/topup/doge/verify",
            "/api/user/topup/sol",
            "/api/user/topup/sol/verify",
            "/api/user/topup/xrp",
            "/api/user/topup/xrp/verify",
            "/api/user/topup/xlm",
            "/api/user/topup/xlm/verify",
            "/api/user/topup/stars",
        }
        is_sensitive = request.path in sensitive_paths and request.method == "POST"
        max_reqs = _API_MAX_SENSITIVE if is_sensitive else _API_MAX_GENERAL
        bucket_suffix = "sens" if is_sensitive else "gen"

    now = time.monotonic()
    cache = request.app.get("cache")
    redis = getattr(cache, "_redis", None) if cache else None

    rate_limited = False
    redis_checked = False

    # Distributed Redis rate-limiting if Redis is active
    if redis:
        try:
            rl_key = f"tma:rl:{subject_id}:{bucket_suffix}"
            pipe = redis.pipeline()
            pipe.incr(rl_key)
            pipe.ttl(rl_key)
            results = await pipe.execute()
            count = int(results[0])
            ttl = int(results[1])
            # Only set TTL on initial key creation to prevent sliding-window starvation
            if ttl < 0:
                await redis.expire(rl_key, int(_API_WINDOW))
            if count > max_reqs:
                rate_limited = True
            redis_checked = True
        except Exception as exc:
            logger.debug("Redis rate limit fallback to memory: %s", exc)
            redis_checked = False

    # In-memory rate limiting fallback if Redis is not used or failed
    if not redis_checked:
        bucket_key = f"{subject_id}:{bucket_suffix}"
        bucket = _api_buckets[bucket_key]

        while bucket and now - bucket[0] > _API_WINDOW:
            bucket.popleft()

        if len(bucket) >= max_reqs:
            rate_limited = True

        bucket.append(now)

        if len(_api_buckets) > 5000:
            stale = [k for k, b in _api_buckets.items() if not b or now - b[-1] > _API_WINDOW]
            for k in stale:
                del _api_buckets[k]

    if rate_limited:
        logger.warning("API rate limit exceeded for IP %s on %s", client_ip, request.path)
        return web.json_response(
            {"ok": False, "error": "درخواست‌های بیش از حد مجاز. لطفاً کمی صبر کنید.", "code": "rate_limited"},
            status=429,
            headers={"Retry-After": "30"},
        )

    return await handler(request)


@web.middleware
async def cors_and_security_middleware(request: web.Request, handler):
    """Add CORS and frame-security headers to enable Telegram Mini App embed."""
    if request.method == "OPTIONS":
        response = web.Response(status=204)
    else:
        response = await handler(request)

    settings = request.app.get("settings")
    trusted_origins = set(DEFAULT_TRUSTED_ORIGINS)
    if settings and getattr(settings, "WEB_APP_URL", ""):
        from urllib.parse import urlparse
        parsed = urlparse(settings.WEB_APP_URL)
        if parsed.scheme and parsed.netloc:
            trusted_origins.add(f"{parsed.scheme}://{parsed.netloc}")

    request_origin = request.headers.get("Origin", "")
    origin_valid = False
    if request_origin:
        if request_origin in trusted_origins or request.app.get("is_dev", False):
            origin_valid = True
        else:
            try:
                from urllib.parse import urlparse
                parsed_origin = urlparse(request_origin)
                host = (parsed_origin.hostname or "").lower()
                if host == "telegram.org" or host.endswith(".telegram.org"):
                    origin_valid = True
            except Exception:
                origin_valid = False

    if origin_valid:
        response.headers["Access-Control-Allow-Origin"] = request_origin

    response.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = (
        "Content-Type, Authorization, X-Telegram-Init-Data, X-Session-Token, X-Dev-Mode"
    )
    # Telegram Mini Apps run inside iframe in web.telegram.org with strict CSP (zero unsafe-inline)
    dns_leak_domain = ""
    try:
        app_settings = request.app.get("settings") if hasattr(request.app, "get") else None
        raw_dns_dom = str(getattr(app_settings, "DNS_LEAK_DOMAIN", "") or "").strip().lower().lstrip("*.")
        if raw_dns_dom and all(c.isalnum() or c in ".-" for c in raw_dns_dom):
            dns_leak_domain = f" https://*.{raw_dns_dom}"
    except Exception:
        dns_leak_domain = ""

    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' https://telegram.org; "
        "style-src 'self'; "
        "img-src 'self' data: blob: https:; "
        "font-src 'self' data:; "
        f"connect-src 'self' https://api.telegram.org https://*.telegram.org https://ipwho.is https://speed.cloudflare.com https://walletbot.me https://*.walletbot.me https://bridge.tonapi.io https://*.tonapi.io https://tonconnectbridge.mytonwallet.org https://tonbridge.telegram.org https://bridge.ton.space https://connect.gramwallet.io https://config.ton.org https://*.ton.org https://connect.tonhubapi.com{dns_leak_domain}; "
        "frame-ancestors 'self' https://web.telegram.org https://*.telegram.org;"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"

    # Caching strategy for static assets (/static/...)
    if request.path.startswith("/static/"):
        if request.path.startswith("/static/js/") or request.path.startswith("/static/css/"):
            response.headers["Cache-Control"] = "public, max-age=300, stale-while-revalidate=60"
        else:
            response.headers["Cache-Control"] = "public, max-age=604800, stale-while-revalidate=86400"
        if request.path.startswith("/static/fonts/"):
            response.headers["Access-Control-Allow-Origin"] = "*"
            if request.path.endswith(".woff2"):
                response.headers["Content-Type"] = "font/woff2"
            elif request.path.endswith(".woff"):
                response.headers["Content-Type"] = "font/woff"
            elif request.path.endswith(".ttf"):
                response.headers["Content-Type"] = "font/ttf"
            elif request.path.endswith(".otf"):
                response.headers["Content-Type"] = "font/otf"
            else:
                response.headers["Content-Type"] = "application/font-woff"

    # Enable gzip/deflate compression for compressible responses > 512 bytes (skip precompressed binary/speedtest)
    req_suffix = Path(request.path).suffix.lower()
    if (
        not response.headers.get("Content-Encoding")
        and not request.path.startswith("/api/user/speedtest")
        and req_suffix not in _PRECOMPRESSED_SUFFIXES
    ):
        accept_enc = request.headers.get("Accept-Encoding", "").lower()
        if "gzip" in accept_enc or "deflate" in accept_enc:
            if isinstance(response, web.FileResponse):
                response.enable_compression()
                response.headers["Vary"] = "Accept-Encoding"
            elif isinstance(response, web.Response) and response.body is not None:
                body_len = (
                    len(response.body)
                    if isinstance(response.body, (bytes, bytearray, memoryview))
                    else (getattr(response.body, "size", 0) or 0)
                )
                ctype = (response.content_type or "").lower()
                if body_len > 512 and (
                    ctype.startswith("text/")
                    or ctype in ("application/json", "application/javascript", "application/x-javascript")
                ):
                    response.enable_compression()
                    response.headers["Vary"] = "Accept-Encoding"

    # Prevent caching of sensitive authenticated user/admin API responses
    if request.path.startswith(("/api/admin", "/api/user")):
        response.headers.setdefault("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        response.headers.setdefault("Pragma", "no-cache")

    # Static & partial asset immutable caching for content-hashed ?v= requests in production
    if request.path.startswith(("/static/", "/partials/")) and request.query.get("v") and not request.app.get("is_dev", False):
        response.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")

    return response


_STATIC_VERSION_CACHE: tuple[str, float] = ("", 0.0)
_VERSIONED_HTML_CACHE: dict[str, tuple[str, float, str]] = {}


_HTML_NO_CACHE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
    "Pragma": "no-cache",
    "Expires": "0",
    "CDN-Cache-Control": "no-store",
    "Cloudflare-CDN-Cache-Control": "no-store",
}


def get_static_asset_version(*, force: bool = False, is_dev: bool | None = None) -> str:
    """Calculate asset version token from hash of CSS/JS/HTML files (pinned in prod, 5s TTL in dev)."""
    global _STATIC_VERSION_CACHE
    now = time.time()
    cached_ver, last_checked = _STATIC_VERSION_CACHE
    if not force and cached_ver:
        if is_dev is False or (now - last_checked < 5.0):
            return cached_ver

    try:
        key_files: list[Path] = []
        if STATIC_DIR.exists():
            key_files.extend(
                f for f in STATIC_DIR.rglob("*")
                if f.is_file() and f.suffix in {".css", ".js"} and not f.name.startswith(".")
            )
        if TEMPLATES_DIR.exists():
            key_files.extend(
                f for f in TEMPLATES_DIR.rglob("*.html")
                if f.is_file() and not f.name.startswith(".")
            )
        if key_files:
            import hashlib
            hasher = hashlib.sha256()
            for kf in sorted(key_files):
                st = kf.stat()
                hasher.update(str(st.st_mtime).encode())
                hasher.update(str(st.st_size).encode())
            version = hasher.hexdigest()[:10]
        else:
            version = "hashv100"
    except Exception:
        version = "hashv100"

    _STATIC_VERSION_CACHE = (version, now)
    return version


def build_versioned_tma_url(base_url: str, path: str = "/admin") -> str:
    """Normalize TMA base URL and append the current static/template version query token."""
    clean = str(base_url or "").strip().strip('"').strip("'")
    if not clean:
        return ""
    if not clean.startswith(("http://", "https://")):
        clean = f"https://{clean}"
    clean_path = path if path.startswith("/") else f"/{path}"
    sep = "&" if "?" in clean_path else "?"
    return f"{clean.rstrip('/')}{clean_path}{sep}v={get_static_asset_version()}"


def get_versioned_html(html_path: Path, is_dev: bool = False) -> str:
    """Read HTML template, inject cache-busting tokens, and serve bundled CSS/JS in production."""
    version = get_static_asset_version(is_dev=is_dev)
    cache_key = f"{html_path}:{'dev' if is_dev else 'prod'}"

    if not is_dev and cache_key in _VERSIONED_HTML_CACHE:
        cached_content, _, cached_version = _VERSIONED_HTML_CACHE[cache_key]
        if cached_version == version:
            return cached_content

    content = html_path.read_text(encoding="utf-8")

    # In production, collapse multiple CSS & JS tags into single pre-built bundles if present
    if not is_dev:
        css_bundle = STATIC_DIR / "js" / "dist" / "bundle.min.css"
        if css_bundle.is_file():
            content = re.sub(
                r'<link rel="stylesheet" href="/static/css/tokens\.css">\s*'
                r'<link rel="stylesheet" href="/static/css/base\.css">\s*'
                r'<link rel="stylesheet" href="/static/css/tailwind\.min\.css">\s*'
                r'<link rel="stylesheet" href="/static/css/components\.css">',
                '<link rel="stylesheet" href="/static/js/dist/bundle.min.css">',
                content,
            )
            content = content.replace('  <link rel="stylesheet" href="/static/css/app.css">\n', "")
            content = content.replace('<link rel="stylesheet" href="/static/css/app.css">', "")

        is_admin = html_path.name == "admin.html"
        js_bundle_name = "admin.bundle.min.js" if is_admin else "user.bundle.min.js"
        js_bundle = STATIC_DIR / "js" / "dist" / js_bundle_name
        if js_bundle.is_file():
            content = re.sub(
                r'(?:[ \t]*<script src="/static/js/[a-zA-Z0-9_.-]+\.js" defer></script>\s*)+',
                f'  <script src="/static/js/dist/{js_bundle_name}" defer></script>\n',
                content,
            )

    def _rewrite_asset(match: re.Match[str]) -> str:
        raw_path = match.group(1)
        if not is_dev and raw_path.startswith("/static/js/") and raw_path.endswith(".js") and not raw_path.endswith(".min.js"):
            js_name = raw_path.removeprefix("/static/js/").removesuffix(".js")
            if (STATIC_DIR / "js" / "dist" / f"{js_name}.min.js").is_file():
                raw_path = f"/static/js/dist/{js_name}.min.js"
        return f"{raw_path}?v={version}"

    versioned_content = re.sub(
        r'(/static/(?:css|js|img)/[^"\'\s>?#]+)(?:\?v=[a-zA-Z0-9_.-]+)?',
        _rewrite_asset,
        content,
    )
    try:
        cur_mtime = html_path.stat().st_mtime
    except OSError:
        cur_mtime = time.time()

    _VERSIONED_HTML_CACHE[cache_key] = (versioned_content, cur_mtime, version)
    return versioned_content


def _serve_template_html(request: web.Request, filename: str, not_found_msg: str) -> web.Response:
    """Serve an HTML Mini App template with asset cache-busting and strict no-store headers."""
    html_path = TEMPLATES_DIR / filename
    if not html_path.exists():
        return web.Response(text=not_found_msg, status=404)
    is_dev = bool(request.app.get("is_dev", False))
    content = get_versioned_html(html_path, is_dev=is_dev)
    return web.Response(
        text=content,
        content_type="text/html",
        charset="utf-8",
        headers=_HTML_NO_CACHE_HEADERS,
    )


async def serve_app_html(request: web.Request) -> web.Response:
    """Serve the user Mini App HTML with dynamic cache-busting asset versions."""
    return _serve_template_html(request, "app.html", "User WebApp template not found")


async def serve_admin_html(request: web.Request) -> web.Response:
    """Serve the admin Mini App HTML with dynamic cache-busting asset versions."""
    return _serve_template_html(request, "admin.html", "Admin WebApp template not found")


_PARTIAL_NAME_RE = re.compile(r"^[a-z0-9_]+\.html$")


async def serve_html_partial(request: web.Request) -> web.Response:
    """Serve a lazy-loaded HTML template fragment for app or admin UI cleanly."""
    scope = request.match_info.get("scope", "")
    name = request.match_info.get("name", "")
    if scope not in ("app", "admin") or not _PARTIAL_NAME_RE.match(name):
        return web.Response(text="Not found", status=404)

    partials_scope_dir = (TEMPLATES_DIR / "partials" / scope).resolve()
    target = (partials_scope_dir / name).resolve()
    if not target.is_relative_to(partials_scope_dir) or not target.is_file():
        return web.Response(text="Not found", status=404)

    is_dev = bool(request.app.get("is_dev", False))
    content = get_versioned_html(target, is_dev=is_dev)
    headers = (
        {"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"}
        if is_dev or not request.query.get("v")
        else {"Cache-Control": "public, max-age=31536000, immutable"}
    )
    return web.Response(text=content, content_type="text/html", charset="utf-8", headers=headers)


async def health_check(request: web.Request) -> web.Response:
    """Liveness and readiness check probing DB, Redis, and worker heartbeats."""
    from bot.services.system_health import probe_liveness_readiness

    probe = await probe_liveness_readiness(
        session_factory=request.app.get("session_factory"),
        cache=request.app.get("cache"),
    )
    status_code = 200 if probe.get("status") == "ok" else 503
    return web.json_response(probe, status=status_code)


async def metrics_endpoint(request: web.Request) -> web.Response:
    """Prometheus/OpenMetrics text exposition endpoint optionally protected by metrics_token."""
    import hmac

    from bot.services.app_settings import get_store_settings
    from bot.services.system_health import collect_system_health, format_prometheus_metrics
    from bot.web.db import db_session

    session_factory = request.app.get("session_factory")
    if session_factory is None:
        return web.Response(text="# Service unavailable\n", status=503)

    async with db_session(request) as session:
        store_settings = await get_store_settings(session)
        expected_token = str(getattr(store_settings, "metrics_token", "") or "").strip()
        if not expected_token:
            if not request.app.get("is_dev", False):
                return web.json_response(
                    {"ok": False, "error": "Forbidden: metrics_token is not configured"},
                    status=403,
                )
        else:
            auth_hdr = str(request.headers.get("Authorization") or "").strip()
            provided = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
            if not provided or not hmac.compare_digest(provided, expected_token):
                return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

        health = await collect_system_health(
            session,
            request.app.get("remnawave"),
            cache=request.app.get("cache"),
            settings=request.app.get("settings"),
            force_refresh=False,
        )

    body = format_prometheus_metrics(health)
    return web.Response(
        text=body,
        content_type="text/plain",
        charset="utf-8",
    )


async def serve_dist_asset(request: web.Request) -> web.StreamResponse:
    """Serve precompressed Brotli (.br) or Gzip (.gz) frontend dist JS/CSS bundles cleanly."""
    filename = request.match_info.get("filename", "")
    if not filename or Path(filename).name != filename or not filename.endswith((".min.js", ".min.css")):
        return web.Response(text="Not found", status=404)

    dist_dir = (STATIC_DIR / "js" / "dist").resolve()
    target = (dist_dir / filename).resolve()
    if not target.is_relative_to(dist_dir) or not target.is_file():
        return web.Response(text="Not found", status=404)

    ctype = "application/javascript; charset=utf-8" if filename.endswith(".js") else "text/css; charset=utf-8"
    accept_enc = request.headers.get("Accept-Encoding", "").lower()

    for enc_name, enc_suffix in (("br", ".br"), ("gzip", ".gz")):
        if enc_name in accept_enc:
            encoded_file = dist_dir / f"{filename}{enc_suffix}"
            if encoded_file.is_file():
                resp = web.FileResponse(
                    encoded_file,
                    headers={
                        "Content-Type": ctype,
                        "Content-Encoding": enc_name,
                        "Vary": "Accept-Encoding",
                    },
                )
                return resp

    return web.FileResponse(target, headers={"Content-Type": ctype, "Vary": "Accept-Encoding"})


async def serve_media_upload(request: web.Request) -> web.StreamResponse:
    """Serve persisted user/admin uploaded media; stream large files or Range requests via FileResponse."""
    import asyncio

    filename = request.match_info.get("filename", "")
    if not filename or Path(filename).name != filename or filename.startswith("."):
        return web.Response(text="Not found", status=404)
    ext = Path(filename).suffix.lstrip(".").lower()
    content_type = _UPLOAD_CONTENT_TYPES.get(ext)
    if not content_type:
        return web.Response(text="Not found", status=404)

    base_dir = Path(request.app.get("uploads_dir") or UPLOADS_DIR).resolve()
    target = (base_dir / filename).resolve()
    if not target.is_relative_to(base_dir) or not target.is_file():
        return web.Response(text="Not found", status=404)

    base_headers = {
        "Cache-Control": "public, max-age=86400",
        "X-Content-Type-Options": "nosniff",
    }
    file_size = await asyncio.to_thread(lambda: target.stat().st_size)
    if file_size > 262_144 or request.headers.get("Range"):
        return web.FileResponse(target, headers={"Content-Type": content_type, **base_headers})

    data = await asyncio.to_thread(target.read_bytes)
    return web.Response(body=data, content_type=content_type, headers=base_headers)


def build_bridge_asset_tags(is_dev: bool = False) -> str:
    """Return versioned external stylesheet and script tags for lightweight HTML bridge pages."""
    version = get_static_asset_version(is_dev=is_dev)
    js_path = "/static/js/bridge.js"
    if not is_dev and (STATIC_DIR / "js" / "dist" / "bridge.min.js").is_file():
        js_path = "/static/js/dist/bridge.min.js"
    return (
        f'<link rel="stylesheet" href="/static/css/bridge.css?v={version}">\n'
        f'  <script src="{js_path}?v={version}" defer></script>'
    )


async def serve_open_client(request: web.Request) -> web.Response:
    """Serve a smart OS-detecting bridge page to launch VPN clients from Telegram/Bot."""
    from urllib.parse import quote

    scheme = request.query.get("scheme", "").strip()
    name = request.query.get("name", "").strip()
    sub_url = request.query.get("url", "").strip()
    ua = request.headers.get("User-Agent", "").lower()

    if sub_url and not sub_url.lower().startswith(("http://", "https://")):
        sub_url = ""

    if not scheme and sub_url:
        encoded_sub = quote(sub_url, safe="")
        if "iphone" in ua or "ipad" in ua or "macintosh" in ua or "darwin" in ua:
            scheme = f"streisand://import/{sub_url}"
            name = name or "Streisand (iOS / macOS)"
        elif "android" in ua:
            scheme = f"v2rayng://install-config?url={encoded_sub}"
            name = name or "v2rayNG (Android)"
        else:
            scheme = f"hiddify://install-config?url={encoded_sub}"
            name = name or "Hiddify (Desktop / Multi-OS)"

    name = name or "نرم‌افزار"

    safe_schemes = (
        "v2rayng://",
        "hiddify://",
        "happ://",
        "incy://",
        "streisand://",
        "v2box://",
        "sing-box://",
        "onexray://",
        "karing://",
        "v2raytun://",
        "clash://",
        "shadowrocket://",
        "sub://",
        "flclash://",
        "dodoapp://",
    )
    if not any(scheme.lower().startswith(s) for s in safe_schemes):
        return web.Response(text="طرح‌واره نامعتبر است.", status=400)

    is_dev = bool(request.app.get("is_dev", False)) if getattr(request, "app", None) is not None else False
    asset_tags = build_bridge_asset_tags(is_dev=is_dev)
    safe_scheme = html.escape(scheme)
    safe_name = html.escape(name)
    safe_sub_url = html.escape(sub_url)

    html_content = f"""<!DOCTYPE html>
<html lang="fa" dir="rtl">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>اتصال به {safe_name}</title>
  {asset_tags}
</head>
<body data-auto-open-url="{safe_scheme}" data-auto-open-delay="0">
  <div class="card">
    <div class="bridge-icon">🚀</div>
    <h2 class="bridge-title">در حال انتقال به {safe_name}...</h2>
    <p class="bridge-desc">
      در صورت باز نشدن خودکار برنامه، دکمه زیر را لمس نمایید یا از گزینه کپی لینک استفاده کنید.
    </p>
    <a href="{safe_scheme}" class="btn btn-primary" id="launchBtn">باز کردن برنامه {safe_name}</a>
    <button type="button" class="btn btn-secondary" id="copyBtn" data-copy-text="{safe_sub_url}" data-copied-msg="لینک اشتراک با موفقیت کپی شد.">📋 کپی لینک اشتراک</button>
    <p class="hint">
      اگر برنامه روی دستگاه شما نصب نیست، ابتدا آن را نصب کرده و سپس اشتراک را ایمپورت کنید.
    </p>
  </div>
</body>
</html>"""
    return web.Response(text=html_content, content_type="text/html", charset="utf-8")


@web.middleware
async def global_error_middleware(request: web.Request, handler):
    """Catch unhandled exceptions and 500 errors in TMA web routes and report them to the admin topic."""
    async def _track_5xx_spike(status_code: int) -> None:
        try:
            from bot.services.system_health import record_api_error_spike
            await record_api_error_spike(
                request.app.get("bot"),
                request.app.get("session_factory"),
                request.app.get("cache"),
                status_code=status_code,
                path=request.path,
            )
        except Exception:
            pass

    try:
        response = await handler(request)
        if isinstance(response, web.Response) and response.status >= 500 and request.path.startswith("/api/"):
            await _track_5xx_spike(response.status)
            try:
                from bot.services.error_reporter import report_error
                bot = request.app.get("bot")
                session_factory = request.app.get("session_factory")
                if bot and session_factory:
                    user_id = None
                    if "user" in request and isinstance(request["user"], dict):
                        user_id = request["user"].get("id")
                    elif "user_auth" in request and isinstance(request["user_auth"], dict):
                        user_id = request["user_auth"].get("id")
                    elif "user_id" in request:
                        user_id = request["user_id"]
                    resp_body = response.text[:300] if hasattr(response, "text") and response.text else "HTTP 500 Internal Error"
                    await report_error(
                        bot,
                        session_factory,
                        exc=f"HTTPResponseError({response.status}): {resp_body}",
                        context=f"WEB {request.method} {request.path}",
                        user_id=user_id,
                    )
            except Exception as rep_err:
                logger.warning("Failed to dispatch web status error to topic: %s", rep_err)
        return response
    except web.HTTPException as http_exc:
        if http_exc.status >= 500 and request.path.startswith("/api/"):
            try:
                from bot.services.error_reporter import report_error
                bot = request.app.get("bot")
                session_factory = request.app.get("session_factory")
                if bot and session_factory:
                    user_id = None
                    if "user" in request and isinstance(request["user"], dict):
                        user_id = request["user"].get("id")
                    elif "user_auth" in request and isinstance(request["user_auth"], dict):
                        user_id = request["user_auth"].get("id")
                    elif "user_id" in request:
                        user_id = request["user_id"]
                    await report_error(
                        bot,
                        session_factory,
                        exc=http_exc,
                        context=f"WEB {request.method} {request.path} [{http_exc.status}]",
                        user_id=user_id,
                    )
            except Exception as rep_err:
                logger.warning("Failed to dispatch HTTPException to topic: %s", rep_err)
        raise
    except Exception as exc:
        if isinstance(exc, (ConnectionResetError, BrokenPipeError)) or (
            isinstance(exc, ConnectionError) and "Connection lost" in str(exc)
        ):
            logger.debug("Client disconnected during %s %s: %s", request.method, request.path, exc)
            return web.Response(status=499)
        logger.exception("Unhandled TMA web error on %s %s: %s", request.method, request.path, exc)
        if request.path.startswith("/api/"):
            await _track_5xx_spike(500)
            try:
                from bot.services.error_reporter import report_error
                bot = request.app.get("bot")
                session_factory = request.app.get("session_factory")
                if bot and session_factory:
                    user_id = None
                    if "user" in request and isinstance(request["user"], dict):
                        user_id = request["user"].get("id")
                    elif "user_auth" in request and isinstance(request["user_auth"], dict):
                        user_id = request["user_auth"].get("id")
                    elif "user_id" in request:
                        user_id = request["user_id"]
                    await report_error(
                        bot,
                        session_factory,
                        exc,
                        context=f"WEB {request.method} {request.path}",
                        user_id=user_id,
                    )
            except Exception as rep_err:
                logger.warning("Failed to dispatch web error to topic: %s", rep_err)
        return web.json_response(
            {"ok": False, "error": "خطای داخلی سرور رخ داد.", "code": "internal_error"},
            status=500,
        )


topic_error_middleware = global_error_middleware


def create_web_app(
    bot,
    session_factory,
    remnawave,
    settings,
    redis_client=None,
    is_dev: bool = False,
    cache=None,
    dp=None,
) -> web.Application:
    app = web.Application(
        middlewares=[cors_and_security_middleware, global_error_middleware, api_rate_limit_middleware, api_ban_check_middleware, api_rbac_middleware],
        client_max_size=32 * 1024 * 1024,
    )

    # Injected dependencies
    app["bot"] = bot
    app["session_factory"] = session_factory
    app["remnawave"] = remnawave
    app["settings"] = settings
    app["bot_token"] = settings.BOT_TOKEN
    app["admin_ids"] = settings.ADMIN_IDS
    app["is_dev"] = is_dev
    app["cache"] = cache if cache is not None else FastCache(redis_client=redis_client)

    # UI routes
    app.router.add_get("/", serve_app_html)
    app.router.add_get("/app", serve_app_html)
    app.router.add_get("/admin", serve_admin_html)
    app.router.add_get("/partials/{scope}/{name}", serve_html_partial)
    app.router.add_get("/health", health_check)
    app.router.add_get("/metrics", metrics_endpoint)
    app.router.add_get("/open-client", serve_open_client)
    app.router.add_get("/tonconnect-manifest.json", routes_user.get_tonconnect_manifest)

    # Static & persisted uploaded media files
    if STATIC_DIR.exists():
        app.router.add_get("/static/js/dist/{filename}", serve_dist_asset)
        app.router.add_static("/static", str(STATIC_DIR), append_version=True)
    app.router.add_get("/media/uploads/{filename}", serve_media_upload)

    # User APIs
    from bot.web.auth import post_auth_session
    app.router.add_post("/api/auth/session", post_auth_session)
    app.router.add_get("/api/user/me", routes_user.get_user_me)
    app.router.add_get("/api/user/transactions", routes_user.get_user_transactions)
    app.router.add_get("/api/user/leaderboard", routes_user.get_user_leaderboard)
    app.router.add_get("/api/user/avatar", routes_user.get_user_avatar)
    app.router.add_get("/api/user/qr", routes_user.get_qr_code)
    app.router.add_get("/api/qr", routes_user.get_qr_code)
    app.router.add_get("/api/user/topup_info", routes_user.get_user_topup_info)
    app.router.add_post("/api/user/topup/card", routes_user.post_user_topup_card)
    app.router.add_post("/api/user/topup/card-auto/create", routes_user.post_user_topup_card_auto_create)
    app.router.add_get("/api/user/topup/card-auto/status", routes_user.get_user_topup_card_auto_status)
    app.router.add_post("/api/user/topup/card-auto/cancel", routes_user.post_user_topup_card_auto_cancel)
    app.router.add_post("/api/webhooks/sms", routes_user.post_webhook_sms)
    from bot.services.remnawave_webhook import post_webhook_remnawave
    raw_rw_path = getattr(settings, "REMNAWAVE_WEBHOOK_PATH", None)
    rw_webhook_path = (
        raw_rw_path.strip()
        if isinstance(raw_rw_path, str) and raw_rw_path.strip()
        else "/api/webhooks/remnawave"
    )
    if not rw_webhook_path.startswith("/"):
        rw_webhook_path = "/" + rw_webhook_path
    app.router.add_post(rw_webhook_path, post_webhook_remnawave)
    raw_update_mode = getattr(settings, "BOT_UPDATE_MODE", "polling")
    if dp is not None and isinstance(raw_update_mode, str) and raw_update_mode.strip().lower() == "webhook":
        from aiogram.webhook.aiohttp_server import SimpleRequestHandler

        raw_tg_path = getattr(settings, "TELEGRAM_WEBHOOK_PATH", None)
        tg_webhook_path = (
            raw_tg_path.strip()
            if isinstance(raw_tg_path, str) and raw_tg_path.strip()
            else "/webhook/telegram"
        )
        if not tg_webhook_path.startswith("/"):
            tg_webhook_path = "/" + tg_webhook_path
        raw_tg_secret = getattr(settings, "resolved_telegram_webhook_secret", None)
        tg_webhook_secret = raw_tg_secret if isinstance(raw_tg_secret, str) and raw_tg_secret else None
        SimpleRequestHandler(
            dispatcher=dp,
            bot=bot,
            handle_in_background=True,
            secret_token=tg_webhook_secret,
        ).register(app, path=tg_webhook_path)
        logger.info("Registered Telegram Bot Webhook route at %s", tg_webhook_path)
    app.router.add_get("/api/user/topup/crypto/active", routes_user.get_user_topup_crypto_active)
    app.router.add_post("/api/user/topup/crypto", routes_user.post_user_topup_crypto)
    app.router.add_post("/api/user/topup/crypto/cancel", routes_user.post_user_topup_crypto_cancel)
    app.router.add_post("/api/user/topup/crypto/check", routes_user.post_user_topup_crypto_check)
    app.router.add_post("/api/user/topup/crypto/tonconnect_submit", routes_user.post_user_topup_tonconnect_submit)
    app.router.add_get("/api/user/topup/ton/wallets", routes_user.get_user_topup_ton_wallets)
    app.router.add_post("/api/user/topup/trx", routes_user.post_user_topup_trx)
    app.router.add_post("/api/user/topup/trx/verify", routes_user.post_user_topup_trx_verify)
    app.router.add_post("/api/user/topup/pol", routes_user.post_user_topup_pol)
    app.router.add_post("/api/user/topup/pol/verify", routes_user.post_user_topup_pol_verify)
    app.router.add_post("/api/user/topup/bnb", routes_user.post_user_topup_bnb)
    app.router.add_post("/api/user/topup/bnb/verify", routes_user.post_user_topup_bnb_verify)
    app.router.add_post("/api/user/topup/doge", routes_user.post_user_topup_doge)
    app.router.add_post("/api/user/topup/doge/verify", routes_user.post_user_topup_doge_verify)
    app.router.add_post("/api/user/topup/sol", routes_user.post_user_topup_sol)
    app.router.add_post("/api/user/topup/sol/verify", routes_user.post_user_topup_sol_verify)
    app.router.add_post("/api/user/topup/xrp", routes_user.post_user_topup_xrp)
    app.router.add_post("/api/user/topup/xrp/verify", routes_user.post_user_topup_xrp_verify)
    app.router.add_post("/api/user/topup/xlm", routes_user.post_user_topup_xlm)
    app.router.add_post("/api/user/topup/xlm/verify", routes_user.post_user_topup_xlm_verify)
    app.router.add_get("/api/user/topup/trx/redirect", routes_user.get_user_topup_trx_redirect)
    app.router.add_post("/api/user/topup/stars", routes_user.post_user_topup_stars)
    app.router.add_post("/api/user/validate_coupon", routes_user.post_user_validate_coupon)
    app.router.add_post("/api/user/wallet/redeem", routes_user.post_user_redeem_voucher)
    app.router.add_post("/api/user/wallet/redeem-voucher", routes_user.post_user_redeem_voucher)
    app.router.add_post("/api/user/auto-renew", routes_user.post_user_auto_renew)
    app.router.add_post("/api/user/purchase", routes_user.post_user_purchase)
    app.router.add_post("/api/user/settings", routes_user.post_user_settings)
    app.router.add_post("/api/user/set_birthday", routes_user.post_user_set_birthday)
    app.router.add_post("/api/user/set_email", routes_user.post_user_set_email)
    app.router.add_post("/api/user/reseller/brand", routes_user.post_user_reseller_brand)
    app.router.add_post("/api/user/spin", routes_user.post_user_spin)
    app.router.add_post("/api/user/easter-egg", routes_user.post_user_easter_egg)
    app.router.add_post("/api/user/profile-completion/claim", routes_user.post_user_profile_completion_reward)
    app.router.add_post("/api/user/revoke_sub", routes_user.post_user_revoke_sub)
    app.router.add_post("/api/user/kill_device", routes_user.post_user_kill_device)
    app.router.add_get("/api/user/nodes", routes_user.get_user_nodes)
    app.router.add_get("/api/user/ip_info", routes_user.get_user_ip_info)
    app.router.add_get("/api/user/privacy-check", routes_user.get_user_privacy_check)
    app.router.add_get("/api/user/privacy-check/dns/{token}", routes_user.get_user_privacy_dns_result)
    app.router.add_get("/api/user/support/messages", routes_user.get_user_support_messages)
    app.router.add_post("/api/user/support/messages", routes_user.post_user_support_message)
    app.router.add_get("/api/user/subscription/configs", routes_user.get_user_subscription_configs)
    app.router.add_get("/api/user/speedtest/ping", routes_user.get_user_speedtest_ping)
    app.router.add_get("/api/user/speedtest/payload", routes_user.get_user_speedtest_payload)
    app.router.add_post("/api/user/speedtest/upload", routes_user.post_user_speedtest_upload)
    app.router.add_post("/api/user/gift/create", routes_user.post_user_create_gift)
    app.router.add_post("/api/user/gift/claim", routes_user.post_user_claim_gift)
    app.router.add_get("/api/user/gifts", routes_user.get_user_gifts_history)
    app.router.add_post("/api/user/quests/event", routes_user.post_user_quest_event)
    app.router.add_post("/api/user/quests/claim", routes_user.post_user_quest_claim)
    app.router.add_get("/api/user/giveaways", routes_user.get_user_giveaways)
    app.router.add_post("/api/user/giveaways/join", routes_user.post_user_giveaway_join)
    app.router.add_post("/api/user/traffic/transfer", routes_user.post_user_traffic_transfer)
    app.router.add_post("/api/user/pay-link/create", routes_user.post_user_pay_link_create)
    app.router.add_get("/api/user/pay-links", routes_user.get_user_pay_links)
    app.router.add_get("/api/user/pay-link/{code}", routes_user.get_user_pay_link_info)
    app.router.add_post("/api/user/pay-link/pay", routes_user.post_user_pay_link_pay)
    app.router.add_post("/api/user/pay-link/cancel", routes_user.post_user_pay_link_cancel)
    app.router.add_post("/api/user/theme", routes_user.post_user_set_theme)
    app.router.add_post("/api/user/wallet/transfer", routes_user.post_user_wallet_transfer)
    app.router.add_post("/api/user/red-packet/create", routes_user.post_user_red_packet_create)
    app.router.add_post("/api/user/red-packet/claim", routes_user.post_user_red_packet_claim)
    app.router.add_post("/api/user/red-packet/refund", routes_user.post_user_red_packet_refund)
    app.router.add_get("/api/user/red-packets", routes_user.get_user_red_packets_history)
    app.router.add_post("/api/user/custom-plan/calculate", routes_user.post_user_custom_plan_calculate)
    app.router.add_post("/api/user/custom-plan/purchase", routes_user.post_user_custom_plan_purchase)
    app.router.add_get("/api/user/invoice/{order_id}", routes_user.get_user_invoice)
    app.router.add_post("/api/user/invoice/{order_id}/send-telegram", routes_user.post_user_send_invoice_telegram)

    # Admin APIs
    app.router.add_get("/api/admin/overview", routes_admin.get_admin_overview)
    app.router.add_get("/api/admin/users", routes_admin.get_admin_users)
    app.router.add_post("/api/admin/users/create", routes_admin.post_admin_create_user)
    app.router.add_post("/api/admin/user/create", routes_admin.post_admin_create_user)
    app.router.add_get("/api/admin/user/check_username", routes_admin.get_admin_check_username)
    app.router.add_get("/api/admin/internal-squads", routes_admin.get_admin_internal_squads)
    app.router.add_post("/api/admin/user/modify", routes_admin.post_admin_modify_user)
    app.router.add_post("/api/admin/user/wallet", routes_admin.post_admin_user_wallet)
    app.router.add_post("/api/admin/user/revoke_sub", routes_admin.post_admin_user_revoke_sub)
    app.router.add_get("/api/admin/user/hwid_devices", routes_admin.get_admin_user_hwid_devices)
    app.router.add_get("/api/admin/user/sessions", routes_admin.get_admin_user_sessions)
    app.router.add_get("/api/admin/user/referrals", routes_admin.get_admin_user_referrals)
    app.router.add_get("/api/admin/user/wallet-history", routes_admin.get_admin_user_wallet_history)
    app.router.add_get("/api/admin/user/srh", routes_admin.get_admin_user_srh)
    app.router.add_get("/api/admin/sessions-explorer", routes_admin.get_admin_sessions_explorer)
    app.router.add_post("/api/admin/users/bulk-action", routes_admin.post_admin_users_bulk_action)
    app.router.add_post("/api/admin/user/delete_hwid", routes_admin.post_admin_user_delete_hwid)
    app.router.add_post("/api/admin/user/kill_sessions", routes_admin.post_admin_kill_sessions)
    app.router.add_post("/api/admin/user/toggle_ban", routes_admin.post_admin_toggle_ban)
    app.router.add_post("/api/admin/user/delete", routes_admin.post_admin_user_delete)
    app.router.add_post("/api/admin/user/profile", routes_admin.post_admin_update_user_profile)
    app.router.add_post("/api/admin/ticket/reply", routes_admin.post_admin_reply_ticket)
    app.router.add_get("/api/admin/tickets/threads", routes_admin.get_admin_ticket_threads)
    app.router.add_get("/api/admin/tickets/messages", routes_admin.get_admin_ticket_messages)
    app.router.add_post("/api/admin/broadcast", routes_admin.post_admin_broadcast)
    app.router.add_get("/api/admin/broadcast/status", routes_admin.get_admin_broadcast_status)
    app.router.add_post("/api/admin/user/reset_trial", routes_admin.post_admin_reset_trial)
    app.router.add_get("/api/admin/plans", routes_admin.get_admin_plans)
    app.router.add_get("/api/admin/remnawave/squads", routes_admin.get_admin_remnawave_squads)
    app.router.add_post("/api/admin/plan/save", routes_admin.post_admin_plan_save)
    app.router.add_post("/api/admin/plan/reorder", routes_admin.post_admin_plan_reorder)
    app.router.add_post("/api/admin/plan/toggle", routes_admin.post_admin_plan_toggle)
    app.router.add_post("/api/admin/plan/bulk-toggle", routes_admin.post_admin_plans_bulk_toggle)
    app.router.add_post("/api/admin/plan/delete", routes_admin.post_admin_plan_delete)
    app.router.add_get("/api/admin/coupons", routes_admin.get_admin_coupons)
    app.router.add_get("/api/admin/coupons/{id}/usages", routes_admin.get_admin_coupon_usages)
    app.router.add_post("/api/admin/coupon/save", routes_admin.post_admin_coupon_save)
    app.router.add_post("/api/admin/coupon/toggle", routes_admin.post_admin_coupon_toggle)
    app.router.add_post("/api/admin/coupon/delete", routes_admin.post_admin_coupon_delete)
    app.router.add_post("/api/admin/coupons/batch-generate", routes_admin.post_admin_batch_vouchers)
    app.router.add_get("/api/admin/topups", routes_admin.get_admin_topups)
    app.router.add_get("/api/admin/accounting/export.csv", routes_admin.get_admin_accounting_export_csv)
    app.router.add_get("/api/admin/topup/photo", routes_admin.get_admin_topup_photo)
    app.router.add_post("/api/admin/topup/action", routes_admin.post_admin_topup_action)
    app.router.add_post("/api/admin/crypto/verify-tx", routes_admin.post_admin_verify_crypto_tx)
    app.router.add_get("/api/admin/crypto/rates", routes_admin.get_admin_crypto_rates)
    app.router.add_get("/api/admin/settings", routes_admin.get_admin_settings)
    app.router.add_post("/api/admin/settings", routes_admin.post_admin_settings)
    app.router.add_post("/api/admin/settings/test-topic", routes_admin.post_admin_test_topic)
    app.router.add_post("/api/admin/settings/upload-logo", routes_admin.post_admin_upload_store_logo)
    app.router.add_post("/api/admin/media/upload", routes_admin.post_admin_upload_media)
    app.router.add_post("/api/admin/media/delete", routes_admin.post_admin_delete_media)
    app.router.add_post("/api/admin/client-error", routes_admin.post_admin_report_client_error)
    app.router.add_get("/api/admin/campaigns", routes_admin.get_admin_campaigns)
    app.router.add_post("/api/admin/campaigns", routes_admin.post_admin_campaign_create)
    app.router.add_post("/api/admin/campaign/create", routes_admin.post_admin_campaign_create)
    app.router.add_post("/api/admin/campaigns/delete", routes_admin.post_admin_campaign_delete)
    app.router.add_post("/api/admin/campaign/delete", routes_admin.post_admin_campaign_delete)
    app.router.add_get("/api/admin/campaigns/giveaways", routes_admin.get_admin_giveaways)
    app.router.add_post("/api/admin/campaigns/giveaways/create", routes_admin.post_admin_giveaway_create)
    app.router.add_post("/api/admin/campaigns/giveaways/draw", routes_admin.post_admin_giveaway_draw)
    app.router.add_post("/api/admin/campaigns/giveaways/cancel", routes_admin.post_admin_giveaway_cancel)
    app.router.add_post("/api/admin/campaigns/giveaways/delete", routes_admin.post_admin_giveaway_delete)
    app.router.add_get("/api/admin/infra/billing", routes_admin.get_admin_infra_billing)
    app.router.add_get("/api/admin/infra/providers", routes_admin.get_admin_infra_providers)
    app.router.add_get("/api/admin/system-health", routes_admin.get_admin_system_health)
    app.router.add_get("/api/admin/logs", routes_admin.get_admin_logs)
    app.router.add_post("/api/admin/backup/preview", routes_admin.post_admin_backup_preview)
    app.router.add_post("/api/admin/backup/restore", routes_admin.post_admin_backup_restore)
    app.router.add_post("/api/admin/reconcile/run", routes_admin.post_admin_reconcile_run)
    app.router.add_post("/api/admin/infra/node-cost", routes_admin.post_admin_node_cost)
    app.router.add_post("/api/admin/infra/node/restart", routes_admin.post_admin_node_restart)
    app.router.add_get("/api/admin/infra/node/keygen", routes_admin.get_admin_node_keygen)
    app.router.add_post("/api/admin/infra/node/create", routes_admin.post_admin_node_create)
    app.router.add_post("/api/admin/infra/node/delete", routes_admin.post_admin_node_delete)
    app.router.add_post("/api/admin/infra/node/action", routes_admin.post_admin_panel_node_action)
    app.router.add_post("/api/admin/infra/providers/save", routes_admin.post_admin_infra_provider_save)
    app.router.add_post("/api/admin/infra/providers/delete", routes_admin.post_admin_infra_provider_delete)
    app.router.add_post("/api/admin/infra/node/sync", routes_admin.post_admin_infra_node_sync)
    app.router.add_post("/api/admin/infra/bills/create", routes_admin.post_admin_infra_bill_create)
    app.router.add_post("/api/admin/infra/bills/delete", routes_admin.post_admin_infra_bill_delete)
    app.router.add_get("/api/admin/panel/control", routes_admin.get_admin_panel_control)
    app.router.add_get("/api/admin/panel/users", routes_admin.get_admin_panel_users_search)
    app.router.add_post("/api/admin/panel/hosts/save", routes_admin.post_admin_panel_host_save)
    app.router.add_post("/api/admin/panel/hosts/bulk", routes_admin.post_admin_panel_hosts_bulk)
    app.router.add_post("/api/admin/panel/config-profiles/save", routes_admin.post_admin_panel_config_profile_save)
    app.router.add_post("/api/admin/panel/config-profiles/delete", routes_admin.post_admin_panel_config_profile_delete)
    app.router.add_post("/api/admin/panel/snippets/save", routes_admin.post_admin_panel_snippet_save)
    app.router.add_post("/api/admin/panel/snippets/delete", routes_admin.post_admin_panel_snippet_delete)
    app.router.add_post("/api/admin/panel/subscription-settings", routes_admin.post_admin_panel_subscription_settings)
    app.router.add_post("/api/admin/panel/external-squads/save", routes_admin.post_admin_panel_external_squad_save)
    app.router.add_post("/api/admin/panel/external-squads/delete", routes_admin.post_admin_panel_external_squad_delete)
    app.router.add_post("/api/admin/panel/external-squads/users", routes_admin.post_admin_panel_external_squad_users)
    app.router.add_post("/api/admin/panel/internal-squads/save", routes_admin.post_admin_panel_internal_squad_save)
    app.router.add_post("/api/admin/panel/internal-squads/delete", routes_admin.post_admin_panel_internal_squad_delete)
    app.router.add_post("/api/admin/panel/internal-squads/users", routes_admin.post_admin_panel_internal_squad_users)
    app.router.add_post("/api/admin/panel/tokens/create", routes_admin.post_admin_panel_token_create)
    app.router.add_post("/api/admin/panel/tokens/delete", routes_admin.post_admin_panel_token_delete)
    app.router.add_get("/api/admin/infra/ssl-health", routes_admin.get_admin_ssl_health)
    app.router.add_post("/api/admin/infra/ssl-check", routes_admin.post_admin_ssl_check)
    app.router.add_post("/api/admin/infra/ssl-domains/add", routes_admin.post_admin_add_ssl_domain)
    app.router.add_post("/api/admin/infra/ssl-domains/delete", routes_admin.post_admin_delete_ssl_domain)
    app.router.add_get("/api/admin/infra/github-releases", routes_admin.get_admin_github_releases)
    app.router.add_get("/api/admin/tools/check-host", routes_admin.get_admin_tools_check_host)
    app.router.add_post("/api/admin/tools/check-host", routes_admin.get_admin_tools_check_host)
    app.router.add_get("/api/admin/tools/asn-prefixes", routes_admin.get_admin_tools_asn_prefixes)

    # Pre-warm static asset version hash once at startup & close shared HTTP pool on shutdown
    get_static_asset_version(is_dev=is_dev)

    async def _cleanup_shared_http(_app: web.Application) -> None:
        from bot.services.http_client import close_http_sessions
        await close_http_sessions()

    app.on_cleanup.append(_cleanup_shared_http)
    return app


async def start_web_server(
    app: web.Application, host: str = "127.0.0.1", port: int = 8080
) -> web.AppRunner:
    """Start the aiohttp web server runner asynchronously."""
    access_logger = logging.getLogger("aiohttp.access")
    if not app.get("is_dev", False):
        access_logger.setLevel(logging.WARNING)
    runner = web.AppRunner(app, access_log=access_logger)
    await runner.setup()
    site = web.TCPSite(runner, host, port)
    await site.start()
    logger.info("🚀 TMA Web Server started at http://%s:%d", host, port)
    return runner
