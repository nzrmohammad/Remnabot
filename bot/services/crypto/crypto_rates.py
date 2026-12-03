"""Crypto alert message and keyboard formatters."""
from aiogram.types import InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder


def resolve_stars_rate(stars_rate_toman: int | float | None, usdt_rate_toman: int | float | None) -> int:
    """Resolve effective Stars rate in Toman.

    If explicit stars_rate_toman > 0 is configured, return it.
    Else if usdt_rate_toman > 0 is available, calculate baseline (round(usdt * 0.0143)).
    Otherwise return 0 (unconfigured).
    """
    if isinstance(stars_rate_toman, (int, float)) and stars_rate_toman > 0:
        return int(stars_rate_toman)
    if isinstance(usdt_rate_toman, (int, float)) and usdt_rate_toman > 0:
        return max(100, round(usdt_rate_toman * 0.0143))
    return 0


def format_rate_alert(
    nobitex_price: int, current_rate: int, hour_str: str = "", source_name: str = "نوبیتکس"
) -> tuple[str, InlineKeyboardMarkup]:
    """Format single-source rate notification text and keyboard with proper LTR signs."""
    diff = nobitex_price - current_rate

    if current_rate > 0:
        percent = (diff / current_rate) * 100.0
    else:
        percent = 0.0

    if diff > 0:
        diff_str = f"{diff:,}+ تومان"
        percent_str = f"(%{percent:.1f}+)"
    elif diff < 0:
        diff_str = f"{abs(diff):,}- تومان"
        percent_str = f"(%{abs(percent):.1f}-)"
    else:
        diff_str = "0 تومان"
        percent_str = "(0%)"

    curr_rate_str = f"{current_rate:,} تومان" if current_rate > 0 else "— (تنظیم‌نشده)"

    time_header = f" — ساعت {hour_str}" if hour_str else ""
    src_title = source_name or "نوبیتکس"
    text = (
        f"💎 <b>استعلام نرخ تون ({src_title}){time_header}</b>\n"
        f"──────────────────\n"
        f"📊 قیمت لحظه‌ای {src_title} : <b>{nobitex_price:,}</b> تومان\n"
        f"⚙️ نرخ فعلی در فروشگاه : <b>{curr_rate_str}</b>\n"
        f"📈 اختلاف : <b>{diff_str}</b> <b>{percent_str}</b>\n\n"
        f"💡 برای به‌روزرسانی نرخ در فروشگاه، دکمه زیر را لمس کنید:"
    )

    kb = InlineKeyboardBuilder()
    kb.button(
        text=f"🔄 اعمال قیمت {src_title} ({nobitex_price:,} تومان)",
        callback_data=f"adm:rate:apply:{nobitex_price}",
    )
    kb.button(
        text="✏️ تنظیم نرخ دلخواه",
        callback_data="adm:set:ton_rate_toman",
    )
    kb.button(
        text="🔙 بازگشت",
        callback_data="adm:settings:crypto",
    )
    kb.adjust(1)

    return text, kb.as_markup()


