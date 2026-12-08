"""Automatic Alembic schema migration runner for container startup."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path

from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import command
from bot.config import get_settings

logger = logging.getLogger(__name__)
_BASELINE_REV = "0001_baseline"
_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def _inspect_migration_state(sync_conn) -> tuple[bool, bool, bool, bool, bool, bool, bool, bool, bool, bool, bool, bool, bool, bool]:
    """Return migration inspection flags including legacy wave states, snapshots, email, giveaways, and pay-links."""
    inspector = inspect(sync_conn)
    tables = set(inspector.get_table_names())
    has_ref_commission = False
    if "referral_rewards" in tables:
        ref_cols = {c.get("name") for c in inspector.get_columns("referral_rewards")}
        has_ref_commission = "commission_toman" in ref_cols
    has_engagement = False
    has_reseller_cols = False
    has_email_col = False
    if "users" in tables:
        user_cols = {c.get("name") for c in inspector.get_columns("users")}
        has_email_col = "email" in user_cols
        if {"red_packets", "red_packet_claims", "wallet_transfers", "weekly_quest_progress"} <= tables:
            has_engagement = "card_theme" in user_cols
            has_reseller_cols = {"is_reseller", "reseller_discount_pct", "reseller_brand_name"} <= user_cols
    has_gift_resolution = False
    if "gift_cards" in tables:
        gc_cols = {c.get("name") for c in inspector.get_columns("gift_cards")}
        has_gift_resolution = {"claim_resolution", "claimed_order_id"} <= gc_cols
    has_snapshot_country = False
    if "hourly_traffic_snapshots" in tables:
        hts_cols = {c.get("name") for c in inspector.get_columns("hourly_traffic_snapshots")}
        has_snapshot_country = "top_country_code" in hts_cols
    has_feature_suite = bool(has_reseller_cols and "account_auto_renews" in tables)
    has_wave3_suite = bool(has_feature_suite and "subscription_freezes" in tables)
    has_user_hourly = "user_hourly_traffic_snapshots" in tables
    has_giveaways = {"scheduled_giveaways", "scheduled_giveaway_entries"} <= tables
    has_wave5_suite = {"shared_payment_links", "traffic_transfers"} <= tables
    has_clean_scopes = False
    if "report_settings" in tables:
        rep_cols = {c.get("name") for c in inspector.get_columns("report_settings")}
        has_clean_scopes = "clean_scopes_json" in rep_cols
    return (
        "alembic_version" in tables,
        "users" in tables,
        "support_chat_messages" in tables,
        has_ref_commission,
        has_engagement,
        has_gift_resolution,
        has_snapshot_country,
        has_feature_suite,
        has_wave3_suite,
        has_user_hourly,
        has_email_col,
        has_giveaways,
        has_wave5_suite,
        has_clean_scopes,
    )


async def ensure_schema_migrated(
    database_url: str | None = None,
    *,
    alembic_ini: str | Path = _ALEMBIC_INI,
) -> str:
    """Safely upgrade DB schema via Alembic, stamping pre-Alembic databases first.

    Returns 'stamped_head', 'stamped_and_upgraded', or 'upgraded'.
    """
    db_url = database_url or get_settings().DATABASE_URL
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", db_url)

    engine = create_async_engine(db_url, pool_pre_ping=True)
    try:
        async with engine.connect() as conn:
            (
                has_alembic,
                has_legacy_users,
                has_support_chat,
                has_ref_commission,
                has_engagement,
                has_gift_resolution,
                has_snapshot_country,
                has_feature_suite,
                has_wave3_suite,
                has_user_hourly,
                has_email_col,
                has_giveaways,
                has_wave5_suite,
                has_clean_scopes,
            ) = await conn.run_sync(_inspect_migration_state)
    finally:
        await engine.dispose()

    if not has_alembic and has_legacy_users:
        if has_support_chat and has_ref_commission and has_engagement and has_gift_resolution and has_snapshot_country and has_feature_suite:
            if not has_wave3_suite and has_user_hourly and has_email_col and has_giveaways and has_wave5_suite and has_clean_scopes:
                logger.info("Existing database already matches current schema; stamping Alembic head directly.")
                await asyncio.to_thread(command.stamp, cfg, "head")
                return "stamped_head"
            if not has_wave3_suite and has_user_hourly and has_email_col and has_giveaways and has_wave5_suite:
                stamp_rev = "0015_wallet_ledger"
            elif not has_wave3_suite and has_user_hourly and has_email_col and has_giveaways:
                stamp_rev = "0012_scheduled_giveaways"
            elif not has_wave3_suite and has_user_hourly and has_email_col:
                stamp_rev = "0011_user_email"
            elif not has_wave3_suite and has_user_hourly:
                stamp_rev = "0010_user_hourly_snapshots"
            else:
                stamp_rev = "0008_wave3_features" if has_wave3_suite else "0009_drop_subscription_freezes"
        elif has_support_chat and has_ref_commission and has_engagement and has_gift_resolution and has_snapshot_country:
            stamp_rev = "0006_hourly_snapshot_country"
        elif has_support_chat and has_ref_commission and has_engagement and has_gift_resolution:
            stamp_rev = "0005_gift_claim_resolution"
        elif has_support_chat and has_ref_commission and has_engagement:
            stamp_rev = "0004_engagement_features"
        elif has_support_chat and has_ref_commission:
            stamp_rev = "0003_referral_commission_total"
        elif has_support_chat:
            stamp_rev = "0002_support_chat_history"
        else:
            stamp_rev = _BASELINE_REV
        logger.info("Existing database without alembic_version detected; stamping %s first.", stamp_rev)
        await asyncio.to_thread(command.stamp, cfg, stamp_rev)
        await asyncio.to_thread(command.upgrade, cfg, "head")
        return "stamped_and_upgraded"

    await asyncio.to_thread(command.upgrade, cfg, "head")
    return "upgraded"


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    result = asyncio.run(ensure_schema_migrated())
    logger.info("Alembic startup check complete (%s).", result)
