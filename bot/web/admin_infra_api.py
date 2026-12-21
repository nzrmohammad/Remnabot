"""Admin Infrastructure Billing and Node Costs API handlers for Telegram Mini App."""
import asyncio
import logging
import math
from datetime import datetime, timedelta, timezone
from typing import Any

from aiohttp import web
from sqlalchemy import func, select

from bot.db.models import AdminLog, Order
from bot.db.repositories.node_cost_repo import NodeCostRepository
from bot.web.admin_common import _check_admin as _default_check_admin
from bot.web.admin_common import db_session
from bot.web.admin_infra_ssl_releases import (
    APPSTORE_IDS,
    GITHUB_REPOS,
    _extract_github_downloads,
    _fetch_single_github_release,
    _pick_first,
    get_admin_github_releases,
    get_admin_ssl_health,
    post_admin_add_ssl_domain,
    post_admin_delete_ssl_domain,
    post_admin_ssl_check,
)
from bot.web.admin_infra_tools import (
    _CHECKHOST_NODES_CACHE,
    _cc_to_flag,
    _pick_checkhost_nodes,
    get_admin_tools_asn_prefixes,
    get_admin_tools_check_host,
)
from bot.web.admin_overview_nodes import (
    compute_due_metadata,
    extract_node_panel_fields,
    extract_panel_billing_map,
    fetch_panel_billing_nodes,
)

logger = logging.getLogger(__name__)


def _check_admin(request):
    import bot.web.routes_admin as routes_admin
    check_fn = getattr(routes_admin, "_check_admin", _default_check_admin)
    return check_fn(request)


