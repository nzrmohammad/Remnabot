"""Service for fetching and parsing single configs from subscription URLs.

Supports Remnawave and standard v2ray subscription links:
- Decodes base64-encoded subscription strings, sing-box JSON, clash YAML, or plaintext config lines.
- Recognizes protocols: vless, vmess, trojan, ss, shadowsocks, hysteria2, hy2, tuic, wireguard, wg.
- Extracts user-friendly display names from URL fragments (#) or vmess JSON (ps).
"""
import asyncio
import base64
import ipaddress
import json
import logging
import socket
import urllib.parse
from contextlib import AsyncExitStack
from typing import Any

import httpx

logger = logging.getLogger(__name__)


def _mask_url(url: str) -> str:
    """Mask sensitive token segments and basic-auth credentials in URLs for safe logging."""
    if not url:
        return ""
    try:
        parsed = urllib.parse.urlparse(url)
        netloc = parsed.netloc
        if "@" in netloc:
            _, hostpart = netloc.rsplit("@", 1)
            netloc = f"***:***@{hostpart}"
        path = parsed.path
        if len(path) > 12:
            masked_path = path[:6] + "..." + path[-4:]
        else:
            masked_path = path
        query = "***" if parsed.query else ""
        return urllib.parse.urlunparse((parsed.scheme, netloc, masked_path, "", query, ""))
    except Exception:
        return "https://***"


def _is_internal_host(hostname: str | None) -> bool:
    """Check if host is an internal docker, local, link-local, metadata, or private network address."""
    if not hostname:
        return False
    clean = hostname.strip().lower().strip("[]").split("%", 1)[0].rstrip(".")
    if clean in ("127.0.0.1", "::1", "localhost", "remnawave", "remnawave-subscription-page", "subscription-page"):
        return True
    if clean.endswith((".local", ".internal", ".localhost")):
        return True
    try:
        ip = ipaddress.ip_address(clean)
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        return (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_unspecified
            or ip.is_multicast
            or ip.is_reserved
        )
    except ValueError:
        return False


def extract_host_and_port(target: str | None, default_port: int = 443) -> tuple[str, int]:
    """Extract normalized hostname/IP and port from a domain, host:port, or URL."""
    raw = str(target or "").strip()
    if not raw:
        return "", default_port

    port = default_port
    if "://" in raw:
        parsed = urllib.parse.urlparse(raw)
        host = (parsed.hostname or "").strip().strip("[]")
        if parsed.port:
            port = parsed.port
        return host, port

    bare = raw.split("/", 1)[0].strip()
    if bare.startswith("["):
        parsed = urllib.parse.urlparse(f"//{bare}")
        return (parsed.hostname or bare.strip("[]")).strip(), parsed.port or default_port

    # Bare IPv6 address without brackets (e.g. '::1' or '2001:db8::1')
    try:
        ipaddress.ip_address(bare.split("%", 1)[0])
        return bare, default_port
    except ValueError:
        pass

    if ":" in bare:
        host_part, port_part = bare.rsplit(":", 1)
        if port_part.isdigit():
            port = int(port_part)
        return host_part.strip(), port

    return bare, default_port


def resolve_public_ips_sync(hostname: str, port: int = 443) -> list[str]:
    """Resolve hostname via DNS and reject any private/internal target (fails closed)."""
    if _is_internal_host(hostname):
        raise ValueError(f"Internal host blocked: {hostname}")
    addr_info = socket.getaddrinfo(hostname, port, type=socket.SOCK_STREAM)
    ips: list[str] = []
    for entry in addr_info:
        if not entry or not entry[4]:
            continue
        ip_str = str(entry[4][0]).strip()
        if _is_internal_host(ip_str):
            raise ValueError(f"Host {hostname} resolves to blocked internal IP {ip_str}")
        if ip_str and ip_str not in ips:
            ips.append(ip_str)
    if not ips:
        raise socket.gaierror(f"No IP addresses resolved for {hostname}")
    return ips

SUPPORTED_PROTOCOLS = (
    "vless://",
    "vmess://",
    "trojan://",
    "ss://",
    "shadowsocks://",
    "hysteria://",
    "hysteria2://",
    "hy2://",
    "tuic://",
    "wireguard://",
    "wg://",
    "socks5://",
    "socks://",
)


