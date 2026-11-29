"""Regression & performance tests for Phase 2 optimizations and SQLite RedPacket lock hardening."""
from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aiohttp.test_utils import TestClient, TestServer, make_mocked_request

from bot.db.models import (
    CryptoInvoice,
    Order,
    OrderStatus,
    RedPacket,
    Topup,
    User,
    Wallet,
    WalletTransfer,
)
from bot.db.repositories.wallet_repo import WalletRepository
from bot.services.wallet_history import fetch_user_transactions
from bot.web.cache import FastCache, user_action_lock
from bot.web.server import create_web_app
from tests.test_tma_web import generate_valid_init_data


@asynccontextmanager
async def _isolated_sqlite_session_factory(tmp_path: Path, db_name: str):
    """Create a per-test SQLite file engine so concurrent tasks never pin shared StaticPool loop locks."""
    from sqlalchemy import event
    from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

    from bot.db.models import Base

    engine = create_async_engine(f"sqlite+aiosqlite:///{tmp_path / db_name}")

    @event.listens_for(engine.sync_engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    try:
        yield async_sessionmaker(engine, expire_on_commit=False)
    finally:
        await engine.dispose()


@pytest.mark.anyio
async def test_red_packet_refund_atomic_guard_and_endpoint_lock(tmp_path):
    """Hardening: Concurrent RedPacket refunds cannot double-credit wallet even on SQLite."""
    from bot.services.engagement_service import refund_red_packet

    expired_at = datetime.now(timezone.utc) - timedelta(hours=2)
    async with _isolated_sqlite_session_factory(tmp_path, "rp_refund.db") as local_sf:
        async with local_sf() as s:
            s.add(User(telegram_id=31001, username="rp_owner"))
            await s.flush()
            s.add(Wallet(telegram_id=31001, balance=10_000))
            s.add(
                RedPacket(
                    id=3101,
                    code="RP-SQLITE-LOCK",
                    sender_telegram_id=31001,
                    total_amount=50_000,
                    remaining_amount=30_000,
                    max_claims=5,
                    claimed_count=2,
                    is_refunded=False,
                    expires_at=expired_at,
                )
            )
            await s.commit()

        async def _attempt():
            async with local_sf() as sess:
                return await refund_red_packet(sess, packet_id=3101, sender_telegram_id=31001, lang="fa")

        r1, r2 = await asyncio.gather(_attempt(), _attempt())
        ok_count = sum(1 for r in (r1, r2) if r.get("ok"))
        assert ok_count == 1

        async with local_sf() as s_chk:
            bal = await WalletRepository(s_chk).get_balance(31001)
            assert bal == 40_000

        # Endpoint enforces user_action_lock -> 429 on overlapping request
        bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
        cache = FastCache()
        async with user_action_lock(cache, 31001, "red_packet_refund:3101", ttl_seconds=15):
            app = create_web_app(
                bot=AsyncMock(),
                session_factory=local_sf,
                remnawave=AsyncMock(),
                settings=SimpleNamespace(BOT_TOKEN=bot_token, ADMIN_IDS=[], WEB_TRUSTED_ORIGINS=[], TIMEZONE="Asia/Tehran"),
                cache=cache,
            )
            headers = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": 31001, "username": "rp_owner"})}
            async with TestClient(TestServer(app)) as client:
                resp = await client.post("/api/user/red-packet/refund", json={"packet_id": 3101}, headers=headers)
                assert resp.status == 429


@pytest.mark.anyio
async def test_wallet_history_db_union_pagination(session_factory):
    """Phase 2: fetch_user_transactions slices exact pages via UNION ALL across movement tables."""
    t0 = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
    async with session_factory() as s:
        s.add_all([User(telegram_id=32001, username="hist_u"), User(telegram_id=32002, username="hist_peer")])
        await s.flush()
        s.add_all([
            Order(telegram_id=32001, service_name="P1", amount=10_000, status=OrderStatus.PAID, created_at=t0),
            Order(telegram_id=32001, service_name="P_fail", amount=10_000, status=OrderStatus.FAILED, created_at=t0 + timedelta(minutes=1)),
            Topup(telegram_id=32001, amount=20_000, status="approved", created_at=t0 + timedelta(minutes=2)),
            CryptoInvoice(
                telegram_id=32001,
                comment="cr-hist-1",
                pay_address="UQTestAddr",
                currency="TON",
                amount_toman=30_000,
                amount_ton="0.1",
                status="paid",
                expires_at=t0 + timedelta(hours=1),
                created_at=t0 + timedelta(minutes=3),
                paid_at=t0 + timedelta(minutes=3),
            ),
            WalletTransfer(
                sender_telegram_id=32002,
                receiver_telegram_id=32001,
                amount=40_000,
                created_at=t0 + timedelta(minutes=4),
            ),
        ])
        await s.commit()

        page1 = await fetch_user_transactions(s, 32001, include_failed_orders=False, limit=2, offset=0, lang="en")
        page2 = await fetch_user_transactions(s, 32001, include_failed_orders=False, limit=2, offset=2, lang="en")
        assert len(page1) == 2
        assert len(page2) == 2
        assert [x["type"] for x in page1] == ["p2p_transfer", "crypto"]
        assert [x["type"] for x in page2] == ["topup", "order"]


@pytest.mark.anyio
async def test_user_me_singleflight_and_include_tx_zero(tmp_path):
    """Phase 2: /api/user/me coalesces concurrent cold misses and respects include_tx=0."""
    bot_token = "123456789:ABCdefGhIJKlmNoPQRsTUVwxyZ"
    cache = FastCache()
    async with _isolated_sqlite_session_factory(tmp_path, "user_me_sf.db") as local_sf:
        async with local_sf() as s:
            s.add(User(telegram_id=33001, username="sf_user"))
            await s.flush()
            s.add_all([
                Wallet(telegram_id=33001, balance=99_000),
                Order(telegram_id=33001, service_name="Plan SF", amount=50_000, status=OrderStatus.PAID),
            ])
            await s.commit()

        panel_calls = 0

        async def _slow_panel_users(tid):
            nonlocal panel_calls
            panel_calls += 1
            await asyncio.sleep(0.05)
            return []

        remna = MagicMock()
        remna.get_users_by_telegram_id = AsyncMock(side_effect=_slow_panel_users)
        remna.get_nodes = AsyncMock(return_value=[])
        remna.get_internal_squads = AsyncMock(return_value=[])
        remna.get_all_panel_users = AsyncMock(return_value=[])

        app = create_web_app(
            bot=MagicMock(_me=SimpleNamespace(username="remnabot")),
            session_factory=local_sf,
            remnawave=remna,
            settings=SimpleNamespace(BOT_TOKEN=bot_token, ADMIN_IDS=[], WEB_TRUSTED_ORIGINS=[], TIMEZONE="Asia/Tehran"),
            cache=cache,
        )
        headers = {"X-Telegram-Init-Data": generate_valid_init_data(bot_token, {"id": 33001, "username": "sf_user"})}

        async with TestClient(TestServer(app)) as client:
            r1, r2, r3 = await asyncio.gather(
                client.get("/api/user/me", headers=headers),
                client.get("/api/user/me", headers=headers),
                client.get("/api/user/me", headers=headers),
            )
            assert r1.status == r2.status == r3.status == 200
            # All 3 concurrent misses shared 1 upstream panel call
            assert panel_calls == 1

            # include_tx=0 returns fast response with empty transactions
            r_no_tx = await client.get("/api/user/me?refresh=1&include_tx=0", headers=headers)
            assert r_no_tx.status == 200
            assert (await r_no_tx.json())["data"]["transactions"] == []


@pytest.mark.anyio
async def test_reports_scheduler_batches_settings_and_panel_snapshot(session_factory):
    """Phase 2: Report sweep fetches bulk panel snapshot once instead of N per-user API calls."""
    from bot.services.reports.scheduler import _sweep

    async with session_factory() as s:
        s.add_all([User(telegram_id=34001, username="rep1"), User(telegram_id=34002, username="rep2")])
        await s.commit()

    remna = MagicMock()
    remna.get_all_panel_users = AsyncMock(return_value=[
        {"id": 101, "telegramId": 34001, "username": "rep1", "trafficLimitBytes": 10 * 1024**3, "usedTrafficBytes": 0},
        {"id": 102, "telegramId": 34002, "username": "rep2", "trafficLimitBytes": 10 * 1024**3, "usedTrafficBytes": 0},
    ])
    remna.get_users_by_telegram_id = AsyncMock(side_effect=AssertionError("Should not call per-user lookup"))
    remna.get_user_bandwidth_stats = AsyncMock(return_value=[])
    remna.get_nodes = AsyncMock(return_value=[])
    bot = AsyncMock()
    bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=901))

    with patch("bot.services.reports.scheduler._send_admin_nightly_summary", AsyncMock()):
        await _sweep(bot, session_factory, remna, "nightly")

    remna.get_all_panel_users.assert_awaited_once()
    assert bot.send_message.await_count == 2


