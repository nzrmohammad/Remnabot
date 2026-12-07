"""Admin SSL certificate monitor and GitHub/App Store release sync endpoints."""
from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

from aiohttp import web

from bot.services.configs import _is_internal_host, extract_host_and_port
from bot.services.ssl_checker import (
    add_custom_ssl_domain,
    check_domain_ssl,
    check_domains_ssl,
    delete_custom_ssl_domain,
    get_system_ssl_domains,
)
from bot.web.admin_common import db_session

logger = logging.getLogger(__name__)

GITHUB_REPOS: dict[str, str] = {
    "v2rayng": "2dust/v2rayNG",
    "v2rayn": "2dust/v2rayN",
    "hiddify": "hiddify/hiddify-app",
    "happ": "Happ-proxy/happ-desktop",
    "nekoray": "MatsuriDayo/nekoray",
    "v2raya": "v2rayA/v2rayA",
    "singbox": "SagerNet/sing-box",
    "karing": "KaringX/karing",
    "pattn": "patterniha/PattN",
    "pattng": "patterniha/PattNG",
    "zedsecure": "CluvexStudio/ZedSecure",
    "blackwall": "ANODs/blackwall",
    "onexray": "YuanDevTeam/OneXray",
    "incy": "INCY-DEV/incy-platforms",
    "v2raytun": "DigneZzZ/v2raytun",
    "byp": "devlsam/byp",
    "dodo": "Jaman003/dodo_program",
    "tunray": "Mahan-Imanian/tunray",
    "rawline": "ttrroyy/RawlineMobile",
    "ghostlane": "ghostlane-project/ghostlane",
    "gatygo": "id-filatov/gatygo",
    "anywhere": "NodePassProject/Anywhere",
    "flowvy": "flowvy/desktop",
    "rabbithole": "",
    "stash": "",
    "nimb": "",
}

APPSTORE_IDS: dict[str, str] = {
    "shadowrocket": "932747118",
    "streisand": "6450534064",
    "v2box": "6446814690",
    "dodo": "6759006686",
    "ghostlane": "6795355210",
    "anywhere": "6758235178",
    "rabbithole": "6683309629",
    "stash": "1596063349",
    "nimb": "6835415042",
}

_ASSET_IGNORE_TOKENS = (
    ".sig", ".asc", ".sha256", ".txt", ".json", ".aab",
    "fdroid", "webapi", "web.tar", "web.zip", "-core",
)


def _require_admin(request: web.Request) -> dict[str, Any] | None:
    from bot.web import admin_infra_api
    return admin_infra_api._check_admin(request)


async def get_admin_ssl_health(request: web.Request) -> web.Response:
    """Check SSL certificate expiration and health for all system domains and nodes."""
    admin = _require_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    remnawave = request.app.get("remnawave")
    if "session_factory" in request.app or "session" in request:
        try:
            async with db_session(request) as session:
                domain_items = await get_system_ssl_domains(remnawave, session)
        except Exception:
            domain_items = await get_system_ssl_domains(remnawave)
    else:
        domain_items = await get_system_ssl_domains(remnawave)

    domains = [item["domain"] for item in domain_items]
    labels_map = {item["domain"]: item["label"] for item in domain_items}
    custom_map = {item["domain"]: item.get("is_custom", False) for item in domain_items}

    results = await check_domains_ssl(domains)
    for res in results:
        res["label"] = labels_map.get(res["domain"], "دامنه سرور")
        res["is_custom"] = custom_map.get(res["domain"], False)

    return web.json_response({"ok": True, "data": results})


async def _parse_ssl_domain_request(request: web.Request, *, action_label: str) -> tuple[str | None, str | None, web.Response | None]:
    """Validate admin auth and extract/validate external domain from JSON body."""
    admin = _require_admin(request)
    if not admin:
        return None, None, web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    domain = str(body.get("domain") or "").strip()
    if not domain:
        return None, None, web.json_response({"ok": False, "error": "آدرس دامنه الزامی است."}, status=400)

    clean_host, _ = extract_host_and_port(domain)
    if not clean_host or _is_internal_host(clean_host):
        return None, None, web.json_response({"ok": False, "error": f"{action_label} آدرس‌های داخلی و خصوصی مجاز نیست."}, status=400)
    return domain, clean_host, None