def _parse_json_subscription(text: str) -> list[dict[str, str]] | None:
    """Parse Sing-box JSON or JSON array/dict of configs."""
    try:
        parsed_json = json.loads(text)
        if isinstance(parsed_json, list):
            json_lines = []
            for item in parsed_json:
                if isinstance(item, str) and "://" in item:
                    json_lines.append(item.strip())
                elif isinstance(item, dict) and item.get("uri"):
                    json_lines.append(str(item["uri"]).strip())
            if json_lines:
                return parse_subscription_text("\n".join(json_lines))
        elif isinstance(parsed_json, dict):
            outbounds = parsed_json.get("outbounds") or []
            extracted_cfgs: list[dict[str, str]] = []
            for idx, ob in enumerate(outbounds, start=1):
                ob_type = str(ob.get("type", "")).lower()
                if ob_type in ("vless", "vmess", "trojan", "shadowsocks", "hysteria2", "tuic", "wireguard"):
                    tag = ob.get("tag") or ob.get("server") or f"{ob_type.upper()} {idx}"
                    extracted_cfgs.append({
                        "name": tag,
                        "protocol": ob_type,
                        "uri": f"{ob_type}://{ob.get('server', '')}:{ob.get('server_port', '')}#{urllib.parse.quote(tag)}",
                    })
            if extracted_cfgs:
                return extracted_cfgs
    except Exception as exc:
        logger.debug("Subscription JSON parse attempt skipped: %s", exc)
    return None


def _parse_clash_yaml(text: str) -> list[dict[str, str]] | None:
    """Parse Clash / Meta YAML proxies list."""
    if "proxies:" not in text and "proxy-groups:" not in text:
        return None
    try:
        clash_cfgs: list[dict[str, str]] = []
        current: dict[str, str] = {}
        for line in text.splitlines():
            line_str = line.strip()
            if line_str.startswith("- name:") or line_str.startswith("- {name:"):
                if current.get("name") and (current.get("type") or current.get("server")):
                    clash_cfgs.append(current)
                name_part = line_str.split("name:", 1)[1].split(",")[0].strip().strip('"').strip("'")
                current = {"name": name_part}
            elif ":" in line_str and current:
                parts = line_str.split(":", 1)
                k = parts[0].strip().lstrip("-").strip().lower()
                v = parts[1].strip().split(",")[0].strip().strip('"').strip("'")
                if k in ("type", "server", "port", "uuid", "password"):
                    current[k] = v
        if current.get("name") and (current.get("type") or current.get("server")):
            clash_cfgs.append(current)

        if clash_cfgs:
            extracted_yaml: list[dict[str, str]] = []
            for idx, c in enumerate(clash_cfgs, start=1):
                p_type = c.get("type", "vpn").lower()
                p_name = c.get("name", f"Server {idx}")
                p_server = c.get("server", "")
                p_port = c.get("port", "")
                uri = f"{p_type}://{p_server}:{p_port}#{urllib.parse.quote(p_name)}" if p_server else ""
                extracted_yaml.append({
                    "name": p_name,
                    "protocol": p_type,
                    "uri": uri,
                })
            return extracted_yaml
    except Exception as exc:
        logger.debug("Clash YAML parse attempt skipped: %s", exc)
    return None


