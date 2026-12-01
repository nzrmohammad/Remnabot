"""On-chain transaction forensic inspector for Admin TxID Verifier (TON / TRX / POL)."""
from __future__ import annotations

import base64
import logging
import re
from datetime import datetime, timezone
from typing import Any

import aiohttp

from bot.services.crypto.pol import POLYGON_RPCS
from bot.services.crypto.ton import fetch_ton_transactions
from bot.services.crypto.trx import hex_to_tron_address
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

_HEADERS = {"User-Agent": "Remnabot/1.0"}


def detect_tx_network(tx_id: str) -> str:
    """Heuristically detect blockchain network from TxID / Hash format."""
    raw = (tx_id or "").strip()
    if re.fullmatch(r"0x[0-9a-fA-F]{64}", raw):
        return "POL"
    if re.fullmatch(r"[0-9a-fA-F]{64}", raw):
        return "TRX"
    return "TON"


def normalize_ton_address_canonical(addr: str) -> str:
    """Decode friendly EQ/UQ or raw 0:... TON address to canonical 'wc:hex' form for equality checks."""
    s = (addr or "").strip()
    if not s:
        return ""
    if ":" in s:
        parts = s.split(":", 1)
        if parts[0].lstrip("-").isdigit() and re.fullmatch(r"[0-9a-fA-F]{64}", parts[1]):
            return f"{int(parts[0])}:{parts[1].lower()}"
    if len(s) == 48:
        try:
            padded = s.replace("-", "+").replace("_", "/")
            raw = base64.b64decode(padded, validate=True)
            if len(raw) == 36:
                wc = raw[1] - 256 if raw[1] > 127 else raw[1]
                return f"{wc}:{raw[2:34].hex()}"
        except Exception:
            pass
    return s.lower()


def _format_ts(sec_or_ms: int | float | None) -> str | None:
    if not sec_or_ms:
        return None
    val = float(sec_or_ms)
    if val > 1e12:
        val /= 1000.0
    try:
        return datetime.fromtimestamp(val, tz=timezone.utc).isoformat()
    except (OSError, OverflowError, ValueError):
        return None


def _base_result(network: str, tx_hash: str, store_wallet: str, explorer_url: str) -> dict[str, Any]:
    return {
        "ok": True,
        "found": False,
        "confirmed": False,
        "status": "not_found",
        "status_label": "تراکنش در بلاک‌چین یافت نشد.",
        "network": network,
        "tx_hash": tx_hash,
        "amount": 0.0,
        "amount_formatted": f"0 {network}",
        "approx_toman": None,
        "from_address": "",
        "to_address": "",
        "store_wallet": store_wallet,
        "matched_store_wallet": None,
        "comment": "",
        "timestamp_iso": None,
        "explorer_url": explorer_url,
    }


def _match_wallet(network: str, to_addr: str, store_wallet: str) -> bool | None:
    if not store_wallet or not to_addr:
        return None if not store_wallet else False
    if network == "TON":
        return normalize_ton_address_canonical(to_addr) == normalize_ton_address_canonical(store_wallet)
    if network == "TRX":
        return hex_to_tron_address(to_addr).lower() == hex_to_tron_address(store_wallet).lower()
    return to_addr.strip().lower() == store_wallet.strip().lower()


def _ton_hash_to_hex(raw_hash: str) -> str:
    s = (raw_hash or "").strip()
    if re.fullmatch(r"[0-9a-fA-F]{64}", s):
        return s.lower()
    if s.startswith("0x") and re.fullmatch(r"0x[0-9a-fA-F]{64}", s):
        return s[2:].lower()
    try:
        padded = s.replace("-", "+").replace("_", "/")
        padded += "=" * (-len(padded) % 4)
        decoded = base64.b64decode(padded, validate=True)
        if len(decoded) == 32:
            return decoded.hex()
    except Exception:
        pass
    return s


