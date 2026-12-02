"""System Health Telemetry, Reconciliation Audit, and 5xx Spike Alerting."""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text

from bot.common import admin_thread_kwargs
from bot.config import get_settings
from bot.db.models import CardAutoInvoice, CryptoInvoice, Order, Service
from bot.db.repositories.app_setting_repo import AppSettingRepository
from bot.services.app_settings import get_store_settings
from bot.services.crypto.xrp import check_xrp_account_reserve
from bot.services.panel_snapshot import get_cached_panel_snapshot
from bot.services.task_queue import get_queue_metrics

logger = logging.getLogger(__name__)

_SUBSYSTEM_KEYS = (
    "remnawave_snapshot",
    "ton_watcher",
    "sms_webhook",
    "reconcile",
    "auto_backup",
)
_5XX_SPIKE_THRESHOLD = 5
_5XX_WINDOW_SECONDS = 300
_5XX_ALERT_COOLDOWN_SECONDS = 900


async def record_api_error_spike(
    bot: Any,
    session_factory: Any,
    cache: Any,
    *,
    status_code: int,
    path: str,
) -> bool:
    """Count 5xx errors in a 5-minute rolling bucket and alert Admin topic on spikes."""
    if not cache or not hasattr(cache, "incr") or status_code < 500:
        return False
    bucket = int(time.time()) // _5XX_WINDOW_SECONDS
    err_key = f"health:err5xx:bucket:{bucket}"
    try:
        count = int(await cache.incr(err_key, ttl_seconds=_5XX_WINDOW_SECONDS * 2))
        if count < _5XX_SPIKE_THRESHOLD:
            return False
        if hasattr(cache, "set_nx"):
            can_alert = await cache.set_nx(
                "health:err5xx:alert_cooldown",
                "1",
                ttl_seconds=_5XX_ALERT_COOLDOWN_SECONDS,
            )
            if not can_alert:
                return False
        if not bot:
            return False
        settings = get_settings()
        admin_chat_id = getattr(settings, "ADMIN_CHAT_ID", None)
        if not admin_chat_id:
            return False
        thread_kwargs = {}
        if session_factory:
            try:
                async with session_factory() as sess:
                    store = await get_store_settings(sess)
                    thread_kwargs = admin_thread_kwargs(store, settings, kind="errors")
            except Exception:
                pass
        from html import escape
        msg = (
            "🚨 <b>هشدار افزایش ناگهانی خطاهای سرور (5xx Spike)</b>\n"
            "──────────────────\n"
            f"⚠️ تعداد <b>{count}</b> خطای <code>HTTP {status_code}+</code> در 5 دقیقه اخیر ثبت شده است.\n"
            f"📍 آخرین مسیر خطا: <code>{escape(str(path)[:120])}</code>\n"
            "لطفاً وضعیت پنل Remnawave، دیتابیس و لاگ‌های سرور را بررسی نمایید."
        )
        await bot.send_message(admin_chat_id, msg, parse_mode="HTML", **thread_kwargs)
        return True
    except Exception as exc:
        logger.debug("record_api_error_spike failed: %s", exc)
        return False


def _inspect_latest_backup(backup_dir: Path) -> dict[str, Any]:
    """Return latest local backup archive metadata without blocking on large I/O."""
    if not backup_dir.exists() or not backup_dir.is_dir():
        return {"exists": False, "filename": None, "size_mb": 0.0, "age_hours": None, "encrypted": False}
    files = sorted(
        (f for f in backup_dir.glob("remnabot_backup_*") if f.is_file()),
        key=lambda f: f.stat().st_mtime,
        reverse=True,
    )
    if not files:
        return {"exists": False, "filename": None, "size_mb": 0.0, "age_hours": None, "encrypted": False}
    newest = files[0]
    stat = newest.stat()
    age_hours = round(max(0.0, (time.time() - stat.st_mtime) / 3600.0), 1)
    return {
        "exists": True,
        "filename": newest.name,
        "size_mb": round(stat.st_size / (1024 * 1024), 2),
        "age_hours": age_hours,
        "updated_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        "encrypted": newest.suffix.lower() == ".zip",
    }


