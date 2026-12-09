"""On-chain transaction forensic inspector for Admin TxID Verifier (TON / TRX / POL / BNB / DOGE / SOL)."""
from __future__ import annotations

import base64
import logging
import re
from datetime import datetime, timezone
from typing import Any

import aiohttp

from bot.services.crypto.bnb import BSC_RPCS
from bot.services.crypto.doge import _fetch_doge_tx_summary, normalize_doge_tx_hash
from bot.services.crypto.evm import inspect_evm_transaction
from bot.services.crypto.pol import POLYGON_RPCS
from bot.services.crypto.sol import (
    _extract_sol_transfer_summary,
    fetch_sol_tx_details,
    normalize_sol_tx_sig,
)
from bot.services.crypto.ton import fetch_ton_transactions
from bot.services.crypto.trx import hex_to_tron_address
from bot.services.crypto.xlm import (
    _extract_xlm_transfer_summary,
    _parse_horizon_timestamp_ms,
    fetch_xlm_tx_details,
    normalize_xlm_tx_hash,
)
from bot.services.crypto.xrp import (
    _extract_xrp_timestamp_ms,
    _extract_xrp_transfer_summary,
    fetch_xrp_tx_details,
    normalize_xrp_tx_hash,
)
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

_HEADERS = {"User-Agent": "Remnabot/1.0"}
_SOL_SIG_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{80,96}$")


_EXPLORER_URL_HINTS: tuple[tuple[str, str], ...] = (
    ("tonviewer.com", "TON"),
    ("tonscan.org", "TON"),
    ("tronscan.org", "TRX"),
    ("polygonscan.com", "POL"),
    ("bscscan.com", "BNB"),
    ("dogechain.info", "DOGE"),
    ("blockchair.com/dogecoin", "DOGE"),
    ("solscan.io", "SOL"),
    ("explorer.solana.com", "SOL"),
    ("xrpscan.com", "XRP"),
    ("livenet.xrpl.org", "XRP"),
    ("bithomp.com", "XRP"),
    ("stellar.expert", "XLM"),
)


def extract_tx_id_from_input(raw_input: str) -> tuple[str, str | None]:
    """Extract raw TxID/Hash and optional explorer network hint from a plain hash or explorer URL."""
    s = (raw_input or "").strip()
    if not s:
        return "", None
    lower = s.lower()
    if lower.startswith(("http://", "https://")):
        hint = next((net for dom, net in _EXPLORER_URL_HINTS if dom in lower), None)
        no_query = s.split("?", 1)[0].rstrip("/")
        frag = no_query.split("#", 1)[1] if "#" in no_query else no_query
        segment = frag.rstrip("/").rsplit("/", 1)[-1].strip()
        return (segment or s), hint
    return s, None


def detect_tx_network(tx_id: str) -> str:
    """Heuristically detect blockchain network from TxID / Hash format."""
    raw, hint = extract_tx_id_from_input(tx_id)
    if hint:
        return hint
    if re.fullmatch(r"0x[0-9a-fA-F]{64}", raw):
        return "POL"
    if _SOL_SIG_RE.fullmatch(raw):
        return "SOL"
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


def _ton_crc16(payload: bytes) -> bytes:
    """Compute TON CRC16-CCITT (XMODEM) checksum for user-friendly addresses."""
    crc = 0
    for b in payload:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if (crc & 0x8000) else ((crc << 1) & 0xFFFF)
    return crc.to_bytes(2, "big")


def format_ton_friendly_address(
    addr: str,
    *,
    bounceable: bool = False,
    prefer_matching: str = "",
) -> str:
    """Convert raw TON 'wc:hex' address to user-friendly UQ/EQ base64url, preserving matching friendly form."""
    s = (addr or "").strip()
    if not s:
        return ""
    pref = (prefer_matching or "").strip()
    if pref and len(pref) == 48 and ":" not in pref:
        if normalize_ton_address_canonical(pref) == normalize_ton_address_canonical(s):
            return pref
    if ":" not in s:
        return s
    parts = s.split(":", 1)
    if not (parts[0].lstrip("-").isdigit() and re.fullmatch(r"[0-9a-fA-F]{64}", parts[1])):
        return s
    wc = int(parts[0])
    if wc < -128 or wc > 127:
        return s
    tag = 0x11 if bounceable else 0x51
    body = bytes([tag, wc & 0xFF]) + bytes.fromhex(parts[1])
    return base64.urlsafe_b64encode(body + _ton_crc16(body)).decode("ascii")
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
    if network in ("DOGE", "SOL", "XRP", "XLM"):
        return to_addr.strip() == store_wallet.strip()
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