def parse_subscription_text(text: str) -> list[dict[str, str]]:
    """Parse raw subscription content (base64, JSON, Clash YAML, or plaintext) into configs list."""
    if not text:
        return []

    text = text.strip().lstrip("\ufeff")
    if not text:
        return []

    # 1. Attempt JSON parsing (e.g. sing-box or raw JSON array/dict)
    if text.startswith(("{", "[")):
        json_cfgs = _parse_json_subscription(text)
        if json_cfgs:
            return json_cfgs

    # 2. Attempt Clash YAML parsing
    clash_cfgs = _parse_clash_yaml(text)
    if clash_cfgs:
        return clash_cfgs

    raw_lines = [line.strip().lstrip("\ufeff") for line in text.splitlines() if line.strip()]
    lines: list[str] = []

    # Check if raw text already has protocol schemes
    is_plain = any(any(line.lower().startswith(p) for p in SUPPORTED_PROTOCOLS) for line in raw_lines)

    if not is_plain:
        try:
            clean = urllib.parse.unquote(text).strip().strip('"').strip("'")
            clean = "".join(clean.split()).replace("-", "+").replace("_", "/")
            clean += "=" * (-len(clean) % 4)
            decoded = base64.b64decode(clean).decode("utf-8", errors="replace").lstrip("\ufeff").strip()

            # Check if decoded is JSON or Clash YAML
            if decoded.startswith(("{", "[")):
                json_res = _parse_json_subscription(decoded)
                if json_res:
                    return json_res
            if "proxies:" in decoded:
                clash_res = _parse_clash_yaml(decoded)
                if clash_res:
                    return clash_res

            lines = [line.strip() for line in decoded.splitlines() if line.strip()]
        except Exception as exc:
            logger.warning("Base64 decoding failed for configs: %s", exc)
            lines = raw_lines
    else:
        lines = raw_lines

    configs: list[dict[str, str]] = []
    for idx, line in enumerate(lines, start=1):
        if not line or line.startswith("#") or "://" not in line:
            continue
        proto = line.split("://", 1)[0].lower()

        name = ""
        if proto == "vmess":
            try:
                payload = line[8:].strip().replace("-", "+").replace("_", "/")
                payload = urllib.parse.unquote(payload)
                payload += "=" * (-len(payload) % 4)
                data: dict[str, Any] = json.loads(
                    base64.b64decode(payload).decode("utf-8", errors="replace")
                )
                name = str(data.get("ps") or data.get("add") or f"VMess {idx}")
            except Exception as exc:
                logger.warning("VMess JSON parsing failed for config %d: %s", idx, exc)
                name = f"VMess {idx}"
        else:
            if "#" in line:
                raw_name = line.split("#", 1)[1]
                name = urllib.parse.unquote(raw_name).strip()
            if not name:
                name = f"{proto.upper()} {idx}"

        configs.append({
            "name": name,
            "protocol": proto,
            "uri": line,
        })

    return configs


async def fetch_subscription_configs(url: str, timeout: float = 2.0) -> list[dict[str, str]]:
    """Download subscription content and return parsed configs with robust candidate fallback."""
    if not url or not url.startswith(("http://", "https://")):
        return []

    try:
        return await asyncio.wait_for(_fetch_subscription_configs_impl(url, timeout), timeout=3.0)
    except TimeoutError:
        logger.warning("Subscription fetch reached overall timeout for %s", _mask_url(url))
        return []
    except Exception as exc:
        logger.warning("Unexpected error during subscription fetch for %s: %s", _mask_url(url), exc)
        return []


