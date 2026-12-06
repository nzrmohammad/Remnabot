"""BNB (BNB Smart Chain / BEP-20) on-chain payment processor and verification service."""
from __future__ import annotations

from typing import Any

from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.crypto.chains import (
    CHAIN_GATEWAY_SPECS,
    resolve_coin_toman_rate,
    resolve_rpc_list,
    verify_and_credit_chain_invoice,
)
from bot.services.crypto.evm import normalize_evm_tx_hash, verify_evm_transaction

BSC_RPCS = [
    "https://bsc-dataseed.binance.org",
    "https://bsc-dataseed1.defibit.io",
    "https://bsc-rpc.publicnode.com",
    "https://1rpc.io/bnb",
]


async def fetch_bnb_rate(store_rate: int = 0) -> int:
    """Resolve BNB/Toman rate via store setting, Nobitex, or Binance BNBUSDT fallback."""
    return await resolve_coin_toman_rate(
        "BNB",
        ("bnb-rls", "bnb-irt"),
        ("BNBUSDT",),
        store_rate=store_rate,
    )


async def verify_bnb_transaction(
    tx_hash: str,
    expected_address: str,
    min_wei: int,
    min_timestamp_ms: int = 0,
    max_wei: int | None = None,
    max_timestamp_ms: int = 0,
) -> tuple[bool, str, int]:
    """Verify native BNB transfer on BNB Smart Chain (BSC) via JSON-RPC."""
    return await verify_evm_transaction(
        tx_hash=tx_hash,
        expected_address=expected_address,
        min_wei=min_wei,
        rpcs=resolve_rpc_list("BSC_RPC_URLS", BSC_RPCS),
        coin_symbol="BNB",
        chain_name_fa="بایننس اسمارت چین (BSC)",
        dust_cap_wei=4_000_000_000_000,
        decimals=5,
        min_timestamp_ms=min_timestamp_ms,
        max_wei=max_wei,
        max_timestamp_ms=max_timestamp_ms,
    )


async def notify_bnb_credit(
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
        currency_code="BNB",
        currency_fa="بایننس کوین",
        emoji="🟡",
        explorer_label="BscScan",
        tx_url=f"https://bscscan.com/tx/{clean_tx}",
        send_user=send_user,
    )


async def verify_and_credit_bnb_invoice(
    session: Any,
    invoice: Any,
    tx_hash: str,
    bot: Any = None,
    *,
    notify: bool = True,
) -> tuple[bool, int, str]:
    """Atomically verify and credit a BNB (BSC) invoice."""
    return await verify_and_credit_chain_invoice(
        session=session,
        invoice=invoice,
        tx_hash=tx_hash,
        spec=CHAIN_GATEWAY_SPECS["BNB"],
        verify_tx_fn=verify_bnb_transaction,
        normalize_hash_fn=normalize_evm_tx_hash,
        bot=bot,
        notify=notify,
        crypto_repo_cls=CryptoRepository,
        wallet_repo_cls=WalletRepository,
    )
