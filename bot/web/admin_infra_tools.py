"""Admin network diagnostic tools (Check-Host probes & RIPE ASN prefixes)."""
from __future__ import annotations

import asyncio
import logging
import socket
import time
from typing import Any
from urllib.parse import quote

import aiohttp
from aiohttp import web

from bot.services.configs import _is_internal_host

logger = logging.getLogger(__name__)

_CHECKHOST_NODES_CACHE: dict[str, Any] = {"ts": 0.0, "nodes": {}}


def _require_admin(request: web.Request) -> dict[str, Any] | None:
    from bot.web import admin_infra_api
    return admin_infra_api._check_admin(request)


def _cc_to_flag(cc: str) -> str:
    """Convert 2-letter country code to flag emoji."""
    if not cc or len(cc) != 2:
        return "🌐"
    try:
        return "".join(chr(127397 + ord(c)) for c in cc.upper())
    except Exception:
        return "🌐"


async def _pick_checkhost_nodes(session: Any, max_nodes: int) -> list[str]:
    """Select Check-Host probes prioritizing real Iran (`ir*`) nodes + diverse global regions."""
    now = time.monotonic()
    nodes_map = _CHECKHOST_NODES_CACHE.get("nodes") or {}
    if not nodes_map or (now - float(_CHECKHOST_NODES_CACHE.get("ts") or 0.0)) > 600.0:
        try:
            async with session.get("https://check-host.net/nodes/hosts", timeout=aiohttp.ClientTimeout(total=3)) as nr:
                if nr.status == 200:
                    payload = await nr.json()
                    raw_nodes = payload.get("nodes") if isinstance(payload, dict) else None
                    if isinstance(raw_nodes, dict) and len(raw_nodes) >= 2:
                        nodes_map = raw_nodes
                        _CHECKHOST_NODES_CACHE["nodes"] = raw_nodes
                        _CHECKHOST_NODES_CACHE["ts"] = now
        except Exception:
            pass

    if not isinstance(nodes_map, dict) or len(nodes_map) < 2:
        return []

    iran_probes: list[str] = []
    other_by_cc: dict[str, str] = {}
    extra_probes: list[str] = []
    for host_key, meta in nodes_map.items():
        if isinstance(meta, dict):
            loc = meta.get("location") or []
            cc = str(loc[0] if loc else "").lower()
        elif isinstance(meta, list):
            cc = str(meta[0] if meta else "").lower()
        else:
            cc = ""
        if cc == "ir" or str(host_key).startswith("ir"):
            iran_probes.append(str(host_key))
        elif cc and cc not in other_by_cc:
            other_by_cc[cc] = str(host_key)
        else:
            extra_probes.append(str(host_key))

    picked: list[str] = iran_probes[:2]
    for cc in ("de", "nl", "tr", "ae", "fi", "gb", "fr", "us", "pl", "ro", "ru", "sg"):
        if len(picked) >= max_nodes:
            break
        if cc in other_by_cc:
            picked.append(other_by_cc.pop(cc))
    for p in (*other_by_cc.values(), *extra_probes):
        if len(picked) >= max_nodes:
            break
        if p not in picked:
            picked.append(p)
    return picked


def _parse_checkhost_node_result(node_key: str, node_val: Any, nodes: dict[str, Any]) -> dict[str, Any]:
    """Normalize a single Check-Host probe response entry."""
    node_info = nodes.get(node_key, ["", "جهانی", ""])
    cc = node_info[0] if len(node_info) > 0 else "UN"
    country = node_info[1] if len(node_info) > 1 else "جهانی"
    city = node_info[2] if len(node_info) > 2 else ""
    loc_name = f"{country} ({city})" if city else country

    pings: list[float] = []
    status_text = "عدم پاسخ (Timeout)"
    if isinstance(node_val, list) and node_val:
        first_elem = node_val[0]
        if isinstance(first_elem, list):
            for p in first_elem:
                if isinstance(p, list) and len(p) >= 2:
                    if str(p[0]).upper() == "OK" and p[1] is not None:
                        try:
                            pings.append(float(p[1]))
                        except (ValueError, TypeError):
                            pass
                    elif p[0]:
                        status_text = str(p[0])
        elif isinstance(first_elem, dict):
            status_text = str(first_elem.get("status") or first_elem.get("error") or "عدم دسترسی")
            if first_elem.get("time") is not None:
                pings.append(float(first_elem["time"]))
    elif isinstance(node_val, dict):
        status_text = str(node_val.get("status") or node_val.get("error") or "عدم دسترسی")
        if node_val.get("time") is not None:
            pings.append(float(node_val["time"]))

    if pings:
        return {
            "node_name": loc_name,
            "flag": _cc_to_flag(cc),
            "ok": True,
            "ping_ms": round((sum(pings) / len(pings)) * 1000.0, 1),
            "status": "OK",
        }
    return {
        "node_name": loc_name,
        "flag": _cc_to_flag(cc),
        "ok": False,
        "ping_ms": None,
        "status": "عدم پاسخ (Timeout)" if (not status_text or status_text == "OK") else status_text,
    }