def _ton_hash_candidates(raw_hash: str) -> set[str]:
    """Build hex + standard/urlsafe base64 variants for a 32-byte TON hash (for DB replay checks)."""
    s = (raw_hash or "").strip()
    if not s:
        return set()
    cands = {s, s.lower(), s.upper()}
    hex_val = _ton_hash_to_hex(s)
    if hex_val:
        cands.update({hex_val, hex_val.lower(), hex_val.upper(), f"0x{hex_val.lower()}"})
    if re.fullmatch(r"[0-9a-fA-F]{64}", hex_val):
        raw_bytes = bytes.fromhex(hex_val)
        cands.add(base64.b64encode(raw_bytes).decode("ascii"))
        cands.add(base64.urlsafe_b64encode(raw_bytes).decode("ascii"))
    return {c for c in cands if c}


def _ton_addr_from_obj(obj: Any) -> str:
    return str(obj.get("address") or "") if isinstance(obj, dict) else str(obj or "")


def _pick_ton_event_transfer(actions: list[Any], store_wallet: str) -> dict[str, Any] | None:
    """Pick the most relevant TonTransfer action (store match > non-self transfer > largest amount)."""
    candidates: list[tuple[tuple[int, int, int, int, int], dict[str, Any]]] = []
    for idx, act in enumerate(actions):
        if not isinstance(act, dict) or act.get("type") != "TonTransfer":
            continue
        transfer = act.get("TonTransfer")
        if not isinstance(transfer, dict):
            continue
        nano = int(transfer.get("amount") or 0)
        if nano <= 0:
            continue
        src = _ton_addr_from_obj(transfer.get("sender"))
        dst = _ton_addr_from_obj(transfer.get("recipient"))
        matched_store = int(_match_wallet("TON", dst, store_wallet) is True)
        non_self = int(bool(dst) and normalize_ton_address_canonical(src) != normalize_ton_address_canonical(dst))
        status_ok = int(act.get("status") == "ok")
        candidates.append(((matched_store, non_self, status_ok, nano, -idx), act))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0], reverse=True)
    return candidates[0][1]


def _pick_ton_tx_message(data: dict[str, Any], store_wallet: str) -> dict[str, Any]:
    """Select the most informative message on a single TON transaction, skipping Highload self-calls when possible."""
    in_msg = data.get("in_msg") or {}
    out_msgs = [m for m in (data.get("out_msgs") or []) if isinstance(m, dict)]
    if int(in_msg.get("value") or 0) > 0 or not out_msgs:
        return in_msg
    best_msg = out_msgs[0]
    best_key = (-1, -1, -1)
    for m in out_msgs:
        val = int(m.get("value") or 0)
        src = _ton_addr_from_obj(m.get("source"))
        dst = _ton_addr_from_obj(m.get("destination"))
        matched_store = int(_match_wallet("TON", dst, store_wallet) is True)
        non_self = int(bool(dst) and normalize_ton_address_canonical(src) != normalize_ton_address_canonical(dst))
        key = (matched_store, non_self, val)
        if key > best_key:
            best_key = key
            best_msg = m
    return best_msg


