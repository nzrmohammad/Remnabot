"""Admin Services, Plans, and Coupons Management API endpoints."""
import logging
from datetime import datetime, timedelta, timezone

# Bot instance resolved dynamically from request.app["bot"]
from aiohttp import web
from sqlalchemy import func, or_, select

from bot.db.models import (
    AdminLog,
    Coupon,
    Service,
)
from bot.db.repositories.coupon_repo import CouponRepository
from bot.db.repositories.service_repo import SERVICE_ORDER_BY
from bot.db.repositories.user_repo import UserRepository
from bot.services.app_settings import get_store_settings
from bot.services.promotions import get_active_flash_sale
from bot.web.admin_common import _check_admin, db_session

logger = logging.getLogger(__name__)

try:
    import jdatetime
except ImportError:
    jdatetime = None


def _parse_bool(val: object, default: bool = True) -> bool:
    if val is None:
        return default
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    return str(val).strip().lower() in {"1", "true", "yes", "on"}


def _parse_int_id(raw_val: object, missing_msg: str = "شناسه الزامی است.", invalid_msg: str = "شناسه نامعتبر است.") -> tuple[int | None, web.Response | None]:
    if raw_val is None or raw_val == "":
        return None, web.json_response({"ok": False, "error": missing_msg}, status=400)
    if isinstance(raw_val, bool):
        return None, web.json_response({"ok": False, "error": invalid_msg}, status=400)
    try:
        val = int(raw_val)
    except (ValueError, TypeError):
        return None, web.json_response({"ok": False, "error": invalid_msg}, status=400)
    if val <= 0:
        return None, web.json_response({"ok": False, "error": invalid_msg}, status=400)
    return val, None


async def _invalidate_plans_cache(request: web.Request) -> None:
    """Clear node overview, squad, and user dashboard caches after plan mutations."""
    cache = request.app.get("cache")
    if cache and hasattr(cache, "delete"):
        await cache.delete("tma:cluster:nodes_overview")
        await cache.delete("tma:squad")
        await cache.delete("tma:user")


async def get_admin_plans(request: web.Request) -> web.Response:
    """List all subscription plans/services."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    squad_name_map: dict[str, str] = {}
    cache = request.app.get("cache")
    raw_squads: list = []
    try:
        if cache and hasattr(cache, "get"):
            cached_sq = await cache.get("tma:cluster:internal_squads")
            if isinstance(cached_sq, list):
                raw_squads = cached_sq
        if not raw_squads:
            remnawave = request.app.get("remnawave")
            if remnawave and hasattr(remnawave, "get_internal_squads"):
                raw_squads = await remnawave.get_internal_squads() or []
                if raw_squads and cache and hasattr(cache, "set"):
                    await cache.set("tma:cluster:internal_squads", raw_squads, ttl_seconds=120)
        for sq in raw_squads:
            if isinstance(sq, dict):
                uid = str(sq.get("uuid") or sq.get("id") or "").strip().lower()
                sq_name = str(sq.get("name") or "").strip()
                if uid and sq_name:
                    squad_name_map[uid] = sq_name
    except Exception as exc:
        logger.debug("Could not resolve internal squad names in get_admin_plans: %s", exc)

    flash_sale = None
    async with db_session(request) as session:
        try:
            result = await session.execute(select(Service).order_by(*SERVICE_ORDER_BY))
            services = result.scalars().all()
        except Exception as exc:
            await session.rollback()
            logger.warning("Error loading plans in get_admin_plans: %s", exc)
            services = []
        try:
            store_settings = await get_store_settings(session)
            flash_info = get_active_flash_sale(store_settings)
            if flash_info.get("active"):
                flash_sale = flash_info
        except Exception as exc:
            logger.debug("Could not load flash_sale summary in get_admin_plans: %s", exc)
        plans = [
            {
                "id": s.id,
                "name": s.name,
                "price": s.price,
                "duration_days": s.duration_days,
                "traffic_gb": s.traffic_gb,
                "description": s.description or "",
                "is_active": s.is_active,
                "hwid_limit": s.hwid_limit or 0,
                "badge": s.badge or "",
                "max_purchases": s.max_purchases,
                "purchases_count": s.purchases_count or 0,
                "squad_uuid": s.squad_uuid or "",
                "squad_name": squad_name_map.get(str(s.squad_uuid or "").strip().lower(), ""),
                "sort_order": s.sort_order or 0,
            }
            for s in services
        ]
    return web.json_response({"ok": True, "plans": plans, "flash_sale": flash_sale})


async def get_admin_remnawave_squads(request: web.Request) -> web.Response:
    """Fetch all internal squads from Remnawave panel."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    remnawave = request.app.get("remnawave")
    if not remnawave:
        return web.json_response({"ok": False, "error": "ارتباط با پنل رمناویو برقرار نیست"}, status=503)

    try:
        raw_squads = await remnawave.get_internal_squads()
        squads = []
        for s in (raw_squads or []):
            uuid = s.get("uuid") or s.get("id")
            name = s.get("name") or uuid
            if uuid:
                squads.append({"uuid": str(uuid), "name": str(name)})
        return web.json_response({"ok": True, "squads": squads})
    except Exception as exc:
        from bot.services.error_reporter import attach_request_error

        logger.exception("Failed to fetch internal squads from Remnawave: %s", exc)
        attach_request_error(request, exc, note="remnawave.get_internal_squads")
        return web.json_response({"ok": False, "error": "خطا در دریافت لیست اسکوادها از پنل"}, status=500)