async def _measure_tcp_latency(
    clean_host: str,
    fallback_port: int,
    *,
    node_name: str,
    timeout_sec: float = 3.0,
    ok_status: str = "OPEN",
    fail_status: str = "عدم دسترسی",
) -> dict[str, Any]:
    """Probe TCP connect latency from the local host with explicit timeout handling."""
    t0 = time.monotonic()
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(clean_host, fallback_port), timeout=timeout_sec)
        dt = (time.monotonic() - t0) * 1000.0
        writer.close()
        await writer.wait_closed()
        return {"node_name": node_name, "flag": "🇮🇷", "ok": True, "ping_ms": round(dt, 1), "status": ok_status}
    except Exception:
        return {"node_name": node_name, "flag": "❌" if fail_status == "عدم دسترسی" else "🇮🇷", "ok": False, "ping_ms": None, "status": fail_status}


def _is_iran_probe_result(item: dict[str, Any]) -> bool:
    name_low = str(item.get("node_name", "")).lower()
    return item.get("flag") == "🇮🇷" or "iran" in name_low or "ایران" in name_low


async def run_check_host_probe(
    host: str,
    check_type: str = "ping",
    *,
    port_val: Any = None,
    max_nodes_val: Any = 10,
) -> dict[str, Any]:
    """Run SSRF-safe network check (Ping, HTTP, TCP, DNS) via Check-Host with local fallback."""
    if not host:
        return {"ok": False, "status_code": 400, "error": "نام دامنه یا آدرس آی‌پی الزامی است."}

    original_host = str(host).strip()
    check_type = str(check_type or "ping").lower().strip()
    is_https = original_host.startswith("https://")
    clean_host = original_host.replace("http://", "").replace("https://", "").split("/")[0].split(":")[0].strip("[] ")
    if not clean_host:
        return {"ok": False, "status_code": 400, "error": "آدرس نامعتبر است."}
    if _is_internal_host(clean_host):
        return {"ok": False, "status_code": 400, "error": "بررسی آدرس‌های داخلی و خصوصی مجاز نیست."}

    is_ip = False
    try:
        socket.inet_aton(clean_host)
        is_ip = True
    except OSError:
        try:
            socket.inet_pton(socket.AF_INET6, clean_host)
            is_ip = True
        except OSError:
            pass

    resolved_ip: str | None = None
    if not is_ip:
        try:
            addr_info = await asyncio.get_running_loop().getaddrinfo(clean_host, None)
            ips = [str(entry[4][0]) for entry in addr_info if entry and entry[4]]
            if any(_is_internal_host(ip) for ip in ips):
                return {"ok": False, "status_code": 400, "error": "دامنه به آدرس داخلی یا خصوصی اشاره دارد و مجاز نیست."}
            resolved_ip = ips[0] if ips else None
        except Exception:
            return {
                "ok": True,
                "type": check_type,
                "host": clean_host,
                "results": [{"node_name": "وضعیت دامنه / DNS", "flag": "❌", "ok": False, "ping_ms": None, "status": "دامنه نامعتبر (عدم پاسخ DNS)"}],
            }
    else:
        resolved_ip = clean_host

    port = int(port_val) if port_val is not None and str(port_val).isdigit() else (443 if check_type == "tcp" else None)
    results: list[dict[str, Any]] = []

    try:
        endpoint = check_type if check_type in ("ping", "tcp", "http", "dns") else "ping"
        query_host = clean_host
        if endpoint == "tcp":
            query_host = f"{clean_host}:{port or 443}"
        elif endpoint == "http":
            if port and port not in (80, 443):
                query_host = f"{clean_host}:{port}"
            elif is_https:
                query_host = f"https://{clean_host}"

        try:
            max_nodes = max(4, min(30, int(max_nodes_val or 10)))
        except (ValueError, TypeError):
            max_nodes = 10

        base_init = f"https://check-host.net/check-{endpoint}?host={quote(query_host)}"
        headers = {"Accept": "application/json", "User-Agent": "Remnabot-Monitor/1.0"}
        from bot.services.http_client import shared_http_session

        async with shared_http_session(headers=headers) as session:
            picked_nodes = await _pick_checkhost_nodes(session, max_nodes)
            init_url = f"{base_init}&" + "&".join(f"node={quote(n)}" for n in picked_nodes) if picked_nodes else f"{base_init}&max_nodes={max_nodes}"
            async with session.get(init_url, headers=headers, timeout=aiohttp.ClientTimeout(total=6)) as init_resp:
                if init_resp.status == 200:
                    init_data = await init_resp.json()
                    req_id, nodes = init_data.get("request_id"), init_data.get("nodes", {})
                    if req_id and nodes:
                        res_url = f"https://check-host.net/check-result/{req_id}"
                        res_data: dict[str, Any] = {}
                        for wait_s in (2.5, 1.5):
                            await asyncio.sleep(wait_s)
                            async with session.get(res_url, headers=headers, timeout=aiohttp.ClientTimeout(total=7)) as res_resp:
                                if res_resp.status != 200:
                                    break
                                res_data = await res_resp.json() or {}
                            if res_data and not any(v is None for v in res_data.values()):
                                break
                        results.extend(_parse_checkhost_node_result(k, v, nodes) for k, v in res_data.items())
    except Exception as check_exc:
        logger.warning("Check-Host external API request failed, falling back to local diagnostics: %s", check_exc)

    fallback_target = resolved_ip or clean_host
    fallback_port = port if port is not None else (80 if check_type == "http" and not is_https else 443)
    if not results:
        if check_type == "dns":
            try:
                addr_info = await asyncio.get_running_loop().getaddrinfo(clean_host, None)
                for ip in sorted({info[4][0] for info in addr_info})[:6]:
                    results.append({"node_name": f"DNS IP: {ip}", "flag": "🔍", "ok": True, "ping_ms": None, "status": "Resolved"})
            except Exception as exc:
                logger.warning("Local DNS probe failed for %s: %s", clean_host, exc)
                results.append({"node_name": "تحلیل DNS", "flag": "❌", "ok": False, "ping_ms": None, "status": "خطا در تحلیل DNS"})
        else:
            results.append(await _measure_tcp_latency(fallback_target, fallback_port, node_name=f"سرور اصلی (پورت {fallback_port})"))

    if check_type != "dns":
        iran_nodes = [r for r in results if _is_iran_probe_result(r)]
        if not iran_nodes:
            results.insert(0, await _measure_tcp_latency(fallback_target, fallback_port, node_name="ایران (تهران)", timeout_sec=2.5, ok_status="OK", fail_status="Timeout"))
        else:
            results = iran_nodes + [r for r in results if not _is_iran_probe_result(r)]

    return {"ok": True, "type": check_type, "host": clean_host, "results": results}


