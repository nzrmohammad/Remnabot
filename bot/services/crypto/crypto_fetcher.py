"""Crypto exchange price fetchers (Nobitex, Bitpin, Wallex, Tetherland, Ramzinex, Binance)."""
import asyncio
import logging

import aiohttp

from bot.config import get_settings
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

_ALTCOIN_MARKET_SPECS: dict[str, dict[str, tuple[str, ...]]] = {
    "trx": {
        "nobitex": ("trx-rls", "trx-irt"),
        "bitpin_tmn": ("TRX_IRT", "TRX_TMN", "TRXIRT"),
        "bitpin_rls": ("TRX_RLS",),
        "wallex": ("TRXTMN", "TRXIRT"),
        "binance": ("TRXUSDT",),
    },
    "pol": {
        "nobitex": ("pol-rls", "pol-irt", "matic-rls", "matic-irt"),
        "bitpin_tmn": ("POL_IRT", "POL_TMN", "POLIRT", "MATIC_IRT", "MATIC_TMN"),
        "bitpin_rls": ("POL_RLS", "MATIC_RLS"),
        "wallex": ("POLTMN", "POLIRT", "MATICTMN", "MATICIRT"),
        "binance": ("POLUSDT", "MATICUSDT"),
    },
    "bnb": {
        "nobitex": ("bnb-rls", "bnb-irt"),
        "bitpin_tmn": ("BNB_IRT", "BNB_TMN", "BNBIRT"),
        "bitpin_rls": ("BNB_RLS",),
        "wallex": ("BNBTMN", "BNBIRT"),
        "binance": ("BNBUSDT",),
    },
    "doge": {
        "nobitex": ("doge-rls", "doge-irt"),
        "bitpin_tmn": ("DOGE_IRT", "DOGE_TMN", "DOGEIRT"),
        "bitpin_rls": ("DOGE_RLS",),
        "wallex": ("DOGETMN", "DOGEIRT"),
        "binance": ("DOGEUSDT",),
    },
    "sol": {
        "nobitex": ("sol-rls", "sol-irt"),
        "bitpin_tmn": ("SOL_IRT", "SOL_TMN", "SOLIRT"),
        "bitpin_rls": ("SOL_RLS",),
        "wallex": ("SOLTMN", "SOLIRT"),
        "binance": ("SOLUSDT",),
    },
    "xrp": {
        "nobitex": ("xrp-rls", "xrp-irt"),
        "bitpin_tmn": ("XRP_IRT", "XRP_TMN", "XRPIRT"),
        "bitpin_rls": ("XRP_RLS",),
        "wallex": ("XRPTMN", "XRPIRT"),
        "binance": ("XRPUSDT",),
    },
    "xlm": {
        "nobitex": ("xlm-rls", "xlm-irt"),
        "bitpin_tmn": ("XLM_IRT", "XLM_TMN", "XLMIRT"),
        "bitpin_rls": ("XLM_RLS",),
        "wallex": ("XLMTMN", "XLMIRT"),
        "binance": ("XLMUSDT",),
    },
}


