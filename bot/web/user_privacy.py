"""Privacy, IP intelligence, and DNS/WebRTC leak-check API for the Mini App."""
from __future__ import annotations

import asyncio
import ipaddress
import logging
import re
import secrets
import socket
import time
from typing import Any

import aiohttp
from aiohttp import web

from bot.services.http_client import shared_http_session
from bot.web.user_common import get_client_ip, require_user, resolve_tma_lang

logger = logging.getLogger(__name__)

_TOKEN_RE = re.compile(r"^[a-f0-9]{16,32}$")
_DOMAIN_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{1,120}[a-z0-9])$")
_IP_INTEL_TTL = 600
_ABUSE_INTEL_TTL = 21600
_NODE_MAP_TTL = 300
_DATACENTER_ISP_RE = re.compile(
    r"\b(?:hetzner|ovh|digitalocean|vultr|linode|akamai|amazon|aws|google\s*cloud|azure|microsoft|"
    r"cloudflare|m247|datacamp|contabo|leaseweb|scaleway|aeza|oracle|alibaba|hostinger|choopa|"
    r"quadranet|tzulo|gcore|frantech|buyvm|stark\s*industries|proton|mullvad|server|hosting|"
    r"cloud|datacenter|data\s*center|vps)\b",
    re.I,
)


def _is_public_ip(ip_str: str) -> bool:
    try:
        obj = ipaddress.ip_address(str(ip_str or "").strip())
        return not (obj.is_private or obj.is_loopback or obj.is_link_local or obj.is_reserved or obj.is_multicast)
    except ValueError:
        return False


def _normalize_ip(ip_str: str) -> str:
    from bot.web.auth import _normalize_ip as _auth_normalize_ip

    ip_obj = _auth_normalize_ip(str(ip_str or "").strip())
    return str(ip_obj) if ip_obj is not None else ""


async def _cache_get_json(cache: Any, key: str) -> Any:
    if not cache or not hasattr(cache, "get"):
        return None
    try:
        res = cache.get(key)
        return (await res) if asyncio.iscoroutine(res) else res
    except Exception:
        return None


async def _cache_set_json(cache: Any, key: str, value: Any, ttl_seconds: int) -> None:
    if not cache or not hasattr(cache, "set"):
        return
    try:
        res = cache.set(key, value, ttl_seconds=ttl_seconds)
        if asyncio.iscoroutine(res):
            await res
    except Exception:
        pass


