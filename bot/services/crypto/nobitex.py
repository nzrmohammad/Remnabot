"""Nobitex rate checker and daily scheduled notifier for TON & USDT prices.

Decomposed into submodules:
- crypto_fetcher.py: multi-exchange API price polling (Nobitex, Bitpin, Wallex, Tetherland, Ramzinex, Binance).
- crypto_rates.py: admin message and inline keyboard formatting.
- crypto_notifier.py: cron-like scheduled notifications in Tehran timezone.
"""
import logging

from bot.services.crypto.crypto_fetcher import (
    fetch_all_exchange_prices,
    fetch_nobitex_ton_price,
    fetch_ton_market_price,
)
from bot.services.crypto.crypto_notifier import (
    RATE_CHECK_HOURS,
    _seconds_until_next_target,
    nobitex_rate_loop,
    send_rate_notification,
)
from bot.services.crypto.crypto_rates import (
    format_full_crypto_market_alert,
    format_multi_rate_alert,
    format_rate_alert,
    format_ton_rate_alert,
    format_usdt_rate_alert,
    resolve_stars_rate,
)

logger = logging.getLogger(__name__)

_rates_cache: dict = {}
_rates_cache_time: float = 0.0


async def get_crypto_rates_summary(force_refresh: bool = False) -> dict:
    """Fetch live crypto rates summary formatted for web & admin dashboards with SWR caching."""
    import time
    global _rates_cache, _rates_cache_time
    now = time.time()
    if not force_refresh and _rates_cache and (now - _rates_cache_time < 60):
        return _rates_cache

    try:
        data = await fetch_all_exchange_prices()
        best_ton_price, best_ton_source = data.get("best_ton", (None, ""))
        best_usdt_price, best_usdt_source = data.get("best_usdt", (None, ""))
        best_eur_price, best_eur_source = data.get("best_eur", (None, ""))
        best_trx_price, best_trx_source = data.get("best_trx", (None, ""))
        best_pol_price, best_pol_source = data.get("best_pol", (None, ""))
        best_bnb_price, best_bnb_source = data.get("best_bnb", (None, ""))
        best_doge_price, best_doge_source = data.get("best_doge", (None, ""))
        best_sol_price, best_sol_source = data.get("best_sol", (None, ""))
        best_xrp_price, best_xrp_source = data.get("best_xrp", (None, ""))
        best_xlm_price, best_xlm_source = data.get("best_xlm", (None, ""))
        summary = {
            "ok": True,
            "ton_prices": data.get("ton", {}),
            "usdt_prices": data.get("usdt", {}),
            "eur_prices": data.get("eur", {}),
            "trx_prices": data.get("trx", {}),
            "pol_prices": data.get("pol", {}),
            "bnb_prices": data.get("bnb", {}),
            "doge_prices": data.get("doge", {}),
            "sol_prices": data.get("sol", {}),
            "xrp_prices": data.get("xrp", {}),
            "xlm_prices": data.get("xlm", {}),
            "closed_status": data.get("closed_status", {}),
            "binance_usd": data.get("binance_usd"),
            "global_ton_usd": data.get("global_ton_usd"),
            "global_ton_source": data.get("global_ton_source", ""),
            "binance_eur_usd": data.get("binance_eur_usd"),
            "binance_trx_usd": data.get("binance_trx_usd"),
            "binance_pol_usd": data.get("binance_pol_usd"),
            "binance_bnb_usd": data.get("binance_bnb_usd"),
            "binance_doge_usd": data.get("binance_doge_usd"),
            "binance_sol_usd": data.get("binance_sol_usd"),
            "binance_xrp_usd": data.get("binance_xrp_usd"),
            "binance_xlm_usd": data.get("binance_xlm_usd"),
            "best_ton": {"price": best_ton_price, "source": best_ton_source},
            "best_usdt": {"price": best_usdt_price, "source": best_usdt_source},
            "best_eur": {"price": best_eur_price, "source": best_eur_source},
            "best_trx": {"price": best_trx_price, "source": best_trx_source},
            "best_pol": {"price": best_pol_price, "source": best_pol_source},
            "best_bnb": {"price": best_bnb_price, "source": best_bnb_source},
            "best_doge": {"price": best_doge_price, "source": best_doge_source},
            "best_sol": {"price": best_sol_price, "source": best_sol_source},
            "best_xrp": {"price": best_xrp_price, "source": best_xrp_source},
            "best_xlm": {"price": best_xlm_price, "source": best_xlm_source},
        }
        if any((best_ton_price, best_usdt_price, best_eur_price, best_trx_price, best_pol_price, best_bnb_price, best_doge_price, best_sol_price, best_xrp_price, best_xlm_price)):
            _rates_cache = summary
            _rates_cache_time = now
        return summary
    except Exception as exc:
        logger.warning("Error fetching live crypto rates: %s", exc)
        if _rates_cache and (now - _rates_cache_time < 300):
            return _rates_cache
        return {"ok": False, "error": "خطا در برقراری ارتباط با صرافی‌ها یا تایم‌اوت شبکه"}


__all__ = [
    "RATE_CHECK_HOURS",
    "fetch_all_exchange_prices",
    "fetch_ton_market_price",
    "fetch_nobitex_ton_price",
    "format_rate_alert",
    "format_multi_rate_alert",
    "format_ton_rate_alert",
    "format_usdt_rate_alert",
    "format_full_crypto_market_alert",
    "_seconds_until_next_target",
    "send_rate_notification",
    "nobitex_rate_loop",
    "get_crypto_rates_summary",
    "resolve_stars_rate",
]
