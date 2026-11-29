"""SSL Certificate Health and Expiry Checker for Nodes and Domains."""
import asyncio
import ipaddress
import logging
import socket
import ssl
from datetime import datetime, timezone
from typing import Any

from bot.services.configs import _is_internal_host, extract_host_and_port, resolve_public_ips_sync

logger = logging.getLogger(__name__)


def is_ip_address(host: str) -> bool:
    """Check if host string is an IPv4 or IPv6 address."""
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        return False


def _check_domain_ssl_sync(domain: str, port: int = 443, timeout: float = 4.0) -> dict[str, Any]:
    """Synchronous SSL certificate inspection (blocks internal/private targets)."""
    clean_host, port = extract_host_and_port(domain, port)
    if not clean_host or _is_internal_host(clean_host):
        return {
            "domain": clean_host or domain,
            "port": port,
            "valid": False,
            "is_ip": is_ip_address(clean_host),
            "days_left": None,
            "expires_at": None,
            "issuer": None,
            "status": "blocked_internal",
            "error": "دسترسی به آدرس‌های داخلی و خصوصی مجاز نیست.",
        }

    if is_ip_address(clean_host):
        return {
            "domain": clean_host or domain,
            "port": port,
            "valid": False,
            "is_ip": True,
            "days_left": None,
            "expires_at": None,
            "issuer": None,
            "status": "skipped_ip",
            "error": "آدرس IP است و گواهی SSL دامنه ندارد.",
        }

    try:
        resolved_ips = resolve_public_ips_sync(clean_host, port)
    except ValueError:
        return {
            "domain": clean_host,
            "port": port,
            "valid": False,
            "is_ip": False,
            "days_left": None,
            "expires_at": None,
            "expires_at_jalali": None,
            "issuer": None,
            "status": "blocked_internal",
            "error": "دامنه به آدرس داخلی یا خصوصی اشاره دارد و مجاز نیست.",
        }
    except Exception:
        return {
            "domain": clean_host,
            "port": port,
            "valid": False,
            "is_ip": False,
            "days_left": None,
            "expires_at": None,
            "expires_at_jalali": None,
            "issuer": None,
            "status": "unreachable",
            "error": f"عدم برقراری ارتباط با پورت {port}",
        }

    context = ssl.create_default_context()
    try:
        with socket.create_connection((resolved_ips[0], port), timeout=timeout) as sock:
            with context.wrap_socket(sock, server_hostname=clean_host) as ssock:
                cert = ssock.getpeercert()
                not_after_str = cert.get("notAfter")
                if not not_after_str:
                    return {
                        "domain": clean_host,
                        "port": port,
                        "valid": False,
                        "days_left": None,
                        "expires_at": None,
                        "issuer": None,
                        "status": "error",
                        "error": "تاریخ انقضای گواهی در دسترس نیست.",
                    }

                expire_date = datetime.strptime(not_after_str, "%b %d %H:%M:%S %Y %Z").replace(tzinfo=timezone.utc)
                now_utc = datetime.now(timezone.utc)
                days_left = (expire_date - now_utc).days

                issuer_dict = dict(x[0] for x in cert.get("issuer", ()))
                issuer = issuer_dict.get("organizationName") or issuer_dict.get("commonName") or "Unknown"

                if days_left < 0:
                    status = "expired"
                elif days_left <= 3:
                    status = "critical"
                elif days_left <= 14:
                    status = "warning"
                else:
                    status = "ok"

                expires_at_jalali = None
                try:
                    import jdatetime
                    expires_at_jalali = jdatetime.datetime.fromgregorian(datetime=expire_date).strftime("%Y/%m/%d")
                except Exception:
                    pass

                return {
                    "domain": clean_host,
                    "port": port,
                    "valid": True,
                    "is_ip": False,
                    "days_left": max(0, days_left),
                    "expires_at": expire_date.strftime("%Y-%m-%d"),
                    "expires_at_jalali": expires_at_jalali,
                    "issuer": issuer,
                    "status": status,
                    "error": None,
                }
    except ssl.SSLCertVerificationError as exc:
        return {
            "domain": clean_host,
            "port": port,
            "valid": False,
            "is_ip": False,
            "days_left": 0,
            "expires_at": None,
            "expires_at_jalali": None,
            "issuer": None,
            "status": "invalid",
            "error": f"گواهی نامعتبر یا منقضی شده: {exc.verify_message}",
        }
    except Exception:
        return {
            "domain": clean_host,
            "port": port,
            "valid": False,
            "is_ip": False,
            "days_left": None,
            "expires_at": None,
            "expires_at_jalali": None,
            "issuer": None,
            "status": "unreachable",
            "error": f"عدم برقراری ارتباط با پورت {port}",
        }


