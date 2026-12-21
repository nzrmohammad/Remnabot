"""Formatting helpers: human-readable bytes, progress bar, localized dates."""
import re
from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

import jdatetime

from bot.locales.texts import normalize_lang

KB = 1024
MB = 1024 ** 2
GB = 1024 ** 3
TB = 1024 ** 4


def human_bytes(n: int | float | None) -> str:
    """Format bytes → '25.50 GB', BiDi-isolated (LRI…PDI) so the Latin unit
    never jumps to the left inside RTL Persian sentences (Telegram & web)."""
    s = _human_bytes_plain(n)
    return ltr_frag(s)


def ltr_frag(s: str) -> str:
    """Wrap a Latin fragment ('25 GB', '(GB)', 'TX 45%') with LRI…PDI so it
    keeps its visual order inside RTL Persian sentences (Telegram & web)."""
    return f"\u2066{s}\u2069"


def compact_traffic(n: int | float | None, *, isolate: bool = True) -> str:
    """Format bytes compactly ('20 GB', '225.9 GB', '500 MB') with optional BiDi isolate."""
    if not n or n <= 0:
        s = "0 MB"
    elif n >= TB:
        tb = n / TB
        s = f"{tb:.1f} TB" if round(tb, 1) != int(tb) else f"{int(tb)} TB"
    elif n >= GB:
        gb = n / GB
        s = f"{gb:.1f} GB" if round(gb, 1) != int(gb) else f"{int(gb)} GB"
    else:
        mb = n / MB
        s = f"{mb:.0f} MB" if mb >= 1 else "0 MB"
    return ltr_frag(s) if isolate else s


def _human_bytes_plain(n: int | float | None) -> str:
    if not n or n <= 0:
        return "0 MB"
    if n >= TB:
        return f"{n / TB:.2f} TB"
    if n >= GB:
        return f"{n / GB:.2f} GB"
    if n >= MB:
        return f"{n / MB:.2f} MB"
    if n >= KB:
        return f"{n / KB:.2f} KB"
    return f"{n / KB:.2f} KB"


def country_flag(code: str | None) -> str:
    """ISO country code → flag emoji ('DE' → 🇩🇪). Falls back to 🌐."""
    if not code or len(code) != 2 or not code.isalpha() or code.upper() == "XX":
        return "🌐"
    code = code.upper()
    return chr(0x1F1E6 + ord(code[0]) - 65) + chr(0x1F1E6 + ord(code[1]) - 65)


COUNTRY_FLAGS_MAP: dict[str, tuple[str, str]] = {
    "netherlands": ("🇳🇱", "NL"),
    "netherland": ("🇳🇱", "NL"),
    "holland": ("🇳🇱", "NL"),
    "germany": ("🇩🇪", "DE"),
    "deutschland": ("🇩🇪", "DE"),
    "france": ("🇫🇷", "FR"),
    "united states": ("🇺🇸", "US"),
    "usa": ("🇺🇸", "US"),
    "united kingdom": ("🇬🇧", "GB"),
    "uk": ("🇬🇧", "GB"),
    "great britain": ("🇬🇧", "GB"),
    "england": ("🇬🇧", "GB"),
    "turkey": ("🇹🇷", "TR"),
    "turkiye": ("🇹🇷", "TR"),
    "finland": ("🇫🇮", "FI"),
    "sweden": ("🇸🇪", "SE"),
    "canada": ("🇨🇦", "CA"),
    "iran": ("🇮🇷", "IR"),
    "russia": ("🇷🇺", "RU"),
    "poland": ("🇵🇱", "PL"),
    "italy": ("🇮🇹", "IT"),
    "spain": ("🇪🇸", "ES"),
    "switzerland": ("🇨🇭", "CH"),
    "united arab emirates": ("🇦🇪", "AE"),
    "uae": ("🇦🇪", "AE"),
    "dubai": ("🇦🇪", "AE"),
    "singapore": ("🇸🇬", "SG"),
    "austria": ("🇦🇹", "AT"),
    "australia": ("🇦🇺", "AU"),
    "brazil": ("🇧🇷", "BR"),
    "norway": ("🇳🇴", "NO"),
    "denmark": ("🇩🇰", "DK"),
    "belgium": ("🇧🇪", "BE"),
    "japan": ("🇯🇵", "JP"),
}