async def _inspect_ton_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    clean_id, _ = extract_tx_id_from_input(tx_id)
    hex_hash = _ton_hash_to_hex(clean_id)
    explorer = f"https://tonviewer.com/transaction/{hex_hash}"
    res = _base_result("TON", clean_id, store_wallet, explorer)
    timeout = aiohttp.ClientTimeout(total=8)

    try:
        async with shared_http_session(timeout=timeout) as session:
            # 1) Prefer TonAPI /v2/events so Highload Wallet v3 / multi-hop CEX traces resolve to final recipient
            event_url = f"https://tonapi.io/v2/events/{hex_hash}"
            async with session.get(event_url, headers=_HEADERS) as ev_resp:
                if ev_resp.status == 200:
                    ev_data = await ev_resp.json()
                    if isinstance(ev_data, dict):
                        chosen_act = _pick_ton_event_transfer(ev_data.get("actions") or [], store_wallet)
                        if chosen_act:
                            transfer = chosen_act["TonTransfer"]
                            in_progress = bool(ev_data.get("in_progress", False))
                            act_ok = chosen_act.get("status") == "ok"
                            res["found"] = True
                            res["confirmed"] = act_ok and not in_progress
                            res["status"] = "pending" if in_progress else ("confirmed" if act_ok else "failed")
                            res["status_label"] = (
                                "تراکنش یافت شد ولی هنوز در حال پردازش روی شبکه TON است"
                                if in_progress
                                else ("معتبر و تاییدشده در شبکه TON" if act_ok else "تراکنش در شبکه TON ناموفق/لغو شده است")
                            )
                            nano = int(transfer.get("amount") or 0)
                            amount_ton = round(nano / 1e9, 6)
                            res["amount"] = amount_ton
                            res["amount_formatted"] = f"{amount_ton:g} TON"
                            res["from_address"] = format_ton_friendly_address(_ton_addr_from_obj(transfer.get("sender")))
                            res["to_address"] = format_ton_friendly_address(
                                _ton_addr_from_obj(transfer.get("recipient")),
                                prefer_matching=store_wallet,
                            )
                            res["matched_store_wallet"] = _match_wallet("TON", res["to_address"], store_wallet)
                            if transfer.get("comment"):
                                res["comment"] = str(transfer["comment"])
                            res["timestamp_iso"] = _format_ts(ev_data.get("timestamp"))
                            base_txs = chosen_act.get("base_transactions") or []
                            resolved_hash = str(base_txs[0] if base_txs else (ev_data.get("event_id") or clean_id))
                            res["tx_hash"] = resolved_hash
                            res["explorer_url"] = f"https://tonviewer.com/transaction/{_ton_hash_to_hex(resolved_hash)}"
                            return res

            # 2) Fallback to single transaction inspection (e.g., failed/non-TonTransfer contracts)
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

                        target_msg = _pick_ton_tx_message(data, store_wallet)
                        nano = int(target_msg.get("value") or 0)
                        amount_ton = round(nano / 1e9, 6)
                        res["amount"] = amount_ton
                        res["amount_formatted"] = f"{amount_ton:g} TON"

                        res["from_address"] = format_ton_friendly_address(_ton_addr_from_obj(target_msg.get("source")))
                        res["to_address"] = format_ton_friendly_address(
                            _ton_addr_from_obj(target_msg.get("destination") or data.get("account")),
                            prefer_matching=store_wallet,
                        )
                        res["matched_store_wallet"] = _match_wallet("TON", res["to_address"], store_wallet)

                        decoded_body = target_msg.get("decoded_body") or {}
                        if isinstance(decoded_body, dict) and decoded_body.get("text"):
                            res["comment"] = str(decoded_body["text"])
                        res["timestamp_iso"] = _format_ts(data.get("utime"))
                        res["tx_hash"] = str(data.get("hash") or clean_id)
                        return res
    except Exception as exc:
        logger.debug("TonAPI lookup error for %s: %s", clean_id, exc)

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
                        "to_address": format_ton_friendly_address(
                            str(tx.get("destination") or store_wallet),
                            prefer_matching=store_wallet,
                        ),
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
                        picked_val: dict[str, Any] | None = None
                        for c in contracts:
                            if c.get("type") == "TransferContract":
                                val = c.get("parameter", {}).get("value", {})
                                to_b58 = hex_to_tron_address(str(val.get("to_address") or ""))
                                if _match_wallet("TRX", to_b58, store_wallet) is True:
                                    picked_val = val
                                    break
                                if picked_val is None:
                                    picked_val = val
                        if picked_val:
                            sun_val = int(picked_val.get("amount") or 0)
                            amt_trx = round(sun_val / 1_000_000, 6)
                            res["amount"] = amt_trx
                            res["amount_formatted"] = f"{amt_trx:g} TRX"
                            res["from_address"] = hex_to_tron_address(str(picked_val.get("owner_address") or ""))
                            res["to_address"] = hex_to_tron_address(str(picked_val.get("to_address") or ""))
                            res["matched_store_wallet"] = _match_wallet("TRX", res["to_address"], store_wallet)
                            res["timestamp_iso"] = _format_ts(data.get("raw_data", {}).get("timestamp"))
                            return res
                        if contracts:
                            val0 = (contracts[0].get("parameter") or {}).get("value") or {}
                            res["from_address"] = hex_to_tron_address(str(val0.get("owner_address") or ""))
                            res["to_address"] = hex_to_tron_address(str(val0.get("contract_address") or val0.get("to_address") or ""))
                            res["matched_store_wallet"] = _match_wallet("TRX", res["to_address"], store_wallet)
                        res["timestamp_iso"] = _format_ts(data.get("raw_data", {}).get("timestamp"))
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
                        amt_sun = int(sdata.get("amount") or 0)
                        from_addr = hex_to_tron_address(str(sdata.get("ownerAddress") or ""))
                        to_addr = hex_to_tron_address(str(sdata.get("toAddress") or ""))
                        # Enrich batch smart-contract TRX payouts via TronScan internal_transactions
                        raw_internal = sdata.get("internal_transactions")
                        internal_items: list[dict[str, Any]] = []
                        if isinstance(raw_internal, dict):
                            for val_list in raw_internal.values():
                                if isinstance(val_list, list):
                                    internal_items.extend([x for x in val_list if isinstance(x, dict)])
                        elif isinstance(raw_internal, list):
                            internal_items = [x for x in raw_internal if isinstance(x, dict)]
                        trx_internals = [
                            it for it in internal_items
                            if str(it.get("token_id") or "_") in ("_", "", "trx", "TRX") and int(it.get("call_value") or 0) > 0
                        ]
                        if trx_internals and amt_sun <= 0:
                            matched_it = [
                                it for it in trx_internals
                                if _match_wallet("TRX", hex_to_tron_address(str(it.get("to") or "")), store_wallet) is True
                            ]
                            chosen_it = matched_it[0] if matched_it else max(trx_internals, key=lambda it: int(it.get("call_value") or 0))
                            amt_sun = int(chosen_it.get("call_value") or 0)
                            if chosen_it.get("from"):
                                from_addr = hex_to_tron_address(str(chosen_it["from"]))
                            if chosen_it.get("to"):
                                to_addr = hex_to_tron_address(str(chosen_it["to"]))
                        amt_trx = round(amt_sun / 1_000_000, 6)
                        res["amount"] = amt_trx
                        res["amount_formatted"] = f"{amt_trx:g} TRX"
                        res["from_address"] = from_addr
                        res["to_address"] = to_addr
                        res["matched_store_wallet"] = _match_wallet("TRX", res["to_address"], store_wallet)
                        res["timestamp_iso"] = _format_ts(sdata.get("timestamp"))
                        return res
    except Exception as exc:
        logger.debug("TronScan inspect fallback error for %s: %s", clean_tx, exc)

    return res


