"""Shared EVM JSON-RPC transaction verifier and forensic inspector (Polygon POL & BSC BNB)."""
from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any

import aiohttp

from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

_HEADERS = {"Content-Type": "application/json", "User-Agent": "Remnabot/1.0"}


def normalize_evm_tx_hash(tx_hash: str) -> str:
    """Normalize 0x-prefixed 64-hex EVM transaction hash."""
    clean = (tx_hash or "").strip().lower()
    if clean and not clean.startswith("0x"):
        clean = "0x" + clean
    return clean


async def verify_evm_transaction(
    *,
    tx_hash: str,
    expected_address: str,
    min_wei: int,
    rpcs: Sequence[str],
    coin_symbol: str,
    chain_name_fa: str,
    dust_cap_wei: int,
    decimals: int = 4,
    min_timestamp_ms: int = 0,
    max_wei: int | None = None,
    max_timestamp_ms: int = 0,
) -> tuple[bool, str, int]:
    """Verify native EVM token transfer (POL on Polygon / BNB on BSC) via JSON-RPC."""
    clean_tx = normalize_evm_tx_hash(tx_hash)
    if len(clean_tx) != 66 or not re.fullmatch(r"0x[0-9a-f]{64}", clean_tx):
        return False, "شناسه تراکنش نامعتبر است (باید 66 کاراکتر هگزادسیمال با پیشوند 0x باشد).", 0

    expected_clean = (expected_address or "").strip().lower()
    timeout = aiohttp.ClientTimeout(total=6)
    payload_tx = {"jsonrpc": "2.0", "method": "eth_getTransactionByHash", "params": [clean_tx], "id": 1}
    payload_receipt = {"jsonrpc": "2.0", "method": "eth_getTransactionReceipt", "params": [clean_tx], "id": 2}
    saw_unmined_tx = False

    for rpc_url in rpcs:
        try:
            async with shared_http_session(timeout=timeout) as session:
                async with session.post(rpc_url, json=payload_tx, headers=_HEADERS) as resp:
                    if resp.status != 200:
                        continue
                    tx_info = (await resp.json()).get("result")
                    if not tx_info:
                        continue

                async with session.post(rpc_url, json=payload_receipt, headers=_HEADERS) as r_resp:
                    if r_resp.status != 200:
                        continue
                    receipt = (await r_resp.json()).get("result")
                    if not receipt:
                        saw_unmined_tx = True
                        continue

                    status = str(receipt.get("status") or "")
                    if status not in ("0x1", "1"):
                        return False, f"تراکنش روی شبکه {chain_name_fa} ناموفق یا برگشت‌خورده (Reverted) است.", 0

                to_addr = str(tx_info.get("to") or "").lower()
                if to_addr != expected_clean:
                    return False, f"مقصد واریزی ({to_addr}) با آدرس ولت تعیین‌شده سامانه مطابقت ندارد.", 0

                val_hex = tx_info.get("value") or "0x0"
                raw_wei = int(val_hex, 16) if isinstance(val_hex, str) else int(val_hex)

                dust_tolerance_wei = min(dust_cap_wei, max(0, min_wei // 1000))
                if raw_wei <= 0 or raw_wei < (min_wei - dust_tolerance_wei):
                    paid = raw_wei / 1e18
                    expected = min_wei / 1e18
                    return (
                        False,
                        f"مبلغ واریزی ({paid:.{decimals}f} {coin_symbol}) کمتر از فاکتور ({expected:.{decimals}f} {coin_symbol}) است.",
                        0,
                    )
                if max_wei is not None and raw_wei > max_wei:
                    paid = raw_wei / 1e18
                    expected = min_wei / 1e18
                    return (
                        False,
                        f"مبلغ تراکنش ({paid:.{decimals}f} {coin_symbol}) با مبلغ دقیق این فاکتور ({expected:.{decimals}f} {coin_symbol}) مطابقت ندارد.",
                        0,
                    )

                if min_timestamp_ms > 0 or max_timestamp_ms > 0:
                    block_num = receipt.get("blockNumber")
                    if not block_num:
                        continue
                    payload_block = {"jsonrpc": "2.0", "method": "eth_getBlockByNumber", "params": [block_num, False], "id": 3}
                    async with session.post(rpc_url, json=payload_block, headers=_HEADERS) as b_resp:
                        if b_resp.status != 200:
                            continue
                        block_info = (await b_resp.json()).get("result")
                        if not block_info or block_info.get("timestamp") is None:
                            continue
                        ts_raw = block_info["timestamp"]
                        block_ts_sec = (
                            int(ts_raw, 16)
                            if isinstance(ts_raw, str) and ts_raw.startswith("0x")
                            else int(ts_raw)
                        )
                        if min_timestamp_ms > 0 and block_ts_sec * 1000 < min_timestamp_ms:
                            return False, "این تراکنش قبل از زمان ایجاد فاکتور ثبت شده و نامعتبر است.", 0
                        if max_timestamp_ms > 0 and block_ts_sec * 1000 > max_timestamp_ms:
                            return False, "این تراکنش پس از پایان مهلت فاکتور ثبت شده و نامعتبر است.", 0

                return True, "SUCCESS", raw_wei
        except Exception as exc:
            logger.debug("%s RPC error on %s for tx %s: %s", coin_symbol, rpc_url, clean_tx, exc)
            continue

    if saw_unmined_tx:
        return False, f"تراکنش هنوز در بلاک‌های شبکه {chain_name_fa} تأیید (Mined) نشده است. لطفاً چند لحظه بعد تلاش کنید.", 0
    return False, f"تراکنش هنوز در شبکه {chain_name_fa} یافت یا تأیید نشده است. لطفاً 1 دقیقه صبر کرده و مجدداً امتحان نمایید.", 0


async def inspect_evm_transaction(
    *,
    tx_id: str,
    network: str,
    network_label: str,
    rpcs: Sequence[str],
    explorer_base: str,
    store_wallet: str = "",
    session_ctx: Any = shared_http_session,
) -> dict[str, Any]:
    """Forensic inspection helper shared across EVM networks (POL & BNB)."""
    clean_tx = normalize_evm_tx_hash(tx_id)
    explorer = f"{explorer_base.rstrip('/')}/{clean_tx}"
    res: dict[str, Any] = {
        "ok": True,
        "found": False,
        "confirmed": False,
        "status": "not_found",
        "status_label": "تراکنش در بلاک‌چین یافت نشد.",
        "network": network,
        "tx_hash": clean_tx,
        "amount": 0.0,
        "amount_formatted": f"0 {network}",
        "approx_toman": None,
        "from_address": "",
        "to_address": "",
        "store_wallet": store_wallet,
        "matched_store_wallet": None,
        "comment": "",
        "timestamp_iso": None,
        "explorer_url": explorer,
    }
    if not re.fullmatch(r"0x[0-9a-f]{64}", clean_tx):
        res["status_label"] = f"فرمت هش تراکنش {network_label} نامعتبر است (باید 0x و ۶۴ کاراکتر هگز باشد)."
        return res

    timeout = aiohttp.ClientTimeout(total=6)
    store_clean = (store_wallet or "").strip().lower()

    for rpc_url in rpcs:
        try:
            async with session_ctx(timeout=timeout) as session:
                async with session.post(
                    rpc_url,
                    json={"jsonrpc": "2.0", "method": "eth_getTransactionByHash", "params": [clean_tx], "id": 1},
                    headers=_HEADERS,
                ) as resp:
                    if resp.status != 200:
                        continue
                    tx_info = (await resp.json()).get("result")
                    if not tx_info:
                        continue

                res["found"] = True
                res["from_address"] = str(tx_info.get("from") or "")
                res["to_address"] = str(tx_info.get("to") or "")
                res["matched_store_wallet"] = (
                    (res["to_address"].strip().lower() == store_clean) if (store_clean and res["to_address"]) else (None if not store_clean else False)
                )
                raw_wei = int(tx_info.get("value") or "0x0", 16)
                amt = round(raw_wei / 1e18, 6)
                res["amount"] = amt
                res["amount_formatted"] = f"{amt:g} {network}"

                async with session.post(
                    rpc_url,
                    json={"jsonrpc": "2.0", "method": "eth_getTransactionReceipt", "params": [clean_tx], "id": 2},
                    headers=_HEADERS,
                ) as r_resp:
                    receipt = (await r_resp.json()).get("result") if r_resp.status == 200 else None

                if not receipt:
                    res["status"] = "pending"
                    res["status_label"] = "تراکنش یافت شد ولی هنوز در بلاک تایید (Mined) نشده است"
                    return res

                status_ok = str(receipt.get("status") or "") in ("0x1", "1")
                res["confirmed"] = status_ok
                res["status"] = "confirmed" if status_ok else "failed"
                res["status_label"] = (
                    f"معتبر و تاییدشده در شبکه {network_label}"
                    if status_ok
                    else f"تراکنش در شبکه {network_label} ناموفق (Reverted) است"
                )

                block_num = receipt.get("blockNumber")
                if block_num:
                    async with session.post(
                        rpc_url,
                        json={"jsonrpc": "2.0", "method": "eth_getBlockByNumber", "params": [block_num, False], "id": 3},
                        headers=_HEADERS,
                    ) as b_resp:
                        if b_resp.status == 200:
                            b_res = (await b_resp.json()).get("result") or {}
                            ts_raw = b_res.get("timestamp")
                            if ts_raw is not None:
                                sec = int(ts_raw, 16) if isinstance(ts_raw, str) and ts_raw.startswith("0x") else int(ts_raw)
                                res["timestamp_iso"] = datetime.fromtimestamp(sec, tz=timezone.utc).isoformat()
                return res
        except Exception as exc:
            logger.debug("%s inspect error on %s for %s: %s", network, rpc_url, clean_tx, exc)
            continue

    return res