COUNTRY_NAMES_FA: dict[str, str] = {
    "NL": "هلند",
    "DE": "آلمان",
    "FR": "فرانسه",
    "US": "آمریکا",
    "GB": "انگلیس",
    "TR": "ترکیه",
    "FI": "فنلاند",
    "SE": "سوئد",
    "CA": "کانادا",
    "IR": "ایران",
    "RU": "روسیه",
    "PL": "لهستان",
    "IT": "ایتالیا",
    "ES": "اسپانیا",
    "CH": "سوئیس",
    "AE": "امارات",
    "SG": "سنگاپور",
    "AT": "اتریش",
    "AU": "استرالیا",
    "BR": "برزیل",
    "NO": "نروژ",
    "DK": "دانمارک",
    "BE": "بلژیک",
    "JP": "ژاپن",
    "KR": "کره جنوبی",
    "UA": "اوکراین",
    "RO": "رومانی",
    "BG": "بلغارستان",
    "CZ": "جمهوری چک",
    "HU": "مجارستان",
    "IE": "ایرلند",
    "PT": "پرتغال",
    "GR": "یونان",
    "IN": "هند",
    "HK": "هنگ کنگ",
    "MY": "مالزی",
    "KZ": "قزاقستان",
    "EU": "اروپا",
}

COUNTRY_NAMES_EN: dict[str, str] = {
    "NL": "Netherlands",
    "DE": "Germany",
    "FR": "France",
    "US": "United States",
    "GB": "United Kingdom",
    "TR": "Turkey",
    "FI": "Finland",
    "SE": "Sweden",
    "CA": "Canada",
    "IR": "Iran",
    "RU": "Russia",
    "PL": "Poland",
    "IT": "Italy",
    "ES": "Spain",
    "CH": "Switzerland",
    "AE": "UAE",
    "SG": "Singapore",
    "AT": "Austria",
    "AU": "Australia",
    "BR": "Brazil",
    "NO": "Norway",
    "DK": "Denmark",
    "BE": "Belgium",
    "JP": "Japan",
    "KR": "South Korea",
    "UA": "Ukraine",
    "RO": "Romania",
    "BG": "Bulgaria",
    "CZ": "Czechia",
    "HU": "Hungary",
    "IE": "Ireland",
    "PT": "Portugal",
    "GR": "Greece",
    "IN": "India",
    "HK": "Hong Kong",
    "MY": "Malaysia",
    "KZ": "Kazakhstan",
    "EU": "Europe",
}


def country_name(code_or_name: str | None, default: str = "", lang: str = "fa") -> str:
    """ISO country code or name → localized country name ('DE' → 'آلمان' or 'Germany')."""
    if not code_or_name:
        return default
    norm_lang = normalize_lang(lang)
    names_map = COUNTRY_NAMES_EN if norm_lang == "en" else COUNTRY_NAMES_FA
    c = str(code_or_name).strip()
    c_up = c.upper()
    if c_up in names_map:
        return names_map[c_up]
    c_low = c.lower()
    for kw, iso in (
        ("netherland", "NL"), ("holland", "NL"), ("germany", "DE"),
        ("deutschland", "DE"), ("france", "FR"), ("united states", "US"),
        ("usa", "US"), ("united kingdom", "GB"), ("england", "GB"),
        ("britain", "GB"), ("turkey", "TR"), ("turkiye", "TR"),
        ("finland", "FI"), ("sweden", "SE"), ("canada", "CA"),
        ("iran", "IR"), ("russia", "RU"), ("poland", "PL"),
        ("italy", "IT"), ("spain", "ES"), ("switzerland", "CH"),
        ("emirates", "AE"), ("uae", "AE"), ("dubai", "AE"),
        ("singapore", "SG"), ("austria", "AT"), ("australia", "AU"),
        ("brazil", "BR"), ("norway", "NO"), ("denmark", "DK"),
        ("belgium", "BE"), ("japan", "JP"),
    ):
        if kw in c_low:
            return names_map.get(iso, default)
    return default