async def _inspect_pol_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    return await inspect_evm_transaction(
        tx_id=tx_id,
        network="POL",
        network_label="Polygon",
        rpcs=POLYGON_RPCS,
        explorer_base="https://polygonscan.com/tx",
        store_wallet=store_wallet,
        session_ctx=shared_http_session,
    )


async def _inspect_bnb_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    return await inspect_evm_transaction(
        tx_id=tx_id,
        network="BNB",
        network_label="BNB Smart Chain (BSC)",
        rpcs=BSC_RPCS,
        explorer_base="https://bscscan.com/tx",
        store_wallet=store_wallet,
        session_ctx=shared_http_session,
    )


async def _inspect_doge_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    clean_tx = normalize_doge_tx_hash(tx_id)
    explorer = f"https://dogechain.info/tx/{clean_tx}"
    res = _base_result("DOGE", clean_tx, store_wallet, explorer)
    if not re.fullmatch(r"[0-9a-f]{64}", clean_tx):
        res["status_label"] = "فرمت شناسه تراکنش دوج‌کوین نامعتبر است (باید ۶۴ کاراکتر هگز باشد)."
        return res

    summary = await _fetch_doge_tx_summary(clean_tx)
    if not summary:
        return res

    outputs = summary.get("outputs") or []
    input_addrs = {str(a).strip() for a in (summary.get("inputs") or []) if a}
    store_clean = (store_wallet or "").strip()
    matched_out = [o for o in outputs if store_clean and store_clean in (o.get("addresses") or [])]

    if matched_out:
        total_koinu = sum(int(o.get("koinu") or 0) for o in matched_out)
        to_addr = store_clean
        matched_flag: bool | None = True
    elif outputs:
        # Skip UTXO change outputs back to the sender when inspecting non-store transfers
        non_change = [
            o for o in outputs
            if (o.get("addresses") or []) and not any(a in input_addrs for a in (o.get("addresses") or []))
        ]
        chosen_out = max(non_change, key=lambda o: int(o.get("koinu") or 0)) if non_change else outputs[0]
        total_koinu = int(chosen_out.get("koinu") or 0)
        addrs = chosen_out.get("addresses") or []
        to_addr = addrs[0] if addrs else ""
        matched_flag = False if store_clean else None
    else:
        total_koinu = 0
        to_addr = ""
        matched_flag = None

    confs = int(summary.get("confirmations") or 0)
    amt_doge = round(total_koinu / 1e8, 6)
    res.update({
        "found": True,
        "confirmed": confs >= 1,
        "status": "confirmed" if confs >= 1 else "pending",
        "status_label": (
            f"معتبر و تاییدشده در شبکه Dogecoin ({confs} تاییدیه)"
            if confs >= 1
            else "تراکنش یافت شد ولی هنوز تاییدیه (Confirmation) نگرفته است"
        ),
        "tx_hash": summary.get("tx_hash") or clean_tx,
        "amount": amt_doge,
        "amount_formatted": f"{amt_doge:g} DOGE",
        "from_address": (summary.get("inputs") or [""])[0],
        "to_address": to_addr,
        "matched_store_wallet": matched_flag,
        "timestamp_iso": _format_ts(summary.get("timestamp_ms")),
    })
    return res


