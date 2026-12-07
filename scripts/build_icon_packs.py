"""Generate Solar (Bold Duotone) and Lucide (Minimal Line) UI icon packs via Iconify JSON API.

Universal brand/OS/crypto/medal SVGs stay shared in bot/web/static/img/icons/.
UI icons are written to bot/web/static/img/icons/solar/<name>.svg and lucide/<name>.svg.
"""
from __future__ import annotations

import json
import urllib.request
from pathlib import Path

ICONS_DIR = Path("bot/web/static/img/icons")

# Candidate names (in priority order) for each UI icon semantic key
SOLAR_MAP: dict[str, list[str]] = {
    "antenna": ["transmission-bold-duotone", "wi-fi-router-bold-duotone", "signal-bold-duotone"],
    "arrow-left": ["arrow-left-bold-duotone", "alt-arrow-left-bold-duotone"],
    "award": ["medal-ribbon-star-bold-duotone", "cup-star-bold-duotone"],
    "ban": ["forbidden-circle-bold-duotone", "minus-circle-bold-duotone"],
    "bell": ["bell-bold-duotone", "bell-bing-bold-duotone"],
    "cake": ["cake-bold-duotone", "gift-bold-duotone"],
    "calendar": ["calendar-bold-duotone", "calendar-mark-bold-duotone"],
    "cart": ["cart-large-2-bold-duotone", "cart-3-bold-duotone"],
    "chat": ["chat-round-dots-bold-duotone", "chat-square-bold-duotone"],
    "check": ["check-circle-bold-duotone", "verified-check-bold-duotone"],
    "chevron-down": ["alt-arrow-down-bold-duotone", "double-alt-arrow-down-bold-duotone"],
    "clock": ["clock-circle-bold-duotone", "alarm-bold-duotone"],
    "close": ["close-circle-bold-duotone", "close-square-bold-duotone"],
    "coins": ["coins-bold-duotone", "dollar-minimalistic-bold-duotone"],
    "copy": ["copy-bold-duotone", "clipboard-bold-duotone"],
    "credit-card": ["card-bold-duotone", "card-2-bold-duotone"],
    "credit_card": ["card-bold-duotone", "card-2-bold-duotone"],
    "cross": ["close-circle-bold-duotone", "forbidden-circle-bold-duotone"],
    "crown": ["crown-bold-duotone", "crown-star-bold-duotone"],
    "dashboard": ["widget-2-bold-duotone", "home-2-bold-duotone"],
    "database": ["database-bold-duotone", "server-2-bold-duotone"],
    "desktop": ["monitor-bold-duotone", "laptop-bold-duotone"],
    "diamond": ["diamond-bold-duotone", "star-shine-bold-duotone"],
    "download": ["download-minimalistic-bold-duotone", "cloud-download-bold-duotone"],
    "edit": ["pen-new-square-bold-duotone", "pen-bold-duotone"],
    "faq": ["question-circle-bold-duotone", "help-bold-duotone"],
    "finance": ["wallet-money-bold-duotone", "banknote-2-bold-duotone"],
    "flame": ["fire-bold-duotone", "flame-bold-duotone"],
    "gamepad": ["gamepad-bold-duotone", "gamepad-minimalistic-bold-duotone"],
    "gift": ["gift-bold-duotone", "box-bold-duotone"],
    "globe": ["global-bold-duotone", "earth-bold-duotone"],
    "image": ["gallery-bold-duotone", "gallery-wide-bold-duotone"],
    "inbox": ["inbox-bold-duotone", "inbox-in-bold-duotone"],
    "key": ["key-bold-duotone", "key-minimalistic-bold-duotone"],
    "layers": ["layers-bold-duotone", "layers-minimalistic-bold-duotone"],
    "lightbulb": ["lightbulb-bolt-bold-duotone", "lightbulb-bold-duotone"],
    "lightning": ["bolt-bold-duotone", "flash-circle-bold-duotone"],
    "link": ["link-bold-duotone", "link-circle-bold-duotone"],
    "lock-shield": ["shield-keyhole-bold-duotone", "lock-password-bold-duotone"],
    "lock_shield": ["shield-keyhole-bold-duotone", "lock-password-bold-duotone"],
    "moon": ["moon-bold-duotone", "moon-stars-bold-duotone"],
    "nodes": ["server-square-bold-duotone", "server-bold-duotone"],
    "package": ["box-bold-duotone", "box-minimalistic-bold-duotone"],
    "pause": ["pause-circle-bold-duotone", "pause-bold-duotone"],
    "phone": ["smartphone-bold-duotone", "iphone-bold-duotone"],
    "photo": ["gallery-bold-duotone", "camera-bold-duotone"],
    "pie-chart": ["pie-chart-2-bold-duotone", "chart-bold-duotone"],
    "plans": ["bag-4-bold-duotone", "box-bold-duotone"],
    "play-btn": ["play-circle-bold-duotone", "play-bold-duotone"],
    "play": ["play-bold-duotone", "play-circle-bold-duotone"],
    "plus": ["add-circle-bold-duotone", "add-square-bold-duotone"],
    "profile": ["user-circle-bold-duotone", "user-bold-duotone"],
    "qr": ["qr-code-bold-duotone", "scanner-bold-duotone"],
    "receipt": ["bill-list-bold-duotone", "document-text-bold-duotone"],
    "recycle": ["restart-circle-bold-duotone", "refresh-circle-bold-duotone"],
    "reports": ["chart-2-bold-duotone", "graph-up-bold-duotone"],
    "rocket": ["rocket-2-bold-duotone", "rocket-bold-duotone"],
    "route": ["routing-2-bold-duotone", "compass-bold-duotone"],
    "router": ["wi-fi-router-bold-duotone", "server-2-bold-duotone"],
    "search": ["magnifer-bold-duotone", "rounded-magnifer-bold-duotone"],
    "settings": ["settings-bold-duotone", "tuning-2-bold-duotone"],
    "share": ["share-bold-duotone", "forward-bold-duotone"],
    "shield": ["shield-check-bold-duotone", "shield-bold-duotone"],
    "shop": ["shop-2-bold-duotone", "bag-heart-bold-duotone"],
    "signal": ["chart-square-bold-duotone", "wi-fi-router-minimalistic-bold-duotone"],
    "sparkles": ["stars-minimalistic-bold-duotone", "star-bold-duotone"],
    "star": ["star-bold-duotone", "star-circle-bold-duotone"],
    "sun": ["sun-bold-duotone", "sun-2-bold-duotone"],
    "sunrise": ["sunrise-bold-duotone", "sun-fog-bold-duotone"],
    "sunset": ["sunset-bold-duotone", "sun-fog-bold-duotone"],
    "support": ["headphones-round-bold-duotone", "chat-round-dots-bold-duotone"],
    "sync": ["refresh-bold-duotone", "restart-bold-duotone"],
    "ticket": ["ticket-sale-bold-duotone", "ticket-bold-duotone"],
    "trash": ["trash-bin-trash-bold-duotone", "trash-bin-2-bold-duotone"],
    "trophy": ["cup-star-bold-duotone", "cup-bold-duotone"],
    "tutorial": ["book-2-bold-duotone", "notebook-bold-duotone"],
    "users": ["users-group-rounded-bold-duotone", "users-group-two-rounded-bold-duotone"],
    "wallet": ["wallet-bold-duotone", "wallet-money-bold-duotone"],
    "warning": ["danger-triangle-bold-duotone", "danger-circle-bold-duotone"],
    "wheel": ["donut-bitten-bold-duotone", "record-circle-bold-duotone"],
    "wifi": ["wi-fi-router-round-bold-duotone", "wi-fi-router-bold-duotone"],
    "zap": ["bolt-bold-duotone", "bolt-circle-bold-duotone"],
}