def resolve_node_country_label(node: dict | None, lang: str = "fa") -> tuple[str, str]:
    """Resolve (flag_emoji, localized_country_name) for a panel node dict."""
    n = node if isinstance(node, dict) else {}
    cc = str(n.get("countryCode") or n.get("country_code") or "").strip().upper()
    c_raw = str(n.get("country") or "").strip()
    raw_name = str(n.get("name") or "").strip()

    flag = country_flag(cc) if len(cc) == 2 and cc.isalpha() and cc != "XX" else "🌐"
    resolved_cc = cc if len(cc) == 2 and cc.isalpha() and cc != "XX" else ""

    if not resolved_cc and c_raw:
        low_c = c_raw.lower()
        for kw, (f_emoji, iso_code) in sorted(COUNTRY_FLAGS_MAP.items(), key=lambda x: len(x[0]), reverse=True):
            if kw in low_c:
                resolved_cc = iso_code
                if flag == "🌐":
                    flag = f_emoji
                break

    if not resolved_cc and raw_name:
        low_n = raw_name.lower()
        for kw, (f_emoji, iso_code) in sorted(COUNTRY_FLAGS_MAP.items(), key=lambda x: len(x[0]), reverse=True):
            if kw in low_n:
                resolved_cc = iso_code
                if flag == "🌐":
                    flag = f_emoji
                break

    c_display = country_name(resolved_cc or c_raw or raw_name, default="", lang=lang)
    if not c_display and c_raw and c_raw.upper() != "XX":
        c_display = c_raw
    return flag, c_display


def progress_bar(percent: float, width: int = 10) -> str:
    percent = max(0.0, min(100.0, percent))
    filled = round(percent / 100 * width)
    return "▓" * filled + "░" * (width - filled)


def now_tz(tz_name: str) -> datetime:
    return datetime.now(ZoneInfo(tz_name))


def start_of_today(tz_name: str) -> datetime:
    now = now_tz(tz_name)
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def format_datetime(dt: datetime | str | int | float | None, lang: str, tz_name: str = "Asia/Tehran") -> str:
    """`1404/12/05 - 23:57` for fa, `2026-02-24 - 23:57` for others, localized to tz_name."""
    if not dt:
        return "—"
    if isinstance(dt, str):
        parsed = parse_iso(dt)
        if not parsed:
            try:
                parsed = datetime.fromisoformat(dt.replace("Z", "+00:00"))
            except Exception:
                return dt
        dt = parsed
    elif isinstance(dt, (int, float)):
        try:
            dt = datetime.fromtimestamp(dt, tz=timezone.utc)
        except Exception:
            return "—"

    if tz_name:
        try:
            tz = ZoneInfo(tz_name)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc).astimezone(tz)
            else:
                dt = dt.astimezone(tz)
        except Exception:
            pass
    if normalize_lang(lang) == "fa":
        try:
            j = jdatetime.datetime.fromgregorian(datetime=dt)
            return ltr_frag(j.strftime("%Y/%m/%d - %H:%M"))
        except Exception:
            return ltr_frag(dt.strftime("%Y/%m/%d - %H:%M"))
    return dt.strftime("%Y-%m-%d - %H:%M")


