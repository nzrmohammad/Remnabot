"""Background job: Real-time Node Health and Resource Monitor.

Monitors nodes every 2 minutes:
1. Sends Telegram alerts to admins if any node goes OFFLINE.
2. Sends alert if memory (RAM) or CPU exceeds 90%.
3. Sends recovery notification when an offline node comes back ONLINE.
4. Prevents duplicate alert spam via cooldown timestamps.
"""
import asyncio
import html
import json
import logging
from datetime import datetime, timezone
from typing import Any

from aiogram import Bot

from bot.config import get_settings
from bot.services.formatting import country_flag, format_datetime, ltr_frag, now_tz
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)

# In-memory fallback state (synchronized with Redis cache when available)
_NODE_STATES: dict[str, dict[str, Any]] = {}
_NODE_UPTIME_SAMPLES: dict[str, list[int]] = {}
_ALERT_DEDUP_LOCKS: dict[str, asyncio.Lock] = {}
COOLDOWN_SECONDS = 3600  # 1 hour cooldown for repeated high-resource or offline alerts


async def _load_cached_json(cache: Any, key: str, fallback: dict[str, Any]) -> dict[str, Any]:
    if cache and hasattr(cache, "get"):
        try:
            raw = await cache.get(key)
            if isinstance(raw, dict):
                fallback.update(raw)
                return fallback
        except Exception as exc:
            logger.debug("node_monitor cache get failed for %s: %s", key, exc)
    return fallback


async def _save_cached_json(cache: Any, key: str, value: dict[str, Any], ttl_seconds: int = 86400 * 7) -> None:
    if cache and hasattr(cache, "set"):
        try:
            await cache.set(key, value, ttl_seconds=ttl_seconds)
        except Exception as exc:
            logger.debug("node_monitor cache set failed for %s: %s", key, exc)


async def _notify_admins_msg(bot: Bot, text: str, session_factory: Any = None) -> Any:
    """Send alert message to the dedicated alerts topic in the admin group, returning the Message or None."""
    settings = get_settings()
    from bot.services.admin_notifier import send_admin_topic_notification
    return await send_admin_topic_notification(
        bot=bot,
        text=text,
        kind="nodes",
        session_factory=session_factory,
        settings=settings,
    )


async def _notify_admins(bot: Bot, text: str, session_factory: Any = None) -> bool:
    """Send alert message to the dedicated alerts topic in the admin group, fallback to super admins."""
    return (await _notify_admins_msg(bot, text, session_factory=session_factory)) is not None


_DEFAULT_NOTIFY_ADMINS = _notify_admins


_NODE_HEALTH_ALERTS_KEY = "node_health_alert_messages"


async def _load_alert_msg_map(
    store_key: str,
    *,
    app_repo: Any = None,
    cache: Any = None,
) -> dict[str, dict[str, int]]:
    """Load persisted {item_key: {chat_id, message_id}} mapping from AppSetting or cache."""
    if app_repo is not None:
        try:
            raw = await app_repo.get(store_key)
            if raw:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    return {str(k): v for k, v in parsed.items() if isinstance(v, dict)}
        except Exception as exc:
            logger.debug("node_monitor DB alert map load failed for %s: %s", store_key, exc)
    if cache and hasattr(cache, "get"):
        try:
            cached = await cache.get(f"node_monitor:msg_map:{store_key}")
            if isinstance(cached, dict):
                return {str(k): v for k, v in cached.items() if isinstance(v, dict)}
        except Exception as exc:
            logger.debug("node_monitor cache alert map load failed for %s: %s", store_key, exc)
    return {}


_NODE_RECOVERED_TTL_SECONDS = 86400  # Auto-delete recovered node summaries after 24h


def _format_downtime_duration(seconds: float) -> str:
    """Format outage duration concisely in Persian with English digits."""
    secs = max(0, int(round(seconds)))
    if secs < 60:
        return "کمتر از 1 دقیقه"
    mins_total = secs // 60
    days, rem_mins = divmod(mins_total, 1440)
    hours, mins = divmod(rem_mins, 60)
    parts: list[str] = []
    if days:
        parts.append(f"{days} روز")
    if hours:
        parts.append(f"{hours} ساعت")
    if mins and not days:
        parts.append(f"{mins} دقیقه")
    return " و ".join(parts) if parts else "1 دقیقه"


