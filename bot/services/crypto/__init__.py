"""Cryptocurrency services package (TON, TRX, POL, BNB, DOGE, SOL, XRP, XLM, Nobitex)."""
from bot.services.crypto.bnb import (
    fetch_bnb_rate,
    notify_bnb_credit,
    verify_and_credit_bnb_invoice,
    verify_bnb_transaction,
)
from bot.services.crypto.doge import (
    fetch_doge_rate,
    notify_doge_credit,
    verify_and_credit_doge_invoice,
    verify_doge_transaction,
)
from bot.services.crypto.notifications import notify_crypto_credit
from bot.services.crypto.pol import (
    fetch_pol_rate,
    notify_pol_credit,
    verify_and_credit_pol_invoice,
    verify_polygon_transaction,
)
from bot.services.crypto.sol import (
    fetch_sol_rate,
    notify_sol_credit,
    verify_and_credit_sol_invoice,
    verify_sol_transaction,
)
from bot.services.crypto.ton import fetch_ton_transactions, verify_and_credit_ton_invoice
from bot.services.crypto.trx import (
    fetch_trx_rate,
    notify_trx_credit,
    verify_and_credit_trx_invoice,
    verify_tron_transaction,
)
from bot.services.crypto.xlm import (
    fetch_xlm_rate,
    notify_xlm_credit,
    verify_and_credit_xlm_invoice,
    verify_xlm_transaction,
)
from bot.services.crypto.xrp import (
    fetch_xrp_rate,
    notify_xrp_credit,
    verify_and_credit_xrp_invoice,
    verify_xrp_transaction,
)

__all__ = [
    "fetch_ton_transactions",
    "verify_and_credit_ton_invoice",
    "fetch_trx_rate",
    "verify_tron_transaction",
    "verify_and_credit_trx_invoice",
    "notify_trx_credit",
    "fetch_pol_rate",
    "verify_polygon_transaction",
    "verify_and_credit_pol_invoice",
    "notify_pol_credit",
    "fetch_bnb_rate",
    "verify_bnb_transaction",
    "verify_and_credit_bnb_invoice",
    "notify_bnb_credit",
    "fetch_doge_rate",
    "verify_doge_transaction",
    "verify_and_credit_doge_invoice",
    "notify_doge_credit",
    "fetch_sol_rate",
    "verify_sol_transaction",
    "verify_and_credit_sol_invoice",
    "notify_sol_credit",
    "fetch_xrp_rate",
    "verify_xrp_transaction",
    "verify_and_credit_xrp_invoice",
    "notify_xrp_credit",
    "fetch_xlm_rate",
    "verify_xlm_transaction",
    "verify_and_credit_xlm_invoice",
    "notify_xlm_credit",
    "notify_crypto_credit",
]
