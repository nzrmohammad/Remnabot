"""Tests for NoneType bg_task crash fix, created_at indexes, event-loop offload, Redis compression, CSV streaming, and log retention."""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp import web
from aiohttp.test_utils import make_mocked_request

from bot.db.models import AdminLog, BankSmsLog, CardAutoInvoice, CryptoInvoice, Order, Topup, User
from bot.db.repositories.card_auto_repo import CardAutoRepository, mask_sensitive_sms_text
from bot.services.accounting_export import iter_accounting_csv_chunks
from bot.services.panel_snapshot import compact_panel_users
from bot.services.retention import cleanup_old_logs
from bot.web.cache import FastCache


@pytest.mark.anyio
async def test_user_me_join_gate_with_none_periodic_bw_task(session_factory):
    """When include_leaderboard=False (periodic_bw_task is None), early gate exit must not raise AttributeError."""
    from bot.web.user_profile import get_user_me

    app = web.Application()
    app["bot_token"] = "123:abc"
    app["admin_ids"] = []
    app["is_dev"] = True
    app["session_factory"] = session_factory
    app["cache"] = FastCache()
    app["bot"] = MagicMock()
    app["settings"] = SimpleNamespace(TIMEZONE="Asia/Tehran")
    app["remnawave"] = SimpleNamespace(
        get_users_by_telegram_id=AsyncMock(return_value=[]),
        get_all_panel_users=AsyncMock(return_value=[]),
        get_nodes=AsyncMock(return_value=[]),
        get_internal_squads=AsyncMock(return_value=[]),
    )

    fake_store = SimpleNamespace(
        access_mode="open",
        join_gate_enabled=True,
        join_gate_channel="@mychannel",
        support_contact="@mysupport",
    )
    req = make_mocked_request("GET", "/api/user/me", app=app)
    req["user"] = {"id": 880011, "first_name": "Test", "username": "tuser", "is_admin": False}

    with patch("bot.web.user_profile.get_store_settings", AsyncMock(return_value=fake_store)), \
         patch("bot.common.helpers.check_channel_membership", AsyncMock(return_value=False)):
        resp = await get_user_me(req)

    assert resp.status == 200
    body = json.loads(resp.text)
    assert body["ok"] is True
    assert body["data"]["is_join_gate"] is True


def test_created_at_indexes_declared_and_migration_valid():
    for model in (Topup, Order, CryptoInvoice, CardAutoInvoice, BankSmsLog, AdminLog):
        assert model.__table__.c.created_at.index is True, f"{model.__name__}.created_at must be indexed"

    mig = Path("alembic/versions/0014_created_at_indexes.py").read_text(encoding="utf-8")
    assert 'revision: str = "0014_created_at_indexes"' in mig
    assert len("0014_created_at_indexes") <= 32
    for idx_name in (
        "ix_topups_created_at",
        "ix_orders_created_at",
        "ix_crypto_invoices_created_at",
        "ix_card_auto_invoices_created_at",
        "ix_bank_sms_logs_created_at",
        "ix_admin_logs_created_at",
    ):
        assert idx_name in mig


def test_topup_card_offloads_base64_and_sha256_and_snapshot_projects_fields():
    card_src = Path("bot/web/user_topup_card.py").read_text(encoding="utf-8")
    assert "asyncio.to_thread(_decode_and_hash_b64" in card_src

    projected = compact_panel_users([
        {
            "id": 1,
            "uuid": "u-1",
            "username": "ali",
            "telegramId": 123,
            "status": "ACTIVE",
            "usedTrafficBytes": 100,
            "hugeUnusedBlob": {"data": "x" * 500},
            "happ": {"secret": "bloated"},
        }
    ])
    assert projected == [
        {"id": 1, "uuid": "u-1", "username": "ali", "telegramId": 123, "status": "ACTIVE", "usedTrafficBytes": 100}
    ]


@pytest.mark.anyio
async def test_fast_cache_compresses_large_redis_payloads():
    store: dict[str, bytes | str] = {}

    class FakeRedis:
        async def set(self, k, v, ex=None):
            store[k] = v

        async def get(self, k):
            return store.get(k)

    cache = FastCache(redis_client=FakeRedis())
    large_list = [{"id": i, "username": f"user_{i}", "blob": "A" * 100} for i in range(300)]
    await cache.set("big_key", large_list, ttl_seconds=60)

    stored_raw = store["big_key"]
    assert isinstance(stored_raw, bytes)
    assert stored_raw.startswith(b"__ZLIB__")

    # Clear L1 so read goes through Redis L2 decompression
    cache._memory.clear()
    loaded = await cache.get("big_key")
    assert loaded == large_list


@pytest.mark.anyio
async def test_accounting_csv_chunks_paginate_cleanly(session_factory):
    now = datetime.now(timezone.utc)
    async with session_factory() as session:
        session.add(User(telegram_id=950001, username="stream_user"))
        await session.flush()
        for i in range(5):
            session.add(Order(telegram_id=950001, service_name=f"Plan {i}", amount=10_000 * (i + 1), status="paid"))
        await session.commit()

        chunks = []
        async for chunk_bytes, cnt in iter_accounting_csv_chunks(session, kind="orders", days=30, batch_size=2):
            chunks.append((chunk_bytes, cnt))

    total_rows = sum(c for _, c in chunks)
    assert total_rows == 5
    full_text = b"".join(b for b, _ in chunks).decode("utf-8-sig")
    assert "Plan 0" in full_text and "Plan 4" in full_text

    _ = now


@pytest.mark.anyio
async def test_sms_masking_and_periodic_log_retention(session_factory):
    raw_sms = "واریز 250,000 ریال به کارت 6037-9918-1234-5678 شبا IR120560081000012345678901"
    masked = mask_sensitive_sms_text(raw_sms)
    assert "9918-1234" not in masked
    assert "6037-****-****-5678" in masked
    assert "IR12******************8901" in masked
    assert "250,000 ریال" in masked

    now = datetime.now(timezone.utc)
    async with session_factory() as session:
        repo = CardAutoRepository(session)
        logged = await repo.log_bank_sms("BANK", raw_sms, 25000, "melli", processed=True)
        assert logged is not None
        assert "9918-1234" not in logged.raw_message
        assert logged.sms_hash == repo.compute_sms_hash("BANK", raw_sms)

        old_dt = now - timedelta(days=200)
        session.add(BankSmsLog(sender="OLD", raw_message="old sms", created_at=old_dt))
        session.add(AdminLog(admin_id=1, action="test_old", detail="stale", created_at=old_dt))
        session.add(AdminLog(admin_id=1, action="test_fresh", detail="keep", created_at=now))
        await session.commit()

        res = await cleanup_old_logs(session, sms_retention_days=30, admin_log_retention_days=180)
        assert res["bank_sms_logs"] == 1
        assert res["admin_logs"] == 1