async def _send_dedup_topic_alert(
    bot: Bot,
    text: str,
    *,
    store_key: str,
    item_key: str,
    session_factory: Any = None,
    app_repo: Any = None,
    msg_map: dict[str, dict[str, Any]] | None = None,
    cache: Any = None,
    delete_after_seconds: int | None = None,
) -> bool:
    """Delete previous topic alert message for the same item/node, send fresh alert, and persist IDs."""
    lock = _ALERT_DEDUP_LOCKS.setdefault(store_key, asyncio.Lock())
    async with lock:
        eff_cache = cache or getattr(bot, "cache", None)
        loaded_map = msg_map
        own_session = None
        own_repo = app_repo
        try:
            if loaded_map is None:
                if own_repo is None and session_factory:
                    try:
                        from bot.db.repositories.app_setting_repo import AppSettingRepository
                        own_session = session_factory()
                        sess = await own_session.__aenter__()
                        own_repo = AppSettingRepository(sess)
                    except Exception:
                        own_session = None
                        own_repo = None
                loaded_map = await _load_alert_msg_map(store_key, app_repo=own_repo, cache=eff_cache)

            prev = loaded_map.get(item_key)
            if isinstance(prev, dict):
                prev_cid, prev_mid = prev.get("chat_id"), prev.get("message_id")
                if isinstance(prev_cid, int) and isinstance(prev_mid, int):
                    try:
                        await bot.delete_message(chat_id=prev_cid, message_id=prev_mid)
                    except Exception as del_exc:
                        logger.debug("Could not delete prior topic alert %s/%s (%s): %s", store_key, item_key, prev_mid, del_exc)

            sent_msg = None
            if _notify_admins is not _DEFAULT_NOTIFY_ADMINS:
                ok = await _notify_admins(bot, text, session_factory=session_factory)
                return bool(ok)
            sent_msg = await _notify_admins_msg(bot, text, session_factory=session_factory)
            if sent_msg is None:
                return False

            cid = getattr(getattr(sent_msg, "chat", None), "id", None)
            mid = getattr(sent_msg, "message_id", None)
            if isinstance(cid, int) and isinstance(mid, int):
                entry: dict[str, Any] = {"chat_id": cid, "message_id": mid}
                if delete_after_seconds and delete_after_seconds > 0:
                    entry["delete_after"] = int(datetime.now(timezone.utc).timestamp()) + int(delete_after_seconds)
                loaded_map[item_key] = entry
                if eff_cache and hasattr(eff_cache, "set"):
                    try:
                        await eff_cache.set(f"node_monitor:msg_map:{store_key}", loaded_map, ttl_seconds=86400 * 30)
                    except Exception as cache_exc:
                        logger.debug("Failed to cache alert msg_map %s: %s", store_key, cache_exc)
                if own_repo is not None:
                    try:
                        await own_repo.set(store_key, json.dumps(loaded_map))
                        if own_session is not None and hasattr(own_repo, "session"):
                            await own_repo.session.commit()
                    except Exception as db_exc:
                        logger.debug("Failed to persist alert msg_map %s: %s", store_key, db_exc)
            return True
        finally:
            if own_session is not None:
                try:
                    await own_session.__aexit__(None, None, None)
                except Exception as sess_exc:
                    logger.debug("Failed to close own session in _send_dedup_topic_alert: %s", sess_exc)


async def _notify_node_health_alert(
    bot: Bot,
    text: str,
    node_id: str,
    *,
    session_factory: Any = None,
    cache: Any = None,
    delete_after_seconds: int | None = None,
) -> bool:
    """Send node offline/recovered alert to admin topic after deleting prior alert for that same node."""
    return await _send_dedup_topic_alert(
        bot,
        text,
        store_key=_NODE_HEALTH_ALERTS_KEY,
        item_key=str(node_id or "unknown"),
        session_factory=session_factory,
        cache=cache,
        delete_after_seconds=delete_after_seconds,
    )


async def _prune_expired_recovered_alerts(
    bot: Bot,
    *,
    session_factory: Any = None,
    cache: Any = None,
) -> int:
    """Auto-delete recovered node alert summaries once their 24h TTL expires."""
    eff_cache = cache or getattr(bot, "cache", None)
    own_session = None
    own_repo = None
    deleted_count = 0
    try:
        if session_factory:
            try:
                from bot.db.repositories.app_setting_repo import AppSettingRepository

                own_session = session_factory()
                sess = await own_session.__aenter__()
                own_repo = AppSettingRepository(sess)
            except Exception:
                own_session = None
                own_repo = None
        loaded_map = await _load_alert_msg_map(_NODE_HEALTH_ALERTS_KEY, app_repo=own_repo, cache=eff_cache)
        if not loaded_map:
            return 0
        now_ts = datetime.now(timezone.utc).timestamp()
        dirty = False
        for item_key, entry in list(loaded_map.items()):
            if not isinstance(entry, dict):
                continue
            delete_after = entry.get("delete_after")
            if not isinstance(delete_after, (int, float)) or delete_after > now_ts:
                continue
            cid, mid = entry.get("chat_id"), entry.get("message_id")
            if isinstance(cid, int) and isinstance(mid, int):
                try:
                    await bot.delete_message(chat_id=cid, message_id=mid)
                except Exception as del_exc:
                    logger.debug("Failed to delete expired recovered alert (%s/%s): %s", cid, mid, del_exc)
            loaded_map.pop(item_key, None)
            deleted_count += 1
            dirty = True
        if dirty:
            if eff_cache and hasattr(eff_cache, "set"):
                try:
                    await eff_cache.set(f"node_monitor:msg_map:{_NODE_HEALTH_ALERTS_KEY}", loaded_map, ttl_seconds=86400 * 30)
                except Exception as cache_exc:
                    logger.debug("Failed to cache pruned alert msg_map: %s", cache_exc)
            if own_repo is not None:
                try:
                    await own_repo.set(_NODE_HEALTH_ALERTS_KEY, json.dumps(loaded_map))
                    if own_session is not None and hasattr(own_repo, "session"):
                        await own_repo.session.commit()
                except Exception as db_exc:
                    logger.debug("Failed to persist pruned alert msg_map: %s", db_exc)
        return deleted_count
    finally:
        if own_session is not None:
            try:
                await own_session.__aexit__(None, None, None)
            except Exception as sess_exc:
                logger.debug("Failed to close own session in _prune_expired_recovered_alerts: %s", sess_exc)