async def _inspect_sol_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    clean_sig = normalize_sol_tx_sig(tx_id)
    explorer = f"https://solscan.io/tx/{clean_sig}"
    res = _base_result("SOL", clean_sig, store_wallet, explorer)
    if not re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{64,96}", clean_sig):
        res["status_label"] = "فرمت امضای تراکنش سولانا (Signature) نامعتبر است."
        return res

    tx_res = await fetch_sol_tx_details(clean_sig)
    if not tx_res:
        return res

    meta = tx_res.get("meta") or {}
    ok_flag = meta.get("err") is None
    received_lamports, src, dst = _extract_sol_transfer_summary(
        tx_res, (store_wallet or "").strip(), forensic=True
    )
    amt_sol = round(received_lamports / 1e9, 6)
    res.update({
        "found": True,
        "confirmed": ok_flag,
        "status": "confirmed" if ok_flag else "failed",
        "status_label": "معتبر و تاییدشده در شبکه Solana" if ok_flag else "تراکنش در شبکه Solana ناموفق بوده است",
        "tx_hash": clean_sig,
        "amount": amt_sol,
        "amount_formatted": f"{amt_sol:g} SOL",
        "from_address": src,
        "to_address": dst,
        "matched_store_wallet": _match_wallet("SOL", dst, store_wallet),
        "timestamp_iso": _format_ts(tx_res.get("blockTime")),
    })
    return res


async def _inspect_xrp_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    clean_tx = normalize_xrp_tx_hash(tx_id)
    explorer = f"https://xrpscan.com/tx/{clean_tx}"
    res = _base_result("XRP", clean_tx, store_wallet, explorer)
    if not re.fullmatch(r"[0-9A-F]{64}", clean_tx):
        res["status_label"] = "فرمت شناسه تراکنش ریپل نامعتبر است (باید ۶۴ کاراکتر هگز باشد)."
        return res

    tx_res = await fetch_xrp_tx_details(clean_tx)
    if not tx_res:
        return res

    meta = tx_res.get("meta") if isinstance(tx_res.get("meta"), dict) else {}
    validated = tx_res.get("validated") is True
    ok_flag = validated and meta.get("TransactionResult") == "tesSUCCESS"
    drops, src, dst, comment, _is_pay = _extract_xrp_transfer_summary(tx_res)
    amt_xrp = round(drops / 1_000_000, 6)
    status_val = "confirmed" if ok_flag else ("pending" if not validated else "failed")
    status_lbl = (
        "معتبر و تاییدشده در شبکه Ripple (XRPL)"
        if ok_flag
        else ("تراکنش یافت شد ولی هنوز در لجر ریپل تایید نهایی نشده است" if not validated else "تراکنش در شبکه Ripple ناموفق بوده است")
    )
    res.update({
        "found": True,
        "confirmed": ok_flag,
        "status": status_val,
        "status_label": status_lbl,
        "tx_hash": str(tx_res.get("hash") or clean_tx),
        "amount": amt_xrp,
        "amount_formatted": f"{amt_xrp:g} XRP",
        "from_address": src,
        "to_address": dst,
        "matched_store_wallet": _match_wallet("XRP", dst, store_wallet),
        "comment": comment,
        "timestamp_iso": _format_ts(_extract_xrp_timestamp_ms(tx_res)),
    })
    return res


