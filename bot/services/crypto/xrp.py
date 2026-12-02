"""XRP Ledger (XRP) mainnet transaction verification and price discovery."""
import logging
import re
from datetime import datetime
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

XRPL_RPCS = (
    "https://s1.ripple.com:51234/",
    "https://s2.ripple.com:51234/",
    "https://xrplcluster.com/",
)

XRP_SPEC = CHAIN_GATEWAY_SPECS["XRP"]
_XRP_HASH_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_RIPPLE_EPOCH_OFFSET = 946_684_800  # 2000-01-01T00:00:00Z in Unix seconds


def normalize_xrp_tx_hash(tx_hash: str) -> str:
    """Normalize XRPL 64-char hex transaction hash (stripping accidental 0x)."""
    clean = (tx_hash or "").strip()
    if clean.lower().startswith("0x"):
        clean = clean[2:]
    return clean.upper()


def _extract_xrp_timestamp_ms(result: dict[str, Any]) -> int:
    """Extract Unix timestamp in milliseconds from XRPL transaction result."""
    tx_obj = result.get("tx_json") if isinstance(result.get("tx_json"), dict) else result
    raw_date = tx_obj.get("date") if tx_obj.get("date") is not None else result.get("date")
    if raw_date is not None:
        try:
            return (int(raw_date) + _RIPPLE_EPOCH_OFFSET) * 1000
        except (TypeError, ValueError):
            pass

    close_iso = result.get("close_time_iso")
    if isinstance(close_iso, str) and close_iso.strip():
        try:
            dt = datetime.fromisoformat(close_iso.strip().replace("Z", "+00:00"))
            return int(dt.timestamp() * 1000)
        except ValueError:
            pass
    return 0


def _extract_xrp_transfer_summary(result: dict[str, Any]) -> tuple[int, str, str, str, bool]:
    """Extract (delivered_drops, sender, destination, comment, is_native_payment) cleanly."""
    tx_obj = result.get("tx_json") if isinstance(result.get("tx_json"), dict) else result
    meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}

    tx_type = str(tx_obj.get("TransactionType") or "")
    sender = str(tx_obj.get("Account") or "").strip()
    dst = str(tx_obj.get("Destination") or "").strip()
    tag = tx_obj.get("DestinationTag")
    comment = f"Tag: {tag}" if tag is not None else ""

    if tx_type != "Payment":
        return 0, sender, dst, comment, False

    # Never trust partial Payment Amount alone: prefer meta.delivered_amount.
    raw_delivered = meta.get("delivered_amount")
    if raw_delivered is None:
        raw_delivered = tx_obj.get("DeliverMax")
    if raw_delivered is None:
        raw_delivered = tx_obj.get("Amount")

    # Dict means an issued token (IOU), NOT native XRP drops.
    if isinstance(raw_delivered, dict) or raw_delivered is None:
        return 0, sender, dst, comment, False

    try:
        drops = int(str(raw_delivered).strip())
    except (TypeError, ValueError):
        return 0, sender, dst, comment, False

    return max(0, drops), sender, dst, comment, True


async def fetch_xrp_tx_details(tx_hash: str) -> dict[str, Any] | None:
    """Query public XRPL JSON-RPC nodes for a validated transaction."""
    clean_tx = normalize_xrp_tx_hash(tx_hash)
    if not _XRP_HASH_RE.fullmatch(clean_tx):
        return None

    timeout = aiohttp.ClientTimeout(total=8)
    payload = {
        "method": "tx",
        "params": [{"transaction": clean_tx, "binary": False}],
    }
    async with shared_http_session(timeout=timeout) as session:
        for rpc_url in XRPL_RPCS:
            try:
                async with session.post(
                    rpc_url,
                    json=payload,
                    headers={"User-Agent": "Remnabot/1.0", "Content-Type": "application/json"},
                ) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                    result = data.get("result") if isinstance(data, dict) else None
                    if isinstance(result, dict) and result.get("status") == "success":
                        return result
            except Exception as exc:
                logger.debug("XRPL RPC error (%s): %s", rpc_url, exc)
    return None