def format_multi_rate_alert(
    market_data: dict,
    current_ton_rate: int,
    current_usdt_rate: int,
    hour_str: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    """Format comprehensive rate notification showing Nobitex, Bitpin, Wallex, and USDT rates."""
    ton_prices = market_data.get("ton", {})
    usdt_prices = market_data.get("usdt", {})
    global_usd = market_data.get("global_ton_usd") or market_data.get("binance_usd")
    global_source = market_data.get("global_ton_source") or "بایننس" 

    best_ton_p, best_ton_src = market_data.get("best_ton", (None, ""))

    if best_ton_p is not None and current_ton_rate > 0:
        diff_ton = best_ton_p - current_ton_rate
        percent = (diff_ton / current_ton_rate) * 100.0
        if diff_ton > 0:
            diff_str = f"{diff_ton:,}+ تومان"
            percent_str = f"(%{percent:.1f}+)"
        elif diff_ton < 0:
            diff_str = f"{abs(diff_ton):,}- تومان"
            percent_str = f"(%{abs(percent):.1f}-)"
        else:
            diff_str = "0 تومان"
            percent_str = "(0%)"
    else:
        diff_str = "—"
        percent_str = ""

    curr_ton_str = f"{current_ton_rate:,} تومان" if current_ton_rate > 0 else "— (تنظیم‌نشده)"
    curr_usdt_str = f"{current_usdt_rate:,} تومان" if current_usdt_rate > 0 else "—"

    time_header = f" — ساعت {hour_str}" if hour_str else ""

    lines = [
        f"💎 <b>استعلام نرخ لحظه‌ای صرافی‌ها{time_header}</b>",
        "──────────────────",
        "📊 <b>قیمت لحظه‌ای تون (TON):</b>",
    ]

    closed = market_data.get("closed_status", {})
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = ton_prices.get(name)
        if p:
            val_str = f"<b>{p:,}</b> تومان"
        elif closed.get(f"{name}_ton"):
            val_str = f"⚠️ {closed[f'{name}_ton']}"
        else:
            val_str = "عدم دسترسی"
        lines.append(f"   🔹 {name} : {val_str}")

    if global_usd:
        lines.append(f"   🌐 {global_source} جهانی : <b>${global_usd:.2f}</b>")

    lines.append("")
    lines.append("💵 <b>قیمت لحظه‌ای تتر (USDT / دلار):</b>")
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = usdt_prices.get(name)
        if p:
            val_str = f"<b>{p:,}</b> تومان"
        elif closed.get(f"{name}_usdt"):
            val_str = f"⚠️ {closed[f'{name}_usdt']}"
        else:
            val_str = "عدم دسترسی"
        lines.append(f"   🔹 {name} : {val_str}")

    lines.append("")
    lines.append("⚙️ <b>وضعیت فعلی در فروشگاه:</b>")
    lines.append(f"   💎 نرخ فعلی تون : <b>{curr_ton_str}</b>")
    if current_ton_rate > 0 and best_ton_p is not None:
        lines.append(f"   📈 اختلاف تون : <b>{diff_str}</b> <b>{percent_str}</b>")
    elif best_ton_p is None:
        lines.append("   ⚠️ نرخ جدیدی از صرافی‌ها دریافت نشد")
    lines.append(f"   💵 نرخ مبنای تتر : <b>{curr_usdt_str}</b>")
    lines.append("")
    lines.append("💡 برای به‌روزرسانی نرخ در فروشگاه، دکمه مورد نظر را لمس فرمایید:")

    text = "\n".join(lines)

    kb = InlineKeyboardBuilder()

    ton_btns_count = 0
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = ton_prices.get(name)
        if p:
            kb.button(
                text=f"🔄 اعمال تون {name} ({p:,} تومان)",
                callback_data=f"adm:rate:apply:ton:{p}",
            )
            ton_btns_count += 1

    usdt_btns_count = 0
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = usdt_prices.get(name)
        if p:
            kb.button(
                text=f"💵 اعمال تتر {name} ({p:,} تومان)",
                callback_data=f"adm:rate:apply:usdt:{p}",
            )
            usdt_btns_count += 1

    kb.button(text="✏️ نرخ دلخواه تون", callback_data="adm:set:ton_rate_toman")
    kb.button(text="✏️ نرخ دلخواه تتر", callback_data="adm:set:usdt_rate_toman")
    kb.button(text="🔙 بازگشت", callback_data="adm:settings:crypto")

    adjust_spec = [1] * ton_btns_count + [1] * usdt_btns_count + [2, 1]
    kb.adjust(*adjust_spec)

    return text, kb.as_markup()


def format_ton_rate_alert(
    market_data: dict,
    current_ton_rate: int,
    hour_str: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    """Format TON price notification showing Nobitex, Bitpin, Wallex, and Binance."""
    ton_prices = market_data.get("ton", {})
    global_usd = market_data.get("global_ton_usd") or market_data.get("binance_usd")
    global_source = market_data.get("global_ton_source") or "بایننس" 

    best_ton_p, best_ton_src = market_data.get("best_ton", (None, ""))

    if best_ton_p is not None and current_ton_rate > 0:
        diff_ton = best_ton_p - current_ton_rate
        percent = (diff_ton / current_ton_rate) * 100.0
        if diff_ton > 0:
            diff_str = f"{diff_ton:,}+ تومان"
            percent_str = f"(%{percent:.1f}+)"
        elif diff_ton < 0:
            diff_str = f"{abs(diff_ton):,}- تومان"
            percent_str = f"(%{abs(percent):.1f}-)"
        else:
            diff_str = "0 تومان"
            percent_str = "(0%)"
    else:
        diff_str = "—"
        percent_str = ""

    curr_ton_str = f"{current_ton_rate:,} تومان" if current_ton_rate > 0 else "— (تنظیم‌نشده)"
    time_header = f" — ساعت {hour_str}" if hour_str else ""

    lines = [
        f"💎 <b>استعلام نرخ لحظه‌ای تون (TON){time_header}</b>",
        "──────────────────",
        "📊 <b>قیمت لحظه‌ای تون در صرافی‌ها:</b>",
    ]

    closed = market_data.get("closed_status", {})
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = ton_prices.get(name)
        if p:
            val_str = f"<b>{p:,}</b> تومان"
        elif closed.get(f"{name}_ton"):
            val_str = f"⚠️ {closed[f'{name}_ton']}"
        else:
            val_str = "عدم دسترسی"
        lines.append(f"   🔹 {name} : {val_str}")

    if global_usd:
        lines.append(f"   🌐 {global_source} جهانی : <b>${global_usd:.2f}</b>")

    lines.append("")
    lines.append("⚙️ <b>وضعیت فعلی در فروشگاه:</b>")
    lines.append(f"   💎 نرخ فعلی تون : <b>{curr_ton_str}</b>")
    if current_ton_rate > 0 and best_ton_p is not None:
        lines.append(f"   📈 اختلاف تون : <b>{diff_str}</b> <b>{percent_str}</b>")
    elif best_ton_p is None:
        lines.append("   ⚠️ نرخ جدیدی از صرافی‌ها دریافت نشد")
    lines.append("")
    lines.append("💡 برای به‌روزرسانی نرخ در فروشگاه، دکمه مورد نظر را لمس فرمایید:")

    text = "\n".join(lines)
    kb = InlineKeyboardBuilder()

    ton_btns_count = 0
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = ton_prices.get(name)
        if p:
            kb.button(
                text=f"🔄 اعمال تون {name} ({p:,} تومان)",
                callback_data=f"adm:rate:apply:ton:{p}",
            )
            ton_btns_count += 1

    kb.adjust(1)

    return text, kb.as_markup()


def format_usdt_rate_alert(
    market_data: dict,
    current_usdt_rate: int,
    hour_str: str = "",
) -> tuple[str, InlineKeyboardMarkup]:
    """Format USDT price notification showing Nobitex, Bitpin, Wallex."""
    usdt_prices = market_data.get("usdt", {})

    best_usdt_p, best_usdt_src = market_data.get("best_usdt", (None, ""))
    ref_usdt_price = best_usdt_p or current_usdt_rate

    diff_usdt = ref_usdt_price - current_usdt_rate
    if current_usdt_rate > 0:
        percent = (diff_usdt / current_usdt_rate) * 100.0
    else:
        percent = 0.0

    if diff_usdt > 0:
        diff_str = f"{diff_usdt:,}+ تومان"
        percent_str = f"(%{percent:.1f}+)"
    elif diff_usdt < 0:
        diff_str = f"{abs(diff_usdt):,}- تومان"
        percent_str = f"(%{abs(percent):.1f}-)"
    else:
        diff_str = "0 تومان"
        percent_str = "(0%)"

    curr_usdt_str = f"{current_usdt_rate:,} تومان" if current_usdt_rate > 0 else "—"
    time_header = f" — ساعت {hour_str}" if hour_str else ""

    lines = [
        f"💵 <b>استعلام نرخ لحظه‌ای تتر (USDT / دلار){time_header}</b>",
        "──────────────────",
        "📊 <b>قیمت لحظه‌ای تتر در صرافی‌ها:</b>",
    ]

    closed = market_data.get("closed_status", {})
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = usdt_prices.get(name)
        if p:
            val_str = f"<b>{p:,}</b> تومان"
        elif closed.get(f"{name}_usdt"):
            val_str = f"⚠️ {closed[f'{name}_usdt']}"
        else:
            val_str = "عدم دسترسی"
        lines.append(f"   🔹 {name} : {val_str}")

    lines.append("")
    lines.append("⚙️ <b>وضعیت فعلی در فروشگاه:</b>")
    lines.append(f"   💵 نرخ مبنای تتر : <b>{curr_usdt_str}</b>")
    if current_usdt_rate > 0 and ref_usdt_price:
        lines.append(f"   📈 اختلاف تتر : <b>{diff_str}</b> <b>{percent_str}</b>")
    lossless_stars = round(ref_usdt_price * 0.0143)
    fragment_stars = round(ref_usdt_price * 0.015)
    lines.append(f"   ⭐️ نرخ بدون ضرر استارز (0.0143$) : <b>{lossless_stars:,} تومان</b>")
    lines.append(f"   🏷 نرخ فرگمنت استارز (0.015$) : <b>{fragment_stars:,} تومان</b>")
    lines.append("")
    lines.append("💡 برای به‌روزرسانی نرخ در فروشگاه، دکمه مورد نظر را لمس فرمایید:")

    text = "\n".join(lines)
    kb = InlineKeyboardBuilder()

    usdt_btns_count = 0
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = usdt_prices.get(name)
        if p:
            kb.button(
                text=f"💵 اعمال تتر {name} ({p:,} تومان)",
                callback_data=f"adm:rate:apply:usdt:{p}",
            )
            usdt_btns_count += 1

    if best_usdt_p:
        lossless_stars_best = round(best_usdt_p * 0.0143)
        kb.button(
            text=f"⭐️ اعمال استارز بدون ضرر ({lossless_stars_best:,} تومان)",
            callback_data=f"adm:rate:apply:stars:{lossless_stars_best}",
        )

    kb.adjust(1)

    return text, kb.as_markup()


def _calc_diff_label(best_price: int | None, current_rate: int) -> str:
    if best_price is not None and current_rate > 0:
        diff = best_price - current_rate
        pct = diff / current_rate * 100.0
        if diff > 0:
            return f"{diff:,}+ ت (%{pct:.1f}+)"
        if diff < 0:
            return f"{abs(diff):,}- ت (%{abs(pct):.1f}-)"
        return "بدون تغییر"
    return "تنظیم‌نشده" if current_rate <= 0 else "دریافت نشد"


def format_full_crypto_market_alert(
    market_data: dict,
    store,
    hour_str: str = "",
) -> tuple[str, InlineKeyboardMarkup | None]:
    """Format comprehensive market notification covering TON, USDT, TRX, POL, BNB, DOGE, SOL, XRP, XLM, Stars, and EUR."""
    ton_prices = market_data.get("ton", {})
    usdt_prices = market_data.get("usdt", {})
    global_usd = market_data.get("global_ton_usd") or market_data.get("binance_usd")
    global_source = market_data.get("global_ton_source") or "بایننس"

    def _rate(field: str) -> int:
        val = getattr(store, field, 0)
        return int(val) if isinstance(val, (int, float)) else 0

    current_ton_rate = _rate("ton_rate_toman")
    current_usdt_rate = _rate("usdt_rate_toman")
    current_stars_rate = _rate("stars_rate_toman")
    current_eur_rate = _rate("eur_rate_toman")

    best_ton_p, _ = market_data.get("best_ton", (None, ""))
    best_usdt_p, _ = market_data.get("best_usdt", (None, ""))
    diff_ton_str = _calc_diff_label(best_ton_p, current_ton_rate)
    diff_usdt_str = _calc_diff_label(best_usdt_p, current_usdt_rate)

    ref_usdt = best_usdt_p or current_usdt_rate
    lossless_stars = max(100, round(ref_usdt * 0.0143)) if ref_usdt else 0
    fragment_stars = round(ref_usdt * 0.015)

    time_header = f" — ساعت {hour_str}" if hour_str else ""
    closed = market_data.get("closed_status", {})

    def _bot_rate_line(rate: int, diff_str: str) -> str:
        if rate > 0:
            return f"   ⚙️ فعلی در بات: <b>{rate:,} ت</b> ({diff_str})"
        return "   ⚙️ فعلی در بات: <b>— (تنظیم‌نشده)</b>"

    def _append_coin_section(title: str, prices: dict, closed_key: str, global_val: float | None, current_rate: int, best_price: int | None, usd_fmt: str = ".4f") -> None:
        lines.append("")
        lines.append(title)
        for name in ("نوبیتکس", "بیت‌پین", "والکس"):
            p = prices.get(name)
            if p:
                val = f"<b>{p:,}</b> تومان"
            elif closed.get(f"{name}_{closed_key}"):
                val = f"⚠️ {closed[f'{name}_{closed_key}']}"
            else:
                val = "عدم دسترسی"
            lines.append(f"   ▫️ {name}: {val}")
        if global_val:
            lines.append(f"   🌐 بایننس جهانی: <b>${global_val:{usd_fmt}}</b>")
        lines.append(_bot_rate_line(current_rate, _calc_diff_label(best_price, current_rate)))

    lines = [
        f"📊 <b>گزارش جامع نرخ لحظه‌ای ارزها{time_header}</b>",
        "──────────────────",
        "💎 <b>قیمت تون (TON):</b>",
    ]
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = ton_prices.get(name)
        if p:
            val = f"<b>{p:,}</b> تومان"
        elif closed.get(f"{name}_ton"):
            val = f"⚠️ {closed[f'{name}_ton']}"
        else:
            val = "عدم دسترسی"
        lines.append(f"   ▫️ {name}: {val}")
    if global_usd:
        lines.append(f"   🌐 {global_source} جهانی: <b>${global_usd:.2f}</b>")
    lines.append(_bot_rate_line(current_ton_rate, diff_ton_str))

    lines.append("")
    lines.append("💵 <b>قیمت تتر (USDT / دلار):</b>")
    for name in ("نوبیتکس", "بیت‌پین", "والکس"):
        p = usdt_prices.get(name)
        if p:
            val = f"<b>{p:,}</b> تومان"
        elif closed.get(f"{name}_usdt"):
            val = f"⚠️ {closed[f'{name}_usdt']}"
        else:
            val = "عدم دسترسی"
        lines.append(f"   ▫️ {name}: {val}")
    lines.append(_bot_rate_line(current_usdt_rate, diff_usdt_str))

    for key, title, rate_field, usd_fmt in (
        ("trx", "🔴 <b>قیمت ترون (TRX):</b>", "trx_rate_toman", ".4f"),
        ("pol", "🟣 <b>قیمت پلیگان (POL):</b>", "pol_rate_toman", ".4f"),
        ("bnb", "🟡 <b>قیمت بایننس کوین (BNB):</b>", "bnb_rate_toman", ".2f"),
        ("doge", "🐕 <b>قیمت دوج‌کوین (DOGE):</b>", "doge_rate_toman", ".4f"),
        ("sol", "🟣 <b>قیمت سولانا (SOL):</b>", "sol_rate_toman", ".2f"),
        ("xrp", "💧 <b>قیمت ریپل (XRP):</b>", "xrp_rate_toman", ".4f"),
        ("xlm", "🚀 <b>قیمت استلار (XLM):</b>", "xlm_rate_toman", ".4f"),
    ):
        best_p, _ = market_data.get(f"best_{key}", (None, ""))
        _append_coin_section(
            title,
            market_data.get(key, {}),
            key,
            market_data.get(f"binance_{key}_usd"),
            _rate(rate_field),
            best_p,
            usd_fmt=usd_fmt,
        )

    lines.append("")
    lines.append("⭐️ <b>نرخ پیشنهادی استارز:</b>")
    if lossless_stars > 0:
        lines.append(f"   ▫️ بدون ضرر (0.0143$): <b>{lossless_stars:,} تومان</b>")
        lines.append(f"   ▫️ خرید فرگمنت (0.015$): <b>{fragment_stars:,} تومان</b>")
    else:
        lines.append("   ▫️ بدون ضرر / فرگمنت: — (وابسته به نرخ تتر)")
    curr_stars_str = f"{current_stars_rate:,} ت" if current_stars_rate > 0 else "— (تنظیم‌نشده)"
    lines.append(f"   ⚙️ فعلی در بات: <b>{curr_stars_str}</b>")

    lines.append("")
    curr_eur_str = f"{current_eur_rate:,} تومان" if current_eur_rate > 0 else "— (تنظیم‌نشده)"
    lines.append(f"💶 <b>نرخ مبنای یورو در بات:</b> <b>{curr_eur_str}</b>")

    return "\n".join(lines), None