async def post_admin_plan_save(request: web.Request) -> web.Response:
    """Create or update a subscription plan."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    plan_id = body.get("id")
    name = str(body.get("name") or "").strip()
    if not name:
        return web.json_response({"ok": False, "error": "نام پلن الزامی است."}, status=400)

    try:
        price = int(body.get("price", 0))
        traffic_gb = int(body.get("traffic_gb", 0))
        duration_days = int(body.get("duration_days", 0))
        hwid_limit = int(body.get("hwid_limit", 0)) if body.get("hwid_limit") not in (None, "", 0) else None
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "مقادیر عددی نامعتبر هستند."}, status=400)
    if price < 0 or traffic_gb < 0 or duration_days < 0 or (hwid_limit is not None and hwid_limit < 0):
        return web.json_response({"ok": False, "error": "مقادیر عددی نمی‌توانند منفی باشند."}, status=400)

    raw_max = body.get("max_purchases")
    max_purchases = None
    if raw_max is not None and str(raw_max).strip() != "":
        try:
            val = int(raw_max)
            if val > 0:
                max_purchases = val
        except (ValueError, TypeError):
            pass

    description = str(body.get("description") or "").strip() or None
    badge = str(body.get("badge") or "").strip() or None
    is_active = _parse_bool(body.get("is_active"), True)
    squad_uuid = str(body.get("squad_uuid") or "").strip() or None
    if not squad_uuid:
        return web.json_response({"ok": False, "error": "انتخاب اسکواد (دسته سرور) برای بسته الزامی است."}, status=400)

    raw_sort_order = body.get("sort_order")
    sort_order: int | None = None
    if raw_sort_order is not None and str(raw_sort_order).strip() != "":
        try:
            sort_order = max(0, int(raw_sort_order))
        except (ValueError, TypeError):
            return web.json_response({"ok": False, "error": "ترتیب نمایش نامعتبر است."}, status=400)

    parsed_plan_id = None
    if plan_id not in (None, ""):
        parsed_plan_id, err_resp = _parse_int_id(plan_id, invalid_msg="شناسه پلن نامعتبر است.")
        if err_resp:
            return err_resp

    async with db_session(request) as session:
        if parsed_plan_id:
            service = await session.get(Service, parsed_plan_id)
            if not service:
                return web.json_response({"ok": False, "error": "پلن مورد نظر یافت نشد."}, status=404)
            service.name = name
            service.price = price
            service.traffic_gb = traffic_gb
            service.duration_days = duration_days
            service.description = description
            service.badge = badge
            service.is_active = is_active
            service.hwid_limit = hwid_limit
            service.max_purchases = max_purchases
            service.squad_uuid = squad_uuid
            if sort_order is not None:
                service.sort_order = sort_order
            msg = "پلن با موفقیت ویرایش شد."
        else:
            if sort_order is None:
                max_sort = await session.scalar(select(func.coalesce(func.max(Service.sort_order), 0)))
                sort_order = (int(max_sort) + 1) if max_sort and int(max_sort) > 0 else 0
            service = Service(
                name=name,
                price=price,
                traffic_gb=traffic_gb,
                duration_days=duration_days,
                description=description,
                badge=badge,
                is_active=is_active,
                hwid_limit=hwid_limit,
                max_purchases=max_purchases,
                squad_uuid=squad_uuid,
                sort_order=sort_order,
                purchases_count=0,
            )
            session.add(service)
            msg = "پلن جدید با موفقیت ایجاد شد."

        session.add(AdminLog(admin_id=admin["id"], action="save_plan", detail=f"{name} ({price:,} تومان)"))
        await session.commit()
        saved_id = service.id
        saved_sort_order = service.sort_order or 0

    await _invalidate_plans_cache(request)

    return web.json_response({
        "ok": True,
        "message": msg,
        "plan": {"id": saved_id, "sort_order": saved_sort_order},
    })


async def post_admin_plan_reorder(request: web.Request) -> web.Response:
    """Persist display sort order of subscription plans for Admin & Store listings."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    raw_ids = body.get("plan_ids")
    if not isinstance(raw_ids, list) or not raw_ids:
        return web.json_response({"ok": False, "error": "لیست ترتیب پلن‌ها الزامی است."}, status=400)

    seen_ids: set[int] = set()
    ordered_ids: list[int] = []
    for raw_id in raw_ids:
        try:
            pid = int(raw_id)
        except (ValueError, TypeError):
            return web.json_response({"ok": False, "error": "شناسه پلن نامعتبر است."}, status=400)
        if pid not in seen_ids:
            seen_ids.add(pid)
            ordered_ids.append(pid)

    async with db_session(request) as session:
        result = await session.execute(select(Service).order_by(*SERVICE_ORDER_BY))
        services = list(result.scalars().all())
        by_id = {s.id: s for s in services}

        valid_ids = [pid for pid in ordered_ids if pid in by_id]
        if not valid_ids:
            return web.json_response({"ok": False, "error": "پلن معتبری برای مرتب‌سازی یافت نشد."}, status=404)

        valid_set = set(valid_ids)
        final_sequence = [by_id[pid] for pid in valid_ids] + [s for s in services if s.id not in valid_set]
        for idx, svc in enumerate(final_sequence, start=1):
            svc.sort_order = idx

        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="reorder_plans",
                detail=f"تغییر ترتیب نمایش {len(final_sequence)} پلن",
            )
        )
        await session.commit()

    await _invalidate_plans_cache(request)

    return web.json_response({
        "ok": True,
        "message": "ترتیب نمایش پلن‌ها ذخیره شد.",
        "order": [s.id for s in final_sequence],
    })


