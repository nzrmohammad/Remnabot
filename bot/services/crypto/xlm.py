"""Stellar (XLM) Horizon transaction verification and price discovery."""
import logging
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import aiohttp

from bot.services.crypto.chains import (
    CHAIN_GATEWAY_SPECS,
    resolve_coin_toman_rate,
    verify_and_credit_chain_invoice,
)
from bot.services.crypto.notifications import notify_crypto_credit
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)

STELLAR_HORIZONS = (
    "https://horizon.stellar.org",
    "https://horizon.publicnode.org",
)

XLM_SPEC = CHAIN_GATEWAY_SPECS["XLM"]
_XLM_HASH_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_STROOPS_PER_XLM = Decimal(10_000_000)


def normalize_xlm_tx_hash(tx_hash: str) -> str:
    """Normalize Stellar 64-char hex transaction hash."""
    clean = (tx_hash or "").strip()
    if clean.lower().startswith("0x"):
        clean = clean[2:]
    return clean.lower()


def _xlm_to_stroops(amount_raw: Any) -> int:
    """Convert XLM decimal string into integer stroops without float drift."""
    try:
        dec = Decimal(str(amount_raw).strip())
        if dec <= 0:
            return 0
        return int((dec * _STROOPS_PER_XLM).quantize(Decimal("1")))
    except (InvalidOperation, ValueError, TypeError):
        return 0


def _parse_horizon_timestamp_ms(created_at: Any) -> int:
    """Parse Stellar ISO-8601 UTC timestamp to milliseconds."""
    if not isinstance(created_at, str) or not created_at.strip():
        return 0
    try:
        dt = datetime.fromisoformat(created_at.strip().replace("Z", "+00:00"))
        return int(dt.timestamp() * 1000)
    except ValueError:
        return 0


def _extract_xlm_transfer_summary(
    bundle: dict[str, Any],
    expected_address: str = "",
    *,
    forensic: bool = False,
) -> tuple[int, str, str, str]:
    """Extract (received_stroops, sender, destination, memo_text) from Horizon tx+ops bundle."""
    tx_data = bundle.get("tx") if isinstance(bundle.get("tx"), dict) else {}
    ops = bundle.get("operations") if isinstance(bundle.get("operations"), list) else []

    memo_type = str(tx_data.get("memo_type") or "none").lower()
    raw_memo = str(tx_data.get("memo") or "").strip()
    memo_text = raw_memo if (raw_memo and memo_type != "none") else ""
    fallback_sender = str(tx_data.get("source_account") or "").strip()

    target = (expected_address or "").strip()
    matched_stroops = 0
    matched_src = fallback_sender

    best_stroops = 0
    best_src = fallback_sender
    best_dst = ""

    for op in ops:
        if not isinstance(op, dict):
            continue
        op_type = str(op.get("type") or "")
        op_src = fallback_sender
        op_dst = ""
        op_stroops = 0

        if op_type == "payment" and op.get("asset_type") == "native":
            op_src = str(op.get("from") or op.get("source_account") or fallback_sender).strip()
            op_dst = str(op.get("to") or "").strip()
            op_stroops = _xlm_to_stroops(op.get("amount"))
        elif op_type == "create_account":
            op_src = str(op.get("funder") or op.get("source_account") or fallback_sender).strip()
            op_dst = str(op.get("account") or "").strip()
            op_stroops = _xlm_to_stroops(op.get("starting_balance"))
        else:
            continue

        if target and op_dst == target:
            matched_stroops += op_stroops
            matched_src = op_src
        elif op_stroops > best_stroops:
            best_stroops = op_stroops
            best_src = op_src
            best_dst = op_dst

    if target:
        if matched_stroops > 0 or not forensic:
            return matched_stroops, matched_src, target if matched_stroops > 0 else best_dst, memo_text
        return best_stroops, best_src, best_dst, memo_text
    return best_stroops, best_src, best_dst, memo_text


async def fetch_xlm_tx_details(tx_hash: str) -> dict[str, Any] | None:
    """Query public Stellar Horizon endpoints for a transaction and its operations."""
    clean_tx = normalize_xlm_tx_hash(tx_hash)
    if not _XLM_HASH_RE.fullmatch(clean_tx):
        return None

    timeout = aiohttp.ClientTimeout(total=8)
    headers = {"User-Agent": "Remnabot/1.0", "Accept": "application/json"}
    async with shared_http_session(timeout=timeout) as session:
        for base_url in STELLAR_HORIZONS:
            try:
                tx_url = f"{base_url}/transactions/{clean_tx}"
                async with session.get(tx_url, headers=headers) as resp:
                    if resp.status != 200:
                        continue
                    tx_data = await resp.json()
                    if not isinstance(tx_data, dict) or not tx_data.get("hash"):
                        continue

                ops_url = f"{base_url}/transactions/{clean_tx}/operations?limit=100"
                ops: list[dict[str, Any]] = []
                async with session.get(ops_url, headers=headers) as ops_resp:
                    if ops_resp.status == 200:
                        ops_data = await ops_resp.json()
                        ops = (ops_data.get("_embedded") or {}).get("records") or []
                return {"tx": tx_data, "operations": ops}
            except Exception as exc:
                logger.debug("Stellar Horizon error (%s): %s", base_url, exc)
    return None