async def _inspect_ton_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    hex_hash = _ton_hash_to_hex(tx_id)
    clean_id = (tx_id or "").strip()
    explorer = f"https://tonviewer.com/transaction/{hex_hash}"
    res = _base_result("TON", clean_id, store_wallet, explorer)
    timeout = aiohttp.ClientTimeout(total=8)

    try:
        async with shared_http_session(timeout=timeout) as session:
            url = f"https://tonapi.io/v2/blockchain/transactions/{hex_hash}"
            async with session.get(url, headers=_HEADERS) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if isinstance(data, dict) and data.get("hash"):
                        res["found"] = True
                        success = bool(data.get("success", True)) and not bool(data.get("aborted", False))
                        res["confirmed"] = success
                        res["status"] = "confirmed" if success else "failed"
                        res["status_label"] = "معتبر و تاییدشده در شبکه TON" if success else "تراکنش در شبکه TON ناموفق/لغو شده است"

                        in_msg = data.get("in_msg") or {}
                        out_msgs = data.get("out_msgs") or []
                        target_msg = in_msg if int(in_msg.get("value") or 0) > 0 or not out_msgs else (out_msgs[0] or {})
                        nano = int(target_msg.get("value") or 0)
                        amount_ton = round(nano / 1e9, 6)
                        res["amount"] = amount_ton
                        res["amount_formatted"] = f"{amount_ton:g} TON"

                        src_obj = target_msg.get("source") or {}
                        dst_obj = target_msg.get("destination") or data.get("account") or {}
                        res["from_address"] = str(src_obj.get("address") or "") if isinstance(src_obj, dict) else str(src_obj)
                        res["to_address"] = str(dst_obj.get("address") or "") if isinstance(dst_obj, dict) else str(dst_obj)
                        res["matched_store_wallet"] = _match_wallet("TON", res["to_address"], store_wallet)

                        decoded_body = target_msg.get("decoded_body") or {}
                        if isinstance(decoded_body, dict) and decoded_body.get("text"):
                            res["comment"] = str(decoded_body["text"])
                        res["timestamp_iso"] = _format_ts(data.get("utime"))
                        res["tx_hash"] = str(data.get("hash") or clean_id)
                        return res
    except Exception as exc:
        logger.debug("TonAPI lookup error for %s: %s", clean_id, exc)

    # Fallback: scan incoming store TON wallet history via TonCenter if TonAPI failed
    if store_wallet:
        try:
            txs = await fetch_ton_transactions(store_wallet, limit=100, max_pages=3)
            norm_inputs = {clean_id.lower(), hex_hash.lower()}
            for tx in txs:
                tx_h = str(tx.get("tx_hash") or "").strip()
                if tx_h.lower() in norm_inputs or _ton_hash_to_hex(tx_h).lower() in norm_inputs:
                    amount_ton = round(int(tx.get("nanotons") or 0) / 1e9, 6)
                    res.update({
                        "found": True,
                        "confirmed": True,
                        "status": "confirmed",
                        "status_label": "معتبر و تاییدشده (دریافت در ولت فروشگاه)",
                        "tx_hash": tx_h,
                        "amount": amount_ton,
                        "amount_formatted": f"{amount_ton:g} TON",
                        "to_address": str(tx.get("destination") or store_wallet),
                        "matched_store_wallet": True,
                        "comment": str(tx.get("comment") or ""),
                        "timestamp_iso": _format_ts(tx.get("utime")),
                    })
                    return res
        except Exception as exc:
            logger.debug("TonCenter fallback error for %s: %s", clean_id, exc)

    return res