async def post_admin_ssl_check(request: web.Request) -> web.Response:
    """Check SSL certificate for an arbitrary custom domain."""
    domain, _, err = await _parse_ssl_domain_request(request, action_label="بررسی")
    if err or not domain:
        return err  # type: ignore[return-value]

    res = await check_domain_ssl(domain)
    if res.get("status") == "blocked_internal":
        return web.json_response({"ok": False, "error": res.get("error") or "آدرس داخلی مجاز نیست.", "data": res}, status=400)
    res["label"] = "بررسی دستی"
    res["is_custom"] = False
    return web.json_response({"ok": True, "data": res})


async def post_admin_add_ssl_domain(request: web.Request) -> web.Response:
    """Add a custom domain to monitor SSL health."""
    domain, clean_host, err = await _parse_ssl_domain_request(request, action_label="ثبت")
    if err or not domain or not clean_host:
        return err  # type: ignore[return-value]

    res = await check_domain_ssl(domain)
    if res.get("status") == "blocked_internal":
        return web.json_response({"ok": False, "error": res.get("error") or "آدرس داخلی مجاز نیست.", "data": res}, status=400)

    try:
        async with db_session(request) as session:
            await add_custom_ssl_domain(session, clean_host)
    except ValueError as exc:
        return web.json_response({"ok": False, "error": str(exc)}, status=400)

    res["label"] = "دامنه سفارشی ادمین"
    res["is_custom"] = True
    return web.json_response({"ok": True, "data": res, "message": "دامنه با موفقیت ثبت شد."})


async def post_admin_delete_ssl_domain(request: web.Request) -> web.Response:
    """Remove a custom domain from SSL monitor."""
    admin = _require_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    domain = str(body.get("domain") or "").strip()
    if not domain:
        return web.json_response({"ok": False, "error": "آدرس دامنه الزامی است."}, status=400)

    async with db_session(request) as session:
        await delete_custom_ssl_domain(session, domain)
    return web.json_response({"ok": True, "message": "دامنه با موفقیت حذف گردید."})


def _pick_first(assets: list[tuple[str, str]], *predicates: Any) -> str:
    """Return the download URL of the first asset matching predicates in priority order."""
    for pred in predicates:
        for low, url in assets:
            if pred(low):
                return url
    return ""


