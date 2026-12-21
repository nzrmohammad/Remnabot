"""Admin System Health, Reconciliation, Audit Logs & Backup Restore API handlers."""
import asyncio
import base64
import binascii
import logging
import os
import tempfile
from pathlib import Path

from aiohttp import web

from bot.db.models import AdminLog
from bot.db.repositories.admin_log_repo import AdminLogRepository
from bot.services.backup_restore import preview_database_backup, restore_database_backup
from bot.services.reconcile import run_reconcile
from bot.services.system_health import collect_system_health
from bot.web.admin_common import _check_admin, db_session, require_admin

logger = logging.getLogger(__name__)
_MAX_BACKUP_UPLOAD_BYTES = 40 * 1024 * 1024


async def get_admin_system_health(request: web.Request) -> web.Response:
    """Return cluster health, latencies, backup state, watchers, and reconciliation mismatches."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    force_refresh = request.query.get("refresh") in ("1", "true")
    remnawave = request.app.get("remnawave")
    cache = request.app.get("cache")
    settings = request.app.get("settings")

    async with db_session(request) as session:
        health = await collect_system_health(
            session,
            remnawave,
            cache=cache,
            settings=settings,
            force_refresh=force_refresh,
        )
    return web.json_response({"ok": True, "health": health})


async def post_admin_reconcile_run(request: web.Request) -> web.Response:
    """Trigger immediate reconciliation sweep from the Admin Health Dashboard."""
    admin = _check_admin(request)
    if not admin:
        return web.json_response({"ok": False, "error": "Forbidden"}, status=403)

    bot = request.app.get("bot")
    session_factory = request.app.get("session_factory")
    remnawave = request.app.get("remnawave")
    if not session_factory:
        return web.json_response({"ok": False, "error": "Database unavailable"}, status=503)

    closed_count = await run_reconcile(bot, session_factory, remnawave=remnawave)
    return web.json_response({
        "ok": True,
        "closed_count": closed_count,
        "message": f"بررسی و آشتی خودکار انجام شد ({closed_count} مورد معلق اصلاح گردید).",
    })


async def get_admin_logs(request: web.Request) -> web.Response:
    """Search and filter AdminLog audit trail with distinct action facets."""
    admin, err = require_admin(request, "logs")
    if err:
        return err

    def _opt_int(raw: str | None) -> int | None:
        s = str(raw or "").strip()
        if s and s.lstrip("-").isdigit():
            return int(s)
        return None

    action = (request.query.get("action") or "").strip() or None
    admin_id = _opt_int(request.query.get("admin_id"))
    target_user_id = _opt_int(request.query.get("target_user_id"))
    query = (request.query.get("q") or "").strip() or None
    limit = max(1, min(100, _opt_int(request.query.get("limit")) or 40))
    offset = max(0, _opt_int(request.query.get("offset")) or 0)

    async with db_session(request) as session:
        rows, total, actions = await AdminLogRepository(session).search_logs(
            action=action,
            admin_id=admin_id,
            target_user_id=target_user_id,
            query=query,
            limit=limit,
            offset=offset,
        )

    return web.json_response({
        "ok": True,
        "total": total,
        "limit": limit,
        "offset": offset,
        "actions": actions,
        "logs": [
            {
                "id": r.id,
                "admin_id": r.admin_id,
                "action": r.action,
                "detail": r.detail or "",
                "target_user_id": r.target_user_id,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    })


async def _extract_uploaded_backup(request: web.Request) -> tuple[Path | None, str | None, bool, web.Response | None]:
    """Read multipart or JSON base64 backup upload safely into a temporary file."""
    content_type = (request.headers.get("Content-Type") or "").lower()
    file_bytes: bytes | None = None
    filename = "backup.json"
    password: str | None = None
    replace_existing = True

    if "application/json" in content_type:
        try:
            body = await request.json()
        except Exception:
            body = None
        if not isinstance(body, dict):
            return None, None, True, web.json_response(
                {"ok": False, "error": "ساختار درخواست نامعتبر است."},
                status=400,
            )
        filename = str(body.get("filename") or "backup.json").strip() or "backup.json"
        raw_pwd = str(body.get("password") or "").strip()
        password = raw_pwd or None
        rep_val = body.get("replace_existing", True)
        if isinstance(rep_val, str):
            replace_existing = rep_val.strip().lower() not in ("0", "false", "no", "off")
        else:
            replace_existing = bool(rep_val)
        raw_b64 = str(body.get("file_b64") or "").strip()
        if not raw_b64:
            return None, None, replace_existing, web.json_response(
                {"ok": False, "error": "فایل پشتیبان انتخاب نشده است."},
                status=400,
            )
        if len(raw_b64) > (_MAX_BACKUP_UPLOAD_BYTES * 4) // 3 + 1024:
            return None, None, replace_existing, web.json_response(
                {"ok": False, "error": "حجم فایل پشتیبان بیش از حد مجاز است (حداکثر 40 MB)."},
                status=400,
            )
        try:
            file_bytes = await asyncio.to_thread(base64.b64decode, raw_b64, validate=True)
        except (binascii.Error, ValueError):
            return None, None, replace_existing, web.json_response(
                {"ok": False, "error": "محتوای فایل بکاپ نامعتبر یا آسیب‌دیده است."},
                status=400,
            )
        if len(file_bytes) > _MAX_BACKUP_UPLOAD_BYTES:
            return None, None, replace_existing, web.json_response(
                {"ok": False, "error": "حجم فایل پشتیبان بیش از حد مجاز است (حداکثر 40 MB)."},
                status=400,
            )
    elif "multipart/" in content_type:
        reader = await request.multipart()
        while True:
            part = await reader.next()
            if part is None:
                break
            if part.name == "file":
                filename = part.filename or "backup.json"
                chunks: list[bytes] = []
                total = 0
                while True:
                    chunk = await part.read_chunk(size=65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > _MAX_BACKUP_UPLOAD_BYTES:
                        return None, None, True, web.json_response(
                            {"ok": False, "error": "حجم فایل پشتیبان بیش از حد مجاز است (حداکثر 40 MB)."},
                            status=400,
                        )
                    chunks.append(chunk)
                file_bytes = b"".join(chunks)
            elif part.name == "password":
                password = (await part.text()).strip() or None
            elif part.name == "replace_existing":
                val = (await part.text()).strip().lower()
                replace_existing = val not in ("0", "false", "no", "off")
    else:
        return None, None, True, web.json_response(
            {"ok": False, "error": "درخواست باید از نوع multipart/form-data یا application/json باشد."},
            status=400,
        )

    if not file_bytes:
        return None, None, replace_existing, web.json_response(
            {"ok": False, "error": "فایل پشتیبان انتخاب نشده است."},
            status=400,
        )

    ext = Path(filename).suffix.lower()
    if ext not in (".json", ".dump", ".zip"):
        return None, None, replace_existing, web.json_response(
            {"ok": False, "error": "فرمت فایل باید .json یا .zip باشد."},
            status=400,
        )

    def _write_temp() -> Path:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tf:
            tf.write(file_bytes)
            return Path(tf.name)

    temp_path = await asyncio.to_thread(_write_temp)
    return temp_path, password, replace_existing, None


async def post_admin_backup_preview(request: web.Request) -> web.Response:
    """Dry-run backup validation returning entity counts and wallet sum without DB mutation."""
    _admin, err = require_admin(request, "superadmin_only")
    if err:
        return err

    temp_path, password, replace_existing, parse_err = await _extract_uploaded_backup(request)
    if parse_err or temp_path is None:
        return parse_err or web.json_response({"ok": False, "error": "Upload error"}, status=400)

    try:
        preview = await preview_database_backup(temp_path, password=password)
        preview["replace_existing"] = replace_existing
        return web.json_response({"ok": True, "preview": preview})
    except Exception as exc:
        logger.warning("Backup dry-run preview failed: %s", exc, exc_info=True)
        return web.json_response(
            {"ok": False, "error": "خطا در خواندن یا رمزگشایی فایل بکاپ. لطفاً فرمت فایل و رمز عبور را بررسی کنید."},
            status=400,
        )
    finally:
        try:
            os.unlink(temp_path)
        except OSError:
            pass


async def post_admin_backup_restore(request: web.Request) -> web.Response:
    """Restore uploaded backup safely with automatic pre-restore snapshot."""
    admin, err = require_admin(request, "superadmin_only")
    if err:
        return err

    temp_path, password, replace_existing, parse_err = await _extract_uploaded_backup(request)
    if parse_err or temp_path is None:
        return parse_err or web.json_response({"ok": False, "error": "Upload error"}, status=400)

    try:
        async with db_session(request) as session:
            stats = await restore_database_backup(
                session,
                temp_path,
                password=password,
                replace_existing=replace_existing,
                create_pre_restore_snapshot=True,
            )
            session.add(
                AdminLog(
                    admin_id=admin["id"],
                    action="backup_restore",
                    detail=f"بازیابی بکاپ از پنل وب (replace={replace_existing}) | کاربران: {stats.get('users', 0)}, سفارشات: {stats.get('orders', 0)}",
                )
            )
            await session.commit()

        cache = request.app.get("cache")
        if cache is not None and hasattr(cache, "clear"):
            try:
                await cache.clear()
            except Exception:
                pass

        return web.json_response({
            "ok": True,
            "stats": stats,
            "message": f"بکاپ با موفقیت بازیابی شد ({stats.get('users', 0)} کاربر، {stats.get('orders', 0)} سفارش).",
        })
    except Exception as exc:
        logger.warning("Admin backup restore failed: %s", exc, exc_info=True)
        return web.json_response(
            {"ok": False, "error": "خطا در بازیابی بکاپ. لطفاً ساختار فایل و رمز عبور آن را بررسی کنید."},
            status=400,
        )
    finally:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