async def _fetch_subscription_configs_impl(url: str, timeout: float = 2.5) -> list[dict[str, str]]:
    from bot.config import get_settings
    settings = get_settings()
    proxy = settings.IRAN_PROXY.strip() if getattr(settings, "IRAN_PROXY", "") else None
    base_remna = (getattr(settings, "REMNAWAVE_BASE_URL", "") or getattr(settings, "REMNAWAVE_URL", "")).strip() if settings else ""

    candidate_urls: list[str] = [url]

    # Add /api/ variant of original URL
    parsed_u = urllib.parse.urlparse(url)

    if parsed_u.path.startswith("/sub/"):
        candidate_urls.append(urllib.parse.urlunparse((
            parsed_u.scheme,
            parsed_u.netloc,
            "/api" + parsed_u.path,
            "",
            parsed_u.query,
            "",
        )))
    elif parsed_u.path.startswith("/api/sub/"):
        candidate_urls.append(urllib.parse.urlunparse((
            parsed_u.scheme,
            parsed_u.netloc,
            parsed_u.path.replace("/api/sub/", "/sub/"),
            "",
            parsed_u.query,
            "",
        )))

    # If base_remna is configured and host differs, add internal panel rewrite as fallback
    if base_remna:
        parsed_orig = urllib.parse.urlparse(url)
        parsed_base = urllib.parse.urlparse(base_remna)
        if parsed_orig.netloc.lower() != parsed_base.netloc.lower():
            orig_path = parsed_orig.path or ""
            if orig_path.startswith("/api/sub/"):
                api_path = orig_path
            elif orig_path.startswith("/sub/"):
                api_path = "/api" + orig_path
            else:
                clean_seg = orig_path.lstrip("/")
                api_path = f"/api/sub/{clean_seg}"

            candidate_urls.append(urllib.parse.urlunparse((
                parsed_base.scheme,
                parsed_base.netloc,
                api_path,
                "",
                parsed_orig.query,
                "",
            )))

    # Deduplicate while preserving order
    seen_urls: set[str] = set()
    deduped_candidates: list[str] = []
    for c_url in candidate_urls:
        if c_url and c_url not in seen_urls:
            seen_urls.add(c_url)
            deduped_candidates.append(c_url)

    primary_ua = "v2rayNG/1.8.5"
    fallback_uas = ["Shadowrocket/1982", "v2ray", "ClashforWindows/0.19.0"]

    async def _get_client(
        pool: dict[tuple[str, bool], httpx.AsyncClient],
        stack: AsyncExitStack,
        *,
        proxy_url: str | None,
        verify: bool,
    ) -> httpx.AsyncClient:
        key = (proxy_url or "", verify)
        client = pool.get(key)
        if client is None:
            # verify=False used only for internal LAN hosts after verify=True fails
            client = await stack.enter_async_context(
                httpx.AsyncClient(
                    verify=verify,  # nosec B501
                    follow_redirects=verify,
                    timeout=timeout,
                    proxy=proxy_url,
                )
            )
            pool[key] = client
        return client

    async def _fetch_text_pooled(
        pool: dict[tuple[str, bool], httpx.AsyncClient],
        stack: AsyncExitStack,
        *,
        target_url: str,
        user_agent: str,
        accept_header: str,
        proxy_url: str | None,
        is_internal: bool,
    ) -> httpx.Response | None:
        headers = {"User-Agent": user_agent, "Accept": accept_header}
        try:
            client = await _get_client(pool, stack, proxy_url=proxy_url, verify=True)
            return await client.get(target_url, headers=headers)
        except Exception as cert_err:
            err_str = str(cert_err).lower()
            if ("ssl" in err_str or "cert" in err_str) and is_internal:
                logger.debug("SSL verify=True failed for internal host (%s), retrying with verify=False", cert_err)
                client = await _get_client(pool, stack, proxy_url=proxy_url, verify=False)
                return await client.get(target_url, headers=headers)
            raise

    async with AsyncExitStack() as stack:
        client_pool: dict[tuple[str, bool], httpx.AsyncClient] = {}
        for target_url in deduped_candidates:
            parsed = urllib.parse.urlparse(target_url)
            is_internal = _is_internal_host(parsed.hostname)

            attempts = [None]
            if proxy and not is_internal:
                attempts = [None, proxy]

            for p in attempts:
                try:
                    resp = await _fetch_text_pooled(
                        client_pool,
                        stack,
                        target_url=target_url,
                        user_agent=primary_ua,
                        accept_header="text/plain, */*",
                        proxy_url=p,
                        is_internal=is_internal,
                    )

                    if resp is not None and resp.status_code == 200 and resp.text.strip():
                        text_body = resp.text.strip()
                        if not text_body.lower().startswith(("<!doctype", "<html")):
                            configs = parse_subscription_text(text_body)
                            if configs:
                                logger.info("Successfully fetched %d configs from %s", len(configs), _mask_url(target_url))
                                return configs
                    elif resp is not None and resp.status_code in (403, 406):
                        for alt_ua in fallback_uas:
                            try:
                                alt_resp = await _fetch_text_pooled(
                                    client_pool,
                                    stack,
                                    target_url=target_url,
                                    user_agent=alt_ua,
                                    accept_header="*/*",
                                    proxy_url=p,
                                    is_internal=is_internal,
                                )
                            except Exception:
                                alt_resp = None
                            if alt_resp and alt_resp.status_code == 200 and alt_resp.text.strip():
                                text_body = alt_resp.text.strip()
                                if not text_body.lower().startswith(("<!doctype", "<html")):
                                    configs = parse_subscription_text(text_body)
                                    if configs:
                                        return configs
                except Exception as exc:
                    logger.warning(
                        "Subscription attempt failed for %s (proxy=%s): %s",
                        _mask_url(target_url),
                        _mask_url(p) if p else None,
                        exc,
                    )

    return []
