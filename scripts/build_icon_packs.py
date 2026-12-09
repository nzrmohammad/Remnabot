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
    "cloud": ["cloud-bold-duotone", "cloud-storage-bold-duotone"],
    "coins": ["coins-bold-duotone", "dollar-minimalistic-bold-duotone"],
    "copy": ["copy-bold-duotone", "clipboard-bold-duotone"],
    "cpu": ["cpu-bolt-bold-duotone", "cpu-bold-duotone"],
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
    "email": ["letter-bold-duotone", "mailbox-bold-duotone"],
    "faq": ["question-circle-bold-duotone", "help-bold-duotone"],
    "finance": ["wallet-money-bold-duotone", "banknote-2-bold-duotone"],
    "flame": ["fire-bold-duotone", "flame-bold-duotone"],
    "gamepad": ["gamepad-bold-duotone", "gamepad-minimalistic-bold-duotone"],
    "gauge": ["speedometer-middle-bold-duotone", "stopwatch-bold-duotone"],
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
    "power": ["power-bold-duotone", "plug-circle-bold-duotone"],
    "profile": ["user-circle-bold-duotone", "user-bold-duotone"],
    "qr": ["qr-code-bold-duotone", "scanner-bold-duotone"],
    "receipt": ["bill-list-bold-duotone", "document-text-bold-duotone"],
    "recycle": ["restart-circle-bold-duotone", "refresh-circle-bold-duotone"],
    "reports": ["chart-2-bold-duotone", "graph-up-bold-duotone"],
    "rocket": ["rocket-2-bold-duotone", "rocket-bold-duotone"],
    "route": ["routing-2-bold-duotone", "compass-bold-duotone"],
    "router": ["wi-fi-router-bold-duotone", "server-2-bold-duotone"],
    "search": ["magnifer-bold-duotone", "rounded-magnifer-bold-duotone"],
    "send": ["plain-2-bold-duotone", "plain-bold-duotone"],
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
    "trend": ["graph-up-bold-duotone", "chart-2-bold-duotone"],
    "trophy": ["cup-star-bold-duotone", "cup-bold-duotone"],
    "tutorial": ["book-2-bold-duotone", "notebook-bold-duotone"],
    "tv": ["tv-bold-duotone", "monitor-bold-duotone"],
    "users": ["users-group-rounded-bold-duotone", "users-group-two-rounded-bold-duotone"],
    "verified": ["verified-check-bold-duotone", "check-circle-bold-duotone"],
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
    "cloud": ["cloud"],
    "coins": ["coins", "circle-dollar-sign"],
    "copy": ["copy"],
    "cpu": ["cpu"],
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
    "email": ["mail"],
    "faq": ["help-circle", "circle-help"],
    "finance": ["landmark", "banknote"],
    "flame": ["flame"],
    "gamepad": ["gamepad-2", "gamepad"],
    "gauge": ["gauge"],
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
    "power": ["power"],
    "profile": ["user-round", "user"],
    "qr": ["qr-code"],
    "receipt": ["receipt", "receipt-text"],
    "recycle": ["recycle", "refresh-cw"],
    "reports": ["bar-chart-3", "chart-column"],
    "rocket": ["rocket"],
    "route": ["route", "compass"],
    "router": ["router", "network"],
    "search": ["search"],
    "send": ["send"],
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
    "trend": ["trending-up"],
    "trophy": ["trophy"],
    "tutorial": ["book-open"],
    "tv": ["tv"],
    "users": ["users"],
    "verified": ["badge-check"],
    "wallet": ["wallet"],
    "warning": ["alert-triangle", "triangle-alert"],
    "wheel": ["disc-3", "loader-pinwheel", "aperture"],
    "wifi": ["wifi"],
    "zap": ["zap"],
}

