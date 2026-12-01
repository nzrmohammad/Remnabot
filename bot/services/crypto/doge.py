"""DOGE (Dogecoin Mainnet) on-chain payment processor and verification service."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

import aiohttp

from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.crypto.chains import (
    CHAIN_GATEWAY_SPECS,
    resolve_coin_toman_rate,
    verify_and_credit_chain_invoice,
)
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

_HEADERS = {"User-Agent": "Remnabot/1.0"}


def normalize_doge_tx_hash(tx_hash: str) -> str:
    clean = (tx_hash or "").strip().lower()
    if clean.startswith("0x") and len(clean) == 66:
        clean = clean[2:]
    return clean


def _parse_iso_ms(raw_ts: str | None) -> int:
    if not raw_ts:
        return 0
    try:
        s = str(raw_ts).strip()
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        dt = datetime.fromisoformat(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return int(dt.timestamp() * 1000)
    except Exception:
        return 0


async def _fetch_doge_tx_summary(clean_tx: str) -> dict[str, Any] | None:
    """Query BlockCypher (primary) or Blockchair/Dogechain (fallback) for Dogecoin UTXO tx details."""
    timeout = aiohttp.ClientTimeout(total=8)
    async with shared_http_session(timeout=timeout) as session:
        # 1. BlockCypher
        try:
            async with session.get(f"https://api.blockcypher.com/v1/doge/main/txs/{clean_tx}", headers=_HEADERS) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if isinstance(data, dict) and data.get("hash"):
                        outputs = [
                            {
                                "addresses": [str(a) for a in (o.get("addresses") or [])],
                                "koinu": int(o.get("value") or 0),
                            }
                            for o in (data.get("outputs") or [])
                        ]
                        in_addrs = [
                            str(a)
                            for inp in (data.get("inputs") or [])
                            for a in (inp.get("addresses") or [])
                        ]
                        ts_ms = _parse_iso_ms(data.get("confirmed") or data.get("received"))
                        return {
                            "tx_hash": str(data["hash"]).lower(),
                            "confirmations": int(data.get("confirmations") or 0),
                            "timestamp_ms": ts_ms,
                            "inputs": in_addrs,
                            "outputs": outputs,
                        }
        except Exception as exc:
            logger.debug("BlockCypher DOGE error for %s: %s", clean_tx, exc)

        # 2. Blockchair fallback
        try:
            async with session.get(
                f"https://api.blockchair.com/dogecoin/dashboards/transaction/{clean_tx}", headers=_HEADERS
            ) as resp:
                if resp.status == 200:
                    payload = await resp.json()
                    entry = (payload.get("data") or {}).get(clean_tx) or {}
                    tx_obj = entry.get("transaction") or {}
                    if tx_obj.get("hash"):
                        outputs = [
                            {
                                "addresses": [str(o.get("recipient") or "")] if o.get("recipient") else [],
                                "koinu": int(o.get("value") or 0),
                            }
                            for o in (entry.get("outputs") or [])
                        ]
                        in_addrs = [str(i.get("recipient") or "") for i in (entry.get("inputs") or []) if i.get("recipient")]
                        ts_ms = _parse_iso_ms(str(tx_obj.get("time") or "").replace(" ", "T"))
                        confs = 1 if int(tx_obj.get("block_id") or -1) > 0 else 0
                        return {
                            "tx_hash": str(tx_obj["hash"]).lower(),
                            "confirmations": confs,
                            "timestamp_ms": ts_ms,
                            "inputs": in_addrs,
                            "outputs": outputs,
                        }
        except Exception as exc:
            logger.debug("Blockchair DOGE error for %s: %s", clean_tx, exc)

    return None


async def fetch_doge_rate(store_rate: int = 0) -> int:
    """Resolve DOGE/Toman rate via store setting, Nobitex, or Binance DOGEUSDT fallback."""
    return await resolve_coin_toman_rate(
        "DOGE",
        ("doge-rls", "doge-irt"),
        ("DOGEUSDT",),
        store_rate=store_rate,
    )


async def verify_doge_transaction(
    tx_hash: str,
    expected_address: str,
    min_koinu: int,
    min_timestamp_ms: int = 0,
    max_koinu: int | None = None,
    max_timestamp_ms: int = 0,
) -> tuple[bool, str, int]:
    """Verify Dogecoin UTXO transaction output to expected address and exact koinu amount."""
    clean_tx = normalize_doge_tx_hash(tx_hash)
    if not re.fullmatch(r"[0-9a-f]{64}", clean_tx):
        return False, "شناسه تراکنش دوج‌کوین نامعتبر است (باید ۶۴ کاراکتر هگز باشد).", 0

    expected_clean = (expected_address or "").strip()
    summary = await _fetch_doge_tx_summary(clean_tx)
    if not summary:
        return False, "تراکنش در شبکه دوج‌کوین یافت نشد. لطفاً 1 دقیقه صبر کرده و دوباره بررسی کنید.", 0

    if int(summary.get("confirmations") or 0) < 1:
        return False, "تراکنش دوج‌کوین در شبکه ثبت شده ولی هنوز تایید (Confirmation) نگرفته است؛ لطفاً چند لحظه بعد تلاش کنید.", 0

    received_koinu = sum(
        int(out.get("koinu") or 0)
        for out in (summary.get("outputs") or [])
        if expected_clean and expected_clean in (out.get("addresses") or [])
    )
    if received_koinu <= 0:
        return False, "در خروجی‌های این تراکنش، واریزی به آدرس کیف پول فروشگاه یافت نشد.", 0

    dust_tol = min(4_000, max(0, min_koinu // 1000))
    if received_koinu < (min_koinu - dust_tol):
        return (
            False,
            f"مبلغ واریزی ({received_koinu / 1e8:.4f} DOGE) کمتر از مبلغ فاکتور ({min_koinu / 1e8:.4f} DOGE) است.",
            0,
        )
    if max_koinu is not None and received_koinu > max_koinu:
        return (
            False,
            f"مبلغ واریزی ({received_koinu / 1e8:.4f} DOGE) با رقم دقیق فاکتور ({min_koinu / 1e8:.4f} DOGE) مطابقت ندارد.",
            0,
        )

    ts_ms = int(summary.get("timestamp_ms") or 0)
    if ts_ms > 0:
        if min_timestamp_ms > 0 and ts_ms < min_timestamp_ms:
            return False, "این تراکنش قبل از زمان ایجاد فاکتور ثبت شده و نامعتبر است.", 0
        if max_timestamp_ms > 0 and ts_ms > max_timestamp_ms:
            return False, "این تراکنش پس از پایان مهلت فاکتور ثبت شده و نامعتبر است.", 0

    return True, "SUCCESS", received_koinu


async def notify_doge_credit(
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

    clean_tx = normalize_doge_tx_hash(tx_hash)
    await notify_crypto_credit(
        bot,
        session,
        invoice,
        new_bal,
        currency_code="DOGE",
        currency_fa="دوج‌کوین",
        emoji="🐕",
        explorer_label="Dogechain",
        tx_url=f"https://dogechain.info/tx/{clean_tx}",
        send_user=send_user,
    )


async def verify_and_credit_doge_invoice(
    session: Any,
    invoice: Any,
    tx_hash: str,
    bot: Any = None,
    *,
    notify: bool = True,
) -> tuple[bool, int, str]:
    """Atomically verify and credit a DOGE invoice."""
    return await verify_and_credit_chain_invoice(
        session=session,
        invoice=invoice,
        tx_hash=tx_hash,
        spec=CHAIN_GATEWAY_SPECS["DOGE"],
        verify_tx_fn=verify_doge_transaction,
        normalize_hash_fn=normalize_doge_tx_hash,
        bot=bot,
        notify=notify,
        crypto_repo_cls=CryptoRepository,
        wallet_repo_cls=WalletRepository,
    )