async def get_admin_infra_billing(request: web.Request) -> web.Response:
    """Return infrastructure billing analytics, server costs, net profit, and renewal dates."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    remnawave = request.app["remnawave"]
    now_utc = datetime.now(timezone.utc)
    thirty_days_ago = now_utc - timedelta(days=30)

    try:
        async with db_session(request) as session:
            # 30-day revenue
            rev_30d_res = await session.execute(
                select(func.coalesce(func.sum(Order.amount), 0)).where(
                    Order.created_at >= thirty_days_ago,
                    Order.status == "paid",
                )
            )
            monthly_revenue = int(rev_30d_res.scalar_one() or 0)

            node_cost_repo = NodeCostRepository(session)
            all_costs = await node_cost_repo.list_all()
            costs_by_uuid = {str(c.node_uuid): c for c in all_costs}
            costs_by_id = {str(c.node_id): c for c in all_costs if c.node_id is not None}

            nodes_res, raw_billing_nodes = await asyncio.gather(
                remnawave.get_nodes(),
                fetch_panel_billing_nodes(remnawave),
                return_exceptions=True,
            )
            nodes = nodes_res if isinstance(nodes_res, list) else []
            panel_billing_map = extract_panel_billing_map(
                raw_billing_nodes if isinstance(raw_billing_nodes, list) else []
            )
            total_infra_cost_toman = sum(c.monthly_cost_toman for c in all_costs)
            total_infra_cost_eur = round(math.fsum(float(c.monthly_cost_eur or 0.0) for c in all_costs), 2)
            net_profit_toman = monthly_revenue - total_infra_cost_toman
            profit_margin_percent = round((net_profit_toman / monthly_revenue * 100), 1) if monthly_revenue > 0 else None

            nodes_data = []
            total_traffic_gb = 0.0
            for i, n in enumerate(nodes, start=1):
                n_uuid = str(n.get("uuid") or n.get("id") or "")
                n_id = n.get("id")
                raw_name = str(n.get("name") or f"Node {i}").strip()
                traffic_bytes = n.get("trafficUsedBytes") or n.get("usedTrafficBytes") or 0
                traffic_gb = round(traffic_bytes / (1024**3), 2) if traffic_bytes else 0.0
                total_traffic_gb += traffic_gb

                cost_item = costs_by_uuid.get(n_uuid) or costs_by_id.get(str(n_id) if n_id else "")
                panel_billing = panel_billing_map.get(n_uuid)
                _eff_dt, due_date_str, due_date_jalali, days_left, due_date_source = compute_due_metadata(
                    cost_item, now_utc, panel_billing=panel_billing
                )

                cost_toman = cost_item.monthly_cost_toman if cost_item else 0
                cost_eur = cost_item.monthly_cost_eur if cost_item else 0.0

                currency = getattr(cost_item, "currency", "EUR") or "EUR" if cost_item else "EUR"
                panel_meta = extract_node_panel_fields(n)
                provider = (
                    (cost_item.provider if cost_item else None)
                    or panel_meta.get("panel_provider_name")
                    or (panel_billing.get("provider_name") if panel_billing else None)
                )
                if not panel_meta.get("provider_uuid") and panel_billing and panel_billing.get("provider_uuid"):
                    panel_meta["provider_uuid"] = panel_billing["provider_uuid"]
                notes = cost_item.notes if cost_item else None
                cost_per_gb = round(cost_toman / traffic_gb, 0) if (cost_toman > 0 and traffic_gb > 0) else 0.0

                is_connected = n.get("isConnected")
                if is_connected is None:
                    is_connected = str(n.get("status", "")).upper() in ("CONNECTED", "ONLINE")

                nodes_data.append({
                    "uuid": n_uuid,
                    "id": n_id,
                    "name": raw_name,
                    "address": str(n.get("address") or "—"),
                    "status": "ONLINE" if is_connected else "OFFLINE",
                    "traffic_used_gb": traffic_gb,
                    "provider": provider,
                    "monthly_cost_toman": cost_toman,
                    "monthly_cost_eur": cost_eur,
                    "currency": currency,
                    "due_date": due_date_str,
                    "due_date_jalali": due_date_jalali,
                    "days_until_due": days_left,
                    "due_date_source": due_date_source,
                    "cost_per_gb": cost_per_gb,
                    "notes": notes,
                    **panel_meta,
                })

            avg_cost_per_gb = round(total_infra_cost_toman / total_traffic_gb, 0) if total_traffic_gb > 0 else 0.0

            return web.json_response({
                "ok": True,
                "data": {
                    "monthly_revenue_toman": monthly_revenue,
                    "total_infra_cost_toman": total_infra_cost_toman,
                    "total_infra_cost_eur": total_infra_cost_eur,
                    "net_profit_toman": net_profit_toman,
                    "profit_margin_percent": profit_margin_percent,
                    "total_traffic_gb": round(total_traffic_gb, 2),
                    "avg_cost_per_gb": avg_cost_per_gb,
                    "nodes": nodes_data,
                }
            })
    except Exception as exc:
        from bot.services.error_reporter import attach_request_error

        logger.exception("Error in get_admin_infra_billing: %s", exc)
        attach_request_error(request, exc, note="infra_billing")
        return web.json_response({"ok": False, "error": "خطا در محاسبه هزینه‌های زیرساخت."}, status=500)


async def _invalidate_node_caches(request: web.Request) -> None:
    """Clear overview and Remnawave cluster caches after node mutations."""
    cache = request.app.get("cache")
    if not cache:
        return
    await cache.delete("tma:admin:overview")
    from bot.services.panel_snapshot import SNAPSHOT_CLUSTER_KEY
    await cache.delete(SNAPSHOT_CLUSTER_KEY)


def _build_node_panel_payload(body: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """Validate and map requested panel node fields to Remnawave UpdateNodeRequestDto keys."""
    panel_payload: dict[str, Any] = {}
    for body_key, dto_key in (
        ("consumption_multiplier", "consumptionMultiplier"),
        ("node_consumption_multiplier", "nodeConsumptionMultiplier"),
    ):
        if body_key in body and body[body_key] not in (None, ""):
            try:
                val = float(body[body_key])
            except (TypeError, ValueError):
                return {}, f"مقدار {dto_key} معتبر نیست."
            if math.isnan(val) or math.isinf(val) or val < 0 or val > 100:
                return {}, f"ضریب {dto_key} باید بین 0 تا 100 باشد."
            panel_payload[dto_key] = round(val, 4)

    if "is_traffic_tracking_active" in body and body["is_traffic_tracking_active"] is not None:
        raw_track = body["is_traffic_tracking_active"]
        if isinstance(raw_track, str):
            panel_payload["isTrafficTrackingActive"] = raw_track.strip().lower() in ("1", "true", "yes", "on")
        else:
            panel_payload["isTrafficTrackingActive"] = bool(raw_track)

    if "traffic_limit_gb" in body and body["traffic_limit_gb"] not in (None, ""):
        try:
            limit_gb = float(body["traffic_limit_gb"])
        except (TypeError, ValueError):
            return {}, "مقدار محدودیت حجم ترافیک نود معتبر نیست."
        if math.isnan(limit_gb) or math.isinf(limit_gb) or limit_gb < 0:
            return {}, "محدودیت حجم ترافیک نود باید صفر یا مثبت باشد."
        panel_payload["trafficLimitBytes"] = int(round(limit_gb * (1024 ** 3)))

    if "traffic_reset_day" in body and body["traffic_reset_day"] not in (None, ""):
        try:
            reset_day = int(body["traffic_reset_day"])
        except (TypeError, ValueError):
            return {}, "روز ریست ماهانه نود معتبر نیست."
        if reset_day < 1 or reset_day > 31:
            return {}, "روز ریست ماهانه باید بین 1 تا 31 باشد."
        panel_payload["trafficResetDay"] = reset_day

    if "notify_percent" in body and body["notify_percent"] not in (None, ""):
        try:
            notify_pct = int(body["notify_percent"])
        except (TypeError, ValueError):
            return {}, "درصد هشدار ترافیک نود معتبر نیست."
        if notify_pct < 0 or notify_pct > 100:
            return {}, "درصد هشدار ترافیک باید بین 0 تا 100 باشد."
        panel_payload["notifyPercent"] = notify_pct

    if "description" in body:
        desc_val = str(body.get("description") or "").strip()
        panel_payload["description"] = desc_val or None

    if "provider_uuid" in body:
        prov_val = str(body.get("provider_uuid") or "").strip()
        panel_payload["providerUuid"] = prov_val or None

    if "config_profile_uuid" in body and str(body.get("config_profile_uuid") or "").strip():
        cfg_uuid = str(body["config_profile_uuid"]).strip()
        raw_inbounds = body.get("active_inbounds")
        inbounds = [str(x).strip() for x in raw_inbounds if str(x).strip()] if isinstance(raw_inbounds, list) else []
        panel_payload["configProfile"] = {
            "activeConfigProfileUuid": cfg_uuid,
            "activeInbounds": inbounds,
        }

    if "panel_node_name" in body and str(body.get("panel_node_name") or "").strip():
        panel_payload["name"] = str(body["panel_node_name"]).strip()
    if "address" in body and str(body.get("address") or "").strip():
        panel_payload["address"] = str(body["address"]).strip()
    if "port" in body and body["port"] not in (None, ""):
        try:
            port_val = int(body["port"])
        except (TypeError, ValueError):
            return {}, "پورت سرور معتبر نیست."
        if port_val < 1 or port_val > 65535:
            return {}, "پورت سرور باید بین 1 تا 65535 باشد."
        panel_payload["port"] = port_val
    if "country_code" in body and str(body.get("country_code") or "").strip():
        panel_payload["countryCode"] = str(body["country_code"]).strip().upper()[:2]

    return panel_payload, None


async def get_admin_infra_providers(request: web.Request) -> web.Response:
    """Return configured hosting/infra providers from Remnawave panel."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    remnawave = request.app.get("remnawave")
    providers: list[dict[str, Any]] = []
    if remnawave and hasattr(remnawave, "get_infra_providers"):
        providers = await remnawave.get_infra_providers()
    return web.json_response({"ok": True, "providers": providers})