async def _inspect_trx_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    clean_tx = (tx_id or "").strip().lower()
    if clean_tx.startswith("0x"):
        clean_tx = clean_tx[2:]
    explorer = f"https://tronscan.org/#/transaction/{clean_tx}"
    res = _base_result("TRX", clean_tx, store_wallet, explorer)
    if not re.fullmatch(r"[0-9a-f]{64}", clean_tx):
        res["status_label"] = "فرمت هش تراکنش ترون نامعتبر است (باید ۶۴ کاراکتر هگز باشد)."
        return res

    timeout = aiohttp.ClientTimeout(total=8)
    try:
        async with shared_http_session(timeout=timeout) as session:
            url = "https://api.trongrid.io/wallet/gettransactionbyid"
            async with session.post(url, json={"value": clean_tx}, headers={**_HEADERS, "Content-Type": "application/json"}) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if isinstance(data, dict) and data.get("txID"):
                        ret_list = data.get("ret") or []
                        contract_ok = bool(ret_list and ret_list[0].get("contractRet") == "SUCCESS")
                        res["found"] = True
                        res["confirmed"] = contract_ok
                        res["status"] = "confirmed" if contract_ok else "failed"
                        res["status_label"] = "معتبر و تاییدشده در شبکه TRON" if contract_ok else "تراکنش در شبکه TRON ناموفق است"

                        contracts = data.get("raw_data", {}).get("contract", [])
                        if contracts and contracts[0].get("type") == "TransferContract":
                            val = contracts[0].get("parameter", {}).get("value", {})
                            sun_val = int(val.get("amount") or 0)
                            amt_trx = round(sun_val / 1_000_000, 6)
                            res["amount"] = amt_trx
                            res["amount_formatted"] = f"{amt_trx:g} TRX"
                            res["from_address"] = hex_to_tron_address(str(val.get("owner_address") or ""))
                            res["to_address"] = hex_to_tron_address(str(val.get("to_address") or ""))
                            res["matched_store_wallet"] = _match_wallet("TRX", res["to_address"], store_wallet)
                        res["timestamp_iso"] = _format_ts(data.get("raw_data", {}).get("timestamp"))
                        return res
    except Exception as exc:
        logger.debug("TronGrid inspect error for %s: %s", clean_tx, exc)

    try:
        async with shared_http_session(timeout=timeout) as session:
            scan_url = f"https://apilist.tronscanapi.com/api/transaction-info?hash={clean_tx}"
            async with session.get(scan_url, headers=_HEADERS) as resp:
                if resp.status == 200:
                    sdata = await resp.json()
                    if isinstance(sdata, dict) and sdata.get("hash"):
                        ok_flag = sdata.get("contractRet") == "SUCCESS" and bool(sdata.get("confirmed", True))
                        res["found"] = True
                        res["confirmed"] = ok_flag
                        res["status"] = "confirmed" if ok_flag else ("pending" if sdata.get("contractRet") == "SUCCESS" else "failed")
                        res["status_label"] = "معتبر و تاییدشده در شبکه TRON" if res["confirmed"] else "تراکنش ناموفق یا در انتظار تایید"
                        amt_trx = round(int(sdata.get("amount") or 0) / 1_000_000, 6)
                        res["amount"] = amt_trx
                        res["amount_formatted"] = f"{amt_trx:g} TRX"
                        res["from_address"] = hex_to_tron_address(str(sdata.get("ownerAddress") or ""))
                        res["to_address"] = hex_to_tron_address(str(sdata.get("toAddress") or ""))
                        res["matched_store_wallet"] = _match_wallet("TRX", res["to_address"], store_wallet)
                        res["timestamp_iso"] = _format_ts(sdata.get("timestamp"))
                        return res
    except Exception as exc:
        logger.debug("TronScan inspect fallback error for %s: %s", clean_tx, exc)

    return res


