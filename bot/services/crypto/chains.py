"""Unified Single Source of Truth (SSOT) registry and shared helpers for chain gateways (TRX, POL, BNB, DOGE, SOL)."""
from __future__ import annotations

import logging
import math
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp

from bot.db.repositories.crypto_repo import CryptoRepository
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.http_client import shared_http_session

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ChainGatewaySpec:
    code: str
    slug: str
    emoji: str
    name_fa: str
    name_en: str
    network_fa: str
    denom: int
    step_units: int
    min_units: int
    decimals: int
    dust_cap_units: int
    max_over_units: int
    explorer_label: str
    tx_url_template: str
    enabled_field: str
    wallet_field: str
    rate_field: str
    amount_field: str
    unit_key: str
    hash_label_fa: str
    hash_prompt_fa: str


CHAIN_GATEWAY_SPECS: dict[str, ChainGatewaySpec] = {
    "TRX": ChainGatewaySpec(
        code="TRX",
        slug="trx",
        emoji="🔴",
        name_fa="ترون",
        name_en="TRON",
        network_fa="شبکه ترون (TRC20)",
        denom=1_000_000,
        step_units=100,
        min_units=1_000_000,
        decimals=4,
        dust_cap_units=50,
        max_over_units=50,
        explorer_label="TronScan",
        tx_url_template="https://tronscan.org/#/transaction/{tx}",
        enabled_field="trx_enabled",
        wallet_field="trx_wallet_address",
        rate_field="trx_rate_toman",
        amount_field="amount_trx",
        unit_key="suns",
        hash_label_fa="شناسه تراکنش (TxID)",
        hash_prompt_fa="لطفاً هش تراکنش ۶۴ رقمی انتقال خود را به صورت متن ارسال نمایید:",
    ),
    "POL": ChainGatewaySpec(
        code="POL",
        slug="pol",
        emoji="🟣",
        name_fa="پلیگان",
        name_en="Polygon",
        network_fa="شبکه پالیگان (Polygon)",
        denom=10**18,
        step_units=100_000_000_000_000,
        min_units=10_000_000_000_000_000,
        decimals=4,
        dust_cap_units=40_000_000_000_000,
        max_over_units=40_000_000_000_000,
        explorer_label="PolygonScan",
        tx_url_template="https://polygonscan.com/tx/{tx}",
        enabled_field="pol_enabled",
        wallet_field="pol_wallet_address",
        rate_field="pol_rate_toman",
        amount_field="amount_pol",
        unit_key="wei",
        hash_label_fa="شناسه تراکنش یا هش (TxHash)",
        hash_prompt_fa="لطفاً هش تراکنش انتقال خود را به صورت متن ارسال نمایید:",
    ),
    "BNB": ChainGatewaySpec(
        code="BNB",
        slug="bnb",
        emoji="🟡",
        name_fa="بایننس کوین",
        name_en="BNB Smart Chain",
        network_fa="شبکه بایننس اسمارت چین (BEP-20)",
        denom=10**18,
        step_units=10_000_000_000_000,  # 0.00001 BNB unique suffix
        min_units=10_000_000_000_000,
        decimals=5,
        dust_cap_units=4_000_000_000_000,
        max_over_units=4_000_000_000_000,
        explorer_label="BscScan",
        tx_url_template="https://bscscan.com/tx/{tx}",
        enabled_field="bnb_enabled",
        wallet_field="bnb_wallet_address",
        rate_field="bnb_rate_toman",
        amount_field="amount_bnb",
        unit_key="wei",
        hash_label_fa="شناسه تراکنش یا هش (TxHash)",
        hash_prompt_fa="لطفاً هش تراکنش 0x انتقال BNB روی شبکه BSC را ارسال نمایید:",
    ),
    "DOGE": ChainGatewaySpec(
        code="DOGE",
        slug="doge",
        emoji="🐕",
        name_fa="دوج‌کوین",
        name_en="Dogecoin",
        network_fa="شبکه دوج‌کوین (Dogecoin)",
        denom=100_000_000,
        step_units=10_000,  # 0.0001 DOGE unique suffix
        min_units=10_000_000,  # 0.1 DOGE min
        decimals=4,
        dust_cap_units=4_000,
        max_over_units=4_000,
        explorer_label="Dogechain",
        tx_url_template="https://dogechain.info/tx/{tx}",
        enabled_field="doge_enabled",
        wallet_field="doge_wallet_address",
        rate_field="doge_rate_toman",
        amount_field="amount_doge",
        unit_key="koinu",
        hash_label_fa="شناسه تراکنش (TxID)",
        hash_prompt_fa="لطفاً شناسه تراکنش (TxID) انتقال دوج‌کوین خود را ارسال نمایید:",
    ),
    "SOL": ChainGatewaySpec(
        code="SOL",
        slug="sol",
        emoji="🟣",
        name_fa="سولانا",
        name_en="Solana",
        network_fa="شبکه سولانا (Solana)",
        denom=1_000_000_000,
        step_units=10_000,  # 0.00001 SOL unique suffix
        min_units=100_000,  # 0.0001 SOL min
        decimals=5,
        dust_cap_units=4_000,
        max_over_units=4_000,
        explorer_label="Solscan",
        tx_url_template="https://solscan.io/tx/{tx}",
        enabled_field="sol_enabled",
        wallet_field="sol_wallet_address",
        rate_field="sol_rate_toman",
        amount_field="amount_sol",
        unit_key="lamports",
        hash_label_fa="امضا یا شناسه تراکنش (Signature)",
        hash_prompt_fa="لطفاً امضا یا شناسه تراکنش (Signature) سولانا را ارسال نمایید:",
    ),
    "XRP": ChainGatewaySpec(
        code="XRP",
        slug="xrp",
        emoji="💧",
        name_fa="ریپل",
        name_en="Ripple (XRP)",
        network_fa="شبکه ریپل (XRP Ledger)",
        denom=1_000_000,
        step_units=100,  # 0.0001 XRP unique suffix (100 drops)
        min_units=100_000,  # 0.1 XRP min
        decimals=4,
        dust_cap_units=50,
        max_over_units=50,
        explorer_label="XRPScan",
        tx_url_template="https://xrpscan.com/tx/{tx}",
        enabled_field="xrp_enabled",
        wallet_field="xrp_wallet_address",
        rate_field="xrp_rate_toman",
        amount_field="amount_xrp",
        unit_key="drops",
        hash_label_fa="شناسه تراکنش (TxID)",
        hash_prompt_fa="لطفاً شناسه تراکنش (Hash ۶۴ کاراکتری) انتقال ریپل خود را ارسال نمایید:",
    ),
    "XLM": ChainGatewaySpec(
        code="XLM",
        slug="xlm",
        emoji="🚀",
        name_fa="استلار",
        name_en="Stellar (XLM)",
        network_fa="شبکه استلار (Stellar)",
        denom=10_000_000,
        step_units=1_000,  # 0.0001 XLM unique suffix (1000 stroops)
        min_units=1_000_000,  # 0.1 XLM min
        decimals=4,
        dust_cap_units=500,
        max_over_units=500,
        explorer_label="StellarExpert",
        tx_url_template="https://stellar.expert/explorer/public/tx/{tx}",
        enabled_field="xlm_enabled",
        wallet_field="xlm_wallet_address",
        rate_field="xlm_rate_toman",
        amount_field="amount_xlm",
        unit_key="stroops",
        hash_label_fa="شناسه تراکنش (TxHash)",
        hash_prompt_fa="لطفاً شناسه تراکنش (Hash ۶۴ کاراکتری) انتقال استلار خود را ارسال نمایید:",
    ),
}