async def get_admin_tools_check_host(request: web.Request) -> web.Response:
    """Perform network check (Ping, HTTP, TCP, DNS) using Check-Host API with local fallback."""
    admin = _require_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    if request.method == "POST":
        try:
            body = await request.json()
        except Exception:
            body = {}
        body = body if isinstance(body, dict) else {}
        host = (body.get("host") or "").strip()
        check_type = (body.get("check_type") or body.get("type") or "ping").lower().strip()
        port_val, max_nodes_val = body.get("port"), body.get("max_nodes")
    else:
        host = (request.query.get("host") or "").strip()
        check_type = (request.query.get("type") or "ping").lower().strip()
        port_val, max_nodes_val = request.query.get("port"), request.query.get("max_nodes")

    logger.info("Admin network check requested: admin_id=%s host=%s check_type=%s port=%s", admin.get("id"), host, check_type, port_val)
    res = await run_check_host_probe(host, check_type, port_val=port_val, max_nodes_val=max_nodes_val)
    status_code = int(res.pop("status_code", 200 if res.get("ok") else 400))
    return web.json_response(res, status=status_code)


async def get_admin_tools_asn_prefixes(request: web.Request) -> web.Response:
    """Fetch announced IP prefixes (CIDRs) for a given Autonomous System Number (ASN)."""
    admin = _require_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    raw_asn = (request.query.get("asn") or "").strip().upper()
    if not raw_asn:
        return web.json_response({"ok": False, "error": "شماره ASN الزامی است (مثال: AS44244 یا 13335)."}, status=400)

    clean_asn = raw_asn.replace("AS", "").strip()
    if not clean_asn.isdigit():
        return web.json_response({"ok": False, "error": "فرمت ASN نامعتبر است. فقط از عدد یا پیشوند AS استفاده کنید."}, status=400)

    from bot.services.http_client import shared_http_session

    url = f"https://stat.ripe.net/data/announced-prefixes/data.json?resource=AS{clean_asn}"
    try:
        async with shared_http_session() as s:
            async with s.get(url, timeout=aiohttp.ClientTimeout(total=8)) as resp:
                if resp.status != 200:
                    return web.json_response({"ok": False, "error": f"خطا در دریافت اطلاعات از پایگاه داده RIPE (کد {resp.status})."}, status=502)
                data = await resp.json()

        raw_prefixes = data.get("data", {}).get("prefixes", [])
        ipv4_list = sorted(p["prefix"] for p in raw_prefixes if p.get("prefix") and ":" not in p["prefix"])
        ipv6_list = sorted(p["prefix"] for p in raw_prefixes if p.get("prefix") and ":" in p["prefix"])
        all_prefixes = ipv4_list + ipv6_list
        return web.json_response({
            "ok": True,
            "asn": f"AS{clean_asn}",
            "total_count": len(all_prefixes),
            "ipv4_count": len(ipv4_list),
            "ipv6_count": len(ipv6_list),
            "prefixes": all_prefixes,
        })
    except TimeoutError:
        return web.json_response({"ok": False, "error": "پایگاه RIPE در زمان مقرر پاسخ نداد (Timeout)."}, status=504)
    except Exception as exc:
        logger.exception("ASN lookup error: %s", exc)
        return web.json_response({"ok": False, "error": "خطا در دریافت اطلاعات از پایگاه داده RIPE."}, status=500)