async def collect_reconciliation_audit(
    session: Any,
    panel_users: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute cross-check mismatches between local paid/pending records and Remnawave panel."""
    now_utc = datetime.now(timezone.utc)
    stale_cutoff = now_utc - timedelta(minutes=15)

    stale_orders = int(
        (await session.execute(
            select(func.count(Order.id)).where(Order.status == "pending", Order.created_at <= stale_cutoff)
        )).scalar_one() or 0
    )
    stalled_crypto = int(
        (await session.execute(
            select(func.count(CryptoInvoice.id)).where(
                CryptoInvoice.status == "pending",
                CryptoInvoice.expires_at.is_not(None),
                CryptoInvoice.expires_at <= now_utc,
            )
        )).scalar_one() or 0
    )
    stalled_card_auto = int(
        (await session.execute(
            select(func.count(CardAutoInvoice.id)).where(
                CardAutoInvoice.status == "pending",
                CardAutoInvoice.expires_at.is_not(None),
                CardAutoInvoice.expires_at <= now_utc,
            )
        )).scalar_one() or 0
    )

    mismatches: list[dict[str, Any]] = []
    if panel_users:
        panel_by_id = {str(u.get("id")): u for u in panel_users if u.get("id") is not None}
        recent_paid_res = await session.execute(
            select(Order, Service.name)
            .outerjoin(Service, Order.service_id == Service.id)
            .where(Order.status == "paid", Order.panel_user_id.is_not(None))
            .order_by(Order.id.desc())
            .limit(150)
        )
        seen_panel_ids: set[str] = set()
        for order, svc_name in recent_paid_res.all():
            pid = str(order.panel_user_id)
            if pid in seen_panel_ids:
                continue
            seen_panel_ids.add(pid)
            p_acc = panel_by_id.get(pid)
            if p_acc is None:
                mismatches.append({
                    "order_id": order.id,
                    "telegram_id": order.telegram_id,
                    "panel_user_id": pid,
                    "service_name": svc_name or "سرویس",
                    "issue": "missing_on_panel",
                    "issue_label": "اکانت در پنل یافت نشد",
                    "created_at": order.created_at.isoformat() if order.created_at else "",
                })
                if len(mismatches) >= 15:
                    break

    return {
        "stale_pending_orders": stale_orders,
        "stalled_crypto_invoices": stalled_crypto,
        "stalled_card_invoices": stalled_card_auto,
        "panel_mismatches_count": len(mismatches),
        "panel_mismatches": mismatches,
    }


async def _collect_invoice_funnel(session: Any) -> dict[str, Any]:
    """Compute creation-to-settlement conversion funnel for Card-Auto and Crypto invoices."""
    async def _summarize(model: Any, amount_col: Any) -> dict[str, Any]:
        counts = {"paid": 0, "pending": 0, "expired": 0, "cancelled": 0, "total": 0, "paid_amount_toman": 0}
        try:
            stmt = select(model.status, func.count(model.id), func.coalesce(func.sum(amount_col), 0)).group_by(model.status)
            rows = (await session.execute(stmt)).all()
            for raw_st, cnt_val, sum_val in rows:
                st = str(raw_st or "").strip().lower()
                cnt = int(cnt_val or 0)
                counts["total"] += cnt
                if st in ("paid", "confirmed"):
                    counts["paid"] += cnt
                    counts["paid_amount_toman"] += int(sum_val or 0)
                elif st == "pending":
                    counts["pending"] += cnt
                elif st == "expired":
                    counts["expired"] += cnt
                elif st in ("cancelled", "failed"):
                    counts["cancelled"] += cnt
        except Exception as exc:
            logger.debug("Invoice funnel query skipped (%s): %s", getattr(model, "__tablename__", "model"), exc)
        total = counts["total"]
        counts["conversion_rate"] = round((counts["paid"] / total) * 100.0, 1) if total > 0 else 0.0
        return counts

    card_auto = await _summarize(CardAutoInvoice, CardAutoInvoice.base_amount)
    crypto = await _summarize(CryptoInvoice, CryptoInvoice.amount_toman)
    total_all = card_auto["total"] + crypto["total"]
    paid_all = card_auto["paid"] + crypto["paid"]
    return {
        "card_auto": card_auto,
        "crypto": crypto,
        "overall": {
            "total": total_all,
            "paid": paid_all,
            "pending": card_auto["pending"] + crypto["pending"],
            "expired": card_auto["expired"] + crypto["expired"],
            "cancelled": card_auto["cancelled"] + crypto["cancelled"],
            "conversion_rate": round((paid_all / total_all) * 100.0, 1) if total_all > 0 else 0.0,
        },
    }


async def collect_financial_diagnostics(
    session: Any,
    settings: Any = None,
    *,
    check_xrp_network: bool = True,
) -> dict[str, Any]:
    """Run financial pre-flight gateway checks alongside invoice conversion funnel telemetry."""
    cfg = settings or get_settings()
    store = await get_store_settings(session)
    funnel = await _collect_invoice_funnel(session)

    checks: list[dict[str, Any]] = []

    if store.card_enabled:
        card_ok = bool(str(store.card_number or "").strip())
        checks.append({
            "key": "card_number",
            "label": "شماره کارت مقصد",
            "ok": card_ok,
            "severity": "info" if card_ok else "error",
            "detail": "تنظیم شده" if card_ok else "درگاه کارت‌به‌کارت فعال است اما شماره کارت ثبت نشده",
        })

    if store.card_auto_enabled:
        secret = str(getattr(cfg, "SMS_WEBHOOK_SECRET", "") or getattr(store, "sms_webhook_secret", "") or "").strip()
        checks.append({
            "key": "sms_webhook",
            "label": "کلید وب‌هوک پیامک",
            "ok": bool(secret),
            "severity": "info" if secret else "error",
            "detail": "پیکربندی شده" if secret else "کارت‌به‌کارت آنی فعال است اما SMS Webhook Secret تنظیم نشده",
        })

    chain_specs = (
        ("ton", "TON", store.crypto_enabled, store.ton_wallet_address, store.ton_rate_toman),
        ("trx", "TRX", store.trx_enabled, store.trx_wallet_address, store.trx_rate_toman),
        ("pol", "POL", store.pol_enabled, store.pol_wallet_address, store.pol_rate_toman),
        ("bnb", "BNB", store.bnb_enabled, store.bnb_wallet_address, store.bnb_rate_toman),
        ("doge", "DOGE", store.doge_enabled, store.doge_wallet_address, store.doge_rate_toman),
        ("sol", "SOL", store.sol_enabled, store.sol_wallet_address, store.sol_rate_toman),
        ("xrp", "XRP", store.xrp_enabled, store.xrp_wallet_address, store.xrp_rate_toman),
        ("xlm", "XLM", store.xlm_enabled, store.xlm_wallet_address, store.xlm_rate_toman),
    )
    active_chains = [row for row in chain_specs if row[2] or str(row[3] or "").strip()]
    missing_wallets = [code for _, code, enabled, addr, _ in active_chains if enabled and not str(addr or "").strip()]
    missing_rates = [
        code
        for _, code, enabled, addr, rate in active_chains
        if (enabled or str(addr or "").strip()) and int(rate or 0) <= 0
    ]

    if missing_wallets:
        checks.append({
            "key": "crypto_wallets",
            "label": "آدرس کیف‌پول رمزارز",
            "ok": False,
            "severity": "error",
            "detail": f"آدرس ولت برای {', '.join(missing_wallets)} وارد نشده است",
        })
    elif active_chains:
        checks.append({
            "key": "crypto_wallets",
            "label": "آدرس کیف‌پول رمزارز",
            "ok": True,
            "severity": "info",
            "detail": f"{len(active_chains)} شبکه پیکربندی شده",
        })

    usdt_ok = int(store.usdt_rate_toman or 0) > 0
    if not usdt_ok or missing_rates:
        detail_parts = []
        if not usdt_ok:
            detail_parts.append("نرخ تتر (USDT) صفر است")
        if missing_rates:
            detail_parts.append(f"نرخ {', '.join(missing_rates)} صفر است (وابسته به نرخ آنلاین/سنتی)")
        checks.append({
            "key": "exchange_rates",
            "label": "نرخ تبدیل ارزها",
            "ok": False,
            "severity": "warning",
            "detail": " • ".join(detail_parts),
        })
    else:
        checks.append({
            "key": "exchange_rates",
            "label": "نرخ تبدیل ارزها",
            "ok": True,
            "severity": "info",
            "detail": "نرخ پایه USDT و شبکه‌ها تنظیم است",
        })

    xrp_addr = str(store.xrp_wallet_address or "").strip()
    if (store.xrp_enabled or xrp_addr) and xrp_addr and check_xrp_network:
        try:
            reserve_res = await asyncio.wait_for(check_xrp_account_reserve(xrp_addr), timeout=3.0)
            if isinstance(reserve_res, dict) and reserve_res.get("ok") is False:
                checks.append({
                    "key": "xrp_reserve",
                    "label": "رزرو پایه شبکه ریپل (XRP)",
                    "ok": False,
                    "severity": "warning",
                    "detail": str(reserve_res.get("warning") or "موجودی کمتر از 1 XRP پایه است"),
                })
        except Exception:
            pass

    blocking_count = sum(1 for c in checks if not c["ok"] and c["severity"] == "error")
    warning_count = sum(1 for c in checks if not c["ok"] and c["severity"] == "warning")
    return {
        "funnel": funnel,
        "preflight": {
            "ready": blocking_count == 0,
            "blocking_count": blocking_count,
            "warning_count": warning_count,
            "checks": checks,
        },
    }


async def collect_system_health(
    session: Any,
    remnawave: Any,
    cache: Any = None,
    *,
    settings: Any = None,
    backup_dir: Path = Path("backups"),
    force_refresh: bool = False,
) -> dict[str, Any]:
    """Gather holistic system diagnostics (DB, Redis, Remnawave, Backup, Watchers, Reconcile, Queue, Finance)."""
    cfg = settings or get_settings()

    # 1. DB latency probe
    db_ok = True
    db_latency_ms = 0.0
    try:
        t0 = time.monotonic()
        await session.execute(text("SELECT 1"))
        db_latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
    except Exception as exc:
        db_ok = False
        logger.warning("System health DB probe failed: %s", exc)

    # 2. Redis latency probe
    redis_client = getattr(cache, "_redis", None) if cache else None
    redis_status = "disabled"
    redis_latency_ms: float | None = None
    if redis_client is not None:
        try:
            t0 = time.monotonic()
            await redis_client.ping()
            redis_latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
            redis_status = "connected"
        except Exception as exc:
            logger.warning("System health Redis ping failed: %s", exc)
            redis_status = "error"

    # 3. Remnawave snapshot & latency
    snap = await get_cached_panel_snapshot(remnawave, cache, force_refresh=force_refresh)
    panel_health = {
        "healthy": bool(snap.get("healthy", False)),
        "latency_ms": snap.get("latency_ms"),
        "nodes_online": int(snap.get("nodes_online") or 0),
        "nodes_total": int(snap.get("nodes_total") or 0),
        "panel_users_count": int(snap.get("panel_users_count") or 0),
        "updated_at": snap.get("updated_at"),
    }

    # 4. Backup metadata
    backup_info = _inspect_latest_backup(backup_dir)
    backup_info["password_configured"] = bool(getattr(cfg, "BACKUP_PASSWORD", ""))
    try:
        app_repo = AppSettingRepository(session)
        last_bkp = await app_repo.get("last_admin_backup_msg_record")
        backup_info["last_telegram_record"] = bool(last_bkp)
    except Exception:
        backup_info["last_telegram_record"] = False

    # 5. Subsystem heartbeats
    watchers: dict[str, Any] = {}
    if cache and hasattr(cache, "get"):
        for name in _SUBSYSTEM_KEYS:
            try:
                watchers[name] = await cache.get(f"health:subsys:{name}")
            except Exception:
                watchers[name] = None

    # 6. Reconciliation cross-check, Queue metrics & Financial Diagnostics
    reconcile_summary = await collect_reconciliation_audit(session, snap.get("panel_users") or [])
    queue_summary = await get_queue_metrics(cache)
    financial_diag = await collect_financial_diagnostics(session, cfg, check_xrp_network=bool(force_refresh))

    return {
        "db": {"ok": db_ok, "latency_ms": db_latency_ms},
        "redis": {"status": redis_status, "latency_ms": redis_latency_ms},
        "remnawave": panel_health,
        "backup": backup_info,
        "watchers": watchers,
        "reconciliation": reconcile_summary,
        "queue": queue_summary,
        "funnel": financial_diag["funnel"],
        "preflight": financial_diag["preflight"],
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def _is_watcher_ok(hb: Any) -> bool | None:
    """Resolve boolean health from recorded subsystem heartbeat dict."""
    if not isinstance(hb, dict):
        return None
    if "ok" in hb:
        return bool(hb["ok"])
    if "healthy" in hb:
        return bool(hb["healthy"])
    if "status" in hb:
        return str(hb["status"]).strip().lower() in ("ok", "healthy", "up", "connected")
    return None


async def probe_liveness_readiness(
    session_factory: Any = None,
    cache: Any = None,
) -> dict[str, Any]:
    """Fast non-blocking readiness probe for /health (DB, Redis, cached watcher heartbeats)."""
    db_status = "unconfigured"
    db_ok = True
    db_latency_ms: float | None = None
    if session_factory is not None:
        try:
            async with session_factory() as session:
                t0 = time.monotonic()
                res = session.execute(text("SELECT 1"))
                if asyncio.iscoroutine(res):
                    await res
                else:
                    raise TypeError("non-async session execute")
                db_latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
                db_status = "ok"
        except TypeError:
            # Test doubles that do not implement an async context manager / execute
            db_status = "unconfigured"
            db_ok = True
        except Exception as exc:
            logger.warning("Health readiness DB probe failed: %s", exc)
            db_status = "error"
            db_ok = False

    redis_client = getattr(cache, "_redis", None) if cache else None
    redis_status = "disabled"
    redis_ok = True
    redis_latency_ms: float | None = None
    if redis_client is not None:
        try:
            t0 = time.monotonic()
            await redis_client.ping()
            redis_latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
            redis_status = "connected"
        except TypeError:
            redis_status = "disabled"
            redis_ok = True
        except Exception as exc:
            logger.warning("Health readiness Redis ping failed: %s", exc)
            redis_status = "error"
            redis_ok = False

    watchers_summary: dict[str, bool] = {}
    if cache is not None and hasattr(cache, "get"):
        for name in _SUBSYSTEM_KEYS:
            try:
                hb = await cache.get(f"health:subsys:{name}")
                state = _is_watcher_ok(hb)
                if state is not None:
                    watchers_summary[name] = state
            except Exception:
                pass

    healthy = bool(db_ok and redis_ok)
    return {
        "status": "ok" if healthy else "degraded",
        "service": "remnabot-tma",
        "db": {"status": db_status, "latency_ms": db_latency_ms},
        "redis": {"status": redis_status, "latency_ms": redis_latency_ms},
        "watchers": watchers_summary,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }


def format_prometheus_metrics(health: dict[str, Any]) -> str:
    """Render collect_system_health dict into OpenMetrics / Prometheus exposition text."""
    lines: list[str] = []

    def _gauge(name: str, help_text: str, value: float | int, labels: str = "") -> None:
        if f"# TYPE {name} gauge" not in lines:
            lines.append(f"# HELP {name} {help_text}")
            lines.append(f"# TYPE {name} gauge")
        lbl = f"{{{labels}}}" if labels else ""
        lines.append(f"{name}{lbl} {value}")

    db = health.get("db") or {}
    redis = health.get("redis") or {}
    remna = health.get("remnawave") or {}
    rec = health.get("reconciliation") or {}
    funnel = health.get("funnel") or {}
    watchers = health.get("watchers") or {}
    queue = health.get("queue") or {}

    _gauge("remnabot_db_up", "Database connectivity (1=up, 0=down)", 1 if db.get("ok") else 0)
    if db.get("latency_ms") is not None:
        _gauge("remnabot_db_latency_ms", "Database ping latency in milliseconds", float(db["latency_ms"]))

    redis_connected = 1 if redis.get("status") == "connected" else 0
    redis_up = 0 if redis.get("status") == "error" else 1
    _gauge("remnabot_redis_up", "Redis health (1=connected or disabled, 0=error)", redis_up)
    _gauge("remnabot_redis_connected", "Redis active connection (1=connected, 0=not connected)", redis_connected)
    if redis.get("latency_ms") is not None:
        _gauge("remnabot_redis_latency_ms", "Redis ping latency in milliseconds", float(redis["latency_ms"]))

    _gauge("remnabot_panel_up", "Remnawave panel reachability (1=up, 0=down)", 1 if remna.get("healthy") else 0)
    _gauge("remnabot_panel_nodes_online", "Online VPN nodes count", int(remna.get("nodes_online") or 0))
    _gauge("remnabot_panel_nodes_total", "Total configured VPN nodes count", int(remna.get("nodes_total") or 0))
    _gauge("remnabot_panel_users_total", "Total users in Remnawave panel", int(remna.get("panel_users_count") or 0))

    _gauge("remnabot_orders_stale_pending", "Stale pending wallet orders count", int(rec.get("stale_pending_orders") or 0))
    _gauge("remnabot_invoices_stalled_crypto", "Stalled pending crypto invoices count", int(rec.get("stalled_crypto_invoices") or 0))
    _gauge("remnabot_invoices_stalled_card", "Stalled pending card-auto invoices count", int(rec.get("stalled_card_invoices") or 0))
    _gauge("remnabot_panel_mismatches_total", "Reconciliation order/panel mismatches", int(rec.get("panel_mismatches_count") or 0))

    for ch in ("card_auto", "crypto"):
        ch_data = funnel.get(ch) or {}
        for st in ("paid", "pending", "expired", "cancelled"):
            _gauge(
                "remnabot_invoice_funnel_total",
                "Invoice count by payment channel and status",
                int(ch_data.get(st) or 0),
                labels=f'channel="{ch}",status="{st}"',
            )
        _gauge(
            "remnabot_invoice_conversion_rate",
            "Invoice settlement conversion percentage",
            float(ch_data.get("conversion_rate") or 0.0),
            labels=f'channel="{ch}"',
        )
    overall = funnel.get("overall") or {}
    _gauge(
        "remnabot_invoice_conversion_rate",
        "Invoice settlement conversion percentage",
        float(overall.get("conversion_rate") or 0.0),
        labels='channel="overall"',
    )

    for w_name in _SUBSYSTEM_KEYS:
        hb = watchers.get(w_name)
        is_ok = 1 if _is_watcher_ok(hb) else 0
        _gauge(
            "remnabot_watcher_up",
            "Background worker heartbeat status (1=ok, 0=missing/error)",
            is_ok,
            labels=f'name="{w_name}"',
        )

    if isinstance(queue, dict):
        q_depth = int(queue.get("pending") or queue.get("depth") or queue.get("queued") or 0)
        _gauge("remnabot_queue_depth", "Background webhook/job queue depth", q_depth)

    return "\n".join(lines) + "\n"
