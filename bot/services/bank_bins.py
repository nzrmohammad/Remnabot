"""Offline Iranian Shetab card BIN lookup table (Single Source of Truth)."""
from __future__ import annotations

import re
from typing import Any

# Standard 6-digit Iranian Shetab BIN prefixes -> (code, name_fa, name_en, tint_hex)
IRAN_SHETAB_BINS: dict[str, tuple[str, str, str, str]] = {
    "603799": ("melli", "بانک ملی ایران", "Bank Melli Iran", "#16a34a"),
    "589210": ("sepah", "بانک سپه", "Bank Sepah", "#ca8a04"),
    "627648": ("edbi", "بانک توسعه صادرات", "Export Development Bank", "#0ea5e9"),
    "627961": ("bim", "بانک صنعت و معدن", "Bank of Industry & Mine", "#4f46e5"),
    "603770": ("keshavarzi", "بانک کشاورزی", "Bank Keshavarzi", "#15803d"),
    "639217": ("keshavarzi", "بانک کشاورزی", "Bank Keshavarzi", "#15803d"),
    "628023": ("maskan", "بانک مسکن", "Bank Maskan", "#ea580c"),
    "627760": ("postbank", "پست بانک ایران", "Post Bank of Iran", "#059669"),
    "502908": ("ttbank", "بانک توسعه تعاون", "Tose'e Ta'avon Bank", "#2563eb"),
    "627412": ("enbank", "بانک اقتصاد نوین", "EN Bank", "#7c3aed"),
    "622106": ("parsian", "بانک پارسیان", "Parsian Bank", "#dc2626"),
    "639194": ("parsian", "بانک پارسیان", "Parsian Bank", "#dc2626"),
    "627884": ("parsian", "بانک پارسیان", "Parsian Bank", "#dc2626"),
    "502229": ("pasargad", "بانک پاسارگاد", "Pasargad Bank", "#d97706"),
    "639347": ("pasargad", "بانک پاسارگاد", "Pasargad Bank", "#d97706"),
    "627488": ("karafarin", "بانک کارآفرین", "Karafarin Bank", "#0d9488"),
    "502910": ("karafarin", "بانک کارآفرین", "Karafarin Bank", "#0d9488"),
    "621986": ("saman", "بانک سامان", "Saman Bank", "#0284c7"),
    "610433": ("mellat", "بانک ملت", "Bank Mellat", "#dc2626"),
    "991975": ("mellat", "بانک ملت", "Bank Mellat", "#dc2626"),
    "639346": ("sina", "بانک سینا", "Sina Bank", "#0284c7"),
    "639607": ("sarmayeh", "بانک سرمایه", "Sarmayeh Bank", "#1d4ed8"),
    "636214": ("ayandeh", "بانک آینده", "Ayandeh Bank", "#9333ea"),
    "502806": ("shahr", "بانک شهر", "Shahr Bank", "#dc2626"),
    "504706": ("shahr", "بانک شهر", "Shahr Bank", "#dc2626"),
    "502938": ("dey", "بانک دی", "Day Bank", "#0284c7"),
    "603769": ("saderat", "بانک صادرات ایران", "Bank Saderat Iran", "#1e40af"),
    "585983": ("tejarat", "بانک تجارت", "Bank Tejarat", "#1d4ed8"),
    "627353": ("tejarat", "بانک تجارت", "Bank Tejarat", "#1d4ed8"),
    "589463": ("refah", "بانک رفاه کارگران", "Refah Bank", "#0369a1"),
    "627381": ("ansar", "بانک سپه (انصار)", "Bank Sepah (Ansar)", "#ca8a04"),
    "639370": ("mehr", "بانک قرض‌الحسنه مهر ایران", "Mehr Iran Bank", "#16a34a"),
    "606373": ("mehr", "بانک قرض‌الحسنه مهر ایران", "Mehr Iran Bank", "#16a34a"),
    "636949": ("hekmat", "بانک سپه (حکمت)", "Bank Sepah (Hekmat)", "#2563eb"),
    "505785": ("iranzamin", "بانک ایران‌زمین", "Iran Zamin Bank", "#7c3aed"),
    "505416": ("gardeshgari", "بانک گردشگری", "Tourism Bank", "#b91c1c"),
    "504172": ("resalat", "بانک قرض‌الحسنه رسالت", "Resalat Bank", "#0e7490"),
    "505801": ("kosar", "بانک سپه (کوثر)", "Bank Sepah (Kosar)", "#d97706"),
    "606256": ("melal", "موسسه اعتباری ملل", "Melal Credit", "#16a34a"),
    "628157": ("noor", "بانک کارآفرین / نور", "Noor Credit", "#0f766e"),
    "636795": ("markazi", "بانک مرکزی", "Central Bank", "#334155"),
    "585947": ("khavarmianeh", "بانک خاورمیانه", "Middle East Bank", "#475569"),
    "507677": ("noor", "موسسه اعتباری نور", "Noor Credit", "#0f766e"),
    # Digital neo-banks sharing parent BINs are noted via 8-digit prefixes when known
    "62198619": ("blubank", "بلوبانک (سامان)", "BluBank (Saman)", "#2563eb"),
    "62198610": ("blubank", "بلوبانک (سامان)", "BluBank (Saman)", "#2563eb"),
    "639599": ("ghavamin", "بانک سپه (قوامین)", "Bank Sepah (Ghavamin)", "#0f766e"),
    "5859831": ("wepod", "ویپاد (پاسارگاد/تجارت)", "Wepod Digital", "#0ea5e9"),
}


def resolve_iranian_bank(card_number: str | None) -> dict[str, Any] | None:
    """Resolve Iranian bank metadata from card digits (8-digit or 6-digit BIN)."""
    if not card_number:
        return None
    digits = re.sub(r"\D", "", str(card_number))
    if len(digits) < 6:
        return None
    match = IRAN_SHETAB_BINS.get(digits[:8]) or IRAN_SHETAB_BINS.get(digits[:7]) or IRAN_SHETAB_BINS.get(digits[:6])
    if not match:
        return None
    code, name_fa, name_en, tint = match
    return {
        "bin": digits[:6],
        "code": code,
        "name_fa": name_fa,
        "name_en": name_en,
        "tint": tint,
    }
