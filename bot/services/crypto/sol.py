"""SOL (Solana Mainnet) on-chain payment processor and verification service."""
from __future__ import annotations

import logging
import re
from typing import Any

import aiohttp

from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.crypto.chains import (
    CHAIN_GATEWAY_SPECS,
    resolve_coin_toman_rate,
    resolve_rpc_list,
    verify_and_credit_chain_invoice,
)
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

SOLANA_RPCS = [
    "https://api.mainnet-beta.solana.com",
    "https://solana-rpc.publicnode.com",
    "https://rpc.ankr.com/solana",
]

_BASE58_SIG_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{64,96}$")
_HEADERS = {"Content-Type": "application/json", "User-Agent": "Remnabot/1.0"}


def normalize_sol_tx_sig(tx_sig: str) -> str:
    return (tx_sig or "").strip()


def _extract_sol_transfer_summary(
    result: dict[str, Any],
    expected_address: str,
    *,
    forensic: bool = False,
) -> tuple[int, str, str]:
    """Extract (lamports_received_by_expected, sender_pubkey, primary_recipient) from getTransaction."""
    meta = result.get("meta") or {}
    msg = (result.get("transaction") or {}).get("message") or {}
    raw_keys = msg.get("accountKeys") or []
    keys = [str(k.get("pubkey") if isinstance(k, dict) else k) for k in raw_keys]

    transfer_sum = 0
    first_src = ""
    first_dst = ""
    best_amt = 0
    best_src = ""
    best_dst = ""

    def _scan_ix(ix_list: list[Any]) -> None:
        nonlocal transfer_sum, first_src, first_dst, best_amt, best_src, best_dst
        for ix in ix_list or []:
            if not isinstance(ix, dict):
                continue
            parsed = ix.get("parsed")
            if ix.get("program") == "system" and isinstance(parsed, dict) and parsed.get("type") == "transfer":
                info = parsed.get("info") or {}
                src = str(info.get("source") or "")
                dst = str(info.get("destination") or "")
                amt = int(info.get("lamports") or 0)
                if not first_src and src:
                    first_src = src
                if not first_dst and dst:
                    first_dst = dst
                if amt > best_amt and (not src or dst != src):
                    best_amt = amt
                    best_src = src
                    best_dst = dst
                if expected_address and dst == expected_address and amt > 0:
                    transfer_sum += amt

    _scan_ix(msg.get("instructions") or [])
    for inner in (meta.get("innerInstructions") or []):
        if isinstance(inner, dict):
            _scan_ix(inner.get("instructions") or [])

    if not first_src and keys:
        first_src = keys[0]

    net_delta = 0
    if expected_address and expected_address in keys:
        idx = keys.index(expected_address)
        pre = meta.get("preBalances") or []
        post = meta.get("postBalances") or []
        if idx < len(pre) and idx < len(post):
            net_delta = max(0, int(post[idx]) - int(pre[idx]))
            first_dst = expected_address

    best_delta = 0
    best_delta_dst = ""
    if not first_dst or (forensic and transfer_sum == 0 and net_delta == 0):
        pre = meta.get("preBalances") or []
        post = meta.get("postBalances") or []
        for i, key in enumerate(keys):
            if i < len(pre) and i < len(post):
                gain = int(post[i]) - int(pre[i])
                if gain > best_delta:
                    best_delta = gain
                    best_delta_dst = key
        if not first_dst and best_delta_dst:
            first_dst = best_delta_dst

    effective_received = transfer_sum if transfer_sum > 0 else net_delta
    if forensic and effective_received <= 0:
        if best_amt > 0:
            return best_amt, best_src or first_src, best_dst or first_dst
        if best_delta > 0:
            return best_delta, first_src, best_delta_dst or first_dst
    return effective_received, first_src, first_dst


async def fetch_sol_tx_details(clean_sig: str) -> dict[str, Any] | None:
    """Query Solana JSON-RPC for confirmed getTransaction result."""
    if not _BASE58_SIG_RE.fullmatch(clean_sig):
        return None
    timeout = aiohttp.ClientTimeout(total=7)
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "getTransaction",
        "params": [
            clean_sig,
            {"encoding": "jsonParsed", "maxSupportedTransactionVersion": 0, "commitment": "confirmed"},
        ],
    }
    for rpc_url in resolve_rpc_list("SOLANA_RPC_URLS", SOLANA_RPCS):
        try:
            async with shared_http_session(timeout=timeout) as session:
                async with session.post(rpc_url, json=payload, headers=_HEADERS) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                    res = data.get("result")
                    if isinstance(res, dict) and res.get("transaction"):
                        return res
        except Exception as exc:
            logger.debug("Solana RPC error on %s for %s: %s", rpc_url, clean_sig, exc)
            continue
    return None