PHOSPHOR_MAP: dict[str, list[str]] = {
    "antenna": ["broadcast-duotone", "cell-tower-duotone", "radio-duotone"],
    "arrow-left": ["arrow-left-duotone"],
    "award": ["medal-duotone", "trophy-duotone"],
    "ban": ["prohibit-duotone", "minus-circle-duotone"],
    "bell": ["bell-duotone", "bell-ringing-duotone"],
    "cake": ["cake-duotone"],
    "calendar": ["calendar-duotone", "calendar-blank-duotone"],
    "cart": ["shopping-cart-duotone"],
    "chat": ["chat-circle-dots-duotone", "chat-teardrop-dots-duotone"],
    "check": ["check-circle-duotone", "seal-check-duotone"],
    "chevron-down": ["caret-down-duotone", "caret-circle-down-duotone"],
    "clock": ["clock-duotone", "timer-duotone"],
    "close": ["x-circle-duotone"],
    "cloud": ["cloud-duotone"],
    "coins": ["coins-duotone", "currency-circle-dollar-duotone"],
    "copy": ["copy-duotone"],
    "cpu": ["cpu-duotone"],
    "credit-card": ["credit-card-duotone"],
    "credit_card": ["credit-card-duotone"],
    "cross": ["x-circle-duotone", "prohibit-duotone"],
    "crown": ["crown-duotone", "crown-simple-duotone"],
    "dashboard": ["squares-four-duotone", "house-duotone"],
    "database": ["database-duotone"],
    "desktop": ["monitor-duotone", "desktop-duotone"],
    "diamond": ["diamond-duotone"],
    "download": ["download-simple-duotone", "cloud-arrow-down-duotone"],
    "edit": ["pencil-simple-duotone", "note-pencil-duotone"],
    "email": ["envelope-duotone"],
    "faq": ["question-duotone"],
    "finance": ["bank-duotone", "money-duotone"],
    "flame": ["flame-duotone", "fire-duotone"],
    "gamepad": ["game-controller-duotone"],
    "gauge": ["gauge-duotone"],
    "gift": ["gift-duotone"],
    "globe": ["globe-duotone", "globe-hemisphere-west-duotone"],
    "image": ["image-duotone"],
    "inbox": ["tray-duotone", "envelope-simple-duotone"],
    "key": ["key-duotone"],
    "layers": ["stack-duotone"],
    "lightbulb": ["lightbulb-duotone"],
    "lightning": ["lightning-duotone"],
    "link": ["link-duotone", "link-simple-duotone"],
    "lock-shield": ["shield-warning-duotone", "lock-key-duotone"],
    "lock_shield": ["shield-warning-duotone", "lock-key-duotone"],
    "moon": ["moon-duotone", "moon-stars-duotone"],
    "nodes": ["hard-drives-duotone", "cpu-duotone"],
    "package": ["package-duotone"],
    "pause": ["pause-circle-duotone"],
    "phone": ["device-mobile-duotone"],
    "photo": ["image-duotone", "camera-duotone"],
    "pie-chart": ["chart-pie-duotone", "chart-pie-slice-duotone"],
    "plans": ["package-duotone", "shopping-bag-duotone"],
    "play-btn": ["play-circle-duotone"],
    "play": ["play-duotone"],
    "plus": ["plus-circle-duotone"],
    "power": ["power-duotone"],
    "profile": ["user-circle-duotone", "user-duotone"],
    "qr": ["qr-code-duotone"],
    "receipt": ["receipt-duotone"],
    "recycle": ["recycle-duotone", "arrows-clockwise-duotone"],
    "reports": ["chart-bar-duotone", "chart-line-up-duotone"],
    "rocket": ["rocket-launch-duotone", "rocket-duotone"],
    "route": ["path-duotone", "compass-duotone"],
    "router": ["wifi-high-duotone", "graph-duotone"],
    "search": ["magnifying-glass-duotone"],
    "send": ["paper-plane-tilt-duotone"],
    "settings": ["gear-duotone", "sliders-duotone"],
    "share": ["share-network-duotone"],
    "shield": ["shield-check-duotone"],
    "shop": ["storefront-duotone", "shopping-bag-open-duotone"],
    "signal": ["cell-signal-full-duotone", "pulse-duotone"],
    "sparkles": ["sparkle-duotone"],
    "star": ["star-duotone"],
    "sun": ["sun-duotone"],
    "sunrise": ["sun-horizon-duotone"],
    "sunset": ["sun-horizon-duotone"],
    "support": ["headphones-duotone", "lifebuoy-duotone"],
    "sync": ["arrows-clockwise-duotone"],
    "ticket": ["ticket-duotone"],
    "trash": ["trash-duotone"],
    "trend": ["trend-up-duotone"],
    "trophy": ["trophy-duotone"],
    "tutorial": ["book-open-duotone"],
    "tv": ["television-duotone"],
    "users": ["users-duotone", "users-three-duotone"],
    "verified": ["seal-check-duotone"],
    "wallet": ["wallet-duotone"],
    "warning": ["warning-duotone"],
    "wheel": ["aperture-duotone", "spinner-duotone"],
    "wifi": ["wifi-high-duotone"],
    "zap": ["lightning-duotone"],
}

