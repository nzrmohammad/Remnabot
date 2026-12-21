from bot.web.user_common import db_session, require_user, resolve_tma_lang

"""TMA User Nodes, IP telemetry, Settings, and Avatar endpoints."""
import hashlib
import ipaddress
import logging

from aiohttp import web

from bot.db.repositories.user_repo import UserRepository
from bot.web.auth import get_authenticated_user, get_client_ip
from bot.web.cache import FastCache

logger = logging.getLogger(__name__)

ALLOWED_AVATAR_ORIGINS = (
    "https://t.me/",
    "https://cdn",
    "https://cdn.telegram.org/",
    "https://telesco.pe/",
    "https://api.telegram.org/",
    "https://cdn-telegram.org/",
    "https://telegram.org/",
)


async def get_user_nodes(request: web.Request) -> web.Response:
    """Return active cluster nodes for the network ping/health checker."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err
    req_lang = resolve_tma_lang(request)
    is_en = req_lang == "en"
    remnawave = request.app["remnawave"]
    cache: FastCache = request.app["cache"]
    cache_key = f"tma:user:{int(user_auth['id'])}:nodes"
    lang_cache_key = cache_key if req_lang == "fa" else f"{cache_key}:{req_lang}"

    cached_nodes = await cache.get(lang_cache_key)
    if cached_nodes:
        return web.json_response({"ok": True, "nodes": cached_nodes})

    telegram_id = int(user_auth["id"])
    nodes = await remnawave.get_nodes() or []
    # Resolve user's active squad(s)
    active_squad_ids = set()
    try:
        user_panel_users = await remnawave.get_users_by_telegram_id(telegram_id) or []
        for pu in user_panel_users:
            if str(pu.get("status") or "").upper() == "ACTIVE":
                raw_sqs = (
                    pu.get("activeInternalSquads")
                    or pu.get("internalSquads")
                    or pu.get("activeInternalSquadsUuids")
                    or pu.get("internalSquadsUuids")
                    or []
                )
                for sq in raw_sqs:
                    if isinstance(sq, dict):
                        u = sq.get("uuid") or sq.get("id")
                        if u:
                            active_squad_ids.add(str(u).strip().lower())
                        n_name = sq.get("name")
                        if n_name:
                            active_squad_ids.add(str(n_name).strip().lower())
                    elif isinstance(sq, str):
                        active_squad_ids.add(sq.strip().lower())
    except Exception as sq_err:
        logger.debug("Failed resolving user squads for nodes filter: %s", sq_err)

    cleaned_nodes = []
    for node in nodes:
        if node.get("isDisabled"):
            continue

        # Extract node squads (node-level and inbound-level)
        node_squad_ids = set()
        sqs = node.get("internalSquads") or node.get("squads") or []
        for sq in sqs:
            if isinstance(sq, dict):
                u = sq.get("uuid") or sq.get("id")
                if u:
                    node_squad_ids.add(str(u).strip().lower())
                n_name = sq.get("name")
                if n_name:
                    node_squad_ids.add(str(n_name).strip().lower())
            elif isinstance(sq, str):
                node_squad_ids.add(sq.strip().lower())

        inbounds = node.get("inbounds") or []
        for ib in inbounds:
            if isinstance(ib, dict):
                ib_sqs = ib.get("internalSquads") or ib.get("squads") or []
                for sq in ib_sqs:
                    if isinstance(sq, dict):
                        u = sq.get("uuid") or sq.get("id")
                        if u:
                            node_squad_ids.add(str(u).strip().lower())
                        n_name = sq.get("name")
                        if n_name:
                            node_squad_ids.add(str(n_name).strip().lower())
                    elif isinstance(sq, str):
                        node_squad_ids.add(sq.strip().lower())

        # If user has active squad, filter out nodes from other squads
        if active_squad_ids and node_squad_ids:
            if not (node_squad_ids & active_squad_ids):
                continue

        cleaned_nodes.append({
            "address": node.get("address") or node.get("host") or ("Direct Connection" if is_en else "اتصال مستقیم"),
            "name": node.get("name", "Server"),
            "country_code": node.get("country_code", "EU"),
            "status": "ONLINE" if (node.get("isConnected") and not node.get("isDisabled")) else "OFFLINE",
        })

    await cache.set(lang_cache_key, cleaned_nodes, ttl_seconds=30)
    return web.json_response({"ok": True, "nodes": cleaned_nodes})


def _is_safe_public_ip(ip_str: str) -> bool:
    try:
        ip = ipaddress.ip_address(ip_str)
        return not (ip.is_private or ip.is_loopback or ip.is_reserved or ip.is_link_local)
    except ValueError:
        return False


async def get_user_ip_info(request: web.Request) -> web.Response:
    """Return the client's public IP detected by Nginx/proxy."""
    user, err = require_user(request)
    if err:
        return err
    client_ip = get_client_ip(request)
    return web.json_response({
        "ok": True,
        "ip": client_ip,
        "is_safe": _is_safe_public_ip(client_ip),
    })