async def fetch_sol_rate(store_rate: int = 0) -> int:
    """Resolve SOL/Toman rate via store setting, Nobitex, or Binance SOLUSDT fallback."""
    return await resolve_coin_toman_rate(
        "SOL",
        ("sol-rls", "sol-irt"),
        ("SOLUSDT",),
        store_rate=store_rate,
    )


async def verify_sol_transaction(
    tx_hash: str,
    expected_address: str,
    min_lamports: int,
    min_timestamp_ms: int = 0,
    max_lamports: int | None = None,
    max_timestamp_ms: int = 0,
) -> tuple[bool, str, int]:
    """Verify native SOL transfer on Solana Mainnet via JSON-RPC."""
    clean_sig = normalize_sol_tx_sig(tx_hash)
    if not _BASE58_SIG_RE.fullmatch(clean_sig):
        return False, "فرمت امضای تراکنش سولانا (Signature) نامعتبر است.", 0

    expected_clean = (expected_address or "").strip()
    tx_res = await fetch_sol_tx_details(clean_sig)
    if not tx_res:
        return False, "تراکنش در شبکه سولانا یافت یا نهایی (Confirmed) نشد. لطفاً 30 ثانیه بعد مجدداً بررسی کنید.", 0

    meta = tx_res.get("meta") or {}
    if meta.get("err") is not None:
        return False, "این تراکنش در شبکه سولانا ناموفق بوده (Failed) است.", 0

    received_lamports, _src, dst = _extract_sol_transfer_summary(tx_res, expected_clean)
    if received_lamports <= 0 or (expected_clean and dst != expected_clean):
        return False, "واریزی به آدرس کیف پول سولانا فروشگاه در این تراکنش یافت نشد.", 0

    dust_tol = min(4_000, max(0, min_lamports // 1000))
    if received_lamports < (min_lamports - dust_tol):
        return (
            False,
            f"مبلغ واریزی ({received_lamports / 1e9:.5f} SOL) کمتر از مبلغ فاکتور ({min_lamports / 1e9:.5f} SOL) است.",
            0,
        )
    if max_lamports is not None and received_lamports > max_lamports:
        return (
            False,
            f"مبلغ واریزی ({received_lamports / 1e9:.5f} SOL) با رقم دقیق فاکتور ({min_lamports / 1e9:.5f} SOL) مطابقت ندارد.",
            0,
        )

    block_time = tx_res.get("blockTime")
    if block_time:
        ts_ms = int(block_time) * 1000
        if min_timestamp_ms > 0 and ts_ms < min_timestamp_ms:
            return False, "این تراکنش قبل از زمان ایجاد فاکتور ثبت شده و نامعتبر است.", 0
        if max_timestamp_ms > 0 and ts_ms > max_timestamp_ms:
            return False, "این تراکنش پس از پایان مهلت فاکتور ثبت شده و نامعتبر است.", 0

    return True, "SUCCESS", received_lamports


async def notify_sol_credit(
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

    clean_sig = normalize_sol_tx_sig(tx_hash)
    await notify_crypto_credit(
        bot,
        session,
        invoice,
        new_bal,
        currency_code="SOL",
        currency_fa="سولانا",
        emoji="🟣",
        explorer_label="Solscan",
        tx_url=f"https://solscan.io/tx/{clean_sig}",
        send_user=send_user,
    )


async def verify_and_credit_sol_invoice(
    session: Any,
    invoice: Any,
    tx_hash: str,
    bot: Any = None,
    *,
    notify: bool = True,
) -> tuple[bool, int, str]:
    """Atomically verify and credit a SOL invoice."""
    return await verify_and_credit_chain_invoice(
        session=session,
        invoice=invoice,
        tx_hash=tx_hash,
        spec=CHAIN_GATEWAY_SPECS["SOL"],
        verify_tx_fn=verify_sol_transaction,
        normalize_hash_fn=normalize_sol_tx_sig,
        bot=bot,
        notify=notify,
        crypto_repo_cls=CryptoRepository,
        wallet_repo_cls=WalletRepository,
    )