async def post_admin_plan_toggle(request: web.Request) -> web.Response:
    """Toggle active status of a plan."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    plan_id, err_resp = _parse_int_id(body.get("id"), "شناسه پلن الزامی است.", "شناسه پلن نامعتبر است.")
    if err_resp:
        return err_resp

    async with db_session(request) as session:
        service = await session.get(Service, plan_id)
        if not service:
            return web.json_response({"ok": False, "error": "پلن یافت نشد."}, status=404)

        service.is_active = bool(body.get("is_active", not service.is_active))
        await session.commit()

    await _invalidate_plans_cache(request)

    return web.json_response({"ok": True, "is_active": service.is_active, "message": "وضعیت پلن تغییر یافت."})


def _matches_plan_category(service: Service, category: str) -> bool:
    """Match service record against store plan category ('full', 'traffic', 'time', 'all')."""
    if category == "all":
        return True
    badge = str(service.badge or "").strip().lower()
    dur = int(service.duration_days or 0)
    traf = int(service.traffic_gb or 0)
    is_traffic = (badge == "traffic" or (dur == 0 and traf > 0)) and badge != "time"
    is_time = not is_traffic and (badge == "time" or (traf == 0 and dur > 0 and badge != "traffic"))
    if category == "traffic":
        return is_traffic
    if category == "time":
        return is_time
    return not is_traffic and not is_time


async def post_admin_plans_bulk_toggle(request: web.Request) -> web.Response:
    """Batch enable or disable plans matching category ('full', 'traffic', 'time', 'all')."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    if "is_active" not in body:
        return web.json_response({"ok": False, "error": "وضعیت هدف الزامی است."}, status=400)
    target_active = _parse_bool(body.get("is_active"), default=True)
    category = str(body.get("category") or "all").strip().lower()
    if category not in ("all", "full", "traffic", "time"):
        return web.json_response({"ok": False, "error": "دسته‌بندی نامعتبر است."}, status=400)

    async with db_session(request) as session:
        services = list((await session.execute(select(Service))).scalars().all())
        matched = [s for s in services if _matches_plan_category(s, category)]
        if not matched:
            return web.json_response({"ok": False, "error": "هیچ سرویسی در این دسته یافت نشد."}, status=404)

        changed = 0
        for s in matched:
            if bool(s.is_active) != target_active:
                s.is_active = target_active
                changed += 1

        action_label = "فعال‌سازی" if target_active else "غیرفعال‌سازی"
        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="bulk_toggle_plans",
                detail=f"{action_label} گروهی {len(matched)} سرویس در دسته {category}",
            )
        )
        await session.commit()

    await _invalidate_plans_cache(request)
    return web.json_response({
        "ok": True,
        "updated_count": len(matched),
        "changed_count": changed,
        "is_active": target_active,
        "message": f"{action_label} {len(matched)} سرویس با موفقیت انجام شد.",
    })