async def _inspect_xlm_tx(tx_id: str, store_wallet: str = "") -> dict[str, Any]:
    clean_tx = normalize_xlm_tx_hash(tx_id)
    explorer = f"https://stellar.expert/explorer/public/tx/{clean_tx}"
    res = _base_result("XLM", clean_tx, store_wallet, explorer)
    if not re.fullmatch(r"[0-9a-f]{64}", clean_tx):
        res["status_label"] = "فرمت شناسه تراکنش استلار نامعتبر است (باید ۶۴ کاراکتر هگز باشد)."
        return res

    bundle = await fetch_xlm_tx_details(clean_tx)
    if not bundle:
        return res

    tx_data = bundle.get("tx") or {}
    ok_flag = tx_data.get("successful") is True
    stroops, src, dst, memo_text = _extract_xlm_transfer_summary(
        bundle, (store_wallet or "").strip(), forensic=True
    )
    amt_xlm = round(stroops / 10_000_000, 6)
    res.update({
        "found": True,
        "confirmed": ok_flag,
        "status": "confirmed" if ok_flag else "failed",
        "status_label": "معتبر و تاییدشده در شبکه Stellar (XLM)" if ok_flag else "تراکنش در شبکه Stellar ناموفق بوده است",
        "tx_hash": str(tx_data.get("hash") or clean_tx),
        "amount": amt_xlm,
        "amount_formatted": f"{amt_xlm:g} XLM",
        "from_address": src,
        "to_address": dst,
        "matched_store_wallet": _match_wallet("XLM", dst, store_wallet),
        "comment": memo_text,
        "timestamp_iso": _format_ts(_parse_horizon_timestamp_ms(tx_data.get("created_at"))),
    })
    return res


_NETWORK_INSPECTORS = {
    "TON": _inspect_ton_tx,
    "TRX": _inspect_trx_tx,
    "POL": _inspect_pol_tx,
    "BNB": _inspect_bnb_tx,
    "DOGE": _inspect_doge_tx,
    "SOL": _inspect_sol_tx,
    "XRP": _inspect_xrp_tx,
    "XLM": _inspect_xlm_tx,
}


async def inspect_blockchain_transaction(
    tx_id: str,
    network: str = "auto",
    store_wallets: dict[str, str] | None = None,
    rates_toman: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Inspect a transaction across supported networks using a uniform dispatch table."""
    clean_id, url_hint = extract_tx_id_from_input(tx_id)
    if not clean_id:
        return {"ok": False, "error": "لطفاً شناسه تراکنش (TxID / Hash) را وارد نمایید."}

    req_net = (network or "auto").strip().upper()
    resolved_net = (url_hint or detect_tx_network(clean_id)) if req_net in ("AUTO", "") else req_net
    inspector_fn = _NETWORK_INSPECTORS.get(resolved_net)
    if not inspector_fn:
        return {"ok": False, "error": f"شبکه {resolved_net} پشتیبانی نمی‌شود."}

    wallet_map = store_wallets or {}
    rate_map = rates_toman or {}
    res = await inspector_fn(clean_id, str(wallet_map.get(resolved_net) or "").strip())

    # Auto mode disambiguation across shared hash formats:
    # 1) 0x + 64 hex can be POL or BNB -> check BNB if POL not found or store BNB wallet matches better
    if req_net in ("AUTO", "") and resolved_net == "POL":
        should_probe_bnb = (not res.get("found")) or (
            bool(wallet_map.get("BNB")) and res.get("matched_store_wallet") is not True
        )
        if should_probe_bnb:
            bnb_alt = await _inspect_bnb_tx(clean_id, str(wallet_map.get("BNB") or "").strip())
            if bnb_alt.get("found") and (not res.get("found") or bnb_alt.get("matched_store_wallet") is True):
                res = bnb_alt
                resolved_net = "BNB"

    # 2) 64-char hex without 0x can be TRX, DOGE, XRP, XLM, or TON
    if req_net in ("AUTO", "") and resolved_net == "TRX" and not res.get("found"):
        for alt_net, alt_fn in (
            ("DOGE", _inspect_doge_tx),
            ("XRP", _inspect_xrp_tx),
            ("XLM", _inspect_xlm_tx),
            ("TON", _inspect_ton_tx),
        ):
            alt_res = await alt_fn(clean_id, str(wallet_map.get(alt_net) or "").strip())
            if alt_res.get("found"):
                res = alt_res
                resolved_net = alt_net
                break

    rate = int(rate_map.get(resolved_net) or 0)
    if rate > 0 and float(res.get("amount") or 0) > 0:
        res["approx_toman"] = int(round(float(res["amount"]) * rate))
    return res