async def post_admin_node_cost(request: web.Request) -> web.Response:
    """Save or update infrastructure costs, renewal date, and optional panel settings for a node."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    node_uuid = str(body.get("node_uuid") or body.get("uuid") or "").strip()
    if not node_uuid:
        return web.json_response({"ok": False, "error": "شناسه نود الزامی است."}, status=400)

    panel_payload, validation_err = _build_node_panel_payload(body)
    if validation_err:
        return web.json_response({"ok": False, "error": validation_err}, status=400)

    remnawave = request.app.get("remnawave")
    if panel_payload and remnawave and hasattr(remnawave, "update_node"):
        ok_panel, panel_res = await remnawave.update_node(node_uuid, panel_payload)
        if not ok_panel:
            return web.json_response(
                {"ok": False, "error": f"خطا در بروزرسانی تنظیمات پنل Remnawave: {panel_res}"},
                status=502,
            )

    node_id = body.get("node_id")
    if node_id is not None:
        try:
            node_id = int(node_id)
        except (ValueError, TypeError):
            node_id = None

    node_name = body.get("node_name")
    provider = body.get("provider")
    try:
        monthly_cost_toman = max(0, int(body.get("monthly_cost_toman") or 0))
    except (ValueError, TypeError):
        monthly_cost_toman = 0

    try:
        monthly_cost_eur = max(0.0, float(body.get("monthly_cost_eur") or 0.0))
    except (ValueError, TypeError):
        monthly_cost_eur = 0.0

    currency = str(body.get("currency") or "EUR").strip().upper()
    if currency not in ("EUR", "USD"):
        currency = "EUR"

    raw_due_date = body.get("due_date")
    due_date = None
    if raw_due_date:
        try:
            clean_due = str(raw_due_date).strip()[:10]
            parts = [int(p) for p in clean_due.split("-")]
            if len(parts) == 3:
                due_date = datetime(parts[0], parts[1], parts[2], tzinfo=timezone.utc)
        except Exception as exc:
            logger.warning("Could not parse due_date '%s': %s", raw_due_date, exc)

    notes = body.get("notes")

    async with db_session(request) as session:
        repo = NodeCostRepository(session)
        item = await repo.upsert(
            node_uuid=node_uuid,
            node_id=node_id,
            node_name=node_name,
            provider=provider,
            monthly_cost_toman=monthly_cost_toman,
            monthly_cost_eur=monthly_cost_eur,
            currency=currency,
            due_date=due_date,
            notes=notes,
        )
        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="update_node_cost",
                detail=f"بروزرسانی تنظیمات و هزینه سرور {node_name or node_uuid}: {monthly_cost_toman:,} تومان، ارائه‌دهنده: {provider or '—'}",
            )
        )
        await session.commit()

    await _invalidate_node_caches(request)

    eff_prov_uuid = str(body.get("provider_uuid") or body.get("billing_provider_uuid") or "").strip()
    panel_sync_ok: bool | None = None
    panel_sync_warning: str | None = None
    if due_date and remnawave and hasattr(remnawave, "sync_infra_billing_node"):
        should_sync = bool(eff_prov_uuid)
        if not should_sync and hasattr(remnawave, "get_infra_billing_nodes"):
            try:
                existing_bn = await remnawave.get_infra_billing_nodes()
                if isinstance(existing_bn, list):
                    should_sync = any(
                        str(x.get("nodeUuid") or (x.get("node") or {}).get("uuid") or "") == node_uuid
                        for x in existing_bn
                        if isinstance(x, dict)
                    )
            except Exception:
                should_sync = False
        if should_sync:
            try:
                next_billing_iso = due_date.strftime("%Y-%m-%dT%H:%M:%S.000Z")
                sync_res = await remnawave.sync_infra_billing_node(
                    eff_prov_uuid, node_uuid, next_billing_at=next_billing_iso
                )
                if isinstance(sync_res, tuple) and len(sync_res) >= 2:
                    panel_sync_ok = bool(sync_res[0])
                    if not panel_sync_ok:
                        panel_sync_warning = str(sync_res[1] or "خطا در همگام‌سازی سررسید با پنل")
                        logger.warning("Panel infra-billing sync rejected for %s: %s", node_uuid, panel_sync_warning)
                else:
                    panel_sync_ok = True
            except Exception as sync_exc:
                panel_sync_ok = False
                panel_sync_warning = str(sync_exc)
                logger.warning("Optional panel infra-billing sync skipped for %s: %s", node_uuid, sync_exc)

    bot_obj = request.app.get("bot")
    sf_obj = request.app.get("session_factory")
    if due_date is not None and bot_obj and sf_obj:
        if (due_date.date() - datetime.now(timezone.utc).date()).days <= 4:
            try:
                from bot.services.node_monitor import check_nodes_billing_due_dates
                await check_nodes_billing_due_dates(bot_obj, sf_obj)
            except Exception as exc:
                logger.warning("Immediate node billing due check failed: %s", exc)

    resp_payload: dict[str, Any] = {
        "ok": True,
        "message": "اطلاعات سرور و تنظیمات پنل با موفقیت ثبت شد.",
        "data": {
            "node_uuid": item.node_uuid,
            "monthly_cost_toman": item.monthly_cost_toman,
            "monthly_cost_eur": item.monthly_cost_eur,
            "due_date": item.due_date.strftime("%Y-%m-%d") if item.due_date else None,
            "provider": item.provider,
            **({"panel_updated": True} if panel_payload else {}),
        },
    }
    if panel_sync_ok is not None:
        resp_payload["panel_sync_ok"] = panel_sync_ok
    if panel_sync_warning:
        resp_payload["panel_sync_warning"] = panel_sync_warning
    return web.json_response(resp_payload)


async def post_admin_node_restart(request: web.Request) -> web.Response:
    """Restart a single Remnawave node on admin request."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    node_uuid = str(body.get("node_uuid") or body.get("uuid") or "").strip()
    if not node_uuid:
        return web.json_response({"ok": False, "error": "شناسه نود الزامی است."}, status=400)

    node_name = str(body.get("node_name") or "").strip()
    force_restart = bool(body.get("force_restart", False))
    remnawave = request.app.get("remnawave")
    if not remnawave or not hasattr(remnawave, "restart_node"):
        return web.json_response({"ok": False, "error": "سرویس پنل در دسترس نیست."}, status=503)

    ok_restart, message = await remnawave.restart_node(node_uuid, force_restart=force_restart)
    if not ok_restart:
        return web.json_response({"ok": False, "error": f"خطا در ریستارت سرور: {message}"}, status=502)

    async with db_session(request) as session:
        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="restart_node",
                detail=f"ریستارت سرور {node_name or node_uuid} (force={force_restart})",
            )
        )
        await session.commit()

    await _invalidate_node_caches(request)
    return web.json_response({"ok": True, "message": message})