async def post_user_settings(request: web.Request) -> web.Response:
    """Save user settings (language, etc.)."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err or web.json_response({"ok": False, "error": "Unauthorized"}, status=401)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    telegram_id = int(user_auth["id"])
    language = body.get("language")
    key = body.get("key")
    value = body.get("value")

    cache: FastCache = request.app["cache"]

    from bot.db.repositories.alert_repo import AlertRepository
    from bot.db.repositories.report_repo import ReportRepository
    from bot.locales.texts import SUPPORTED_LANGS, normalize_lang

    async with db_session(request) as session:
        user_repo = UserRepository(session)
        user = await user_repo.get_or_create(telegram_id, user_auth.get("username"))
        if isinstance(language, str) and language.strip():
            norm_req_lang = normalize_lang(language)
            if norm_req_lang in SUPPORTED_LANGS:
                user.language = norm_req_lang

        rep_repo = ReportRepository(session)
        rep_settings = await rep_repo.get_settings(telegram_id)
        alert_repo = AlertRepository(session)
        alert_settings = await alert_repo.get_settings(telegram_id)

        # 1. Direct fields in JSON body
        if "nightly" in body:
            rep_settings.nightly = bool(body["nightly"])
        if "weekly" in body:
            rep_settings.weekly = bool(body["weekly"])
        if "monthly" in body:
            rep_settings.monthly = bool(body["monthly"])
        if "clean_reports" in body:
            rep_settings.clean_reports = bool(body["clean_reports"])
        if isinstance(body.get("clean_scopes"), dict):
            await rep_repo.set_clean_scopes(telegram_id, body["clean_scopes"])
        if "wheel_notify" in body:
            rep_settings.wheel_notify = bool(body["wheel_notify"])
        if "traffic_percent" in body:
            try:
                alert_settings.traffic_percent = max(0, min(99, int(body["traffic_percent"])))
            except (ValueError, TypeError):
                pass
        elif "low_traffic" in body:
            alert_settings.traffic_percent = 80 if body["low_traffic"] else 0

        if "expire_days" in body:
            try:
                alert_settings.expire_days = max(0, min(30, int(body["expire_days"])))
            except (ValueError, TypeError):
                pass
        elif "expire_warning" in body:
            alert_settings.expire_days = 3 if body["expire_warning"] else 0

        from bot.db.repositories.app_setting_repo import AppSettingRepository
        from bot.services.user_preferences import get_user_prefs, update_user_prefs

        pref_repo = AppSettingRepository(session)
        pref_key = f"user_pref:{telegram_id}:auto_renew_shortage_notify"
        if "auto_renew_shortage_notify" in body:
            await pref_repo.set(pref_key, "1" if body["auto_renew_shortage_notify"] else "0")

        ext_pref_keys = (
            "accent_color",
            "surface_style",
            "surface_style_manual",
            "glass_opacity",
            "profile_layout",
            "gauge_mode",
            "gauge_style",
            "unit_format",
            "date_format",
            "haptic_profile",
            "silent_bot_alerts",
            "leaderboard_alias_mode",
            "leaderboard_alias_name",
            "card_invoice_name",
            "account_alerts",
        )
        pref_updates: dict = {k: body[k] for k in ext_pref_keys if k in body}

        # 2. Key-value pair style {key: "...", value: ...}
        if key == "nightly":
            rep_settings.nightly = bool(value)
        elif key == "weekly":
            rep_settings.weekly = bool(value)
        elif key == "monthly":
            rep_settings.monthly = bool(value)
        elif key == "clean_reports":
            rep_settings.clean_reports = bool(value)
        elif key == "clean_scopes" and isinstance(value, dict):
            await rep_repo.set_clean_scopes(telegram_id, value)
        elif isinstance(key, str) and key.startswith("clean_scope_"):
            scope_name = key.removeprefix("clean_scope_")
            await rep_repo.set_clean_scopes(telegram_id, {scope_name: bool(value)})
        elif key == "wheel_notify":
            rep_settings.wheel_notify = bool(value)
        elif key == "low_traffic":
            alert_settings.traffic_percent = 80 if value else 0
        elif key == "expire_warning":
            alert_settings.expire_days = 3 if value else 0
        elif key == "auto_renew_shortage_notify":
            await pref_repo.set(pref_key, "1" if value else "0")
        elif key == "traffic_percent":
            try:
                alert_settings.traffic_percent = max(0, min(99, int(value)))
            except (ValueError, TypeError):
                pass
        elif key == "expire_days":
            try:
                alert_settings.expire_days = max(0, min(30, int(value)))
            except (ValueError, TypeError):
                pass
        elif isinstance(key, str) and key in ext_pref_keys:
            pref_updates[key] = value

        user_prefs_data = (
            await update_user_prefs(session, telegram_id, pref_updates, cache=cache)
            if pref_updates
            else await get_user_prefs(session, telegram_id, cache=cache)
        )

        from bot.services.menu import parse_clean_scopes
        from bot.web.cache import invalidate_user_cache

        ar_shortage_val = await pref_repo.get(pref_key)
        await session.commit()
        await invalidate_user_cache(cache, telegram_id)

        return web.json_response({
            "ok": True,
            "language": normalize_lang(user.language),
            "settings": {
                "nightly": bool(rep_settings.nightly),
                "weekly": bool(rep_settings.weekly),
                "monthly": bool(rep_settings.monthly),
                "clean_reports": bool(rep_settings.clean_reports),
                "clean_scopes": parse_clean_scopes(getattr(rep_settings, "clean_scopes_json", None)),
                "wheel_notify": bool(rep_settings.wheel_notify),
                "low_traffic": bool(alert_settings.traffic_percent > 0),
                "expire_warning": bool(alert_settings.expire_days > 0),
                "traffic_percent": alert_settings.traffic_percent if alert_settings.traffic_percent > 0 else 80,
                "expire_days": alert_settings.expire_days if alert_settings.expire_days > 0 else 3,
                "auto_renew_shortage_notify": (ar_shortage_val != "0"),
                **user_prefs_data,
            },
        })


async def get_user_avatar(request: web.Request) -> web.Response:
    """Fetch user Telegram avatar and stream image bytes with caching, strict authentication and SSRF protection."""
    user_auth = get_authenticated_user(request)
    if not user_auth and not request.app.get("is_dev", False):
        return web.Response(status=401)

    req_user_id = int(user_auth["id"]) if user_auth else 0
    settings = request.app.get("settings")
    admin_ids = (getattr(settings, "ADMIN_IDS", None) if settings else None) or request.app.get("admin_ids", [])
    is_admin = req_user_id in admin_ids

    target_id_param = request.query.get("user_id") or request.query.get("id")
    telegram_id = req_user_id
    if target_id_param:
        try:
            tid = int(target_id_param)
            if tid == req_user_id or is_admin:
                telegram_id = tid
        except ValueError:
            pass

    fallback_url = request.query.get("url")
    if not telegram_id and not fallback_url:
        return web.Response(status=404)

    cors_headers = {
        "Cache-Control": "private, max-age=300, must-revalidate",
    }

    cache = request.app.get("cache")
    fallback_hash = hashlib.sha256(fallback_url.encode("utf-8")).hexdigest()[:32] if fallback_url else ""
    base_key = f"tma:avatar:v3:{telegram_id}" if telegram_id else f"tma:avatar:v3:url:{fallback_hash}"
    cache_key = f"{base_key}:{fallback_hash}" if (telegram_id and fallback_hash) else base_key
    src_track_key = f"tma:avatar:src:{telegram_id}" if telegram_id else ""

    if cache and telegram_id and fallback_hash:
        prev_src = await cache.get(src_track_key)
        if prev_src and prev_src != fallback_hash:
            await cache.delete(base_key)
            await cache.delete(f"{base_key}:{prev_src}")
        await cache.set(src_track_key, fallback_hash, ttl_seconds=86400 * 7)

    if cache:
        cached_bytes = await cache.get(cache_key)
        if cached_bytes == b"EMPTY" and not fallback_url:
            return web.Response(status=404, headers={"Cache-Control": "private, max-age=180"})
        if cached_bytes and cached_bytes != b"EMPTY" and isinstance(cached_bytes, (bytes, bytearray)):
            return web.Response(
                body=cached_bytes,
                content_type="image/jpeg",
                headers=cors_headers,
            )

    bot = request.app.get("bot")
    proxy = (getattr(settings, "IRAN_PROXY", "") or "").strip() or None

    if bot and telegram_id:
        try:
            photos = await bot.get_user_profile_photos(telegram_id, limit=1)
            if photos.total_count > 0 and photos.photos and photos.photos[0]:
                file_id = photos.photos[0][-1].file_id
                tg_file = await bot.get_file(file_id)
                if tg_file and tg_file.file_path:
                    import io
                    stream = io.BytesIO()
                    await bot.download_file(tg_file.file_path, destination=stream)
                    img_bytes = stream.getvalue()
                    if img_bytes:
                        if cache:
                            await cache.set(cache_key, img_bytes, ttl_seconds=900)
                        return web.Response(
                            body=img_bytes,
                            content_type="image/jpeg",
                            headers=cors_headers,
                        )
            else:
                logger.info("User %s has no public Telegram avatar photos (total_count=0)", telegram_id)
        except Exception as exc:
            logger.warning("Failed to fetch avatar for %s via bot: %s", telegram_id, exc)

    # Fallback: strictly validated Telegram avatar URL (reachable even if bot cannot see hidden profile photo)
    def _is_safe_tg_avatar_url(raw_url: str) -> bool:
        from urllib.parse import urlparse
        parsed_url = urlparse(raw_url)
        scheme = (parsed_url.scheme or "").lower()
        host = (parsed_url.hostname or "").lower()
        allowed_hosts = ("telegram.org", "t.me", "telesco.pe", "telegram-cdn.org", "cdn-telegram.org")
        allowed_suffixes = tuple(f".{h}" for h in allowed_hosts)
        return scheme in ("http", "https") and (
            host in allowed_hosts or any(host.endswith(s) for s in allowed_suffixes)
        )

    if fallback_url and _is_safe_tg_avatar_url(fallback_url):
        from urllib.parse import urljoin
        try:
            import aiohttp

            from bot.services.http_client import shared_http_session
            custom_headers = {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            }
            async with shared_http_session(headers=custom_headers) as client:
                cur_url = fallback_url
                for _ in range(3):
                    async with client.get(
                        cur_url,
                        headers=custom_headers,
                        timeout=aiohttp.ClientTimeout(total=5, connect=2.0),
                        proxy=proxy,
                        allow_redirects=False,
                    ) as resp:
                        if resp.status in (301, 302, 303, 307, 308):
                            loc = resp.headers.get("Location", "")
                            next_url = urljoin(cur_url, loc) if loc else ""
                            if next_url and _is_safe_tg_avatar_url(next_url):
                                cur_url = next_url
                                continue
                            break
                        ctype = (resp.headers.get("Content-Type") or "image/jpeg").lower()
                        content_len = resp.headers.get("Content-Length")
                        max_avatar_bytes = 5 * 1024 * 1024
                        if content_len and content_len.isdigit() and int(content_len) > max_avatar_bytes:
                            break
                        if resp.status == 200 and ctype.startswith("image/") and "svg" not in ctype:
                            img_bytes = await resp.content.read(max_avatar_bytes + 1)
                            if img_bytes and len(img_bytes) <= max_avatar_bytes:
                                if cache:
                                    await cache.set(cache_key, img_bytes, ttl_seconds=900)
                                return web.Response(
                                    body=img_bytes,
                                    content_type=ctype,
                                    headers=cors_headers,
                                )
                        break
        except Exception as exc:
            logger.warning("Failed to proxy fallback avatar for %s: %s", telegram_id or 'unknown', exc)

    if cache and telegram_id:
        await cache.set(cache_key, b"EMPTY", ttl_seconds=180)
    return web.Response(status=404, headers={"Cache-Control": "private, max-age=180"})


async def get_qr_code(request: web.Request) -> web.Response:
    """Generate self-hosted QR code image for authenticated users or signed URLs."""
    from bot.web.auth import get_authenticated_user, verify_qr_token

    text = (request.query.get("text") or "").strip()
    if not text or len(text) > 4096:
        return web.Response(status=400, text="Invalid or missing text parameter")

    # QR Code v40 byte capacity: ERROR_CORRECT_M <= 2331 bytes, ERROR_CORRECT_L <= 2953 bytes
    text_bytes = len(text.encode("utf-8"))
    if text_bytes > 2953:
        return web.Response(status=400, text="Text exceeds QR code capacity (max 2953 UTF-8 bytes)")

    is_dev = bool(request.app.get("is_dev", False))
    bot_token = str(request.app.get("bot_token", "") or "")
    has_auth = bool(get_authenticated_user(request))
    has_sig = verify_qr_token(text, request.query.get("exp"), request.query.get("sig"), bot_token)
    if not (is_dev or has_auth or has_sig):
        return web.Response(status=401, text="Unauthorized")

    try:
        import asyncio
        from io import BytesIO

        import qrcode

        error_level = (
            qrcode.constants.ERROR_CORRECT_L
            if text_bytes > 2331
            else qrcode.constants.ERROR_CORRECT_M
        )

        def _render_qr():
            qr = qrcode.QRCode(
                version=None,
                error_correction=error_level,
                box_size=6,
                border=2,
            )
            qr.add_data(text)
            qr.make(fit=True)
            img = qr.make_image(fill_color="#000000", back_color="#ffffff")
            buf = BytesIO()
            img.save(buf, format="PNG")
            return buf.getvalue()

        img_bytes = await asyncio.to_thread(_render_qr)
        return web.Response(
            body=img_bytes,
            content_type="image/png",
            headers={
                "Cache-Control": "private, max-age=86400",
            },
        )
    except Exception as exc:
        from bot.services.error_reporter import attach_request_error

        logger.exception("QR generation error (bytes=%d, chars=%d): %s", text_bytes, len(text), exc)
        attach_request_error(request, exc, note=f"bytes={text_bytes} chars={len(text)}")
        return web.Response(status=500, text="QR generation failed")