def _extract_github_downloads(app_id: str, assets_raw: Any) -> dict[str, dict[str, str]]:
    """Extract direct per-platform 64-bit download URLs from GitHub release assets."""
    if not isinstance(assets_raw, list):
        return {}
    assets: list[tuple[str, str]] = []
    for item in assets_raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        url = str(item.get("browser_download_url") or "").strip()
        low = name.lower()
        if name and url and not any(tok in low for tok in _ASSET_IGNORE_TOKENS):
            assets.append((low, url))
    if not assets:
        return {}

    def is_x64(n: str) -> bool:
        return any(a in n for a in ("x64", "amd64", "x86_64", "win64", "windows-64", "windows64", "linux-64", "linux64"))

    def not_alt_arch(n: str) -> bool:
        return not any(a in n for a in ("arm64", "aarch64", "armv7", "windows-86", "windows-32", "ia32", "loong", "riscv"))

    def not_non_android_apk(n: str) -> bool:
        # Exclude Alpine / OpenWrt / router CLI .apk packages (e.g. ghostlane-cli-linux-amd64.apk, gatygo-*-r1.apk)
        if any(k in n for k in ("linux", "cortex", "router", "openwrt", "luci-app", "gatygo", "-cli", "alpine", "generic")):
            return False
        return not re.search(r"-r\d+\.apk$", n)

    downloads: dict[str, dict[str, str]] = {}

    if app_id != "gatygo":
        apk_arm64 = _pick_first(
            assets,
            lambda n: n.endswith(".apk") and not_non_android_apk(n) and ("arm64-v8a" in n or "arm64_v8a" in n),
            lambda n: n.endswith(".apk") and not_non_android_apk(n) and "arm64" in n and "x86" not in n,
            lambda n: n.endswith(".apk") and not_non_android_apk(n) and "universal" in n,
            lambda n: n.endswith(".apk") and not_non_android_apk(n) and "android" in n and "armeabi" not in n,
            lambda n: n.endswith(".apk") and not_non_android_apk(n),
        )
        if apk_arm64:
            downloads["android"] = {"direct_url": apk_arm64}

    if app_id == "gatygo" or any(("openwrt" in n or n.startswith("luci-app-")) and n.endswith((".apk", ".ipk")) for n, _ in assets):
        openwrt_core = _pick_first(
            assets,
            lambda n: n.endswith((".apk", ".ipk")) and not n.startswith("luci-app-") and ("gatygo" in n or "openwrt" in n),
            lambda n: n.endswith((".apk", ".ipk")) and not n.startswith("luci-app-") and bool(re.search(r"-r\d+\.apk$", n)),
        )
        openwrt_luci = _pick_first(
            assets,
            lambda n: n.startswith("luci-app-") and n.endswith((".apk", ".ipk")),
            lambda n: "luci" in n and n.endswith((".apk", ".ipk")),
        )
        main_url = openwrt_core or openwrt_luci
        if main_url:
            ow_cfg: dict[str, str] = {"url": main_url}
            if openwrt_luci and openwrt_luci != main_url:
                ow_cfg["extra_url"] = openwrt_luci
            downloads["openwrt"] = ow_cfg

    win_setup = _pick_first(
        assets,
        lambda n: n.endswith((".exe", ".msi")) and "portable" not in n and is_x64(n) and not_alt_arch(n),
        lambda n: n.endswith((".exe", ".msi")) and "portable" not in n and ("windows" in n or "win" in n or "setup" in n or "installer" in n) and not_alt_arch(n),
        lambda n: n.endswith(".zip") and ("setup" in n or "installer" in n) and "portable" not in n and is_x64(n) and not_alt_arch(n),
    )
    win_portable = _pick_first(
        assets,
        lambda n: "portable" in n and n.endswith((".zip", ".7z", ".exe")) and is_x64(n) and not_alt_arch(n),
        lambda n: "portable" in n and n.endswith((".zip", ".7z", ".exe")) and ("windows" in n or "win" in n or "64" in n) and not_alt_arch(n),
        lambda n: n.endswith((".zip", ".7z")) and "setup" not in n and "installer" not in n and is_x64(n) and not_alt_arch(n) and ("windows" in n or "win" in n or "desktop" in n),
    )
    if win_setup or win_portable:
        win_cfg: dict[str, str] = {}
        if win_setup:
            win_cfg["url"] = win_setup
        if win_portable and win_portable != win_setup:
            win_cfg["portable_url"] = win_portable
        downloads["windows"] = win_cfg

    mac_dmg = _pick_first(
        assets,
        lambda n: n.endswith(".dmg") and "universal" in n,
        lambda n: n.endswith(".dmg") and "arm64" in n,
        lambda n: n.endswith(".dmg") and ("x64" in n or "x86_64" in n or "64" in n or "macos" in n),
        lambda n: n.endswith(".pkg") and "macos" in n,
        lambda n: n.endswith((".dmg", ".pkg", ".zip")) and ("macos" in n or "darwin" in n or "mac" in n),
    )
    if mac_dmg:
        downloads["macos"] = {"url": mac_dmg}

    linux_pkg = _pick_first(
        assets,
        lambda n: n.endswith(".appimage") and "-cli" not in n and is_x64(n) and not_alt_arch(n),
        lambda n: n.endswith(".deb") and "-cli" not in n and is_x64(n) and not_alt_arch(n),
        lambda n: n.endswith((".tar.gz", ".tar.xz", ".zip", ".rpm")) and "-cli" not in n and "linux" in n and is_x64(n) and not_alt_arch(n),
        lambda n: n.endswith(".tar.gz") and "-cli" not in n and is_x64(n) and "appimage" in n and not_alt_arch(n),
    )
    if linux_pkg:
        downloads["linux"] = {"url": linux_pkg}

    return downloads


_PLATFORM_TAG_PREFIXES = ("android-", "windows-", "win-", "macos-", "linux-", "desktop-", "ios-")
_APP_TAG_PREFIXES = ("rawline-",)


def _clean_tag_version(raw_tag: str) -> tuple[str, bool]:
    """Normalize release tag and report whether it carries a platform prefix."""
    tag = str(raw_tag or "").strip()
    low = tag.lower()
    has_plat_prefix = False
    for pref in _PLATFORM_TAG_PREFIXES:
        if low.startswith(pref):
            tag = tag[len(pref):]
            has_plat_prefix = True
            break
    if not has_plat_prefix:
        for app_pref in _APP_TAG_PREFIXES:
            if low.startswith(app_pref):
                tag = tag[len(app_pref):]
                break
    return tag.lstrip("vV"), has_plat_prefix