def _format_node_offline_msg(flag: str, safe_name: str, safe_address: str, online_users: int, timestamp: str) -> str:
    return (
        f"🚨 <b>هشدار قطعی سرور (Node Offline)</b>\n\n"
        f"سرور: <b>{flag} {safe_name}</b>\n"
        f"آدرس: <code>{safe_address}</code>\n"
        f"وضعیت: ❌ <b>آفلاین / قطع اتصال</b>\n"
        f"کاربران متأثر: <b>{online_users} نفر</b>\n"
        f"زمان بررسی: <code>{timestamp}</code>"
    )


def _format_node_recovered_msg(
    flag: str,
    safe_name: str,
    safe_address: str,
    timestamp: str,
    *,
    offline_since: str = "",
    downtime_str: str = "",
) -> str:
    lines = [
        "✅ <b>اتصال سرور برقرار شد (Node Recovered)</b>\n",
        f"سرور: <b>{flag} {safe_name}</b>",
        f"آدرس: <code>{safe_address}</code>",
        "وضعیت: 🟢 <b>آنلاین</b>",
    ]
    if offline_since:
        lines.append(f"زمان قطعی: <code>{offline_since}</code>")
    lines.append(f"زمان بازیابی: <code>{timestamp}</code>")
    if downtime_str:
        lines.append(f"مدت قطعی: <b>{downtime_str}</b>")
    return "\n".join(lines)


def _format_node_traffic_msg(
    flag: str, safe_name: str, used_bytes: int, limit_bytes: int, notify_pct: int, timestamp: str
) -> str:
    used_pct = (used_bytes / limit_bytes * 100.0) if limit_bytes > 0 else float(notify_pct or 0)
    used_gb = used_bytes / (1024 ** 3)
    limit_gb = limit_bytes / (1024 ** 3)
    usage_str = ltr_frag(f"{used_gb:.1f} / {limit_gb:.1f} GB ({used_pct:.1f}%)") if limit_bytes > 0 else f"{used_pct:.1f}%"
    lines = [
        "📊 <b>هشدار مصرف ترافیک سرور (Node Traffic Alert)</b>\n",
        f"سرور: <b>{flag} {safe_name}</b>",
        f"مصرف فعلی: <b>{usage_str}</b>",
    ]
    if notify_pct > 0:
        lines.append(f"آستانه هشدار تنظیم‌شده: <b>{notify_pct}%</b>")
    lines.append(f"زمان بررسی: <code>{timestamp}</code>\n")
    lines.append("توصیه: برای جلوگیری از محدودیت ترافیک سرور، وضعیت مصرف یا پلن هاست را بررسی کنید.")
    return "\n".join(lines)


async def handle_node_webhook_event(
    bot: Bot,
    event: str,
    node_data: dict[str, Any],
    *,
    session_factory: Any = None,
    cache: Any = None,
) -> bool:
    """Handle real-time Remnawave node.* webhooks using shared node monitor state & formatting."""
    if not isinstance(node_data, dict):
        return False
    eff_cache = cache or getattr(bot, "cache", None)
    await _load_cached_json(eff_cache, "node_monitor:states", _NODE_STATES)

    settings = get_settings()
    now_ts = datetime.now(timezone.utc).timestamp()
    shamsi_time = format_datetime(now_tz(settings.TIMEZONE), "fa")

    node_id = str(node_data.get("id") or node_data.get("uuid") or node_data.get("name") or "unknown")
    raw_name = str(node_data.get("name") or "Node")
    safe_name = html.escape(raw_name)
    country_code = node_data.get("countryCode") or node_data.get("country_code")
    flag = country_flag(country_code) if country_code else "🌐"
    safe_address = html.escape(str(node_data.get("address") or "—"))
    online_users = int(node_data.get("usersOnline") or node_data.get("connectionCount") or 0)
    state = _NODE_STATES.setdefault(node_id, {"is_offline": False, "last_alert_ts": 0.0})

    ev = (event or "").strip().lower()
    sent = False

    if ev in ("node.connection_lost", "node.disabled"):
        if not state.get("is_offline") or (now_ts - float(state.get("last_alert_ts") or 0.0) > min(300.0, COOLDOWN_SECONDS)):
            if not state.get("is_offline") or not state.get("offline_at_ts"):
                state["offline_at_ts"] = now_ts
                state["offline_at_str"] = shamsi_time
            state["is_offline"] = True
            state["last_alert_ts"] = now_ts
            msg = _format_node_offline_msg(flag, safe_name, safe_address, online_users, shamsi_time)
            sent = await _notify_node_health_alert(bot, msg, node_id, session_factory=session_factory, cache=eff_cache)
    elif ev in ("node.connection_restored", "node.enabled"):
        if state.get("is_offline") or ev == "node.connection_restored":
            off_ts = float(state.pop("offline_at_ts", 0.0) or 0.0)
            off_str = str(state.pop("offline_at_str", "") or "")
            downtime = _format_downtime_duration(now_ts - off_ts) if off_ts > 0 else ""
            state["is_offline"] = False
            state["last_alert_ts"] = now_ts
            msg = _format_node_recovered_msg(
                flag, safe_name, safe_address, shamsi_time,
                offline_since=off_str, downtime_str=downtime,
            )
            sent = await _notify_node_health_alert(
                bot, msg, node_id,
                session_factory=session_factory, cache=eff_cache,
                delete_after_seconds=_NODE_RECOVERED_TTL_SECONDS,
            )
    elif ev == "node.traffic_notify":
        try:
            limit_bytes = int(node_data.get("trafficLimitBytes") or 0)
            used_bytes = int(node_data.get("trafficUsedBytes") or node_data.get("usedTrafficBytes") or 0)
            notify_pct = int(node_data.get("notifyPercent") or 0)
        except (TypeError, ValueError):
            limit_bytes, used_bytes, notify_pct = 0, 0, 0
        last_traffic_ts = float(state.get("last_traffic_alert_ts") or 0.0)
        if now_ts - last_traffic_ts > COOLDOWN_SECONDS * 6:
            state["last_traffic_alert_ts"] = now_ts
            msg = _format_node_traffic_msg(flag, safe_name, used_bytes, limit_bytes, notify_pct, shamsi_time)
            sent = await _notify_admins(bot, msg, session_factory=session_factory)

    await _save_cached_json(eff_cache, "node_monitor:states", _NODE_STATES)
    if eff_cache and hasattr(eff_cache, "delete"):
        try:
            from bot.services.panel_snapshot import SNAPSHOT_CLUSTER_KEY
            await eff_cache.delete(SNAPSHOT_CLUSTER_KEY)
        except Exception as cache_exc:
            logger.debug("Failed to invalidate cluster snapshot cache: %s", cache_exc)
    return sent