async def fetch_all_exchange_prices(usdt_rate: int | None = None) -> dict:
    """Fetch live TON, USDT, EUR, TRX, POL, BNB, DOGE, SOL, XRP, and XLM prices across exchanges."""
    settings = get_settings()
    proxy = settings.IRAN_PROXY.strip() if getattr(settings, "IRAN_PROXY", "") else None

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "fa,en-US;q=0.9,en;q=0.8",
        "Referer": "https://nobitex.ir/",
    }
    timeout = aiohttp.ClientTimeout(total=5, connect=2.0)

    ton_prices: dict[str, int] = {}
    usdt_prices: dict[str, int] = {}
    eur_prices: dict[str, int] = {}
    alt_prices: dict[str, dict[str, int]] = {k: {} for k in _ALTCOIN_MARKET_SPECS}
    binance_alt_usd: dict[str, float | None] = {k: None for k in _ALTCOIN_MARKET_SPECS}
    closed_status: dict[str, str] = {}
    binance_ton_usd: float | None = None
    binance_eur_usd: float | None = None
    global_ton_usd: float | None = None
    global_ton_source: str = ""

    async with shared_http_session(timeout=timeout) as session:
        def _http_get(url: str, **kwargs):
            kwargs.setdefault("headers", headers)
            kwargs.setdefault("timeout", timeout)
            return session.get(url, **kwargs)

        # 1. Nobitex
        async def _fetch_nobitex():
            # First fetch stats to verify market active/closed status
            try:
                async with _http_get("https://apiv2.nobitex.ir/market/stats", proxy=proxy) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        st = data.get("stats", {})

                        # TON stats
                        ton_info = st.get("gram-rls") or st.get("ton-rls")
                        if ton_info:
                            if ton_info.get("isClosed") or ton_info.get("status") == "closed":
                                closed_status["نوبیتکس_ton"] = "موقتاً غیرفعال (محدودیت نظارتی)"
                            elif ton_info.get("latest"):
                                ton_prices["نوبیتکس"] = int(float(ton_info["latest"]) // 10)

                        # USDT stats
                        usdt_info = st.get("usdt-rls")
                        if usdt_info:
                            if usdt_info.get("isClosed") or usdt_info.get("status") == "closed":
                                closed_status["نوبیتکس_usdt"] = "موقتاً غیرفعال (محدودیت نظارتی)"
                            elif usdt_info.get("latest"):
                                usdt_prices["نوبیتکس"] = int(float(usdt_info["latest"]) // 10)

                        # EUR stats
                        eur_info = st.get("eur-rls") or st.get("eur-irt")
                        if eur_info:
                            if eur_info.get("isClosed") or eur_info.get("status") == "closed":
                                closed_status["نوبیتکس_eur"] = "موقتاً غیرفعال (محدودیت نظارتی)"
                            elif eur_info.get("latest"):
                                eur_prices["نوبیتکس"] = int(float(eur_info["latest"]) // 10)

                        # Altcoins stats (TRX, POL, BNB, DOGE, SOL)
                        for coin_key, spec in _ALTCOIN_MARKET_SPECS.items():
                            for market_sym in spec["nobitex"]:
                                c_info = st.get(market_sym)
                                if not c_info:
                                    continue
                                if c_info.get("isClosed") or c_info.get("status") == "closed":
                                    closed_status[f"نوبیتکس_{coin_key}"] = "موقتاً غیرفعال"
                                    break
                                if c_info.get("latest"):
                                    alt_prices[coin_key]["نوبیتکس"] = int(float(c_info["latest"]) // 10)
                                    break
            except Exception as e:
                logger.debug("Nobitex stats failed: %s", e)

            # Orderbook as secondary for TON only if market is active and not already obtained
            if not closed_status.get("نوبیتکس_ton") and "نوبیتکس" not in ton_prices:
                for symbol in ("GRAMIRT", "TONIRT"):
                    try:
                        async with _http_get(f"https://apiv2.nobitex.ir/v2/orderbook/{symbol}", proxy=proxy) as resp:
                            if resp.status == 200:
                                data = await resp.json()
                                if not data.get("isClosed") and data.get("status") != "closed":
                                    p = data.get("lastTradePrice")
                                    if p:
                                        ton_prices["نوبیتکس"] = int(float(p) // 10)
                                        break
                    except Exception as exc:
                        logger.warning("Nobitex orderbook fetch failed for %s: %s", symbol, exc)

        # 2. Bitpin
        async def _fetch_bitpin():
            for bitpin_domain in ("api.bitpin.org", "api.bitpin.ir"):
                try:
                    async with _http_get(f"https://{bitpin_domain}/v1/mkt/markets/", proxy=proxy) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            results = data.get("results") or (data if isinstance(data, list) else [])
                            for m in results:
                                code = (m.get("code") or "").upper()
                                if code in ("GRAM_IRT", "TON_IRT"):
                                    p = m.get("price") or (m.get("order_book_info") or {}).get("last_trade_price")
                                    if p:
                                        ton_prices["بیت‌پین"] = int(float(p))
                                elif code in ("GRAM_RLS", "TON_RLS"):
                                    p = m.get("price") or (m.get("order_book_info") or {}).get("last_trade_price")
                                    if p:
                                        ton_prices["بیت‌پین"] = int(float(p) // 10)
                                elif code == "USDT_IRT":
                                    p = m.get("price") or (m.get("order_book_info") or {}).get("last_trade_price")
                                    if p:
                                        usdt_prices["بیت‌پین"] = int(float(p))
                                elif code == "USDT_RLS":
                                    p = m.get("price") or (m.get("order_book_info") or {}).get("last_trade_price")
                                    if p:
                                        usdt_prices["بیت‌پین"] = int(float(p) // 10)
                                else:
                                    for coin_key, spec in _ALTCOIN_MARKET_SPECS.items():
                                        if code in spec["bitpin_tmn"]:
                                            p = m.get("price") or (m.get("order_book_info") or {}).get("last_trade_price")
                                            if p:
                                                alt_prices[coin_key]["بیت‌پین"] = int(float(p))
                                            break
                                        if code in spec["bitpin_rls"]:
                                            p = m.get("price") or (m.get("order_book_info") or {}).get("last_trade_price")
                                            if p:
                                                alt_prices[coin_key]["بیت‌پین"] = int(float(p) // 10)
                                            break
                            if "بیت‌پین" in ton_prices or "بیت‌پین" in usdt_prices:
                                break
                except Exception as e:
                    logger.debug("Bitpin %s failed: %s", bitpin_domain, e)

        # 3. Wallex
        async def _fetch_wallex():
            try:
                async with _http_get("https://api.wallex.ir/v1/markets", proxy=proxy) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        symbols = (data.get("result") or {}).get("symbols") or {}
                        for sym in ("GRAMTMN", "GRAMIRT", "TONTMN", "TONIRT"):
                            if sym in symbols:
                                lp = (symbols[sym].get("stats") or {}).get("lastPrice")
                                if lp and str(lp).strip() not in ("", "-"):
                                    ton_prices["والکس"] = int(float(lp))
                                    break
                        for sym in ("USDTTMN", "USDTIRT"):
                            if sym in symbols:
                                lp = (symbols[sym].get("stats") or {}).get("lastPrice")
                                if lp and str(lp).strip() not in ("", "-"):
                                    usdt_prices["والکس"] = int(float(lp))
                                    break
                        for coin_key, spec in _ALTCOIN_MARKET_SPECS.items():
                            for sym in spec["wallex"]:
                                if sym in symbols:
                                    lp = (symbols[sym].get("stats") or {}).get("lastPrice")
                                    if lp and str(lp).strip() not in ("", "-"):
                                        alt_prices[coin_key]["والکس"] = int(float(lp))
                                        break
            except Exception as e:
                logger.debug("Wallex failed: %s", e)

        # 4. TetherLand (تترلند)
        async def _fetch_tetherland():
            try:
                async with _http_get("https://api.tetherland.com/currencies", proxy=proxy) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        p = (data.get("data", {}).get("currencies", {}).get("USDT", {})).get("price")
                        if p:
                            usdt_prices["تترلند"] = int(float(p))
            except Exception as e:
                logger.debug("Tetherland failed: %s", e)

        # 5. Ramzinex (رمزینکس)
        async def _fetch_ramzinex():
            try:
                async with _http_get("https://publicapi.ramzinex.com/exchange/api/v1.0/exchange/pairs/11", proxy=proxy) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        sell = (data.get("data") or {}).get("sell")
                        if sell:
                            usdt_prices["رمزینکس"] = int(float(sell) // 10)
            except Exception as e:
                logger.debug("Ramzinex USDT failed: %s", e)

            try:
                async with _http_get("https://publicapi.ramzinex.com/exchange/api/v1.0/exchange/pairs/272", proxy=proxy) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        sell = (data.get("data") or {}).get("sell")
                        if sell:
                            ton_prices["رمزینکس"] = int(float(sell) // 10)
            except Exception as e:
                logger.debug("Ramzinex TON failed: %s", e)

        # 6. Binance (global) & TonAPI
        async def _fetch_binance():
            nonlocal binance_ton_usd, binance_eur_usd, global_ton_usd, global_ton_source
            # 1. Binance spot: Toncoin spot trades under active symbol GRAMUSDT
            try:
                async with _http_get("https://api.binance.com/api/v3/ticker/price?symbol=GRAMUSDT") as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        p = float(data.get("price", "0"))
                        if p > 0:
                            binance_ton_usd = p
                            global_ton_usd = p
                            global_ton_source = "بایننس"
            except Exception as e:
                logger.debug("Binance GRAMUSDT failed: %s", e)

            # 2. TonAPI official fallback if Binance did not return a valid price
            if not global_ton_usd:
                try:
                    async with _http_get("https://tonapi.io/v2/rates?tokens=ton&currencies=usd") as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            p = float((data.get("rates", {}).get("TON", {}).get("prices", {})).get("USD", 0))
                            if p > 0:
                                binance_ton_usd = round(p, 4)
                                global_ton_usd = round(p, 4)
                                global_ton_source = "TonAPI"
                except Exception as e:
                    logger.debug("TonAPI rates failed: %s", e)

            # 3. CoinGecko fallback
            if not global_ton_usd:
                try:
                    async with _http_get("https://api.coingecko.com/api/v3/simple/price?ids=the-open-network&vs_currencies=usd") as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            p = float(data.get("the-open-network", {}).get("usd", 0))
                            if p > 0:
                                binance_ton_usd = round(p, 4)
                                global_ton_usd = round(p, 4)
                                global_ton_source = "CoinGecko"
                except Exception as e:
                    logger.debug("CoinGecko rates failed: %s", e)

            if not global_ton_usd:
                logger.warning("All global TON price sources (Binance, TonAPI, CoinGecko) failed!")

            try:
                async with _http_get("https://api.binance.com/api/v3/ticker/price?symbol=EURUSDT") as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        p = float(data.get("price", "0"))
                        if p > 0:
                            binance_eur_usd = p
            except Exception as e:
                logger.debug("Binance EUR failed: %s", e)

            for coin_key, spec in _ALTCOIN_MARKET_SPECS.items():
                try:
                    for sym in spec["binance"]:
                        async with _http_get(f"https://api.binance.com/api/v3/ticker/price?symbol={sym}") as resp:
                            if resp.status == 200:
                                data = await resp.json()
                                p = float(data.get("price", "0"))
                                if p > 0:
                                    binance_alt_usd[coin_key] = p
                                    break
                except Exception as e:
                    logger.debug("Binance %s failed: %s", coin_key.upper(), e)

        await asyncio.gather(
            _fetch_nobitex(),
            _fetch_bitpin(),
            _fetch_wallex(),
            _fetch_tetherland(),
            _fetch_ramzinex(),
            _fetch_binance(),
            return_exceptions=True,
        )

    # Priority for single best TON: Nobitex > Ramzinex > Bitpin > Wallex > Binance
    best_ton_price: int | None = None
    best_ton_source = ""
    for src in ("نوبیتکس", "رمزینکس", "بیت‌پین", "والکس"):
        if src in ton_prices:
            best_ton_price = ton_prices[src]
            best_ton_source = src
            break

    effective_usdt = (
        usdt_prices.get("نوبیتکس")
        or usdt_prices.get("تترلند")
        or usdt_prices.get("رمزینکس")
        or usdt_prices.get("بیت‌پین")
        or usdt_prices.get("والکس")
        or usdt_rate
    )
    effective_usdt = int(effective_usdt or 0)

    if best_ton_price is None and global_ton_usd and effective_usdt > 0:
        best_ton_price = int(round(global_ton_usd * effective_usdt))
        src_label = global_ton_source or "جهانی"
        best_ton_source = f"{src_label} (${global_ton_usd:.2f})"

    # Priority for single best USDT: Nobitex > Tetherland > Ramzinex > Bitpin > Wallex
    best_usdt_price: int | None = None
    best_usdt_source = ""
    for src in ("نوبیتکس", "تترلند", "رمزینکس", "بیت‌پین", "والکس"):
        if src in usdt_prices:
            best_usdt_price = usdt_prices[src]
            best_usdt_source = src
            break

    # Calculate EUR in Toman for all domestic exchanges based on Binance EUR/USDT benchmark (no hardcoded fallback)
    eur_rate_mult = binance_eur_usd if (binance_eur_usd and binance_eur_usd > 0) else None
    if eur_rate_mult:
        for exch_name in ("نوبیتکس", "تترلند", "رمزینکس", "بیت‌پین", "والکس"):
            if exch_name not in eur_prices and exch_name in usdt_prices:
                u_price = usdt_prices[exch_name]
                if u_price > 0:
                    eur_prices[exch_name] = int(round(u_price * eur_rate_mult))

        if "بایننس" not in eur_prices and effective_usdt > 0:
            eur_prices["بایننس"] = int(round(eur_rate_mult * effective_usdt))

    best_eur_price: int | None = None
    best_eur_source = ""
    for src in ("نوبیتکس", "تترلند", "رمزینکس", "بیت‌پین", "والکس", "بایننس"):
        if src in eur_prices:
            best_eur_price = eur_prices[src]
            best_eur_source = src if src != "بایننس" else f"بایننس (${binance_eur_usd:.3f})"
            break

    best_alts: dict[str, tuple[int | None, str]] = {}
    for coin_key in _ALTCOIN_MARKET_SPECS:
        best_p: int | None = None
        best_src = ""
        coin_map = alt_prices[coin_key]
        for src in ("نوبیتکس", "بیت‌پین", "والکس"):
            if src in coin_map:
                best_p = coin_map[src]
                best_src = src
                break
        usd_val = binance_alt_usd[coin_key]
        if best_p is None and usd_val and effective_usdt > 0:
            best_p = int(round(usd_val * effective_usdt))
            best_src = f"بایننس (${usd_val:.4f})"
        best_alts[coin_key] = (best_p, best_src)

    if not ton_prices:
        logger.warning(
            "All domestic exchange rates failed for TON; fallback=%s source=%r",
            best_ton_price, best_ton_source,
        )
    if not usdt_prices:
        logger.warning("All domestic exchange rates failed for USDT; fallback_usdt=%s", effective_usdt)
    if not alt_prices["trx"]:
        logger.warning(
            "All domestic exchange rates failed for TRX; fallback=%s source=%r",
            best_alts["trx"][0], best_alts["trx"][1],
        )

    return {
        "ton": ton_prices,
        "usdt": usdt_prices,
        "eur": eur_prices,
        "trx": alt_prices["trx"],
        "pol": alt_prices["pol"],
        "bnb": alt_prices["bnb"],
        "doge": alt_prices["doge"],
        "sol": alt_prices["sol"],
        "xrp": alt_prices["xrp"],
        "xlm": alt_prices["xlm"],
        "closed_status": closed_status,
        "binance_usd": global_ton_usd,
        "global_ton_usd": global_ton_usd,
        "global_ton_source": global_ton_source,
        "binance_eur_usd": binance_eur_usd,
        "binance_trx_usd": binance_alt_usd["trx"],
        "binance_pol_usd": binance_alt_usd["pol"],
        "binance_bnb_usd": binance_alt_usd["bnb"],
        "binance_doge_usd": binance_alt_usd["doge"],
        "binance_sol_usd": binance_alt_usd["sol"],
        "binance_xrp_usd": binance_alt_usd["xrp"],
        "binance_xlm_usd": binance_alt_usd["xlm"],
        "best_ton": (best_ton_price, best_ton_source),
        "best_usdt": (best_usdt_price, best_usdt_source),
        "best_eur": (best_eur_price, best_eur_source),
        "best_trx": best_alts["trx"],
        "best_pol": best_alts["pol"],
        "best_bnb": best_alts["bnb"],
        "best_doge": best_alts["doge"],
        "best_sol": best_alts["sol"],
        "best_xrp": best_alts["xrp"],
        "best_xlm": best_alts["xlm"],
    }


async def fetch_ton_market_price(usdt_rate: int | None = None) -> tuple[int | None, str]:
    """Fetch latest TON price in Toman from Nobitex, Bitpin, Wallex, or global Binance.

    Returns (price_in_toman, source_name).
    """
    market_data = await fetch_all_exchange_prices(usdt_rate=usdt_rate)
    p, src = market_data.get("best_ton", (None, ""))
    if p is not None:
        return p, src
    return None, ""


async def fetch_nobitex_ton_price() -> int | None:
    """Fetch latest TON/IRT price in Toman (backward compatible)."""
    price, _ = await fetch_ton_market_price()
    return price