MINGCUTE_MAP: dict[str, list[str]] = {
    "antenna": ["antenna-line", "signal-line", "wifi-line"],
    "arrow-left": ["arrow-left-line"],
    "award": ["medal-line", "award-line", "trophy-line"],
    "ban": ["forbid-circle-line", "close-circle-line"],
    "bell": ["notification-line", "bell-ringing-line"],
    "cake": ["cake-line", "gift-line"],
    "calendar": ["calendar-line", "calendar-2-line"],
    "cart": ["shopping-cart-2-line", "shopping-cart-1-line"],
    "chat": ["chat-3-line", "message-3-line"],
    "check": ["check-circle-line"],
    "chevron-down": ["down-line", "down-small-line"],
    "clock": ["time-line", "alarm-1-line"],
    "close": ["close-circle-line", "close-line"],
    "cloud": ["cloud-line"],
    "coins": ["coin-line", "currency-dollar-line"],
    "copy": ["copy-2-line", "copy-line"],
    "cpu": ["chip-line", "server-line"],
    "credit-card": ["bank-card-line"],
    "credit_card": ["bank-card-line"],
    "cross": ["close-circle-line", "forbid-circle-line"],
    "crown": ["vip-1-line", "crown-line"],
    "dashboard": ["dashboard-line", "home-4-line"],
    "database": ["database-line", "server-2-line"],
    "desktop": ["computer-line", "monitor-line"],
    "diamond": ["diamond-2-line", "diamond-line"],
    "download": ["download-2-line", "download-line"],
    "edit": ["edit-2-line", "pencil-line"],
    "email": ["mail-line"],
    "faq": ["question-line"],
    "finance": ["bank-line", "wallet-4-line"],
    "flame": ["fire-line", "flame-line"],
    "gamepad": ["game-2-line", "game-1-line"],
    "gauge": ["dashboard-4-line", "dashboard-line"],
    "gift": ["gift-line"],
    "globe": ["world-2-line", "earth-line"],
    "image": ["pic-line", "photo-album-line"],
    "inbox": ["inbox-line", "mail-line"],
    "key": ["key-2-line", "key-1-line"],
    "layers": ["layers-line"],
    "lightbulb": ["bulb-line", "light-line"],
    "lightning": ["flash-line", "lightning-line"],
    "link": ["link-2-line", "link-line"],
    "lock-shield": ["shield-line", "lock-line"],
    "lock_shield": ["shield-line", "lock-line"],
    "moon": ["moon-line", "moon-stars-line"],
    "nodes": ["server-line", "cpu-line"],
    "package": ["package-line", "box-2-line"],
    "pause": ["pause-circle-line"],
    "phone": ["cellphone-line", "smartphone-line"],
    "photo": ["pic-line", "camera-line"],
    "pie-chart": ["chart-pie-line", "pie-chart-line"],
    "plans": ["shopping-bag-2-line", "box-3-line"],
    "play-btn": ["play-circle-line"],
    "play": ["play-line"],
    "plus": ["add-circle-line", "add-line"],
    "power": ["power-line"],
    "profile": ["user-3-line", "user-2-line"],
    "qr": ["qrcode-line"],
    "receipt": ["bill-line", "receipt-line"],
    "recycle": ["recycle-line", "refresh-2-line"],
    "reports": ["chart-bar-line", "chart-line-line"],
    "rocket": ["rocket-line"],
    "route": ["route-line", "compass-line"],
    "router": ["router-modem-line", "wifi-line"],
    "search": ["search-line", "search-2-line"],
    "send": ["send-line"],
    "settings": ["settings-3-line", "settings-1-line"],
    "share": ["share-forward-line", "share-2-line"],
    "shield": ["shield-shape-line", "shield-line"],
    "shop": ["store-line", "shopping-bag-1-line"],
    "signal": ["signal-line", "chart-vertical-line"],
    "sparkles": ["sparkles-line", "magic-2-line"],
    "star": ["star-line"],
    "sun": ["sun-line"],
    "sunrise": ["sunrise-line", "sun-line"],
    "sunset": ["sunset-line", "sun-line"],
    "support": ["headphone-line", "service-line"],
    "sync": ["refresh-2-line", "refresh-1-line"],
    "ticket": ["coupon-line", "ticket-line"],
    "trash": ["delete-2-line", "delete-line"],
    "trend": ["trending-up-line"],
    "trophy": ["trophy-line"],
    "tutorial": ["book-2-line", "book-6-line"],
    "tv": ["tv-1-line"],
    "users": ["group-line", "user-add-line"],
    "verified": ["check-circle-line"],
    "wallet": ["wallet-4-line", "wallet-line"],
    "warning": ["alert-line", "warning-line"],
    "wheel": ["steering-wheel-line", "refresh-3-line", "disc-line"],
    "wifi": ["wifi-line"],
    "zap": ["flash-line", "lightning-line"],
}