async def check_nodes_health_once(
    bot: Bot, remnawave: RemnawaveClient, session_factory: Any = None, cache: Any = None
) -> None:
    """Run one health check iteration across all cluster nodes."""
    eff_cache = cache or getattr(bot, "cache", None)
    await _load_cached_json(eff_cache, "node_monitor:states", _NODE_STATES)
    await _load_cached_json(eff_cache, "node_monitor:uptime_24h", _NODE_UPTIME_SAMPLES)

    try:
        nodes = await remnawave.get_nodes()
        if not nodes:
            return
    except Exception as exc:
        logger.warning("Failed to fetch nodes for health monitor: %s", exc)
        return

    settings = get_settings()
    now_ts = datetime.now(timezone.utc).timestamp()
    now_dt = now_tz(settings.TIMEZONE)
    shamsi_time = format_datetime(now_dt, "fa")
    seen_node_ids: set[str] = set()

    for n in nodes:
        node_id = str(n.get("id") or n.get("uuid") or n.get("name") or "unknown")
        seen_node_ids.add(node_id)
        raw_name = str(n.get("name") or "Node")
        safe_name = html.escape(raw_name)
        country_code = n.get("countryCode") or n.get("country_code")
        flag = country_flag(country_code) if country_code else "🌐"
        address = str(n.get("address") or "—")
        safe_address = html.escape(address)
        online_users = int(n.get("usersOnline") or n.get("connectionCount") or 0)

        is_connected = n.get("isConnected")
        if is_connected is None:
            is_connected = str(n.get("status", "")).upper() in ("CONNECTED", "ONLINE")

        samples = _NODE_UPTIME_SAMPLES.setdefault(node_id, [])
        samples.append(1 if is_connected else 0)
        if len(samples) > 720:
            _NODE_UPTIME_SAMPLES[node_id] = samples[-720:]

        state = _NODE_STATES.setdefault(node_id, {"is_offline": False, "last_alert_ts": 0.0})

        # --- 1. Offline Check ---
        if not is_connected:
            # If newly offline or cooldown expired (dampen flapping with minimum 5-min gap)
            time_since_alert = now_ts - state["last_alert_ts"]
            if (not state["is_offline"] and time_since_alert > min(300.0, COOLDOWN_SECONDS)) or (time_since_alert > COOLDOWN_SECONDS):
                if not state.get("is_offline") or not state.get("offline_at_ts"):
                    state["offline_at_ts"] = now_ts
                    state["offline_at_str"] = shamsi_time
                state["is_offline"] = True
                state["last_alert_ts"] = now_ts
                msg = _format_node_offline_msg(flag, safe_name, safe_address, online_users, shamsi_time)
                await _notify_node_health_alert(bot, msg, node_id, session_factory=session_factory, cache=eff_cache)
        else:
            # Node is connected
            if state["is_offline"]:
                # Was offline before, now recovered!
                off_ts = float(state.pop("offline_at_ts", 0.0) or 0.0)
                off_str = str(state.pop("offline_at_str", "") or "")
                downtime = _format_downtime_duration(now_ts - off_ts) if off_ts > 0 else ""
                state["is_offline"] = False
                state["last_alert_ts"] = now_ts
                msg = _format_node_recovered_msg(
                    flag, safe_name, safe_address, shamsi_time,
                    offline_since=off_str, downtime_str=downtime,
                )
                await _notify_node_health_alert(
                    bot, msg, node_id,
                    session_factory=session_factory, cache=eff_cache,
                    delete_after_seconds=_NODE_RECOVERED_TTL_SECONDS,
                )

            # --- 2. Resource Overload Check (RAM / CPU > 90%) ---
            sys_info = n.get("system") or n.get("sys") or n.get("metrics") or {}
            raw_cpu = sys_info.get("cpu") or sys_info.get("cpuUsage") or n.get("cpu") or 0
            raw_ram = sys_info.get("ram") or sys_info.get("memory") or sys_info.get("memoryUsage") or n.get("memory") or 0

            cpu = float(raw_cpu) * 100.0 if 0.0 < float(raw_cpu) <= 1.0 else float(raw_cpu)
            ram = float(raw_ram) * 100.0 if 0.0 < float(raw_ram) <= 1.0 else float(raw_ram)

            if (ram >= 90.0 or cpu >= 90.0) and (now_ts - state["last_alert_ts"] > COOLDOWN_SECONDS):
                state["last_alert_ts"] = now_ts
                msg = (
                    f"⚠️ <b>هشدار فشار سنگین منابع (High Resource Alert)</b>\n\n"
                    f"سرور: <b>{flag} {safe_name}</b>\n"
                    f"مصرف رم (RAM): <b>{ram:.1f}%</b>\n"
                    f"مصرف پردازنده (CPU): <b>{cpu:.1f}%</b>\n"
                    f"کاربران آنلاین: <b>{online_users} نفر</b>\n"
                    f"زمان بررسی: <code>{shamsi_time}</code>\n\n"
                    f"توصیه: ترافیک یا سرویس‌های سرور را بررسی فرمایید."
                )
                await _notify_admins(bot, msg, session_factory=session_factory)

            # --- 3. Panel Track-Traffic Quota Alert ---
            is_track = bool(n.get("isTrafficTrackingActive"))
            try:
                limit_bytes = int(n.get("trafficLimitBytes") or 0)
                used_bytes = int(n.get("trafficUsedBytes") or n.get("usedTrafficBytes") or 0)
                notify_pct = int(n.get("notifyPercent") or 0)
            except (TypeError, ValueError):
                limit_bytes, used_bytes, notify_pct = 0, 0, 0

            if is_track and limit_bytes > 0 and notify_pct > 0:
                used_pct = (used_bytes / limit_bytes) * 100.0
                last_traffic_ts = float(state.get("last_traffic_alert_ts") or 0.0)
                if used_pct >= notify_pct and (now_ts - last_traffic_ts > COOLDOWN_SECONDS * 6):
                    state["last_traffic_alert_ts"] = now_ts
                    msg = _format_node_traffic_msg(flag, safe_name, used_bytes, limit_bytes, notify_pct, shamsi_time)
                    await _notify_admins(bot, msg, session_factory=session_factory)

    for stale_id in list(_NODE_STATES.keys()):
        if stale_id not in seen_node_ids:
            _NODE_STATES.pop(stale_id, None)
    for stale_id in list(_NODE_UPTIME_SAMPLES.keys()):
        if stale_id not in seen_node_ids:
            _NODE_UPTIME_SAMPLES.pop(stale_id, None)

    await _save_cached_json(eff_cache, "node_monitor:states", _NODE_STATES)
    await _save_cached_json(eff_cache, "node_monitor:uptime_24h", _NODE_UPTIME_SAMPLES)
    await _prune_expired_recovered_alerts(bot, session_factory=session_factory, cache=eff_cache)
    if session_factory:
        try:
            from bot.services.payment.card_auto_service import sync_expired_admin_card_auto_messages

            async with session_factory() as _c2c_sess:
                if await sync_expired_admin_card_auto_messages(_c2c_sess, bot):
                    await _c2c_sess.commit()
        except Exception as exc:
            logger.debug("sync_expired_admin_card_auto_messages skipped: %s", exc)
        await update_public_status_channel(bot, nodes, session_factory, cache=eff_cache)