async def _lookup_ip_intel(ip_str: str, *, cache: Any = None, lang: str = "fa") -> dict[str, Any]:
    """Fetch and cache geolocation, ISP, ASN, timezone, and proxy/hosting flags for an IP."""
    norm = _normalize_ip(ip_str)
    if not norm:
        return {
            "ip": "",
            "is_private": True,
            "country": "",
            "country_code": "",
            "city": "",
            "isp": "",
            "org": "",
            "asn": "",
            "timezone": "",
            "timezone_offset": "",
            "is_proxy_or_hosting": False,
            "is_iran": False,
        }

    if not _is_public_ip(norm):
        return {
            "ip": norm,
            "is_private": True,
            "country": "Local Network" if lang == "en" else "شبکه محلی",
            "country_code": "",
            "city": "",
            "isp": "Local / Private IP",
            "org": "",
            "asn": "",
            "timezone": "",
            "timezone_offset": "",
            "is_proxy_or_hosting": False,
            "is_iran": False,
        }

    cache_key = f"tma:privacy:ip:v2:{norm}"
    cached = await _cache_get_json(cache, cache_key)
    if isinstance(cached, dict) and cached.get("ip") == norm:
        return cached

    intel: dict[str, Any] = {
        "ip": norm,
        "is_private": False,
        "country": "",
        "country_code": "",
        "city": "",
        "isp": "",
        "org": "",
        "asn": "",
        "timezone": "",
        "timezone_offset": "",
        "is_proxy_or_hosting": False,
        "is_proxy": False,
        "is_hosting": False,
        "is_mobile": False,
        "is_iran": False,
    }

    timeout = aiohttp.ClientTimeout(total=2.2)
    try:
        async with shared_http_session(timeout=timeout) as session:
            # Primary: HTTPS ipwho.is
            try:
                url = f"https://ipwho.is/{norm}?fields=success,ip,country,country_code,city,connection,timezone"
                async with session.get(url, timeout=timeout) as resp:
                    if resp.status == 200:
                        d = await resp.json()
                        if d.get("success"):
                            conn = d.get("connection") or {}
                            tz = d.get("timezone") or {}
                            intel["country"] = str(d.get("country") or "").strip()
                            intel["country_code"] = str(d.get("country_code") or "").strip().upper()
                            intel["city"] = str(d.get("city") or "").strip()
                            intel["isp"] = str(conn.get("isp") or conn.get("org") or "").strip()
                            intel["org"] = str(conn.get("org") or "").strip()
                            asn_val = conn.get("asn")
                            intel["asn"] = f"AS{asn_val}" if asn_val else ""
                            intel["timezone"] = str(tz.get("id") or "").strip()
                            intel["timezone_offset"] = str(tz.get("utc") or "").strip()
            except Exception as exc:
                logger.debug("ipwho.is lookup failed for %s: %s", norm, exc)

            # Secondary enrichment / fallback: ip-api.com (provides proxy, hosting & mobile flags)
            ip_api_ok = False
            try:
                url2 = (
                    f"http://ip-api.com/json/{norm}"
                    "?fields=status,country,countryCode,city,isp,org,as,timezone,proxy,hosting,mobile"
                )
                async with session.get(url2, timeout=timeout) as resp2:
                    if resp2.status == 200:
                        d2 = await resp2.json()
                        if d2.get("status") == "success":
                            ip_api_ok = True
                            if not intel["country"]:
                                intel["country"] = str(d2.get("country") or "").strip()
                            if not intel["country_code"]:
                                intel["country_code"] = str(d2.get("countryCode") or "").strip().upper()
                            if not intel["city"]:
                                intel["city"] = str(d2.get("city") or "").strip()
                            if not intel["isp"]:
                                intel["isp"] = str(d2.get("isp") or d2.get("org") or "").strip()
                            if not intel["org"]:
                                intel["org"] = str(d2.get("org") or "").strip()
                            if not intel["asn"] and d2.get("as"):
                                intel["asn"] = str(d2.get("as")).split()[0]
                            if not intel["timezone"]:
                                intel["timezone"] = str(d2.get("timezone") or "").strip()
                            intel["is_proxy"] = bool(d2.get("proxy"))
                            intel["is_hosting"] = bool(d2.get("hosting"))
                            intel["is_mobile"] = bool(d2.get("mobile"))
            except Exception as exc:
                logger.debug("ip-api.com lookup failed for %s: %s", norm, exc)
    except Exception:
        ip_api_ok = False

    if not intel["is_hosting"] and _DATACENTER_ISP_RE.search(f"{intel['isp']} {intel['org']}"):
        intel["is_hosting"] = True
    intel["is_proxy_or_hosting"] = bool(intel["is_proxy"] or intel["is_hosting"])
    intel["is_iran"] = intel["country_code"] == "IR"
    if intel["country_code"] or intel["isp"]:
        ttl = _IP_INTEL_TTL if ip_api_ok else 60
        await _cache_set_json(cache, cache_key, intel, ttl)
    return intel


async def _lookup_abuse_score(
    ip_str: str,
    *,
    api_key: str = "",
    cache: Any = None,
) -> dict[str, Any]:
    """Optionally query AbuseIPDB v2 confidence score (cached 6h) when configured."""
    norm = _normalize_ip(ip_str)
    clean_key = str(api_key or "").strip()
    if not clean_key or not norm or not _is_public_ip(norm):
        return {"abuse_confidence_score": None, "abuse_reports": None}

    cache_key = f"tma:privacy:abuse:{norm}"
    cached = await _cache_get_json(cache, cache_key)
    if isinstance(cached, dict) and "abuse_confidence_score" in cached:
        return cached

    result: dict[str, Any] = {"abuse_confidence_score": None, "abuse_reports": None}
    timeout = aiohttp.ClientTimeout(total=2.0)
    try:
        async with shared_http_session(timeout=timeout) as session:
            async with session.get(
                "https://api.abuseipdb.com/api/v2/check",
                params={"ipAddress": norm, "maxAgeInDays": "90"},
                headers={"Key": clean_key, "Accept": "application/json"},
                timeout=timeout,
            ) as resp:
                if resp.status == 200:
                    payload = await resp.json()
                    data = (payload or {}).get("data") or {}
                    score = data.get("abuseConfidenceScore")
                    if score is not None:
                        result["abuse_confidence_score"] = int(score)
                        result["abuse_reports"] = int(data.get("totalReports") or 0)
                        await _cache_set_json(cache, cache_key, result, _ABUSE_INTEL_TTL)
    except Exception as exc:
        logger.debug("AbuseIPDB lookup failed for %s: %s", norm, exc)
    return result