async def post_admin_plan_delete(request: web.Request) -> web.Response:
    """Delete a plan."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    plan_id, err_resp = _parse_int_id(body.get("id"), "شناسه پلن الزامی است.", "شناسه پلن نامعتبر است.")
    if err_resp:
        return err_resp

    async with db_session(request) as session:
        service = await session.get(Service, plan_id)
        if not service:
            return web.json_response({"ok": False, "error": "پلن یافت نشد."}, status=404)

        await session.delete(service)
        session.add(AdminLog(admin_id=admin["id"], action="delete_plan", detail=f"حذف پلن #{plan_id}: {service.name}"))
        await session.commit()

    await _invalidate_plans_cache(request)

    return web.json_response({"ok": True, "message": "پلن با موفقیت حذف شد."})


async def get_admin_coupons(request: web.Request) -> web.Response:
    """List all discount coupons."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    async with db_session(request) as session:
        now_utc = datetime.now(timezone.utc)
        result = await session.execute(
            select(Coupon)
            .where(or_(Coupon.expires_at.is_(None), Coupon.expires_at > now_utc))
            .order_by(Coupon.id.desc())
        )
        coupons = result.scalars().all()
        data = []
        for c in coupons:
            if c.expires_at:
                exp = c.expires_at if c.expires_at.tzinfo else c.expires_at.replace(tzinfo=timezone.utc)
                if exp <= now_utc:
                    continue
            jalali_exp = None
            if c.expires_at and jdatetime:
                try:
                    pj = jdatetime.datetime.fromgregorian(datetime=c.expires_at)
                    jalali_exp = f"{pj.year}/{pj.month:02d}/{pj.day:02d}"
                except Exception:
                    pass
            data.append({
                "id": c.id,
                "code": c.code,
                "discount_percent": c.discount_percent,
                "discount_amount": c.discount_amount,
                "max_uses": c.max_uses,
                "used_count": c.used_count,
                "expires_at": c.expires_at.strftime("%Y-%m-%d") if c.expires_at else None,
                "expires_at_jalali": jalali_exp,
                "is_active": c.is_active,
            })
    return web.json_response({"ok": True, "coupons": data})