@pytest.mark.anyio
async def test_admin_users_caches_panel_and_topups_paginates(session_factory, tmp_path):
    """Phase 2: admin_users reuses cache and search avoids full scan; admin_topups paginates."""
    from bot.web.admin_topups import get_admin_topups
    from bot.web.admin_users_list import get_admin_users

    async with session_factory() as s:
        for i in range(1, 5):
            s.add(User(telegram_id=35000 + i, username=f"pag_u_{i}"))
        await s.flush()
        for i in range(1, 5):
            s.add(Topup(telegram_id=35001, amount=10_000 * i, status="pending"))
        await s.commit()

    cache = FastCache()
    remna = MagicMock()
    remna.get_all_panel_users = AsyncMock(return_value=[{"id": 501, "telegramId": 35001, "username": "pag_u_1", "status": "ACTIVE"}])
    remna.get_active_sessions = AsyncMock(return_value=[])
    remna.get_all_hwid_devices = AsyncMock(return_value=[])
    remna.get_users_by_telegram_id = AsyncMock(return_value=[])

    with patch("bot.web.admin_users_list._check_admin", return_value={"id": 1}):
        # Search query while cache cold does NOT trigger get_all_panel_users
        req_q = make_mocked_request("GET", "/api/admin/users?q=pag_u_1", app={"session_factory": session_factory, "remnawave": remna, "cache": cache})
        resp_q = await get_admin_users(req_q)
        assert resp_q.status == 200
        assert remna.get_all_panel_users.await_count == 0

        # Non-search call populates cache, second call reuses cache
        req_1 = make_mocked_request("GET", "/api/admin/users?page=1&limit=5", app={"session_factory": session_factory, "remnawave": remna, "cache": cache})
        req_2 = make_mocked_request("GET", "/api/admin/users?page=2&limit=5", app={"session_factory": session_factory, "remnawave": remna, "cache": cache})
        await get_admin_users(req_1)
        await get_admin_users(req_2)
        assert remna.get_all_panel_users.await_count == 1

    with patch("bot.web.admin_topups._check_admin", return_value={"id": 1}):
        req_tp = make_mocked_request("GET", "/api/admin/topups?page=1&limit=2", app={"session_factory": session_factory})
        resp_tp = await get_admin_topups(req_tp)
        tp_data = json.loads(resp_tp.text)
        assert tp_data["total"] == 4
        assert len(tp_data["topups"]) == 2