async def _match_our_node(client_ip: str, *, remnawave: Any, cache: Any) -> dict[str, Any]:
    """Check safely whether client_ip matches any active Remnawave node without leaking panel internals."""
    norm = _normalize_ip(client_ip)
    if not norm or not _is_public_ip(norm) or remnawave is None:
        return {"is_our_node": False, "matched_node_name": "", "matched_country_code": ""}

    cache_key = "tma:privacy:node_ip_map"
    node_map = await _cache_get_json(cache, cache_key)
    if not isinstance(node_map, dict):
        node_map = {}
        try:
            raw_nodes = await remnawave.get_nodes()
            loop = asyncio.get_running_loop()
            if isinstance(raw_nodes, list):
                for n in raw_nodes:
                    if not isinstance(n, dict) or n.get("isDisabled"):
                        continue
                    addr = str(n.get("address") or "").strip()
                    if not addr:
                        continue
                    name = str(n.get("name") or "").strip()
                    cc = str(n.get("countryCode") or "").strip().upper()
                    meta = {"name": name, "cc": cc}
                    direct_ip = _normalize_ip(addr)
                    if direct_ip:
                        node_map[direct_ip] = meta
                    else:
                        try:
                            infos = await asyncio.wait_for(
                                loop.getaddrinfo(addr, None, proto=socket.IPPROTO_TCP),
                                timeout=1.0,
                            )
                            for info in infos:
                                resolved = _normalize_ip(info[4][0])
                                if resolved and _is_public_ip(resolved):
                                    node_map[resolved] = meta
                        except Exception:
                            pass
            if node_map:
                await _cache_set_json(cache, cache_key, node_map, _NODE_MAP_TTL)
        except Exception:
            node_map = {}

    hit = node_map.get(norm)
    if isinstance(hit, dict):
        return {
            "is_our_node": True,
            "matched_node_name": str(hit.get("name") or ""),
            "matched_country_code": str(hit.get("cc") or ""),
        }
    return {"is_our_node": False, "matched_node_name": "", "matched_country_code": ""}


def _resolve_dns_leak_config(request: web.Request) -> tuple[str, str]:
    settings = request.app.get("settings") if hasattr(request.app, "get") else None
    domain = str(getattr(settings, "DNS_LEAK_DOMAIN", "") or "").strip().lower().lstrip("*.")
    local_url = str(getattr(settings, "DNS_LEAK_LOCAL_URL", "") or "http://127.0.0.1:8053").strip().rstrip("/")
    if domain and not _DOMAIN_RE.match(domain):
        domain = ""
    return domain, local_url