async def fetch_xrp_rate(store_rate: int = 0) -> int:
    """Fetch XRP rate in Toman (admin override -> Nobitex xrp-rls/irt -> Binance XRPUSDT * USDT)."""
    return await resolve_coin_toman_rate(
        "XRP",
        ("xrp-rls", "xrp-irt"),
        ("XRPUSDT",),
        store_rate=store_rate,
    )


async def verify_xrp_transaction(
    tx_hash: str,
    expected_address: str,
    min_drops: int,
    min_timestamp_ms: int = 0,
    max_drops: int | None = None,
    max_timestamp_ms: int = 0,
) -> tuple[bool, str, int]:
    """Verify an XRP Ledger native Payment transaction against invoice constraints."""
    clean_tx = normalize_xrp_tx_hash(tx_hash)
    if not _XRP_HASH_RE.fullmatch(clean_tx):
        return False, "فرمت شناسه تراکنش ریپل (TxID) معتبر نیست. باید 64 کاراکتر هگز باشد.", 0

    expected_clean = (expected_address or "").strip()
    if not expected_clean.startswith("r"):
        return False, "آدرس کیف پول مقصد ریپل فروشگاه معتبر نیست.", 0

    result = await fetch_xrp_tx_details(clean_tx)
    if not result:
        return False, "تراکنش در شبکه ریپل (XRPL) یافت نشد یا هنوز تایید نهایی نشده است.", 0

    if result.get("validated") is not True:
        return False, "این تراکنش هنوز در لجر ریپل تایید نهایی (Validated) نشده است.", 0

    meta = result.get("meta") if isinstance(result.get("meta"), dict) else {}
    tx_result = str(meta.get("TransactionResult") or "")
    if tx_result != "tesSUCCESS":
        return False, f"تراکنش در شبکه ریپل ناموفق بوده است ({tx_result or 'failed'}).", 0

    delivered_drops, _src, dst, _comment, is_native_payment = _extract_xrp_transfer_summary(result)
    if not is_native_payment:
        return False, "نوع تراکنش ریپل انتقال مستقیم XRP نیست.", 0

    if dst != expected_clean:
        return False, "این تراکنش به آدرس کیف پول ریپل فروشگاه واریز نشده است.", 0

    tx_ts_ms = _extract_xrp_timestamp_ms(result)
    if min_timestamp_ms > 0 and tx_ts_ms > 0 and tx_ts_ms < (min_timestamp_ms - 120_000):
        return False, "این تراکنش قبل از ایجاد این فاکتور انجام شده و معتبر نیست.", 0
    if max_timestamp_ms > 0 and tx_ts_ms > 0 and tx_ts_ms > (max_timestamp_ms + 300_000):
        return False, "این تراکنش پس از انقضای فاکتور انجام شده است.", 0

    effective_min = max(1, min_drops - XRP_SPEC.dust_cap_units)
    if delivered_drops < effective_min:
        sent_xrp = delivered_drops / XRP_SPEC.denom
        expected_xrp = min_drops / XRP_SPEC.denom
        return (
            False,
            f"مبلغ واریزی ({sent_xrp:.4f} XRP) کمتر از مبلغ دقیق فاکتور ({expected_xrp:.4f} XRP) است.",
            delivered_drops,
        )

    if max_drops is not None and max_drops > 0 and delivered_drops > max_drops:
        sent_xrp = delivered_drops / XRP_SPEC.denom
        expected_xrp = min_drops / XRP_SPEC.denom
        return (
            False,
            f"مبلغ واریزی ({sent_xrp:.4f} XRP) با رقم دقیق فاکتور ({expected_xrp:.4f} XRP) مطابقت ندارد.",
            delivered_drops,
        )

    return True, "تراکنش ریپل تایید شد.", delivered_drops