@pytest.mark.anyio
async def test_task_queue_separates_sent_checkpoint_in_redis():
    """Phase 2: Broadcast checkpoint stores sent pairs via Redis RPUSH and keeps job metadata compact."""
    from bot.services.task_queue import execute_broadcast_job, load_broadcast_sent

    kv: dict[str, object] = {}
    lists: dict[str, list[str]] = {}
    sets: dict[str, set[str]] = {}

    class _FakeRedis:
        async def rpush(self, k, *vals):
            lists.setdefault(k, []).extend(vals)
        async def lrange(self, k, start, end):
            return lists.get(k, [])
        async def expire(self, k, ttl):
            pass
        async def sadd(self, k, *vals):
            sets.setdefault(k, set()).update(vals)
        async def srem(self, k, *vals):
            for v in vals:
                sets.get(k, set()).discard(v)

    class _FakeCache:
        def __init__(self):
            self._redis = _FakeRedis()
        async def get(self, k):
            return kv.get(k)
        async def set(self, k, v, ttl_seconds=60):
            kv[k] = v

    cache = _FakeCache()
    bot = MagicMock()
    bot.send_message = AsyncMock(return_value=SimpleNamespace(message_id=777))
    job = {"job_id": "bcast-p2-1", "kind": "bot", "status": "queued", "recipient_ids": [1, 2, 3], "draft": "hi"}

    await execute_broadcast_job(bot, job, cache=cache)
    saved_meta = kv["queue:job:bcast-p2-1"]
    assert "sent" not in saved_meta
    assert len(lists["queue:job:bcast-p2-1:sent"]) == 3
    reconstructed = await load_broadcast_sent(cache, {"job_id": "bcast-p2-1"})
    assert reconstructed == [(1, 777), (2, 777), (3, 777)]