def format_date(dt: datetime | str | int | float | None, lang: str, tz_name: str = "Asia/Tehran") -> str:
    if not dt:
        return "—"
    if isinstance(dt, str):
        parsed = parse_iso(dt)
        if not parsed:
            try:
                parsed = datetime.fromisoformat(dt.replace("Z", "+00:00"))
            except Exception:
                return dt
        dt = parsed
    elif isinstance(dt, (int, float)):
        try:
            dt = datetime.fromtimestamp(dt, tz=timezone.utc)
        except Exception:
            return "—"

    if tz_name:
        try:
            tz = ZoneInfo(tz_name)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc).astimezone(tz)
            else:
                dt = dt.astimezone(tz)
        except Exception:
            pass
    if normalize_lang(lang) == "fa":
        try:
            return jdatetime.datetime.fromgregorian(datetime=dt).strftime("%Y/%m/%d")
        except Exception:
            return dt.strftime("%Y/%m/%d")
    return dt.strftime("%Y-%m-%d")


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None


def as_utc(dt: datetime | None) -> datetime | None:
    """Normalize a datetime to timezone-aware UTC (returns None if missing or invalid)."""
    if dt is None or not isinstance(dt, datetime):
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def dominant_country_from_counts(counts: dict[str, int | float] | None) -> str | None:
    """Return the uppercase 2-letter country code with the highest traffic weight."""
    if not counts:
        return None
    best_cc = max(counts, key=lambda c: counts[c])
    clean = str(best_cc or "").strip().upper()
    return clean if len(clean) == 2 and clean.isalpha() else None


FLAG_EMOJI_RE = re.compile(r"[\U0001F1E6-\U0001F1FF]{2}")


def extract_node_flag(
    node: dict[str, Any] | None = None,
    *,
    name: str = "",
    country_code: str = "",
    country_name_hint: str = "",
) -> str | None:
    """Resolve a country flag emoji from node metadata, ISO code, embedded emoji, or keywords."""
    cc = country_code.strip().upper()
    raw_name = name
    search_parts: list[str] = [name, country_name_hint]

    if isinstance(node, dict):
        if not cc:
            cc = str(node.get("countryCode") or node.get("country_code") or node.get("country") or "").strip().upper()
        if not raw_name:
            raw_name = str(node.get("name") or node.get("nodeName") or "")
        tags_str = " ".join(str(t) for t in (node.get("tags") or []) if t)
        search_parts.extend([
            raw_name,
            str(node.get("country_name") or ""),
            str(node.get("address") or ""),
            str(node.get("hostname") or ""),
            str(node.get("city") or ""),
            str(node.get("remark") or ""),
            tags_str,
        ])

    if len(cc) == 2 and cc.isalpha() and cc != "XX":
        flag = country_flag(cc)
        if flag and flag != "🌐":
            return flag

    match = FLAG_EMOJI_RE.search(raw_name)
    if match:
        return match.group(0)

    search_text = " ".join(p for p in search_parts if p).lower()
    for kw, (f_emoji, _) in sorted(COUNTRY_FLAGS_MAP.items(), key=lambda x: len(x[0]), reverse=True):
        if kw in search_text:
            return f_emoji
    if "ایران" in search_text or "تهران" in search_text:
        return "🇮🇷"
    return None


def safe_int(
    raw: Any,
    default: int = 0,
    *,
    low: int | None = None,
    high: int | None = None,
    reject_bool: bool = False,
) -> int:
    """Convert value to int safely with optional boolean rejection and clamping."""
    if raw is None or (reject_bool and isinstance(raw, bool)):
        return default
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    if low is not None and val < low:
        return low
    if high is not None and val > high:
        return high
    return val


def opt_int(val: Any, default: int | None = None) -> int | None:
    """Convert optional string/numeric value to int, returning `default` when blank or invalid."""
    if val is None or str(val).strip() == "":
        return default
    try:
        return int(str(val).strip()) if isinstance(val, str) else int(val)
    except (TypeError, ValueError):
        return default
