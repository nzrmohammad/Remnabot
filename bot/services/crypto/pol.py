"""POL (Polygon Ecosystem Token) on-chain payment processor and verification service."""
from __future__ import annotations

from typing import Any

import aiohttp  # noqa: F401 - exposed for test compatibility

from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.crypto.chains import (
    CHAIN_GATEWAY_SPECS,
    resolve_coin_toman_rate,
    resolve_rpc_list,
    verify_and_credit_chain_invoice,
)
from bot.services.crypto.evm import normalize_evm_tx_hash, verify_evm_transaction

POLYGON_RPCS = [
    "https://polygon-rpc.com",
    "https://rpc.ankr.com/polygon",
    "https://polygon-bor-rpc.publicnode.com",
    "https://1rpc.io/matic",
]


async def fetch_pol_rate(store_rate: int = 0) -> int:
    """Resolve POL/Toman rate. Uses store setting if configured, else polls Nobitex/Binance live."""
    return await resolve_coin_toman_rate(
        "POL",
        ("pol-rls", "matic-rls", "pol-irt", "matic-irt"),
        ("POLUSDT", "MATICUSDT"),
        store_rate=store_rate,
    )


async def verify_polygon_transaction(
    tx_hash: str,
    expected_address: str,
    min_wei: int,
    min_timestamp_ms: int = 0,
    max_wei: int | None = None,
    max_timestamp_ms: int = 0,
) -> tuple[bool, str, int]:
    """Verify on-chain Polygon transaction via shared EVM JSON-RPC verifier."""
    return await verify_evm_transaction(
        tx_hash=tx_hash,
        expected_address=expected_address,
        min_wei=min_wei,
        rpcs=resolve_rpc_list("POLYGON_RPC_URLS", POLYGON_RPCS),
        coin_symbol="POL",
        chain_name_fa="پالیگان",
        dust_cap_wei=40_000_000_000_000,
        decimals=4,
        min_timestamp_ms=min_timestamp_ms,
        max_wei=max_wei,
        max_timestamp_ms=max_timestamp_ms,
    )


async def notify_pol_credit(
    bot: Any,
    session: Any,
    invoice: Any,
    new_bal: int,
    tx_hash: str,
    *,
    send_user: bool = True,
) -> None:
    """Send Telegram notifications to user and admin topic AFTER DB commit."""
    from bot.services.crypto.notifications import notify_crypto_credit

    clean_tx = normalize_evm_tx_hash(tx_hash)
    await notify_crypto_credit(
        bot,
        session,
        invoice,
        new_bal,
        currency_code="POL",
        currency_fa="پالیگان",
        emoji="🟣",
        explorer_label="PolygonScan",
        tx_url=f"https://polygonscan.com/tx/{clean_tx}",
        send_user=send_user,
    )


async def verify_and_credit_pol_invoice(
    session: Any,
    invoice: Any,
    tx_hash: str,
    bot: Any = None,
    *,
    notify: bool = True,
) -> tuple[bool, int, str]:
    """Atomically verify and credit a POL invoice."""
    return await verify_and_credit_chain_invoice(
        session=session,
        invoice=invoice,
        tx_hash=tx_hash,
        spec=CHAIN_GATEWAY_SPECS["POL"],
        verify_tx_fn=verify_polygon_transaction,
        normalize_hash_fn=normalize_evm_tx_hash,
        bot=bot,
        notify=notify,
        crypto_repo_cls=CryptoRepository,
        wallet_repo_cls=WalletRepository,
    )