async def notify_xrp_credit(bot, session, invoice, new_balance: int, tx_hash: str, send_user: bool = True):
    """Send XRP top-up notifications to user and admin log topic."""
    clean_tx = normalize_xrp_tx_hash(tx_hash)
    await notify_crypto_credit(
        bot,
        session,
        invoice,
        new_balance,
        currency_code=XRP_SPEC.code,
        currency_fa=XRP_SPEC.name_fa,
        emoji=XRP_SPEC.emoji,
        explorer_label=XRP_SPEC.explorer_label,
        tx_url=XRP_SPEC.tx_url_template.format(tx=clean_tx),
        send_user=send_user,
    )


async def verify_and_credit_xrp_invoice(session, invoice, tx_hash: str, bot=None, notify: bool = True) -> tuple[bool, int, str]:
    """Verify XRP invoice idempotently and credit user's wallet."""
    return await verify_and_credit_chain_invoice(
        session=session,
        invoice=invoice,
        tx_hash=tx_hash,
        spec=XRP_SPEC,
        verify_tx_fn=verify_xrp_transaction,
        normalize_hash_fn=normalize_xrp_tx_hash,
        bot=bot,
        notify=notify,
    )


_XRP_MIN_RESERVE_DROPS = 1_000_000  # XRPL mainnet base reserve (1 XRP since Dec 2024)


async def check_xrp_account_reserve(address: str) -> dict[str, Any]:
    """Check whether an XRPL destination wallet meets the 1 XRP account activation reserve."""
    clean_addr = (address or "").strip()
    if not clean_addr or not clean_addr.startswith("r"):
        return {
            "ok": False,
            "activated": False,
            "balance_xrp": 0.0,
            "warning": "آدرس کیف پول ریپل (XRP) نامعتبر است (باید با r شروع شود).",
        }

    payload = {"method": "account_info", "params": [{"account": clean_addr, "ledger_index": "validated"}]}
    timeout = aiohttp.ClientTimeout(total=6)
    try:
        async with shared_http_session(timeout=timeout) as session:
            for rpc_url in XRPL_RPCS:
                try:
                    async with session.post(
                        rpc_url,
                        json=payload,
                        headers={"User-Agent": "Remnabot/1.0", "Content-Type": "application/json"},
                    ) as resp:
                        if resp.status != 200:
                            continue
                        data = await resp.json()
                        result = data.get("result") if isinstance(data, dict) else None
                        if not isinstance(result, dict):
                            continue
                        err = str(result.get("error") or "")
                        if err == "actNotFound":
                            return {
                                "ok": False,
                                "activated": False,
                                "balance_xrp": 0.0,
                                "warning": "⚠️ کیف پول ریپل (XRP) هنوز در شبکه فعال نشده است (کمتر از 1 XRP موجودی پایه دارد). اولین واریز زیر 1 XRP شکست خواهد خورد!",
                            }
                        acct_data = result.get("account_data") or {}
                        drops = int(str(acct_data.get("Balance") or "0"))
                        bal_xrp = round(drops / 1_000_000, 6)
                        if drops < _XRP_MIN_RESERVE_DROPS:
                            return {
                                "ok": False,
                                "activated": False,
                                "balance_xrp": bal_xrp,
                                "warning": f"⚠️ موجودی کیف پول ریپل ({bal_xrp} XRP) کمتر از 1 XRP است و هنوز به حداقل رزرو پایه نرسیده.",
                            }
                        return {"ok": True, "activated": True, "balance_xrp": bal_xrp, "warning": None}
                except Exception as exc:
                    logger.debug("XRPL reserve check error (%s): %s", rpc_url, exc)
    except Exception as exc:
        logger.debug("XRPL reserve check outer error: %s", exc)

    return {"ok": True, "activated": None, "balance_xrp": None, "warning": None}