async def fetch_xlm_rate(store_rate: int = 0) -> int:
    """Fetch XLM rate in Toman (admin override -> Nobitex xlm-rls/irt -> Binance XLMUSDT * USDT)."""
    return await resolve_coin_toman_rate(
        "XLM",
        ("xlm-rls", "xlm-irt"),
        ("XLMUSDT",),
        store_rate=store_rate,
    )


async def verify_xlm_transaction(
    tx_hash: str,
    expected_address: str,
    min_stroops: int,
    min_timestamp_ms: int = 0,
    max_stroops: int | None = None,
    max_timestamp_ms: int = 0,
) -> tuple[bool, str, int]:
    """Verify a Stellar native XLM transfer against invoice constraints."""
    clean_tx = normalize_xlm_tx_hash(tx_hash)
    if not _XLM_HASH_RE.fullmatch(clean_tx):
        return False, "فرمت شناسه تراکنش استلار (TxHash) معتبر نیست. باید 64 کاراکتر هگز باشد.", 0

    expected_clean = (expected_address or "").strip()
    if not expected_clean.startswith("G"):
        return False, "آدرس کیف پول مقصد استلار فروشگاه معتبر نیست.", 0

    bundle = await fetch_xlm_tx_details(clean_tx)
    if not bundle:
        return False, "تراکنش در شبکه استلار (Stellar) یافت نشد یا هنوز تایید نشده است.", 0

    tx_data = bundle.get("tx") or {}
    if tx_data.get("successful") is not True:
        return False, "تراکنش در شبکه استلار ناموفق (Failed) ثبت شده است.", 0

    received_stroops, _src, dst, _memo = _extract_xlm_transfer_summary(bundle, expected_clean)
    if received_stroops <= 0 or dst != expected_clean:
        return False, "انتقال XLM به آدرس کیف پول استلار فروشگاه یافت نشد.", 0

    tx_ts_ms = _parse_horizon_timestamp_ms(tx_data.get("created_at"))
    if min_timestamp_ms > 0 and tx_ts_ms > 0 and tx_ts_ms < (min_timestamp_ms - 120_000):
        return False, "این تراکنش قبل از ایجاد این فاکتور انجام شده و معتبر نیست.", 0
    if max_timestamp_ms > 0 and tx_ts_ms > 0 and tx_ts_ms > (max_timestamp_ms + 300_000):
        return False, "این تراکنش پس از انقضای فاکتور انجام شده است.", 0

    effective_min = max(1, min_stroops - XLM_SPEC.dust_cap_units)
    if received_stroops < effective_min:
        sent_xlm = received_stroops / XLM_SPEC.denom
        expected_xlm = min_stroops / XLM_SPEC.denom
        return (
            False,
            f"مبلغ واریزی ({sent_xlm:.4f} XLM) کمتر از مبلغ دقیق فاکتور ({expected_xlm:.4f} XLM) است.",
            received_stroops,
        )

    if max_stroops is not None and max_stroops > 0 and received_stroops > max_stroops:
        sent_xlm = received_stroops / XLM_SPEC.denom
        expected_xlm = min_stroops / XLM_SPEC.denom
        return (
            False,
            f"مبلغ واریزی ({sent_xlm:.4f} XLM) با رقم دقیق فاکتور ({expected_xlm:.4f} XLM) مطابقت ندارد.",
            received_stroops,
        )

    return True, "تراکنش استلار تایید شد.", received_stroops


async def notify_xlm_credit(bot, session, invoice, new_balance: int, tx_hash: str, send_user: bool = True):
    """Send XLM top-up notifications to user and admin log topic."""
    clean_tx = normalize_xlm_tx_hash(tx_hash)
    await notify_crypto_credit(
        bot,
        session,
        invoice,
        new_balance,
        currency_code=XLM_SPEC.code,
        currency_fa=XLM_SPEC.name_fa,
        emoji=XLM_SPEC.emoji,
        explorer_label=XLM_SPEC.explorer_label,
        tx_url=XLM_SPEC.tx_url_template.format(tx=clean_tx),
        send_user=send_user,
    )


async def verify_and_credit_xlm_invoice(session, invoice, tx_hash: str, bot=None, notify: bool = True) -> tuple[bool, int, str]:
    """Verify XLM invoice idempotently and credit user's wallet."""
    return await verify_and_credit_chain_invoice(
        session=session,
        invoice=invoice,
        tx_hash=tx_hash,
        spec=XLM_SPEC,
        verify_tx_fn=verify_xlm_transaction,
        normalize_hash_fn=normalize_xlm_tx_hash,
        bot=bot,
        notify=notify,
    )