async def _fetch_single_github_release(session: Any, app_id: str, repo: str) -> tuple[str, str, dict[str, dict[str, str]]]:
    """Fetch version tag and platform download URLs for one GitHub or App Store app."""
    gh_headers = {"User-Agent": "Remnabot-App-Monitor/1.0"}
    appstore_ver = ""
    if app_id in APPSTORE_IDS:
        itunes_url = f"https://itunes.apple.com/lookup?id={APPSTORE_IDS[app_id]}"
        try:
            async with session.get(itunes_url, headers=gh_headers, timeout=8) as resp:
                if resp.status == 200:
                    payload = await resp.json(content_type=None)
                    results = payload.get("results") or []
                    if results and isinstance(results[0], dict):
                        appstore_ver = str(results[0].get("version") or "").strip()
        except Exception as exc:
            logger.warning("Failed to fetch App Store version for %s: %s", app_id, exc)
        if not repo:
            return app_id, appstore_ver, {}

    if not repo:
        return app_id, "", {}

    candidates = [
        f"https://api.github.com/repos/{repo}/releases/latest",
        f"https://api.github.com/repos/{repo}/releases?per_page=15",
    ]
    for idx, endpoint in enumerate(candidates):
        try:
            async with session.get(endpoint, headers=gh_headers, timeout=8) as resp:
                if resp.status == 403:
                    break
                if resp.status != 200:
                    continue
                payload = await resp.json()
                if isinstance(payload, list):
                    non_drafts = [r for r in payload if isinstance(r, dict) and not r.get("draft")]
                    release = non_drafts[0] if non_drafts else (payload[0] if payload and isinstance(payload[0], dict) else None)
                elif isinstance(payload, dict):
                    non_drafts = [payload]
                    release = payload
                else:
                    non_drafts = []
                    release = None
                if not release:
                    continue
                clean_ver, is_plat_scoped = _clean_tag_version(str(release.get("tag_name") or ""))
                if clean_ver.lower() == "draft" and idx == 0:
                    continue
                # Platform-tagged repos (e.g. windows-v1.0.2 & android-v2.2.0-2107) publish one OS per release; scan full list.
                if idx == 0 and is_plat_scoped:
                    continue
                if clean_ver.lower() in ("latest", "release", "current"):
                    v_match = re.search(r"(\d+\.\d+(?:\.\d+)*)", f"{release.get('name') or ''} {release.get('body') or ''}")
                    if v_match:
                        clean_ver = v_match.group(1)

                if isinstance(payload, list) and is_plat_scoped:
                    dl_map: dict[str, dict[str, str]] = {}
                    for rel in non_drafts:
                        rel_ver, _ = _clean_tag_version(str(rel.get("tag_name") or ""))
                        rel_dl = _extract_github_downloads(app_id, rel.get("assets"))
                        for plat, plat_cfg in rel_dl.items():
                            if plat not in dl_map:
                                cfg_copy = dict(plat_cfg)
                                if rel_ver:
                                    cfg_copy["version"] = rel_ver
                                dl_map[plat] = cfg_copy
                    if appstore_ver:
                        dl_map.setdefault("ios", {})["version"] = appstore_ver
                    top_ver = (
                        dl_map.get("android", {}).get("version")
                        or dl_map.get("windows", {}).get("version")
                        or clean_ver
                        or appstore_ver
                    )
                    return app_id, top_ver, dl_map

                dl_map = _extract_github_downloads(app_id, release.get("assets"))
                if appstore_ver:
                    dl_map.setdefault("ios", {})["version"] = appstore_ver
                if clean_ver:
                    if app_id == "blackwall" and clean_ver.lower().endswith("-en"):
                        clean_ver = clean_ver[:-3]
                    if app_id == "happ":
                        dl_map.setdefault("windows", {})["version"] = clean_ver
                        dl_map.setdefault("macos", {})["version"] = clean_ver
                        try:
                            async with session.get(
                                "https://api.github.com/repos/Happ-proxy/happ-android/releases/latest",
                                headers=gh_headers, timeout=6,
                            ) as a_resp:
                                if a_resp.status == 200:
                                    a_data = await a_resp.json()
                                    a_tag = str(a_data.get("tag_name") or "").strip().lstrip("vV")
                                    a_dl = _extract_github_downloads("happ", a_data.get("assets"))
                                    if "android" in a_dl:
                                        dl_map["android"] = a_dl["android"]
                                    if a_tag:
                                        dl_map.setdefault("android", {})["version"] = a_tag
                        except Exception:
                            pass
                    if app_id == "incy":
                        body_str = f"{release.get('name') or ''} {release.get('body') or ''}"
                        d_m = re.search(r"Desktop\s*\*\*([0-9.]+)\*\*", body_str, re.IGNORECASE)
                        a_m = re.search(r"Android\s*\*\*([0-9.]+)\*\*", body_str, re.IGNORECASE)
                        d_ver, a_ver = (d_m.group(1) if d_m else "3.9.1"), (a_m.group(1) if a_m else "4.0.1")
                        for plat in ("windows", "macos", "linux"):
                            dl_map.setdefault(plat, {})["version"] = d_ver
                        dl_map.setdefault("android", {})["version"] = a_ver
                        clean_ver = d_ver
                    return app_id, clean_ver, dl_map
        except Exception as exc:
            if idx == len(candidates) - 1:
                logger.warning("Failed to fetch GitHub release for %s (%s): %s", app_id, repo, exc)
        await asyncio.sleep(0)

    try:
        async with session.get(f"https://github.com/{repo}/releases/latest", headers=gh_headers, allow_redirects=False, timeout=8) as r:
            loc = r.headers.get("Location") or ""
            if "/releases/tag/" in loc:
                clean_ver, _ = _clean_tag_version(loc.rstrip("/").split("/")[-1])
                if clean_ver.lower() in ("latest", "release", "current") and app_id == "incy":
                    clean_ver = "3.9.1"
                if clean_ver:
                    if app_id == "blackwall" and clean_ver.lower().endswith("-en"):
                        clean_ver = clean_ver[:-3]
                    dl_map: dict[str, dict[str, str]] = {}
                    if app_id == "happ":
                        dl_map.setdefault("windows", {})["version"] = clean_ver
                        dl_map.setdefault("macos", {})["version"] = clean_ver
                        try:
                            async with session.get(
                                "https://github.com/Happ-proxy/happ-android/releases/latest",
                                headers=gh_headers, allow_redirects=False, timeout=8,
                            ) as ar:
                                aloc = ar.headers.get("Location") or ""
                                if "/releases/tag/" in aloc:
                                    a_tag = aloc.rstrip("/").split("/")[-1].strip().lstrip("vV")
                                    if a_tag:
                                        dl_map["android"] = {"version": a_tag}
                        except Exception:
                            pass
                    if app_id == "incy":
                        for plat in ("windows", "macos", "linux"):
                            dl_map.setdefault(plat, {})["version"] = "3.9.1"
                        dl_map.setdefault("android", {})["version"] = "4.0.1"
                        clean_ver = "3.9.1"
                    return app_id, clean_ver, dl_map
    except Exception as exc:
        logger.debug("HTML redirect fallback failed for %s: %s", repo, exc)

    if appstore_ver:
        return app_id, appstore_ver, {"ios": {"version": appstore_ver}}
    return app_id, "", {}


async def get_admin_github_releases(request: web.Request) -> web.Response:
    """Fetch latest release versions and direct 64-bit/Arm64v8 asset links from GitHub."""
    admin = _require_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    target_app = request.query.get("app_id", "").strip().lower()
    all_targets: dict[str, str] = {**{k: "" for k in APPSTORE_IDS}, **GITHUB_REPOS}
    items_to_check = {target_app: all_targets[target_app]} if target_app in all_targets else all_targets

    from bot.services.http_client import shared_http_session

    versions: dict[str, str] = {}
    downloads: dict[str, dict[str, dict[str, str]]] = {}
    async with shared_http_session(headers={"User-Agent": "Remnabot-App-Monitor/1.0"}) as session:
        results = await asyncio.gather(
            *(_fetch_single_github_release(session, app_id, repo) for app_id, repo in items_to_check.items()),
            return_exceptions=False,
        )
        for app_id, ver, dl_map in results:
            if ver:
                versions[app_id] = ver
            if dl_map:
                downloads[app_id] = dl_map

    return web.json_response({"ok": True, "versions": versions, "downloads": downloads})