async def get_admin_node_keygen(request: web.Request) -> web.Response:
    """Generate node pairing secretKey / pubKey via Remnawave /api/keygen."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    remnawave = request.app.get("remnawave")
    if not remnawave or not hasattr(remnawave, "get_node_keygen"):
        return web.json_response({"ok": False, "error": "سرویس پنل در دسترس نیست."}, status=503)
    ok, res = await remnawave.get_node_keygen()
    if not ok:
        return web.json_response({"ok": False, "error": str(res)}, status=502)
    return web.json_response({"ok": True, "keygen": res})


async def post_admin_node_create(request: web.Request) -> web.Response:
    """Create/register a new Remnawave node directly from Admin Mini App."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    name = str(body.get("name") or "").strip()
    address = str(body.get("address") or "").strip()
    if not name or not address:
        return web.json_response({"ok": False, "error": "نام و آدرس IP/دامنه سرور الزامی است."}, status=400)
    try:
        port = int(body.get("port") or 2222)
    except (TypeError, ValueError):
        return web.json_response({"ok": False, "error": "پورت سرور معتبر نیست."}, status=400)
    if port < 1 or port > 65535:
        return web.json_response({"ok": False, "error": "پورت سرور باید بین 1 تا 65535 باشد."}, status=400)

    country_code = str(body.get("country_code") or "XX").strip().upper()[:2] or "XX"
    cfg_profile_uuid = str(body.get("config_profile_uuid") or "").strip()
    raw_inbounds = body.get("active_inbounds") or []
    inbounds = [str(x).strip() for x in raw_inbounds if str(x).strip()] if isinstance(raw_inbounds, list) else []

    payload: dict[str, Any] = {
        "name": name,
        "address": address,
        "port": port,
        "countryCode": country_code,
    }
    if cfg_profile_uuid:
        payload["configProfile"] = {
            "activeConfigProfileUuid": cfg_profile_uuid,
            "activeInbounds": inbounds,
        }

    remnawave = request.app.get("remnawave")
    if not remnawave or not hasattr(remnawave, "create_node"):
        return web.json_response({"ok": False, "error": "سرویس پنل در دسترس نیست."}, status=503)

    ok, res = await remnawave.create_node(payload)
    if not ok:
        return web.json_response({"ok": False, "error": f"خطا در ثبت سرور در پنل: {res}"}, status=502)

    async with db_session(request) as session:
        session.add(AdminLog(admin_id=admin["id"], action="create_node", detail=f"ثبت سرور {name} ({address}:{port})"))
        await session.commit()
    await _invalidate_node_caches(request)
    return web.json_response({"ok": True, "message": f"سرور «{name}» در پنل ایجاد شد.", "node": res})


