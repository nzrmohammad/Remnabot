"""Database backup facade, encrypted archival, and automated daily backup loop."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import tempfile
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from bot.common import admin_thread_kwargs
from bot.services.backup_export import (
    _json_serializer,
    _serialize_val,
    _stream_all,
    create_database_backup,
)
from bot.services.backup_restore import (
    _BACKUP_SECTIONS,
    _sync_postgres_sequences,
    _validate_backup_payload,
    restore_database_backup,
)
from bot.services.formatting import now_tz

logger = logging.getLogger(__name__)

BACKUP_HOUR = 1
BACKUP_MINUTE = 30


def _resolve_backup_output_dir(out_dir: str | Path | None = None) -> Path:
    """Resolve and verify writable backup output directory with temp-dir fallback."""
    target_dir = Path(out_dir) if out_dir else Path.cwd() / "backups"
    try:
        target_dir.mkdir(parents=True, exist_ok=True)
        test_file = target_dir / ".write_test"
        test_file.touch()
        test_file.unlink(missing_ok=True)
    except (PermissionError, OSError) as exc:
        logger.warning("Directory %s is not writable (%s), falling back to temp dir", target_dir, exc)
        target_dir = Path(tempfile.gettempdir()) / "backups"
        target_dir.mkdir(parents=True, exist_ok=True)
    return target_dir


def _seconds_until_backup(hour: int = BACKUP_HOUR, minute: int = BACKUP_MINUTE) -> float:
    from bot.config import get_settings

    now = now_tz(get_settings().TIMEZONE)
    target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return max(1.0, (target - now).total_seconds())


def create_encrypted_backup_archive(json_path: Path, password: str | None = None) -> Path | None:
    """Compress JSON dump into an AES-256 ZIP archive when password is set and unlink plaintext JSON."""
    zip_path = json_path.with_suffix(".zip")
    pwd = (password or "").strip()

    if pwd:
        try:
            import pyzipper
            with pyzipper.AESZipFile(
                zip_path,
                "w",
                compression=pyzipper.ZIP_DEFLATED,
                encryption=pyzipper.WZ_AES,
            ) as zf:
                zf.setpassword(pwd.encode("utf-8"))
                zf.write(json_path, arcname=json_path.name)
            try:
                json_path.unlink(missing_ok=True)
            except Exception as exc:
                logger.warning("Could not unlink json_path: %s", exc)
            return zip_path
        except Exception as exc:
            logger.critical("pyzipper encryption failed: %s. Aborting backup to prevent unencrypted plaintext leak.", exc)
            try:
                json_path.unlink(missing_ok=True)
            except Exception:
                pass
            return None

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(json_path, arcname=json_path.name)
    try:
        json_path.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Could not unlink json_path: %s", exc)
    return zip_path


async def auto_backup_loop(bot, session_factory) -> None:
    """Daily automated backup loop sending encrypted database export to admin chat/topic at 01:30 AM."""
    from aiogram.types import FSInputFile

    from bot.config import get_settings
    from bot.db.repositories.app_setting_repo import AppSettingRepository
    from bot.services.app_settings import get_store_settings

    logger.info("Starting auto database backup loop (target: %02d:%02d)", BACKUP_HOUR, BACKUP_MINUTE)
    while True:
        wait = _seconds_until_backup(BACKUP_HOUR, BACKUP_MINUTE)
        logger.info("Auto database backup scheduled in %.0f s (at %02d:%02d)", wait, BACKUP_HOUR, BACKUP_MINUTE)
        await asyncio.sleep(wait)
        try:
            settings = get_settings()
            admin_chat_id = settings.ADMIN_CHAT_ID
            if not admin_chat_id:
                await asyncio.sleep(120)
                continue

            async with session_factory() as session:
                backup_pwd = (getattr(settings, "BACKUP_PASSWORD", "") or os.environ.get("BACKUP_PASSWORD", "") or "").strip()
                if not backup_pwd:
                    logger.critical(
                        "Automated database backup skipped: BACKUP_PASSWORD is not set. "
                        "Refusing to create backup with predictable/default encryption keys."
                    )
                    store = await get_store_settings(session)
                    thread_kwargs = admin_thread_kwargs(store, settings, kind="alerts")
                    try:
                        await bot.send_message(
                            chat_id=admin_chat_id,
                            text=(
                                "⚠️ <b>هشدار امنیتی سیستم بکاپ خودکار</b>\n\n"
                                "متغیر <code>BACKUP_PASSWORD</code> در فایل <code>.env</code> مقداردهی نشده است. "
                                "جهت جلوگیری از نشت داده‌های حساس دیتابیس (API Keys، کلیدها و اطلاعات مالی)، ایجاد نسخه پشتیبان خودکار تا زمان تنظیم رمز متوقف شد.\n\n"
                                "👉 لطفاً یک رمز عبور قوی در متغیر <code>BACKUP_PASSWORD</code> در <code>.env</code> قرار دهید."
                            ),
                            **thread_kwargs,
                        )
                    except Exception as alert_err:
                        logger.warning("Failed alerting admin about missing BACKUP_PASSWORD: %s", alert_err)
                    continue

                backup_path = await create_database_backup(session, password=backup_pwd, require_password=True)
                if not backup_path or not backup_path.is_file():
                    logger.error("Failed to generate encrypted backup archive.")
                    continue

                store = await get_store_settings(session)
                thread_kwargs = admin_thread_kwargs(store, settings, kind="backups") or admin_thread_kwargs(
                    store, settings, kind="alerts"
                )
                app_repo = AppSettingRepository(session)
                prev_backup_record = await app_repo.get("last_admin_backup_msg_record")
                if prev_backup_record:
                    try:
                        prev_data = json.loads(prev_backup_record)
                        prev_cid, prev_mid = prev_data.get("chat_id"), prev_data.get("message_id")
                        if prev_cid and prev_mid:
                            await bot.delete_message(chat_id=prev_cid, message_id=prev_mid)
                            logger.info("Deleted previous backup message %s in chat %s", prev_mid, prev_cid)
                    except Exception as del_err:
                        logger.debug("Could not delete previous backup message: %s", del_err)

                backup_time_str = now_tz(getattr(settings, "TIMEZONE", "Asia/Tehran")).strftime("%Y-%m-%d %H:%M:%S")
                caption = (
                    "💾 <b>نسخه پشتیبان خودکار دیتابیس (ساعت 01:30 بامداد)</b>\n\n"
                    f"📅 تاریخ: <code>{backup_time_str}</code>\n"
                    f"🔐 وضعیت رمزگذاری: <b>{'رمزدار (AES-256)' if backup_pwd else 'فشرده‌سازی استاندارد'}</b>\n"
                    "📦 فایل شامل نسخه پشتیبان جداول ضروری (کاربران، کیف پول، سفارشات، سرویس‌ها، کدهای تخفیف، تنظیمات) می‌باشد."
                )
                sent_msg = await bot.send_document(
                    chat_id=admin_chat_id,
                    document=FSInputFile(backup_path, filename=backup_path.name),
                    caption=caption,
                    **thread_kwargs,
                )
                if sent_msg and getattr(sent_msg, "message_id", None):
                    await app_repo.set(
                        "last_admin_backup_msg_record",
                        json.dumps({"chat_id": admin_chat_id, "message_id": sent_msg.message_id}),
                    )
                    await session.commit()

                logger.info("Auto database backup delivered to %s (topic: %s)", admin_chat_id, thread_kwargs.get("message_thread_id"))
                try:
                    from bot.services.panel_snapshot import record_subsystem_heartbeat
                    await record_subsystem_heartbeat(
                        getattr(bot, "cache", None), "auto_backup", status="ok", detail=backup_path.name
                    )
                except Exception:
                    pass

                try:
                    now_ts = datetime.now(timezone.utc).timestamp()
                    retention_secs = 7 * 86400
                    for folder, glob_pat in ((Path("backups"), "remnabot_backup_*"), (Path("data/receipts"), "receipt_*")):
                        if folder.exists():
                            for old_f in folder.glob(glob_pat):
                                if old_f.is_file() and (now_ts - old_f.stat().st_mtime) > retention_secs:
                                    old_f.unlink(missing_ok=True)
                                    logger.info("Purged expired local file: %s", old_f.name)
                except Exception as clean_err:
                    logger.warning("Error cleaning expired backups: %s", clean_err)
        except Exception as exc:
            logger.exception("Failed to execute scheduled database backup: %s", exc)
        await asyncio.sleep(120)


__all__ = [
    "BACKUP_HOUR",
    "BACKUP_MINUTE",
    "_BACKUP_SECTIONS",
    "_json_serializer",
    "_resolve_backup_output_dir",
    "_seconds_until_backup",
    "_serialize_val",
    "_stream_all",
    "_sync_postgres_sequences",
    "_validate_backup_payload",
    "auto_backup_loop",
    "create_database_backup",
    "create_encrypted_backup_archive",
    "restore_database_backup",
]