def _fetch_iconify_collection(prefix: str, icon_names: list[str]) -> dict:
    if not icon_names:
        return {}
    unique = ",".join(sorted(set(icon_names)))
    url = f"https://api.iconify.design/{prefix}.json?icons={unique}"
    req = urllib.request.Request(url, headers={"User-Agent": "RemnabotIconBuilder/1.0"})
    with urllib.request.urlopen(req, timeout=25) as resp:
        return json.loads(resp.read().decode("utf-8"))


# Telegram iOS Settings squircle spec: key -> (squircle_bg_hex, [(prefix, icon_name), ...])
TELEGRAM_SPECS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "antenna": ("#0EA5E9", [("f7", "antenna-radiowaves-left-right")]),
    "arrow-left": ("#636366", [("f7", "arrow-left")]),
    "award": ("#FF9500", [("fluent", "ribbon-star-24-filled"), ("f7", "rosette")]),
    "ban": ("#FF3B30", [("f7", "nosign"), ("f7", "minus-circle-fill")]),
    "bell": ("#FF3B30", [("f7", "bell-fill")]),
    "cake": ("#FF2D55", [("fluent", "food-cake-24-filled"), ("f7", "gift-fill")]),
    "calendar": ("#007AFF", [("f7", "calendar")]),
    "cart": ("#34C759", [("f7", "cart-fill")]),
    "chat": ("#FF9500", [("f7", "bubble-left-bubble-right-fill")]),
    "check": ("#34C759", [("f7", "checkmark-circle-fill")]),
    "chevron-down": ("#636366", [("f7", "chevron-down")]),
    "clock": ("#636366", [("f7", "clock-fill")]),
    "close": ("#FF3B30", [("f7", "xmark")]),
    "cloud": ("#32ADE6", [("f7", "cloud-fill")]),
    "coins": ("#FF9500", [("f7", "money-dollar-circle-fill")]),
    "copy": ("#636366", [("f7", "doc-on-doc"), ("f7", "doc-on-doc-fill")]),
    "cpu": ("#32ADE6", [("fluent", "developer-board-24-filled"), ("f7", "gear-alt-fill")]),
    "credit-card": ("#34C759", [("f7", "creditcard-fill")]),
    "credit_card": ("#34C759", [("f7", "creditcard-fill")]),
    "cross": ("#FF3B30", [("f7", "xmark-circle-fill")]),
    "crown": ("#FF9500", [("fluent", "crown-24-filled")]),
    "dashboard": ("#007AFF", [("f7", "square-grid-2x2-fill")]),
    "database": ("#5856D6", [("fluent", "database-24-filled")]),
    "desktop": ("#32ADE6", [("f7", "desktopcomputer")]),
    "diamond": ("#0EA5E9", [("ion", "diamond"), ("fluent", "diamond-24-filled")]),
    "download": ("#007AFF", [("f7", "arrow-down-circle-fill")]),
    "edit": ("#5856D6", [("f7", "pencil-circle-fill")]),
    "email": ("#007AFF", [("f7", "envelope-fill")]),
    "faq": ("#5856D6", [("fluent", "question-circle-24-filled")]),
    "finance": ("#34C759", [("f7", "money-dollar-circle-fill")]),
    "flame": ("#FF9500", [("f7", "flame-fill")]),
    "gamepad": ("#AF52DE", [("f7", "gamecontroller-fill")]),
    "gauge": ("#0EA5E9", [("f7", "gauge")]),
    "gift": ("#FF2D55", [("f7", "gift-fill")]),
    "globe": ("#AF52DE", [("f7", "globe")]),
    "image": ("#AF52DE", [("f7", "photo-fill")]),
    "inbox": ("#007AFF", [("f7", "tray-fill")]),
    "key": ("#34C759", [("fluent", "key-24-filled")]),
    "layers": ("#007AFF", [("f7", "square-stack-3d-up-fill")]),
    "lightbulb": ("#F59E0B", [("f7", "lightbulb-fill")]),
    "lightning": ("#F59E0B", [("f7", "bolt-fill")]),
    "link": ("#007AFF", [("f7", "link")]),
    "lock-shield": ("#34C759", [("f7", "lock-shield-fill")]),
    "lock_shield": ("#34C759", [("f7", "lock-shield-fill")]),
    "moon": ("#5856D6", [("f7", "moon-fill")]),
    "nodes": ("#32ADE6", [("fluent", "server-24-filled")]),
    "package": ("#FF9500", [("f7", "cube-box-fill"), ("f7", "archivebox-fill")]),
    "pause": ("#636366", [("f7", "pause-circle-fill")]),
    "phone": ("#32ADE6", [("f7", "device-phone-portrait")]),
    "photo": ("#AF52DE", [("f7", "photo-fill")]),
    "pie-chart": ("#3B5BDB", [("f7", "chart-pie-fill")]),
    "plans": ("#007AFF", [("f7", "bag-fill")]),
    "play-btn": ("#32ADE6", [("f7", "play-circle-fill")]),
    "play": ("#32ADE6", [("f7", "play-fill")]),
    "plus": ("#007AFF", [("f7", "plus"), ("f7", "plus-circle-fill")]),
    "power": ("#FF3B30", [("f7", "power")]),
    "profile": ("#007AFF", [("f7", "person-crop-circle-fill")]),
    "qr": ("#48484A", [("f7", "qrcode")]),
    "receipt": ("#34C759", [("f7", "doc-text-fill")]),
    "recycle": ("#34C759", [("f7", "arrow-2-circlepath-circle-fill")]),
    "reports": ("#3B5BDB", [("f7", "chart-bar-fill"), ("f7", "chart-pie-fill")]),
    "rocket": ("#0EA5E9", [("fluent", "rocket-24-filled")]),
    "route": ("#32ADE6", [("f7", "compass-fill")]),
    "router": ("#32ADE6", [("f7", "wifi")]),
    "search": ("#636366", [("f7", "search")]),
    "send": ("#007AFF", [("f7", "paperplane-fill")]),
    "settings": ("#636366", [("f7", "gear-alt-fill")]),
    "share": ("#007AFF", [("f7", "paperplane-fill")]),
    "shield": ("#34C759", [("f7", "checkmark-shield-fill")]),
    "shop": ("#FF9500", [("f7", "bag-fill")]),
    "signal": ("#0EA5E9", [("f7", "waveform-path-ecg")]),
    "sparkles": ("#AF52DE", [("f7", "sparkles")]),
    "star": ("#F59E0B", [("f7", "star-fill")]),
    "sun": ("#FF9500", [("f7", "sun-max-fill")]),
    "sunrise": ("#FF9500", [("f7", "sunrise-fill")]),
    "sunset": ("#FF6B00", [("f7", "sunset-fill")]),
    "support": ("#007AFF", [("f7", "headphones")]),
    "sync": ("#32ADE6", [("f7", "arrow-2-circlepath")]),
    "ticket": ("#FF2D55", [("f7", "ticket-fill")]),
    "trash": ("#FF3B30", [("f7", "trash-fill")]),
    "trend": ("#34C759", [("f7", "chart-bar-alt-fill"), ("f7", "chart-bar-fill")]),
    "trophy": ("#FF9500", [("fluent", "trophy-24-filled")]),
    "tutorial": ("#007AFF", [("f7", "book-fill")]),
    "tv": ("#5856D6", [("f7", "tv-fill")]),
    "users": ("#007AFF", [("f7", "person-2-fill")]),
    "verified": ("#007AFF", [("f7", "checkmark-seal-fill")]),
    "wallet": ("#34C759", [("f7", "creditcard-fill")]),
    "warning": ("#FF9500", [("f7", "exclamationmark-triangle-fill")]),
    "wheel": ("#AF52DE", [("f7", "circle-grid-hex-fill"), ("f7", "sparkles")]),
    "wifi": ("#007AFF", [("f7", "wifi")]),
    "zap": ("#F59E0B", [("f7", "bolt-fill")]),
    "medal-gold": ("#F59E0B", [("f7", "rosette"), ("fluent", "ribbon-star-24-filled")]),
    "medal-silver": ("#64748B", [("f7", "rosette"), ("fluent", "ribbon-star-24-filled")]),
    "medal-bronze": ("#D97706", [("f7", "rosette"), ("fluent", "ribbon-star-24-filled")]),
    "android": ("#34C759", [("simple-icons", "android")]),
    "ios": ("#3A3A3C", [("f7", "logo-apple"), ("simple-icons", "apple")]),
    "macos": ("#3A3A3C", [("simple-icons", "macos")]),
    "windows": ("#0078D4", [("f7", "logo-windows"), ("simple-icons", "windows")]),
    "linux": ("#48484A", [("simple-icons", "linux")]),
    "github": ("#24292E", [("f7", "logo-github"), ("simple-icons", "github")]),
}