async def post_admin_node_delete(request: web.Request) -> web.Response:
    """Delete a node from Remnawave panel and clean local caches."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)
    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    node_uuid = str(body.get("node_uuid") or body.get("uuid") or "").strip()
    node_name = str(body.get("node_name") or "").strip()
    if not node_uuid:
        return web.json_response({"ok": False, "error": "شناسه نود الزامی است."}, status=400)

    remnawave = request.app.get("remnawave")
    if not remnawave or not hasattr(remnawave, "delete_node"):
        return web.json_response({"ok": False, "error": "سرویس پنل در دسترس نیست."}, status=503)

    ok, res = await remnawave.delete_node(node_uuid)
    if not ok:
        return web.json_response({"ok": False, "error": f"خطا در حذف سرور: {res}"}, status=502)

    async with db_session(request) as session:
        session.add(AdminLog(admin_id=admin["id"], action="delete_node", detail=f"حذف سرور {node_name or node_uuid}"))
        await session.commit()
    await _invalidate_node_caches(request)
    return web.json_response({"ok": True, "message": "سرور با موفقیت از پنل حذف شد."})


__all__ = [
    "APPSTORE_IDS",
    "GITHUB_REPOS",
    "_CHECKHOST_NODES_CACHE",
    "_build_node_panel_payload",
    "_cc_to_flag",
    "_check_admin",
    "_extract_github_downloads",
    "_fetch_single_github_release",
    "_invalidate_node_caches",
    "_pick_checkhost_nodes",
    "_pick_first",
    "get_admin_github_releases",
    "get_admin_infra_billing",
    "get_admin_infra_providers",
    "get_admin_ssl_health",
    "get_admin_tools_asn_prefixes",
    "get_admin_tools_check_host",
    "post_admin_add_ssl_domain",
    "post_admin_delete_ssl_domain",
    "post_admin_node_cost",
    "post_admin_node_create",
    "post_admin_node_delete",
    "post_admin_node_restart",
    "post_admin_ssl_check",
]