LUCIDE_MAP: dict[str, list[str]] = {
    "antenna": ["radio-tower", "radio"],
    "arrow-left": ["arrow-left"],
    "award": ["award", "medal"],
    "ban": ["ban", "circle-slash"],
    "bell": ["bell"],
    "cake": ["cake"],
    "calendar": ["calendar", "calendar-days"],
    "cart": ["shopping-cart"],
    "chat": ["message-circle", "messages-square"],
    "check": ["check-circle-2", "circle-check", "check"],
    "chevron-down": ["chevron-down"],
    "clock": ["clock", "timer"],
    "close": ["x", "circle-x"],
    "coins": ["coins", "circle-dollar-sign"],
    "copy": ["copy"],
    "credit-card": ["credit-card"],
    "credit_card": ["credit-card"],
    "cross": ["x-circle", "circle-x", "x"],
    "crown": ["crown"],
    "dashboard": ["layout-dashboard", "home"],
    "database": ["database"],
    "desktop": ["monitor", "laptop"],
    "diamond": ["gem", "diamond"],
    "download": ["download", "cloud-download"],
    "edit": ["pencil", "square-pen"],
    "faq": ["help-circle", "circle-help"],
    "finance": ["landmark", "banknote"],
    "flame": ["flame"],
    "gamepad": ["gamepad-2", "gamepad"],
    "gift": ["gift"],
    "globe": ["globe"],
    "image": ["image"],
    "inbox": ["inbox"],
    "key": ["key-round", "key"],
    "layers": ["layers"],
    "lightbulb": ["lightbulb"],
    "lightning": ["zap"],
    "link": ["link-2", "link"],
    "lock-shield": ["shield-alert", "lock"],
    "lock_shield": ["shield-alert", "lock"],
    "moon": ["moon"],
    "nodes": ["server", "cpu"],
    "package": ["package"],
    "pause": ["pause-circle", "circle-pause"],
    "phone": ["smartphone"],
    "photo": ["image", "camera"],
    "pie-chart": ["pie-chart", "chart-pie"],
    "plans": ["package-2", "shopping-bag"],
    "play-btn": ["play-circle", "circle-play"],
    "play": ["play"],
    "plus": ["plus-circle", "plus"],
    "profile": ["user-round", "user"],
    "qr": ["qr-code"],
    "receipt": ["receipt", "receipt-text"],
    "recycle": ["recycle", "refresh-cw"],
    "reports": ["bar-chart-3", "chart-column"],
    "rocket": ["rocket"],
    "route": ["route", "compass"],
    "router": ["router", "network"],
    "search": ["search"],
    "settings": ["settings"],
    "share": ["share-2", "share"],
    "shield": ["shield-check", "shield"],
    "shop": ["store", "shopping-bag"],
    "signal": ["signal", "activity"],
    "sparkles": ["sparkles"],
    "star": ["star"],
    "sun": ["sun"],
    "sunrise": ["sunrise"],
    "sunset": ["sunset"],
    "support": ["headphones", "life-buoy"],
    "sync": ["refresh-cw"],
    "ticket": ["ticket"],
    "trash": ["trash-2", "trash"],
    "trophy": ["trophy"],
    "tutorial": ["book-open"],
    "users": ["users"],
    "wallet": ["wallet"],
    "warning": ["alert-triangle", "triangle-alert"],
    "wheel": ["disc-3", "loader-pinwheel", "aperture"],
    "wifi": ["wifi"],
    "zap": ["zap"],
}