async def get_user_privacy_check(request: web.Request) -> web.Response:
    """Return client IP intelligence, Remnawave node match, headers, and optional DNS leak token."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err or web.json_response({"ok": False, "error": "Unauthorized"}, status=401)

    lang = resolve_tma_lang(request)
    cache = request.app.get("cache") if hasattr(request.app, "get") else None
    remnawave = request.app.get("remnawave") if hasattr(request.app, "get") else None
    client_ip = get_client_ip(request)

    if cache and hasattr(cache, "incr"):
        try:
            rl_key = f"tma:privacy:rl:{user_auth.get('id')}"
            cnt = cache.incr(rl_key, ttl_seconds=60)
            if asyncio.iscoroutine(cnt):
                cnt = await cnt
            if int(cnt) > 30:
                msg = (
                    "Too many check requests. Please wait a moment."
                    if lang == "en"
                    else "تعداد درخواست‌های بررسی بیش از حد مجاز است. لطفاً کمی صبر کنید."
                )
                return web.json_response({"ok": False, "error": msg}, status=429)
        except Exception:
            pass

    settings = request.app.get("settings") if hasattr(request.app, "get") else None
    abuse_key = str(getattr(settings, "ABUSEIPDB_API_KEY", "") or "").strip()

    intel, node_match, abuse_info = await asyncio.gather(
        _lookup_ip_intel(client_ip, cache=cache, lang=lang),
        _match_our_node(client_ip, remnawave=remnawave, cache=cache),
        _lookup_abuse_score(client_ip, api_key=abuse_key, cache=cache),
    )
    if node_match.get("is_our_node") and not intel.get("is_private"):
        intel = {**intel, "is_hosting": True, "is_proxy_or_hosting": True}

    dns_domain, _ = _resolve_dns_leak_config(request)
    dns_token = secrets.token_hex(10) if dns_domain else ""
    if dns_token and cache and hasattr(cache, "set"):
        await _cache_set_json(cache, f"tma:privacy:dnstoken:{dns_token}", int(user_auth.get("id") or 0), 180)

    accept_lang = str(request.headers.get("Accept-Language") or "").split(",")[0].strip()[:24]
    ua = str(request.headers.get("User-Agent") or "").strip()[:180]

    return web.json_response(
        {
            "ok": True,
            "checked_at": int(time.time()),
            **intel,
            **node_match,
            **abuse_info,
            "headers": {
                "accept_language": accept_lang,
                "user_agent": ua,
            },
            "dns_leak": {
                "enabled": bool(dns_domain),
                "domain": dns_domain,
                "token": dns_token,
            },
        },
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )


async def get_user_privacy_dns_result(request: web.Request) -> web.Response:
    """Query local DNS leak responder for resolvers observed during a token's probe."""
    user_auth, err = require_user(request)
    if err or not user_auth:
        return err or web.json_response({"ok": False, "error": "Unauthorized"}, status=401)

    lang = resolve_tma_lang(request)
    token = str(request.match_info.get("token") or "").strip().lower()
    if not _TOKEN_RE.match(token):
        return web.json_response({"ok": False, "error": "Invalid token"}, status=400)

    dns_domain, local_url = _resolve_dns_leak_config(request)
    if not dns_domain or not local_url:
        return web.json_response({"ok": True, "enabled": False, "resolvers": [], "has_iran_leak": False})

    cache = request.app.get("cache") if hasattr(request.app, "get") else None
    if cache:
        owner = await _cache_get_json(cache, f"tma:privacy:dnstoken:{token}")
        if owner is not None and int(owner or 0) != int(user_auth.get("id") or 0):
            return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    raw_resolvers: list[dict[str, Any]] = []
    timeout = aiohttp.ClientTimeout(total=1.8)
    try:
        async with shared_http_session(timeout=timeout) as session:
            async with session.get(f"{local_url}/lookup/{token}", timeout=timeout) as resp:
                if resp.status == 200:
                    payload = await resp.json()
                    if isinstance(payload, dict) and isinstance(payload.get("resolvers"), list):
                        raw_resolvers = payload["resolvers"][:12]
    except Exception as exc:
        logger.debug("[privacy] DNS leak lookup unavailable: %s", exc)
        return web.json_response(
            {"ok": True, "enabled": True, "unavailable": True, "resolvers": [], "has_iran_leak": False},
            headers={"Cache-Control": "no-store"},
        )

    unique_ips: list[str] = []
    for item in raw_resolvers:
        ip_val = _normalize_ip(item.get("ip") if isinstance(item, dict) else str(item))
        if ip_val and ip_val not in unique_ips:
            unique_ips.append(ip_val)

    enriched = await asyncio.gather(
        *(_lookup_ip_intel(ip_val, cache=cache, lang=lang) for ip_val in unique_ips[:8])
    )
    has_iran_leak = any(bool(r.get("is_iran")) for r in enriched)

    return web.json_response(
        {
            "ok": True,
            "enabled": True,
            "unavailable": False,
            "resolvers": enriched,
            "has_iran_leak": has_iran_leak,
        },
        headers={"Cache-Control": "no-store, no-cache, must-revalidate, max-age=0"},
    )