# Track panel-only infra-billing alerts to avoid duplicate notifications per due day
_PANEL_BILLING_ALERTED: dict[str, str] = {}


_BILLING_ALERTS_MSG_KEY = "node_billing_alert_messages"


async def _load_billing_alert_msgs(app_repo: Any) -> dict[str, dict[str, int]]:
    """Load persisted {server_key: {chat_id, message_id}} mapping for due-date reminders."""
    return await _load_alert_msg_map(_BILLING_ALERTS_MSG_KEY, app_repo=app_repo)


async def _send_billing_due_notice(
    bot: Bot,
    text: str,
    server_key: str,
    app_repo: Any,
    msg_map: dict[str, dict[str, int]],
    session_factory: Any = None,
) -> bool:
    """Delete previous billing alert message for the same server (if any), send fresh alert, and persist IDs."""
    return await _send_dedup_topic_alert(
        bot,
        text,
        store_key=_BILLING_ALERTS_MSG_KEY,
        item_key=server_key,
        session_factory=session_factory,
        app_repo=app_repo,
        msg_map=msg_map,
    )


async def check_nodes_billing_due_dates(
    bot: Bot, session_factory: Any, remnawave: Any = None
) -> None:
    """Check if any nodes are approaching their billing due date (<= 3 days) and alert admins."""
    if not session_factory:
        return
    try:
        from bot.db.repositories.app_setting_repo import AppSettingRepository
        from bot.db.repositories.node_cost_repo import NodeCostRepository
        from bot.web.admin_overview_nodes import (
            extract_panel_billing_map,
            fetch_panel_billing_nodes,
        )

        settings = get_settings()
        raw_tz = getattr(settings, "TIMEZONE", "Asia/Tehran")
        tz_name = raw_tz if isinstance(raw_tz, str) and raw_tz else "Asia/Tehran"
        now_local = now_tz(tz_name)

        panel_billing_map: dict[str, dict[str, Any]] = {}
        panel_node_names: dict[str, str] = {}
        raw_bn = await fetch_panel_billing_nodes(remnawave) if remnawave else []
        if raw_bn:
            panel_billing_map = extract_panel_billing_map(raw_bn)
            if panel_billing_map and hasattr(remnawave, "get_nodes"):
                try:
                    raw_nodes = await remnawave.get_nodes() or []
                    if isinstance(raw_nodes, list):
                        for rn in raw_nodes:
                            if isinstance(rn, dict) and rn.get("uuid"):
                                panel_node_names[str(rn["uuid"])] = str(rn.get("name") or "")
                except Exception as panel_exc:
                    logger.debug("Panel node name fetch skipped: %s", panel_exc)

        async with session_factory() as session:
            repo = NodeCostRepository(session)
            app_repo = AppSettingRepository(session)
            billing_msg_map = await _load_billing_alert_msgs(app_repo)
            all_local = await repo.list_all()
            local_by_uuid = {str(n.node_uuid): n for n in all_local}

            # Sync panel nextBillingAt updates into local NodeCost rows if dates differ
            for nuuid, pinfo in panel_billing_map.items():
                p_dt = pinfo.get("next_billing_dt")
                existing = local_by_uuid.get(nuuid)
                if p_dt is not None and existing is not None:
                    if existing.due_date is None or existing.due_date.date() != p_dt.date():
                        existing.due_date = p_dt
                        existing.alert_notified = False
                        if pinfo.get("provider_name") and not existing.provider:
                            existing.provider = pinfo["provider_name"]

            due_nodes = await repo.list_due_soon(days_threshold=3, reference_date=now_local)

            for node in due_nodes:
                if not node.due_date:
                    continue
                days_left = (node.due_date.date() - now_local.date()).days
                node_name = html.escape(node.node_name or f"Node {node.node_id or (node.node_uuid[:8] if node.node_uuid else '')}")
                provider = html.escape(node.provider or "نامشخص")

                cost_parts = []
                if node.monthly_cost_toman:
                    cost_parts.append(f"{node.monthly_cost_toman:,} تومان")
                if node.monthly_cost_eur:
                    curr_sym = "$" if getattr(node, "currency", "EUR") == "USD" else "€"
                    cost_parts.append(f"{curr_sym}{node.monthly_cost_eur:.2f}")
                cost_str = " / ".join(cost_parts) if cost_parts else "ثبت نشده"

                due_date_str = node.due_date.strftime("%Y-%m-%d")

                if days_left < 0:
                    status_text = f"🚨 <b>سررسید منقضی شده است! ({abs(days_left)} روز گذشته)</b>"
                elif days_left == 0:
                    status_text = "⚠️ <b>موعد سررسید امروز است!</b>"
                else:
                    status_text = f"⏳ <b>فقط {days_left} روز تا موعد تمدید باقی مانده</b>"

                msg = (
                    f"💳 <b>هشدار موعد تمدید سرور (Server Billing Due)</b>\n\n"
                    f"سرور: <b>🖥️ {node_name}</b>\n"
                    f"ارائه‌دهنده: <b>{provider}</b>\n"
                    f"هزینه ماهانه: <b>{cost_str}</b>\n"
                    f"تاریخ سررسید: <code>{due_date_str}</code>\n"
                    f"وضعیت: {status_text}\n\n"
                    f"لطفاً جهت جلوگیری از مسدود شدن یا حذف سرور نسبت به پرداخت فاکتور اقدام فرمایید."
                )
                server_key = str(node.node_uuid or f"name:{node.node_name or node.node_id}")
                delivered = await _send_billing_due_notice(
                    bot, msg, server_key, app_repo, billing_msg_map, session_factory=session_factory
                )
                if delivered:
                    await repo.mark_alert_sent(node.node_uuid, True)
                else:
                    logger.warning("Node billing due alert delivery failed for %s; will retry next cycle.", node.node_uuid)

            # Also notify for panel-only infra-billing nodes not yet saved in local node_costs
            for nuuid, pinfo in panel_billing_map.items():
                if nuuid in local_by_uuid:
                    continue
                p_dt = pinfo.get("next_billing_dt")
                if p_dt is None:
                    continue
                days_left = (p_dt.date() - now_local.date()).days
                due_date_str = p_dt.strftime("%Y-%m-%d")
                if days_left > 3 or _PANEL_BILLING_ALERTED.get(nuuid) == due_date_str:
                    continue
                node_name = html.escape(panel_node_names.get(nuuid) or nuuid[:8])
                provider = html.escape(pinfo.get("provider_name") or "پنل Remnawave")
                status_text = (
                    f"🚨 <b>سررسید منقضی شده است! ({abs(days_left)} روز گذشته)</b>"
                    if days_left < 0
                    else ("⚠️ <b>موعد سررسید امروز است!</b>" if days_left == 0 else f"⏳ <b>فقط {days_left} روز تا موعد تمدید باقی مانده</b>")
                )
                msg = (
                    f"💳 <b>هشدار موعد تمدید سرور (Infra Billing پنل)</b>\n\n"
                    f"سرور: <b>🖥️ {node_name}</b>\n"
                    f"ارائه‌دهنده: <b>{provider}</b>\n"
                    f"تاریخ سررسید: <code>{due_date_str}</code>\n"
                    f"وضعیت: {status_text}\n\n"
                    f"لطفاً جهت جلوگیری از مسدود شدن سرور نسبت به ثبت پرداخت و تمدید اقدام فرمایید."
                )
                if await _send_billing_due_notice(
                    bot, msg, str(nuuid), app_repo, billing_msg_map, session_factory=session_factory
                ):
                    _PANEL_BILLING_ALERTED[nuuid] = due_date_str
                    if len(_PANEL_BILLING_ALERTED) > 256:
                        _PANEL_BILLING_ALERTED.pop(next(iter(_PANEL_BILLING_ALERTED)), None)

            await session.commit()
    except Exception as exc:
        logger.warning("Error checking node billing due dates: %s", exc)