async def check_domain_ssl(domain: str, port: int = 443, timeout: float = 4.0) -> dict[str, Any]:
    """Check a single domain's SSL certificate asynchronously."""
    return await asyncio.to_thread(_check_domain_ssl_sync, domain, port, timeout)


async def check_domains_ssl(domains: list[str], timeout: float = 4.0) -> list[dict[str, Any]]:
    """Check multiple domains concurrently with deduplication."""
    clean_domains = list(dict.fromkeys(d.strip() for d in domains if d and d.strip()))
    if not clean_domains:
        return []
    tasks = [asyncio.to_thread(_check_domain_ssl_sync, d, 443, timeout) for d in clean_domains]
    return await asyncio.gather(*tasks)


async def get_custom_ssl_domains(session: Any) -> list[str]:
    """Retrieve custom user-added SSL domains from app settings."""
    if not session:
        return []
    try:
        from bot.db.repositories.app_setting_repo import AppSettingRepository
        repo = AppSettingRepository(session)
        val = await repo.get("custom_ssl_domains")
        if val:
            import json
            parsed = json.loads(val)
            if isinstance(parsed, list):
                return [str(d).strip().lower() for d in parsed if d]
    except Exception as exc:
        logger.debug("Failed loading custom SSL domains: %s", exc)
    return []


async def add_custom_ssl_domain(session: Any, domain: str) -> list[str]:
    """Add a custom public domain to app settings."""
    clean, _ = extract_host_and_port(domain)
    clean = clean.strip().lower()
    if not clean:
        return await get_custom_ssl_domains(session)
    if _is_internal_host(clean):
        raise ValueError("دسترسی به آدرس‌های داخلی و خصوصی مجاز نیست.")

    from bot.db.repositories.app_setting_repo import AppSettingRepository
    repo = AppSettingRepository(session)
    domains = await get_custom_ssl_domains(session)
    if clean not in domains:
        domains.append(clean)
        import json
        await repo.set("custom_ssl_domains", json.dumps(domains))
        await session.commit()
    return domains


async def delete_custom_ssl_domain(session: Any, domain: str) -> list[str]:
    """Delete a custom domain from app settings."""
    clean = domain.strip().lower()
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    repo = AppSettingRepository(session)
    domains = await get_custom_ssl_domains(session)
    domains = [d for d in domains if d.lower() != clean]
    import json
    await repo.set("custom_ssl_domains", json.dumps(domains))
    await session.commit()
    return domains


async def get_system_ssl_domains(remnawave: Any, session: Any = None) -> list[dict[str, Any]]:
    """Extract candidate SSL domains from custom DB domains. Fallback to remnawave nodes if no session."""
    items: list[dict[str, Any]] = []
    seen = set()

    def _add(host_or_url: str, label: str, is_custom: bool = True):
        if not host_or_url:
            return
        clean, _ = extract_host_and_port(host_or_url)
        clean = clean.strip().lower()
        if clean and not _is_internal_host(clean) and clean not in seen:
            seen.add(clean)
            items.append({"domain": clean, "label": label, "is_custom": is_custom})

    if session:
        custom_domains = await get_custom_ssl_domains(session)
        for cd in custom_domains:
            _add(cd, "دامنه اختصاصی", is_custom=True)
        return items

    if remnawave:
        try:
            nodes = await remnawave.get_nodes() or []
            for n in nodes:
                addr = str(n.get("address") or "").strip()
                name = str(n.get("name") or "نود سرور").strip()
                if addr:
                    _add(addr, f"نود: {name}", is_custom=False)
        except Exception as exc:
            logger.warning("Could not fetch nodes for SSL domains: %s", exc)

    return items

