"""Unified Multi-Chain Blockchain Watcher for TRX, POL, BNB, DOGE, SOL, XRP, and XLM."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Any

import aiohttp

from bot.db.repositories.crypto_repo import CryptoRepository
from bot.services.app_settings import get_store_settings
from bot.services.crypto.bnb import BSC_RPCS, verify_and_credit_bnb_invoice
from bot.services.crypto.chains import CHAIN_GATEWAY_SPECS, CHAIN_ORDER, resolve_rpc_list
from bot.services.crypto.doge import verify_and_credit_doge_invoice
from bot.services.crypto.pol import POLYGON_RPCS, verify_and_credit_pol_invoice
from bot.services.crypto.sol import (
    SOLANA_RPCS,
    _extract_sol_transfer_summary,
    fetch_sol_tx_details,
    verify_and_credit_sol_invoice,
)
from bot.services.crypto.trx import hex_to_tron_address, verify_and_credit_trx_invoice
from bot.services.crypto.xlm import (
    STELLAR_HORIZONS,
    _parse_horizon_timestamp_ms,
    _xlm_to_stroops,
    verify_and_credit_xlm_invoice,
)
from bot.services.crypto.xrp import (
    XRPL_RPCS,
    _extract_xrp_timestamp_ms,
    _extract_xrp_transfer_summary,
    verify_and_credit_xrp_invoice,
)
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

_HEADERS = {"User-Agent": "Remnabot/1.0"}
_JSON_HEADERS = {"User-Agent": "Remnabot/1.0", "Content-Type": "application/json"}

# Lightweight in-memory polling cursors to avoid re-scanning identical EVM blocks or Solana signatures
_LAST_EVM_BLOCK: dict[str, int] = {}
_SEEN_SOL_SIGS: dict[str, float] = {}


def _to_ms(dt: datetime | None) -> int:
    if dt is None:
        return 0
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp() * 1000)


async def _discover_incoming_trx(address: str) -> list[dict[str, Any]]:
    """Fetch recent confirmed incoming TRX native transfers via TronGrid or TronScan."""
    clean = (address or "").strip()
    if not clean:
        return []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    timeout = aiohttp.ClientTimeout(total=8)
    async with shared_http_session(timeout=timeout) as session:
        try:
            url = f"https://api.trongrid.io/v1/accounts/{clean}/transactions?only_to=true&only_confirmed=true&limit=25"
            async with session.get(url, headers=_HEADERS) as resp:
                if resp.status == 200:
                    payload = await resp.json()
                    for tx in (payload.get("data") or []):
                        tx_id = str(tx.get("txID") or "").strip().lower()
                        if not tx_id or tx_id in seen:
                            continue
                        ret = tx.get("ret") or []
                        if not ret or ret[0].get("contractRet") != "SUCCESS":
                            continue
                        contracts = (tx.get("raw_data") or {}).get("contract") or []
                        for c in contracts:
                            if c.get("type") != "TransferContract":
                                continue
                            val = (c.get("parameter") or {}).get("value") or {}
                            to_b58 = hex_to_tron_address(str(val.get("to_address") or ""))
                            amt = int(val.get("amount") or 0)
                            if to_b58.lower() == clean.lower() and amt > 0:
                                seen.add(tx_id)
                                out.append({
                                    "tx_hash": tx_id,
                                    "units": amt,
                                    "timestamp_ms": int(tx.get("block_timestamp") or 0),
                                })
                                break
        except Exception as exc:
            logger.debug("TronGrid watcher poll failed for %s: %s", clean, exc)

        if not out:
            try:
                url = f"https://apilist.tronscanapi.com/api/transfer?sort=-timestamp&limit=20&toAddress={clean}&token=_"
                async with session.get(url, headers=_HEADERS) as resp:
                    if resp.status == 200:
                        payload = await resp.json()
                        for tr in (payload.get("data") or []):
                            tx_id = str(tr.get("transactionHash") or "").strip().lower()
                            to_b58 = hex_to_tron_address(str(tr.get("transferToAddress") or ""))
                            amt = int(tr.get("amount") or 0)
                            if tx_id and tx_id not in seen and to_b58.lower() == clean.lower() and amt > 0 and tr.get("confirmed"):
                                seen.add(tx_id)
                                out.append({
                                    "tx_hash": tx_id,
                                    "units": amt,
                                    "timestamp_ms": int(tr.get("timestamp") or 0),
                                })
            except Exception as exc:
                logger.debug("TronScan watcher poll failed for %s: %s", clean, exc)
    return out


async def _discover_incoming_xlm(address: str) -> list[dict[str, Any]]:
    """Fetch recent incoming native XLM operations from Stellar Horizon."""
    clean = (address or "").strip()
    if not clean.startswith("G"):
        return []
    out: list[dict[str, Any]] = []
    timeout = aiohttp.ClientTimeout(total=8)
    async with shared_http_session(timeout=timeout) as session:
        for base in STELLAR_HORIZONS:
            try:
                url = f"{base}/accounts/{clean}/payments?order=desc&limit=25"
                async with session.get(url, headers={**_HEADERS, "Accept": "application/json"}) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                    recs = (data.get("_embedded") or {}).get("records") or []
                    for op in recs:
                        if not isinstance(op, dict) or not op.get("transaction_successful", True):
                            continue
                        op_type = str(op.get("type") or "")
                        if op_type == "payment" and op.get("asset_type") == "native" and op.get("to") == clean:
                            units = _xlm_to_stroops(op.get("amount"))
                        elif op_type == "create_account" and op.get("account") == clean:
                            units = _xlm_to_stroops(op.get("starting_balance"))
                        else:
                            continue
                        tx_hash = str(op.get("transaction_hash") or "").strip().lower()
                        if tx_hash and units > 0:
                            out.append({
                                "tx_hash": tx_hash,
                                "units": units,
                                "timestamp_ms": _parse_horizon_timestamp_ms(op.get("created_at")),
                            })
                    return out
            except Exception as exc:
                logger.debug("Stellar watcher poll failed (%s): %s", base, exc)
    return out


async def _discover_incoming_xrp(address: str) -> list[dict[str, Any]]:
    """Fetch recent validated incoming XRP Payment transactions from XRPL JSON-RPC."""
    clean = (address or "").strip()
    if not clean.startswith("r"):
        return []
    payload = {"method": "account_tx", "params": [{"account": clean, "limit": 25, "forward": False}]}
    timeout = aiohttp.ClientTimeout(total=8)
    out: list[dict[str, Any]] = []
    async with shared_http_session(timeout=timeout) as session:
        for rpc_url in XRPL_RPCS:
            try:
                async with session.post(rpc_url, json=payload, headers=_JSON_HEADERS) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                    txs = ((data.get("result") or {}).get("transactions") or []) if isinstance(data, dict) else []
                    for entry in txs:
                        if not isinstance(entry, dict) or entry.get("validated") is not True:
                            continue
                        tx_obj = entry.get("tx") or entry.get("tx_json") or {}
                        meta = entry.get("meta") or {}
                        if str(meta.get("TransactionResult") or "") != "tesSUCCESS":
                            continue
                        drops, _src, dst, _comment, is_native = _extract_xrp_transfer_summary({"tx_json": tx_obj, "meta": meta})
                        tx_hash = str(tx_obj.get("hash") or entry.get("hash") or "").strip().upper()
                        if is_native and dst == clean and drops > 0 and tx_hash:
                            out.append({
                                "tx_hash": tx_hash,
                                "units": drops,
                                "timestamp_ms": _extract_xrp_timestamp_ms(tx_obj),
                            })
                    return out
            except Exception as exc:
                logger.debug("XRPL watcher poll failed (%s): %s", rpc_url, exc)
    return out


async def _discover_incoming_sol(address: str) -> list[dict[str, Any]]:
    """Fetch recent confirmed Solana signatures and extract incoming SOL transfers."""
    clean = (address or "").strip()
    if not clean:
        return []
    payload = {"jsonrpc": "2.0", "id": 1, "method": "getSignaturesForAddress", "params": [clean, {"limit": 12}]}
    timeout = aiohttp.ClientTimeout(total=8)
    sigs: list[dict[str, Any]] = []
    async with shared_http_session(timeout=timeout) as session:
        for rpc_url in resolve_rpc_list("SOLANA_RPC_URLS", SOLANA_RPCS):
            try:
                async with session.post(rpc_url, json=payload, headers=_JSON_HEADERS) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                    res = data.get("result")
                    if isinstance(res, list):
                        sigs = res
                        break
            except Exception as exc:
                logger.debug("Solana signature poll failed (%s): %s", rpc_url, exc)

    now_ts = datetime.now(timezone.utc).timestamp()
    # Prune old cached signatures (>1h)
    for k, ts in list(_SEEN_SOL_SIGS.items()):
        if now_ts - ts > 3600:
            _SEEN_SOL_SIGS.pop(k, None)
    if len(_SEEN_SOL_SIGS) > 2000:
        for k in list(_SEEN_SOL_SIGS.keys())[: len(_SEEN_SOL_SIGS) - 1000]:
            _SEEN_SOL_SIGS.pop(k, None)

    out: list[dict[str, Any]] = []
    for sig_info in sigs:
        if not isinstance(sig_info, dict) or sig_info.get("err") is not None:
            continue
        sig = str(sig_info.get("signature") or "").strip()
        if not sig or sig in _SEEN_SOL_SIGS:
            continue
        _SEEN_SOL_SIGS[sig] = now_ts
        details = await fetch_sol_tx_details(sig)
        if not details or (details.get("meta") or {}).get("err") is not None:
            continue
        lamports, _src, dst = _extract_sol_transfer_summary(details, clean)
        if lamports > 0 and dst == clean:
            block_time = int(details.get("blockTime") or 0) * 1000
            out.append({"tx_hash": sig, "units": lamports, "timestamp_ms": block_time})
    return out


async def _discover_incoming_doge(address: str) -> list[dict[str, Any]]:
    """Fetch recent Dogecoin incoming outputs from BlockCypher."""
    clean = (address or "").strip()
    if not clean:
        return []
    timeout = aiohttp.ClientTimeout(total=8)
    out: list[dict[str, Any]] = []
    try:
        async with shared_http_session(timeout=timeout) as session:
            async with session.get(f"https://api.blockcypher.com/v1/doge/main/addrs/{clean}?limit=20", headers=_HEADERS) as resp:
                if resp.status != 200:
                    return []
                data = await resp.json()
                for ref in (data.get("txrefs") or []) + (data.get("unconfirmed_txrefs") or []):
                    if not isinstance(ref, dict) or int(ref.get("tx_input_n", 0)) != -1:
                        continue
                    if int(ref.get("confirmations") or 0) < 1:
                        continue
                    tx_hash = str(ref.get("tx_hash") or "").strip().lower()
                    koinu = int(ref.get("value") or 0)
                    if tx_hash and koinu > 0:
                        out.append({"tx_hash": tx_hash, "units": koinu, "timestamp_ms": 0})
    except Exception as exc:
        logger.debug("DOGE watcher poll failed for %s: %s", clean, exc)
    return out


async def _discover_incoming_evm(currency: str, address: str, rpcs: list[str]) -> list[dict[str, Any]]:
    """Scan recent confirmed EVM blocks (POL / BNB) for native incoming transfers to address."""
    clean = (address or "").strip().lower()
    if not clean.startswith("0x"):
        return []
    timeout = aiohttp.ClientTimeout(total=8)
    out: list[dict[str, Any]] = []
    async with shared_http_session(timeout=timeout) as session:
        for rpc_url in rpcs:
            try:
                num_payload = {"jsonrpc": "2.0", "id": 1, "method": "eth_blockNumber", "params": []}
                async with session.post(rpc_url, json=num_payload, headers=_JSON_HEADERS) as resp:
                    if resp.status != 200:
                        continue
                    head_hex = (await resp.json()).get("result")
                    if not head_hex:
                        continue
                    head_num = int(head_hex, 16)

                prev_num = _LAST_EVM_BLOCK.get(currency, head_num - 8)
                start_num = max(head_num - 12, prev_num + 1)
                if start_num > head_num:
                    return []

                for blk_num in range(start_num, head_num + 1):
                    blk_payload = {
                        "jsonrpc": "2.0",
                        "id": blk_num,
                        "method": "eth_getBlockByNumber",
                        "params": [hex(blk_num), True],
                    }
                    async with session.post(rpc_url, json=blk_payload, headers=_JSON_HEADERS) as b_resp:
                        if b_resp.status != 200:
                            continue
                        blk = (await b_resp.json()).get("result") or {}
                        blk_ts_ms = int(blk.get("timestamp") or "0x0", 16) * 1000
                        for tx in (blk.get("transactions") or []):
                            if str(tx.get("to") or "").lower() != clean:
                                continue
                            val_wei = int(tx.get("value") or "0x0", 16)
                            tx_hash = str(tx.get("hash") or "").strip().lower()
                            if val_wei > 0 and tx_hash:
                                out.append({"tx_hash": tx_hash, "units": val_wei, "timestamp_ms": blk_ts_ms})
                _LAST_EVM_BLOCK[currency] = head_num
                if len(_LAST_EVM_BLOCK) > 32:
                    _LAST_EVM_BLOCK.pop(next(iter(_LAST_EVM_BLOCK)), None)
                return out
            except Exception as exc:
                logger.debug("%s EVM block scan error (%s): %s", currency, rpc_url, exc)
    return out


async def _discover_transfers_for_chain(currency: str, address: str) -> list[dict[str, Any]]:
    if currency == "TRX":
        return await _discover_incoming_trx(address)
    if currency == "POL":
        return await _discover_incoming_evm("POL", address, resolve_rpc_list("POLYGON_RPC_URLS", POLYGON_RPCS))
    if currency == "BNB":
        return await _discover_incoming_evm("BNB", address, resolve_rpc_list("BSC_RPC_URLS", BSC_RPCS))
    if currency == "DOGE":
        return await _discover_incoming_doge(address)
    if currency == "SOL":
        return await _discover_incoming_sol(address)
    if currency == "XRP":
        return await _discover_incoming_xrp(address)
    if currency == "XLM":
        return await _discover_incoming_xlm(address)
    return []


def _get_verifier(currency: str):
    return {
        "TRX": verify_and_credit_trx_invoice,
        "POL": verify_and_credit_pol_invoice,
        "BNB": verify_and_credit_bnb_invoice,
        "DOGE": verify_and_credit_doge_invoice,
        "SOL": verify_and_credit_sol_invoice,
        "XRP": verify_and_credit_xrp_invoice,
        "XLM": verify_and_credit_xlm_invoice,
    }.get(currency)


async def verify_and_process_multi_chain_payments(bot: Any, session_factory: Any) -> int:
    """Poll public chain RPCs/explorers for pending extra-chain invoices and auto-credit uniquely matched TXs."""
    async with session_factory() as session:
        repo = CryptoRepository(session)
        expired_invoices = await repo.expire_and_collect_overdue()
        if expired_invoices:
            await session.commit()
            from bot.services.crypto.notifications import notify_crypto_expired

            await notify_crypto_expired(bot, session, expired_invoices)
        all_pending = await repo.get_all_pending()

    pending_by_chain_addr: dict[tuple[str, str], list[int]] = {}
    for inv in all_pending:
        curr = str(getattr(inv, "currency", "") or "").upper()
        addr = str(getattr(inv, "pay_address", "") or "").strip()
        if curr in CHAIN_ORDER and addr:
            pending_by_chain_addr.setdefault((curr, addr), []).append(inv.id)

    if not pending_by_chain_addr:
        return 0

    processed_count = 0
    for (curr, addr), inv_ids in pending_by_chain_addr.items():
        spec = CHAIN_GATEWAY_SPECS.get(curr)
        verify_fn = _get_verifier(curr)
        if not spec or not verify_fn:
            continue

        transfers = await _discover_transfers_for_chain(curr, addr)
        if not transfers:
            continue

        for inv_id in inv_ids:
            async with session_factory() as session:
                inv_repo = CryptoRepository(session)
                live_inv = await inv_repo.get_by_id(inv_id)
                if not live_inv or live_inv.status != "pending":
                    continue
                target_units = int(live_inv.nanotons or 0)
                if target_units <= 0:
                    continue
                min_units = max(1, target_units - spec.dust_cap_units)
                max_units = target_units + spec.max_over_units
                inv_start_ms = _to_ms(live_inv.created_at) - 60_000

                for tx in transfers:
                    units = int(tx.get("units") or 0)
                    tx_hash = str(tx.get("tx_hash") or "").strip()
                    tx_ts_ms = int(tx.get("timestamp_ms") or 0)
                    if not tx_hash or units < min_units or units > max_units:
                        continue
                    if tx_ts_ms > 0 and inv_start_ms > 0 and tx_ts_ms < (inv_start_ms - 120_000):
                        continue

                    ok, new_bal, msg = await verify_fn(
                        session=session,
                        invoice=live_inv,
                        tx_hash=tx_hash,
                        bot=bot,
                        notify=True,
                    )
                    if ok:
                        processed_count += 1
                        logger.info(
                            "Multi-chain watcher auto-credited invoice #%s (%s) tx=%s bal=%s",
                            live_inv.id,
                            curr,
                            tx_hash,
                            new_bal,
                        )
                        if hasattr(bot, "cache") and bot.cache:
                            try:
                                if hasattr(bot.cache, "invalidate_user"):
                                    await bot.cache.invalidate_user(live_inv.telegram_id)
                                else:
                                    await bot.cache.delete(f"tma:user:{live_inv.telegram_id}")
                                await bot.cache.delete("tma:admin:overview")
                            except Exception:
                                pass
                        break
                    else:
                        logger.debug("Multi-chain watcher skipped tx=%s for inv#%s (%s): %s", tx_hash, inv_id, curr, msg)

    return processed_count


async def multi_chain_watcher_loop(bot: Any, session_factory: Any) -> None:
    """Background polling loop checking open TRX/POL/BNB/DOGE/SOL/XRP/XLM invoices every 45s."""
    logger.info("Starting multi-chain blockchain watcher loop")
    await asyncio.sleep(25)
    while True:
        try:
            async with session_factory() as session:
                store = await get_store_settings(session)
            has_any_chain = any(
                bool(getattr(store, CHAIN_GATEWAY_SPECS[c].enabled_field, False))
                for c in CHAIN_ORDER
            )
            if has_any_chain:
                await verify_and_process_multi_chain_payments(bot, session_factory)
                try:
                    from bot.services.panel_snapshot import record_subsystem_heartbeat
                    await record_subsystem_heartbeat(
                        getattr(bot, "cache", None), "multi_chain_watcher", status="ok"
                    )
                except Exception:
                    pass
        except asyncio.CancelledError:
            break
        except Exception as exc:
            logger.error("Error in multi-chain watcher loop: %s", exc)
            try:
                from bot.services.panel_snapshot import record_subsystem_heartbeat
                await record_subsystem_heartbeat(
                    getattr(bot, "cache", None), "multi_chain_watcher", status="error", detail=str(exc)
                )
            except Exception:
                pass
        await asyncio.sleep(45)