# Track alerted SSL domains: {domain: last_alert_timestamp}
_SSL_ALERTED: dict[str, float] = {}


async def check_ssl_certificates_due_dates(
    bot: Bot, session_factory: Any = None, remnawave: Any = None, cache: Any = None
) -> None:
    """Check SSL certificate expirations for custom and system domains and alert admins if expiring <= 7 days."""
    if not session_factory:
        return
    eff_cache = cache or getattr(bot, "cache", None)
    await _load_cached_json(eff_cache, "node_monitor:ssl_alerted", _SSL_ALERTED)
    try:
        from bot.services.ssl_checker import check_domains_ssl, get_system_ssl_domains
        async with session_factory() as session:
            domain_items = await get_system_ssl_domains(remnawave, session)
        if not domain_items:
            return

        domains = [item["domain"] for item in domain_items]
        results = await check_domains_ssl(domains)
        now_ts = datetime.now(timezone.utc).timestamp()

        for res in results:
            if not res or not res.get("valid"):
                continue
            days_left = res.get("days_left")
            domain = res.get("domain") or ""
            if days_left is None or not domain:
                continue

            # Only alert if expiring within 7 days or expired
            if days_left <= 7:
                last_alert = _SSL_ALERTED.get(domain, 0.0)
                # Alert once every 24 hours per domain
                if now_ts - last_alert < 86400:
                    continue

                issuer = res.get("issuer") or "نامشخص"
                shamsi_exp = (
                    res.get("expires_at_jalali")
                    or res.get("expires_at")
                    or res.get("not_after_shamsi")
                    or res.get("not_after")
                    or "—"
                )
                if days_left < 0:
                    status_text = f"🚨 <b>گواهی امنیتی منقضی شده است! ({abs(days_left)} روز گذشته)</b>"
                elif days_left == 0:
                    status_text = "⚠️ <b>گواهی امنیتی امروز منقضی می‌شود!</b>"
                else:
                    status_text = f"⏳ <b>فقط {days_left} روز تا انقضای گواهی SSL باقی مانده</b>"

                msg = (
                    f"🔒 <b>هشدار موعد انقضای گواهی SSL</b>\n\n"
                    f"دامنه: <code>{domain}</code>\n"
                    f"صادرکننده: <b>{issuer}</b>\n"
                    f"تاریخ انقضا: <code>{shamsi_exp}</code>\n"
                    f"وضعیت: {status_text}\n\n"
                    f"لطفاً نسبت به تمدید گواهی SSL دامنه اقدام فرمایید تا دسترسی کاربران دچار اختلال نشود."
                )
                await _notify_admins(bot, msg, session_factory=session_factory)
                _SSL_ALERTED[domain] = now_ts
                if len(_SSL_ALERTED) > 256:
                    _SSL_ALERTED.pop(next(iter(_SSL_ALERTED)), None)
        await _save_cached_json(eff_cache, "node_monitor:ssl_alerted", _SSL_ALERTED)
    except Exception as exc:
        logger.warning("Error checking SSL certificates due dates: %s", exc)