def _fetch_iconify_collection(prefix: str, icon_names: list[str]) -> dict:
    unique = ",".join(sorted(set(icon_names)))
    url = f"https://api.iconify.design/{prefix}.json?icons={unique}"
    req = urllib.request.Request(url, headers={"User-Agent": "RemnabotIconBuilder/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _write_pack(pack_name: str, prefix: str, mapping: dict[str, list[str]], color: str) -> None:
    all_candidates = [c for cands in mapping.values() for c in cands]
    data = _fetch_iconify_collection(prefix, all_candidates)
    icons = data.get("icons", {})
    aliases = data.get("aliases", {})
    default_w = data.get("width") or 24
    default_h = data.get("height") or 24

    out_dir = ICONS_DIR / pack_name
    out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    missing = []
    for key, cands in mapping.items():
        chosen = None
        for cand in cands:
            if cand in icons:
                chosen = icons[cand]
                break
            if cand in aliases and aliases[cand].get("parent") in icons:
                chosen = icons[aliases[cand]["parent"]]
                break
        if not chosen:
            missing.append((key, cands))
            continue
        w = chosen.get("width") or default_w
        h = chosen.get("height") or default_h
        body = chosen["body"].replace("currentColor", color)
        svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'width="{w}" height="{h}">{body}</svg>'
        )
        (out_dir / f"{key}.svg").write_text(svg, encoding="utf-8")
        written += 1

    print(f"[{pack_name}] written={written}, missing={missing}")


if __name__ == "__main__":
    _write_pack("solar", "solar", SOLAR_MAP, color="#0ea5e9")
    _write_pack("lucide", "lucide", LUCIDE_MAP, color="#0f172a")

    # Medal icons per pack (Gold, Silver, Bronze with metallic stroke/duotone hues)
    medal_colors = {
        "medal-gold": "#f59e0b",
        "medal-silver": "#94a3b8",
        "medal-bronze": "#d97706",
    }
    solar_medals = _fetch_iconify_collection("solar", ["medal-ribbons-star-bold-duotone"])
    lucide_medals = _fetch_iconify_collection("lucide", ["medal"])
    s_icon = (solar_medals.get("icons") or {}).get("medal-ribbons-star-bold-duotone")
    l_icon = (lucide_medals.get("icons") or {}).get("medal")
    for m_key, m_color in medal_colors.items():
        if s_icon:
            w = s_icon.get("width") or 24
            h = s_icon.get("height") or 24
            body = s_icon["body"].replace("currentColor", m_color)
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body}</svg>'
            (ICONS_DIR / "solar" / f"{m_key}.svg").write_text(svg, encoding="utf-8")
        if l_icon:
            w = l_icon.get("width") or 24
            h = l_icon.get("height") or 24
            body = l_icon["body"].replace("currentColor", m_color)
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body}</svg>'
            (ICONS_DIR / "lucide" / f"{m_key}.svg").write_text(svg, encoding="utf-8")
    print("[medals] updated solar & lucide gold/silver/bronze")

    # Remaining OS & GitHub brand icons for Solar & Lucide
    si_map = {
        "android": "android",
        "ios": "apple",
        "macos": "macos",
        "windows": "windows",
        "linux": "linux",
        "github": "github",
    }
    si_data = _fetch_iconify_collection("simple-icons", list(si_map.values()))
    lu_gh = _fetch_iconify_collection("lucide", ["github"])
    si_icons = si_data.get("icons") or {}
    for out_key, si_key in si_map.items():
        s_def = si_icons.get(si_key)
        if s_def:
            w = s_def.get("width") or 24
            h = s_def.get("height") or 24
            body_solar = s_def["body"].replace("currentColor", "#0ea5e9")
            (ICONS_DIR / "solar" / f"{out_key}.svg").write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body_solar}</svg>',
                encoding="utf-8",
            )
            l_def = (lu_gh.get("icons") or {}).get("github") if out_key == "github" else s_def
            lw = l_def.get("width") or 24
            lh = l_def.get("height") or 24
            body_lu = l_def["body"].replace("currentColor", "#0f172a")
            (ICONS_DIR / "lucide" / f"{out_key}.svg").write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {lw} {lh}" width="{lw}" height="{lh}">{body_lu}</svg>',
                encoding="utf-8",
            )
    print("[brands] updated solar & lucide OS/github icons")

    share_root = ICONS_DIR / "share.svg"
    if not share_root.exists():
        data = _fetch_iconify_collection("fluent", ["share-24-filled"])
        icon = data.get("icons", {}).get("share-24-filled")
        if icon:
            w = icon.get("width") or 24
            h = icon.get("height") or 24
            body = icon["body"].replace("currentColor", "#38bdf8")
            share_root.write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body}</svg>',
                encoding="utf-8",
            )
            print("[fluent] wrote share.svg")