async def _inspect_pol_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    clean_tx = (tx_id or "").strip().lower()
    if not clean_tx.startswith("0x"):
        clean_tx = "0x" + clean_tx
    explorer = f"https://polygonscan.com/tx/{clean_tx}"
    res = _base_result("POL", clean_tx, store_wallet, explorer)
    if not re.fullmatch(r"0x[0-9a-f]{64}", clean_tx):
        res["status_label"] = "فرمت هش تراکنش پالیگان نامعتبر است (باید 0x و ۶۴ کاراکتر هگز باشد)."
        return res

    timeout = aiohttp.ClientTimeout(total=6)
    headers = {**_HEADERS, "Content-Type": "application/json"}
    for rpc_url in POLYGON_RPCS:
        try:
            async with shared_http_session(timeout=timeout) as session:
                async with session.post(rpc_url, json={"jsonrpc": "2.0", "method": "eth_getTransactionByHash", "params": [clean_tx], "id": 1}, headers=headers) as resp:
                    if resp.status != 200:
                        continue
                    tx_info = (await resp.json()).get("result")
                    if not tx_info:
                        continue

                res["found"] = True
                res["from_address"] = str(tx_info.get("from") or "")
                res["to_address"] = str(tx_info.get("to") or "")
                res["matched_store_wallet"] = _match_wallet("POL", res["to_address"], store_wallet)
                raw_wei = int(tx_info.get("value") or "0x0", 16)
                amt_pol = round(raw_wei / 1e18, 6)
                res["amount"] = amt_pol
                res["amount_formatted"] = f"{amt_pol:g} POL"

                async with session.post(rpc_url, json={"jsonrpc": "2.0", "method": "eth_getTransactionReceipt", "params": [clean_tx], "id": 2}, headers=headers) as r_resp:
                    receipt = (await r_resp.json()).get("result") if r_resp.status == 200 else None

                if not receipt:
                    res["status"] = "pending"
                    res["status_label"] = "تراکنش یافت شد ولی هنوز در بلاک تایید (Mined) نشده است"
                    return res

                status_ok = str(receipt.get("status") or "") in ("0x1", "1")
                res["confirmed"] = status_ok
                res["status"] = "confirmed" if status_ok else "failed"
                res["status_label"] = "معتبر و تاییدشده در شبکه Polygon" if status_ok else "تراکنش در شبکه Polygon ناموفق (Reverted) است"

                block_num = receipt.get("blockNumber")
                if block_num:
                    async with session.post(rpc_url, json={"jsonrpc": "2.0", "method": "eth_getBlockByNumber", "params": [block_num, False], "id": 3}, headers=headers) as b_resp:
                        if b_resp.status == 200:
                            b_res = (await b_resp.json()).get("result") or {}
                            ts_raw = b_res.get("timestamp")
                            if ts_raw is not None:
                                sec = int(ts_raw, 16) if isinstance(ts_raw, str) and ts_raw.startswith("0x") else int(ts_raw)
                                res["timestamp_iso"] = _format_ts(sec)
                return res
        except Exception as exc:
            logger.debug("Polygon inspect error on %s for %s: %s", rpc_url, clean_tx, exc)
            continue

    return res


_NETWORK_INSPECTORS = {
    "TON": _inspect_ton_tx,
    "TRX": _inspect_trx_tx,
    "POL": _inspect_pol_tx,
}


async def inspect_blockchain_transaction(
    tx_id: str,
    network: str = "auto",
    store_wallets: dict[str, str] | None = None,
    rates_toman: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Inspect a transaction across supported networks using a uniform dispatch table."""
    clean_id = (tx_id or "").strip()
    if not clean_id:
        return {
            "ok": False,
            "error": "لطفاً شناسه تراکنش (TxID / Hash) را وارد نمایید.",
        }

    req_net = (network or "auto").strip().upper()
    resolved_net = detect_tx_network(clean_id) if req_net in ("AUTO", "") else req_net
    inspector_fn = _NETWORK_INSPECTORS.get(resolved_net)
    if not inspector_fn:
        return {"ok": False, "error": f"شبکه {resolved_net} پشتیبانی نمی‌شود."}

    wallet_map = store_wallets or {}
    rate_map = rates_toman or {}
    res = await inspector_fn(clean_id, str(wallet_map.get(resolved_net) or "").strip())

    # If auto-detected 64-hex TRX wasn't found on Tron, retry TON once (TON hashes can also be 64-hex)
    if req_net in ("AUTO", "") and resolved_net == "TRX" and not res.get("found"):
        ton_alt = await _inspect_ton_tx(clean_id, str(wallet_map.get("TON") or "").strip())
        if ton_alt.get("found"):
            res = ton_alt
            resolved_net = "TON"

    rate = int(rate_map.get(resolved_net) or 0)
    if rate > 0 and float(res.get("amount") or 0) > 0:
        res["approx_toman"] = int(round(float(res["amount"]) * rate))
    return res