async def update_public_status_channel(
    bot: Bot,
    nodes: list[dict[str, Any]],
    session_factory: Any,
    cache: Any = None,
) -> bool:
    """Maintain a clean, IP-free live server health message pinned in the configured public Telegram channel."""
    import hashlib
    import json

    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.app_settings import get_store_settings
    from bot.services.formatting import country_name

    if not bot or not session_factory or not nodes:
        return False

    try:
        async with session_factory() as session:
            store = await get_store_settings(session)
            channel_ref = str(getattr(store, "public_status_channel", "") or "").strip()
            if not channel_ref:
                return False

            target_chat: int | str = int(channel_ref) if channel_ref.lstrip("-").isdigit() else (
                channel_ref if channel_ref.startswith("@") else f"@{channel_ref}"
            )
            by_country: dict[str, dict[str, int]] = {}
            total_online = 0
            for n in nodes:
                if not isinstance(n, dict) or n.get("isDisabled"):
                    continue
                cc = str(n.get("countryCode") or n.get("country_code") or "XX").strip().upper()
                stat = by_country.setdefault(cc, {"total": 0, "online": 0, "users": 0})
                stat["total"] += 1
                is_conn = n.get("isConnected")
                if is_conn is None:
                    is_conn = str(n.get("status", "")).upper() in ("CONNECTED", "ONLINE")
                if is_conn:
                    stat["online"] += 1
                    total_online += 1
                stat["users"] += int(n.get("usersOnline") or n.get("connectionCount") or 0)

            if not by_country:
                return False

            lines = []
            for cc, info in sorted(by_country.items(), key=lambda kv: (-kv[1]["total"], kv[0])):
                flag = country_flag(cc) if cc != "XX" else "🌐"
                cname = country_name(cc) or cc
                if info["online"] == info["total"]:
                    dot = "🟢"
                    status_label = "پایدار و آنلاین"
                elif info["online"] > 0:
                    dot = "🟡"
                    status_label = f"{info['online']} از {info['total']} آنلاین"
                else:
                    dot = "🔴"
                    status_label = "در حال بررسی"
                lines.append(f"{dot} {flag} <b>{html.escape(cname)}</b> — {status_label}")

            total_nodes = sum(v["total"] for v in by_country.values())
            settings = get_settings()
            now_dt = now_tz(getattr(settings, "TIMEZONE", "Asia/Tehran"))
            time_str = format_datetime(now_dt, "fa")
            sig = hashlib.sha256(json.dumps(by_country, sort_keys=True).encode()).hexdigest()[:12]

            if cache and hasattr(cache, "get"):
                prev_sig = await cache.get("node_monitor:public_status_sig")
                if prev_sig == sig:
                    return True

            board_text = (
                "📡 <b>تابلوی وضعیت زنده سرورها (Live Network Status)</b>\n"
                "──────────────────\n"
                + "\n".join(lines)
                + "\n──────────────────\n"
                f"✅ کل نودهای آنلاین: <b>{total_online} / {total_nodes}</b>\n"
                f"🕒 آخرین پایش خودکار: <code>{time_str}</code>"
            )

            app_repo = AppSettingRepository(session)
            saved_raw = await app_repo.get("public_status_message_record")
            saved_cid, saved_mid = None, None
            if saved_raw:
                try:
                    rec = json.loads(saved_raw)
                    saved_cid, saved_mid = rec.get("chat_id"), rec.get("message_id")
                except Exception as parse_exc:
                    logger.debug("Invalid public_status_message_record JSON: %s", parse_exc)

            if saved_cid == target_chat and saved_mid:
                try:
                    await bot.edit_message_text(
                        chat_id=target_chat,
                        message_id=int(saved_mid),
                        text=board_text,
                        parse_mode="HTML",
                    )
                    if cache and hasattr(cache, "set"):
                        await cache.set("node_monitor:public_status_sig", sig, ttl_seconds=600)
                    return True
                except Exception as edit_err:
                    if "message is not modified" in str(edit_err).lower():
                        if cache and hasattr(cache, "set"):
                            await cache.set("node_monitor:public_status_sig", sig, ttl_seconds=600)
                        return True

            sent = await bot.send_message(
                chat_id=target_chat,
                text=board_text,
                parse_mode="HTML",
                disable_notification=True,
            )
            if sent and getattr(sent, "message_id", None):
                await app_repo.set(
                    "public_status_message_record",
                    json.dumps({"chat_id": target_chat, "message_id": sent.message_id}),
                )
                await session.commit()
                try:
                    await bot.pin_chat_message(
                        chat_id=target_chat,
                        message_id=sent.message_id,
                        disable_notification=True,
                    )
                except Exception as pin_exc:
                    logger.debug("Failed to pin public status message: %s", pin_exc)
                if cache and hasattr(cache, "set"):
                    await cache.set("node_monitor:public_status_sig", sig, ttl_seconds=600)
                return True
    except Exception as exc:
        logger.debug("Public status channel update skipped/failed: %s", exc)
    return False