@pytest.mark.anyio
async def test_precompressed_bundles_and_streaming_and_docker_healthcheck(tmp_path):
    """Phase 2: Brotli/Gzip dist serving, feature bundle split, streaming upload, and Redis healthcheck."""
    from bot.web.server import create_web_app

    dist_dir = Path("bot/web/static/js/dist")
    assert (dist_dir / "user.bundle.min.js.br").is_file()
    assert (dist_dir / "user.bundle.min.js.gz").is_file()
    assert (dist_dir / "bundle.min.css.br").is_file()
    assert (dist_dir / "speedtest.min.js.br").is_file()
    assert (dist_dir / "story.min.js.br").is_file()

    # Lazy-loaded feature modules are excluded from core bundle
    core_bundle = (dist_dir / "user.bundle.min.js").read_text(encoding="utf-8")
    assert "createRandomBuffer(524288)" not in core_bundle

    app_html = Path("bot/web/templates/app.html").read_text(encoding="utf-8")
    assert "/static/js/speedtest.js" not in app_html
    assert "/static/js/story.js" not in app_html

    # Pooled HTTP subscription fetch reuses AsyncClient across fallback candidate/UA tries
    from bot.services.configs import fetch_subscription_configs
    created_clients: list[object] = []

    class _FakeResp:
        def __init__(self, status_code: int, text: str):
            self.status_code = status_code
            self.text = text

    class _FakeAsyncClient:
        def __init__(self, *args, **kwargs):
            created_clients.append(self)
            self._calls = 0

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, headers=None):
            self._calls += 1
            if headers and headers.get("User-Agent") == "v2rayNG/1.8.5":
                return _FakeResp(403, "")
            return _FakeResp(200, "vless://11111111-1111-1111-1111-111111111111@1.2.3.4:443#Pooled")

    with patch("bot.services.configs.httpx.AsyncClient", _FakeAsyncClient), \
         patch("bot.config.get_settings", return_value=SimpleNamespace(IRAN_PROXY="", REMNAWAVE_BASE_URL="")):
        cfgs = await fetch_subscription_configs("https://sub.example.com/sub/abc")
    assert len(cfgs) == 1
    assert len(created_clients) == 1  # Single pooled client reused for UA retry

    # Streaming upload media route serves uploaded files cleanly (>256KB uses FileResponse Accept-Ranges)
    logo_file = tmp_path / "store_logo.png"
    logo_file.write_bytes(b"\x89PNG\r\n\x1a\n")
    large_file = tmp_path / "large_logo.png"
    large_file.write_bytes(b"\x89PNG\r\n\x1a\n" + (b"\x00" * 300_000))

    app = create_web_app(
        bot=AsyncMock(),
        session_factory=MagicMock(),
        remnawave=AsyncMock(),
        settings=SimpleNamespace(BOT_TOKEN="123:abc", ADMIN_IDS=[], WEB_TRUSTED_ORIGINS=[]),
        cache=FastCache(),
    )
    app["uploads_dir"] = tmp_path
    async with TestClient(TestServer(app)) as client:
        import aiohttp
        async with aiohttp.ClientSession(auto_decompress=False) as raw_client:
            resp_br = await raw_client.get(
                client.make_url("/static/js/dist/user.bundle.min.js"),
                headers={"Accept-Encoding": "br, gzip"},
            )
            assert resp_br.status == 200
            assert resp_br.headers.get("Content-Encoding") == "br"
            assert "javascript" in resp_br.headers.get("Content-Type", "")
            raw_br = await resp_br.read()
            assert len(raw_br) == (dist_dir / "user.bundle.min.js.br").stat().st_size

        resp_gz = await client.get("/static/js/dist/bundle.min.css", headers={"Accept-Encoding": "gzip"})
        assert resp_gz.status == 200
        assert resp_gz.headers.get("Content-Encoding") == "gzip"
        assert "text/css" in resp_gz.headers.get("Content-Type", "")

        resp_media = await client.get("/media/uploads/store_logo.png")
        assert resp_media.status == 200
        assert resp_media.headers.get("Content-Type") == "image/png"

        resp_large = await client.get("/media/uploads/large_logo.png")
        assert resp_large.status == 200
        assert resp_large.headers.get("Accept-Ranges") == "bytes"

    compose_text = Path("docker-compose.yml").read_text(encoding="utf-8")
    assert "redis-cli" in compose_text
    assert "condition: service_healthy" in compose_text