CHAIN_ORDER = ("TRX", "POL", "BNB", "DOGE", "SOL", "XRP", "XLM")


async def resolve_coin_toman_rate(
    coin_code: str,
    nobitex_keys: tuple[str, ...],
    binance_symbols: tuple[str, ...],
    store_rate: int = 0,
) -> int:
    """Resolve coin/Toman rate using store config, Nobitex stats, or Binance * USDT fallback."""
    if store_rate and store_rate > 0:
        return int(store_rate)

    try:
        timeout = aiohttp.ClientTimeout(total=4)
        async with shared_http_session(timeout=timeout) as session:
            async with session.get("https://apiv2.nobitex.ir/market/stats", headers={"User-Agent": "Remnabot/1.0"}) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    stats = data.get("stats", {})
                    for key in nobitex_keys:
                        stat = stats.get(key)
                        if stat and stat.get("latest"):
                            raw_val = float(stat["latest"])
                            toman_price = int(raw_val if key.endswith("-irt") else raw_val // 10)
                            if toman_price > 100:
                                return toman_price
    except Exception as exc:
        logger.debug("Nobitex %s rate lookup failed: %s", coin_code, exc)

    try:
        from bot.services.crypto.nobitex import get_crypto_rates_summary

        summary = await get_crypto_rates_summary()
        usdt_prices = summary.get("usdt_prices") or {}
        best_usdt = next((v for v in usdt_prices.values() if v and v > 0), 0)
        if best_usdt > 0:
            timeout = aiohttp.ClientTimeout(total=3)
            async with shared_http_session(timeout=timeout) as session:
                for symbol in binance_symbols:
                    try:
                        async with session.get(f"https://api.binance.com/api/v3/ticker/price?symbol={symbol}") as b_resp:
                            if b_resp.status == 200:
                                b_data = await b_resp.json()
                                coin_usd = float(b_data.get("price") or 0)
                                if coin_usd > 0:
                                    return int(round(coin_usd * best_usdt))
                    except Exception:
                        continue
    except Exception as exc:
        logger.debug("Secondary %s rate lookup failed: %s", coin_code, exc)

    return 0


async def allocate_chain_invoice_amount(
    crypto_repo: CryptoRepository,
    spec: ChainGatewaySpec,
    amount_toman: int,
    rate_toman: int,
) -> tuple[int, str]:
    """Compute smallest-unit exact invoice amount with unique suffix slot."""
    coarse_steps = max(1, 10 ** max(1, spec.decimals - 1))
    unit_per_coarse = spec.denom // coarse_steps
    base_units = max(
        spec.min_units,
        math.ceil((amount_toman / rate_toman) * coarse_steps) * unit_per_coarse,
    )
    units = await crypto_repo.allocate_unique_crypto_units(base_units, spec.step_units, spec.code, max_steps=99)
    amt_str = f"{units / spec.denom:.{spec.decimals}f}"
    return units, amt_str


TxVerifyFn = Callable[[str, str, int, int, int | None, int], Awaitable[tuple[bool, str, int]]]


async def verify_and_credit_chain_invoice(
    *,
    session: Any,
    invoice: Any,
    tx_hash: str,
    spec: ChainGatewaySpec,
    verify_tx_fn: TxVerifyFn,
    normalize_hash_fn: Callable[[str], str] | None = None,
    bot: Any = None,
    notify: bool = True,
    crypto_repo_cls: type[CryptoRepository] = CryptoRepository,
    wallet_repo_cls: type[WalletRepository] = WalletRepository,
) -> tuple[bool, int, str]:
    """Unified idempotent anti-replay verify + credit pipeline for extra blockchain gateways."""
    clean_tx = normalize_hash_fn(tx_hash) if normalize_hash_fn else (tx_hash or "").strip()

    if getattr(invoice, "currency", spec.code) != spec.code:
        logger.warning(
            "verify_%s called with currency=%s invoice #%s",
            spec.code,
            getattr(invoice, "currency", None),
            invoice.id,
        )
        return False, 0, f"این فاکتور مربوط به ارز {spec.name_fa} ({spec.code}) نمی‌باشد."

    if invoice.status == "paid":
        w = await wallet_repo_cls(session).get_wallet(invoice.telegram_id)
        return True, (w.balance if w else 0), "این فاکتور قبلاً پرداخت و تسویه شده است."

    if invoice.status == "cancelled":
        return False, 0, "این فاکتور لغو شده و دیگر قابل پرداخت نیست."

    crypto_repo = crypto_repo_cls(session)
    wallet_repo = wallet_repo_cls(session)

    existing = await crypto_repo.get_by_tx_hash(clean_tx)
    if existing and existing.id != invoice.id:
        logger.warning(
            "%s verify replay attempted: tx=%s inv=%s existing=%s tg=%s",
            spec.code,
            clean_tx,
            invoice.id,
            existing.id,
            invoice.telegram_id,
        )
        return False, 0, "این شناسه تراکنش قبلاً برای فاکتور دیگری ثبت و استفاده شده است."

    min_units = int(invoice.nanotons or 0)
    max_units = min_units + spec.max_over_units

    now = datetime.now(timezone.utc)
    inv_created = (
        invoice.created_at
        if (invoice.created_at and invoice.created_at.tzinfo)
        else (invoice.created_at.replace(tzinfo=timezone.utc) if invoice.created_at else now)
    )
    min_ts_ms = int(inv_created.timestamp() * 1000) - 60_000

    inv_exp = getattr(invoice, "expires_at", None)
    max_ts_ms = 0
    if inv_exp is not None:
        exp_utc = inv_exp if inv_exp.tzinfo else inv_exp.replace(tzinfo=timezone.utc)
        if invoice.status == "expired" or exp_utc < now:
            if (now - exp_utc) > timedelta(hours=2):
                return False, 0, "مهلت این فاکتور به پایان رسیده است. لطفاً فاکتور جدید ایجاد نمایید."
        max_ts_ms = int(exp_utc.timestamp() * 1000) + 60_000

    ok, reason, _confirmed = await verify_tx_fn(
        clean_tx,
        invoice.pay_address,
        min_units,
        min_ts_ms,
        max_units,
        max_ts_ms,
    )
    if not ok:
        return False, 0, reason

    paid_inv = await crypto_repo.mark_paid(invoice.id, clean_tx, allow_expired=True, max_expired_grace_minutes=120)
    if not paid_inv:
        existing_paid = await crypto_repo.get_by_id(invoice.id)
        if existing_paid and existing_paid.status == "paid":
            w = await wallet_repo.get_wallet(invoice.telegram_id)
            return True, (w.balance if w else 0), "این فاکتور قبلاً پرداخت و تسویه شده است."
        return False, 0, "مهلت این فاکتور به پایان رسیده یا لغو شده است."

    new_bal = await wallet_repo.add_balance_atomic(invoice.telegram_id, invoice.amount_toman)
    from bot.services.engagement_service import safe_record_weekly_quest_event

    await safe_record_weekly_quest_event(
        session, invoice.telegram_id, "wallet_topup", increment=int(invoice.amount_toman or 0)
    )

    if notify:
        await session.commit()
        from bot.services.crypto.notifications import notify_crypto_credit

        await notify_crypto_credit(
            bot,
            session,
            invoice,
            new_bal,
            currency_code=spec.code,
            currency_fa=spec.name_fa,
            emoji=spec.emoji,
            explorer_label=spec.explorer_label,
            tx_url=spec.tx_url_template.format(tx=clean_tx),
        )

    return True, new_bal, f"پرداخت {spec.name_fa} تأیید شد و کیف پول شما شارژ گردید."