async def nodes_monitor_loop(
    bot: Bot,
    remnawave: RemnawaveClient,
    session_factory: Any = None,
    interval_seconds: int = 120,
    cache: Any = None,
) -> None:
    """Loop that continuously monitors node health, resource limits, and billing renewal dates."""
    logger.info("📡 Nodes health monitor loop started (every %ds)", interval_seconds)
    # Initial sleep to allow system boot & network stabilization
    await asyncio.sleep(20)
    last_billing_check_ts = 0.0
    eff_cache = cache or getattr(bot, "cache", None)
    while True:
        try:
            await check_nodes_health_once(bot, remnawave, session_factory=session_factory, cache=eff_cache)

            # Check billing and SSL due dates once every hour
            now_ts = datetime.now(timezone.utc).timestamp()
            if session_factory and (now_ts - last_billing_check_ts >= 3600):
                last_billing_check_ts = now_ts
                await check_nodes_billing_due_dates(bot, session_factory, remnawave=remnawave)
                await check_ssl_certificates_due_dates(bot, session_factory, remnawave, cache=eff_cache)
        except asyncio.CancelledError:
            logger.info("Nodes monitor loop canceled.")
            break
        except Exception as exc:
            logger.error("Error in nodes monitor loop: %s", exc)

        await asyncio.sleep(interval_seconds)