_TELEGRAM_CHROME_KEYS = {"arrow-left", "chevron-down", "copy", "plus", "qr", "search", "sync"}


def _write_telegram_pack() -> None:
    """Build Telegram iOS style squircle SVGs + borderless mono glyphs for chrome & solid CTA buttons."""
    by_prefix: dict[str, list[str]] = {}
    for _, candidates in TELEGRAM_SPECS.values():
        for prefix, icon_name in candidates:
            by_prefix.setdefault(prefix, []).append(icon_name)

    fetched: dict[str, dict] = {}
    for prefix, names in by_prefix.items():
        fetched[prefix] = _fetch_iconify_collection(prefix, names)

    out_dir = ICONS_DIR / "telegram"
    mono_dir = out_dir / "mono"
    out_dir.mkdir(parents=True, exist_ok=True)
    mono_dir.mkdir(parents=True, exist_ok=True)
    written = 0
    missing = []
    for key, (bg_hex, candidates) in TELEGRAM_SPECS.items():
        chosen = None
        def_w = 24
        def_h = 24
        for prefix, icon_name in candidates:
            pdata = fetched.get(prefix) or {}
            icons = pdata.get("icons") or {}
            aliases = pdata.get("aliases") or {}
            def_w = pdata.get("width") or 24
            def_h = pdata.get("height") or 24
            if icon_name in icons:
                chosen = icons[icon_name]
                break
            if icon_name in aliases and aliases[icon_name].get("parent") in icons:
                chosen = icons[aliases[icon_name]["parent"]]
                break
        if not chosen:
            missing.append((key, candidates))
            continue
        w = chosen.get("width") or def_w
        h = chosen.get("height") or def_h
        body_mono = chosen["body"].replace("currentColor", "#0f172a")
        mono_svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" '
            f'width="{w}" height="{h}" fill="#0f172a">{body_mono}</svg>'
        )
        (mono_dir / f"{key}.svg").write_text(mono_svg, encoding="utf-8")

        if key in _TELEGRAM_CHROME_KEYS:
            (out_dir / f"{key}.svg").write_text(mono_svg, encoding="utf-8")
        else:
            body = chosen["body"].replace("currentColor", "#ffffff")
            pad, box = (4.5, 23) if key == "close" else (5.5, 21)
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="32" height="32">'
                f'<rect x="0.5" y="0.5" width="31" height="31" rx="8.5" ry="8.5" fill="{bg_hex}"/>'
                f'<svg x="{pad}" y="{pad}" width="{box}" height="{box}" viewBox="0 0 {w} {h}" fill="#ffffff">{body}</svg>'
                f'</svg>'
            )
            (out_dir / f"{key}.svg").write_text(svg, encoding="utf-8")
        written += 1
    for key, (bg_hex, rank_path) in {
        "medal-gold": ("#F59E0B", "M16.4 13.6v9.2h-1.8v-7l-1.9 1.2v-1.7l2.1-1.7h1.6Z"),
        "medal-silver": (
            "#64748B",
            "M13 16.3c0-1.6 1.2-2.7 3-2.7 1.7 0 2.9 1 2.9 2.5 0 1-.5 1.8-1.8 2.9l-1.9 1.6h3.9v1.6h-6.2v-1.4l3-2.7c.9-.8 1.2-1.3 1.2-1.9 0-.7-.5-1.1-1.2-1.1-.8 0-1.2.5-1.2 1.2H13Z",
        ),
        "medal-bronze": (
            "#D97706",
            "M13.1 15.8c.2-1.4 1.3-2.2 2.9-2.2 1.6 0 2.7.9 2.7 2.2 0 .9-.5 1.5-1.2 1.8.9.3 1.5 1 1.5 2.1 0 1.5-1.2 2.5-3 2.5-1.7 0-2.8-.9-3-2.3h1.8c.1.6.6.9 1.2.9.7 0 1.2-.4 1.2-1.1s-.5-1.1-1.4-1.1h-.7v-1.4h.7c.7 0 1.1-.4 1.1-1 0-.6-.4-1-1-1-.6 0-1 .4-1.1 1h-1.8Z",
        ),
    }.items():
        medal_svg = (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="32" height="32">'
            f'<rect x="0.5" y="0.5" width="31" height="31" rx="8.5" ry="8.5" fill="{bg_hex}"/>'
            f'<path d="M10.4 4.2h3.5l2.1 4.8-3.4.3-2.2-5.1Zm11.2 0h-3.5l-2.1 4.8 3.4.3 2.2-5.1Z" fill="#ffffff" fill-opacity="0.9"/>'
            f'<circle cx="16" cy="18.2" r="8" fill="#ffffff"/>'
            f'<path d="{rank_path}" fill="{bg_hex}"/>'
            f"</svg>"
        )
        (out_dir / f"{key}.svg").write_text(medal_svg, encoding="utf-8")

    # Root Fluent fallback SVGs for new semantic keys
    fluent_extras = {
        "cloud": ("cloud-24-filled", "#38bdf8"),
        "cpu": ("developer-board-24-filled", "#38bdf8"),
        "email": ("mail-24-filled", "#38bdf8"),
        "gauge": ("top-speed-24-filled", "#38bdf8"),
        "power": ("power-24-filled", "#f43f5e"),
        "send": ("send-24-filled", "#38bdf8"),
        "trend": ("arrow-trending-24-filled", "#10b981"),
        "tv": ("tv-24-filled", "#38bdf8"),
        "verified": ("checkmark-starburst-24-filled", "#38bdf8"),
    }
    fl_data = _fetch_iconify_collection("fluent", [v[0] for v in fluent_extras.values()])
    fl_icons = fl_data.get("icons") or {}
    for out_key, (fl_name, fl_color) in fluent_extras.items():
        icon_def = fl_icons.get(fl_name)
        if not icon_def:
            continue
        w = icon_def.get("width") or 24
        h = icon_def.get("height") or 24
        body = icon_def["body"].replace("currentColor", fl_color)
        (ICONS_DIR / f"{out_key}.svg").write_text(
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body}</svg>',
            encoding="utf-8",
        )

    print(f"[telegram] written={written}, missing={missing}")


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
    import sys

    if "--only-telegram" in sys.argv:
        _write_telegram_pack()
        raise SystemExit(0)

    _write_pack("solar", "solar", SOLAR_MAP, color="#0ea5e9")
    _write_pack("lucide", "lucide", LUCIDE_MAP, color="#0f172a")
    _write_pack("phosphor", "ph", PHOSPHOR_MAP, color="#0ea5e9")
    _write_pack("mingcute", "mingcute", MINGCUTE_MAP, color="#0f172a")
    _write_telegram_pack()

    # Medal icons per pack (Gold, Silver, Bronze with metallic stroke/duotone hues)
    medal_colors = {
        "medal-gold": "#f59e0b",
        "medal-silver": "#94a3b8",
        "medal-bronze": "#d97706",
    }
    pack_medal_sources = [
        ("solar", "solar", "medal-ribbons-star-bold-duotone"),
        ("lucide", "lucide", "medal"),
        ("phosphor", "ph", "medal-duotone"),
        ("mingcute", "mingcute", "medal-line"),
    ]
    for pack_dir, prefix, icon_name in pack_medal_sources:
        fetched = _fetch_iconify_collection(prefix, [icon_name])
        icon_def = (fetched.get("icons") or {}).get(icon_name)
        if not icon_def:
            continue
        w = icon_def.get("width") or 24
        h = icon_def.get("height") or 24
        for m_key, m_color in medal_colors.items():
            body = icon_def["body"].replace("currentColor", m_color)
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body}</svg>'
            (ICONS_DIR / pack_dir / f"{m_key}.svg").write_text(svg, encoding="utf-8")
    print("[medals] updated solar, lucide, phosphor & mingcute gold/silver/bronze")

    # Remaining OS & GitHub brand icons across all packs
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
    ph_gh = _fetch_iconify_collection("ph", ["github-logo-duotone"])
    mc_gh = _fetch_iconify_collection("mingcute", ["github-line"])
    si_icons = si_data.get("icons") or {}
    brand_packs = [
        ("solar", "#0ea5e9", None),
        ("lucide", "#0f172a", (lu_gh.get("icons") or {}).get("github")),
        ("phosphor", "#0ea5e9", (ph_gh.get("icons") or {}).get("github-logo-duotone")),
        ("mingcute", "#0f172a", (mc_gh.get("icons") or {}).get("github-line")),
    ]
    for out_key, si_key in si_map.items():
        s_def = si_icons.get(si_key)
        if not s_def:
            continue
        for pack_dir, color, custom_gh in brand_packs:
            src_def = custom_gh if (out_key == "github" and custom_gh) else s_def
            w = src_def.get("width") or 24
            h = src_def.get("height") or 24
            body = src_def["body"].replace("currentColor", color)
            (ICONS_DIR / pack_dir / f"{out_key}.svg").write_text(
                f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">{body}</svg>',
                encoding="utf-8",
            )
    print("[brands] updated solar, lucide, phosphor & mingcute OS/github icons")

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