async def post_admin_coupon_save(request: web.Request) -> web.Response:
    """Create a new discount coupon."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    code = str(body.get("code") or "").strip().upper()
    if not code:
        return web.json_response({"ok": False, "error": "کد تخفیف الزامی است."}, status=400)

    try:
        percent = int(body.get("discount_percent", 0))
        amount = int(body.get("discount_amount", 0))
        max_uses = int(body.get("max_uses", 0))
        expires_days = int(body.get("expires_days", 0))
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "مقادیر عددی نامعتبر هستند."}, status=400)

    if percent < 0 or percent > 100 or amount < 0 or max_uses < 0 or expires_days < 0:
        return web.json_response({"ok": False, "error": "مقادیر درصد (0 تا 100)، مبلغ یا سقف استفاده نامعتبر است."}, status=400)

    if percent <= 0 and amount <= 0:
        return web.json_response({"ok": False, "error": "درصد تخفیف یا مبلغ تخفیف باید مشخص باشد."}, status=400)

    expires_at = datetime.now(timezone.utc) + timedelta(days=expires_days) if expires_days > 0 else None
    is_active = _parse_bool(body.get("is_active"), True)

    async with db_session(request) as session:
        existing = await session.execute(select(Coupon).where(Coupon.code == code))
        if existing.scalar_one_or_none():
            return web.json_response({"ok": False, "error": "کد تخفیف با این نام از قبل وجود دارد."}, status=400)

        coupon = Coupon(
            code=code,
            kind="discount",
            discount_percent=percent,
            discount_amount=amount,
            max_uses=max_uses,
            expires_at=expires_at,
            is_active=is_active,
        )
        session.add(coupon)
        session.add(AdminLog(admin_id=admin["id"], action="create_coupon", detail=f"ساخت کوپن {code} ({percent}%)"))
        await session.commit()

    return web.json_response({"ok": True, "message": f"کد تخفیف {code} با موفقیت ساخته شد."})


async def post_admin_coupon_toggle(request: web.Request) -> web.Response:
    """Toggle active status of a coupon."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    coupon_id, err_resp = _parse_int_id(body.get("id"), "شناسه کوپن الزامی است.", "شناسه کوپن نامعتبر است.")
    if err_resp:
        return err_resp

    async with db_session(request) as session:
        coupon = await session.get(Coupon, coupon_id)
        if not coupon:
            return web.json_response({"ok": False, "error": "کوپن یافت نشد."}, status=404)

        coupon.is_active = bool(body.get("is_active", not coupon.is_active))
        await session.commit()

    return web.json_response({"ok": True, "is_active": coupon.is_active, "message": "وضعیت کوپن تغییر یافت."})


async def post_admin_coupon_delete(request: web.Request) -> web.Response:
    """Delete a coupon."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        body = {}
    if not isinstance(body, dict):
        body = {}

    coupon_id, err_resp = _parse_int_id(body.get("id"), "شناسه کوپن الزامی است.", "شناسه کوپن نامعتبر است.")
    if err_resp:
        return err_resp

    async with db_session(request) as session:
        coupon = await session.get(Coupon, coupon_id)
        if not coupon:
            return web.json_response({"ok": False, "error": "کوپن یافت نشد."}, status=404)

        await session.delete(coupon)
        session.add(AdminLog(admin_id=admin["id"], action="delete_coupon", detail=f"حذف کوپن {coupon.code}"))
        await session.commit()

    return web.json_response({"ok": True, "message": "کد تخفیف با موفقیت حذف شد."})


async def get_admin_coupon_usages(request: web.Request) -> web.Response:
    """Get list of users who redeemed a specific coupon."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    coupon_id_raw = request.match_info.get("id") or request.query.get("id")
    try:
        coupon_id = int(coupon_id_raw)
    except (TypeError, ValueError):
        return web.json_response({"ok": False, "error": "شناسه کوپن نامعتبر است."}, status=400)

    try:
        async with db_session(request) as session:
            coupon_repo = CouponRepository(session)
            user_repo = UserRepository(session)
            coupon = await coupon_repo.get_by_id(coupon_id)
            if not coupon:
                return web.json_response({"ok": False, "error": "کد تخفیف یافت نشد."}, status=404)

            usages = await coupon_repo.get_usages(coupon_id)
            items = []
            for u in usages:
                user = await user_repo.get_by_telegram_id(u.telegram_id)
                items.append({
                    "id": u.id,
                    "telegram_id": u.telegram_id,
                    "username": user.username if user else None,
                    "full_name": getattr(user, "full_name", None),
                    "order_id": u.order_id,
                    "discount_applied": u.discount_applied or 0,
                    "created_at": u.created_at.isoformat() if u.created_at else None,
                })

            return web.json_response({
                "ok": True,
                "coupon": {
                    "id": coupon.id,
                    "code": coupon.code,
                    "discount_percent": coupon.discount_percent,
                    "discount_amount": coupon.discount_amount,
                    "used_count": coupon.used_count,
                    "max_uses": coupon.max_uses,
                },
                "usages": items,
            })
    except Exception as exc:
        logger.exception("Error in get_admin_coupon_usages: %s", exc)
        return web.json_response({"ok": False, "error": "خطا در دریافت لیست استفاده‌کنندگان"}, status=500)


async def post_admin_batch_vouchers(request: web.Request) -> web.Response:
    """Batch generate credit / gift voucher codes."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    try:
        body = await request.json()
    except Exception:
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)
    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "Invalid JSON"}, status=400)

    if not isinstance(body, dict):
        return web.json_response({"ok": False, "error": "فرمت داده نامعتبر است."}, status=400)

    try:
        amount = int(body.get("amount") or 0)
        count = int(body.get("count") or 1)
        max_uses = int(body.get("max_uses") or 1)
        expire_days = int(body.get("expire_days") or 0)
    except (ValueError, TypeError):
        return web.json_response({"ok": False, "error": "مقادیر عددی ارسالی نامعتبر است."}, status=400)

    prefix = str(body.get("prefix") or "GIFT-").strip().upper()

    if amount <= 0:
        return web.json_response({"ok": False, "error": "مبلغ اعتبار کارت شارژ باید بیشتر از صفر باشد."}, status=400)
    if count <= 0 or count > 500:
        return web.json_response({"ok": False, "error": "تعداد کدهای درخواستی باید بین 1 تا 500 باشد."}, status=400)
    if max_uses <= 0:
        return web.json_response({"ok": False, "error": "سقف استفاده از هر کد باید حداقل 1 باشد."}, status=400)
    if expire_days < 0:
        expire_days = 0

    expires_at = None
    if expire_days > 0:
        expires_at = datetime.now(timezone.utc) + timedelta(days=expire_days)

    async with db_session(request) as session:
        coupon_repo = CouponRepository(session)
        codes = await coupon_repo.batch_generate_vouchers(
            count=count,
            amount=amount,
            prefix=prefix,
            max_uses=max_uses,
            expires_at=expires_at,
        )
        session.add(
            AdminLog(
                admin_id=admin["id"],
                action="batch_vouchers",
                detail=f"تولید {len(codes)} کارت شارژ به مبلغ هر کدام {amount:,} تومان با پیشوند {prefix}",
            )
        )
        await session.commit()

        return web.json_response({
            "ok": True,
            "count": len(codes),
            "amount": amount,
            "codes": codes,
            "message": f"{len(codes)} کارت شارژ با موفقیت تولید شد.",
        })
