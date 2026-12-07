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


async def _send_and_rotate_backup(
    bot,
    app_repo,
    backup_path: Path,
    chat_id: int | str,
    caption: str,
    *,
    history_key: str,
    keep_count: int = 5,
    extra_kwargs: dict | None = None,
) -> None:
    """Send encrypted backup to Telegram chat and retain a rolling window of recent messages."""
    from aiogram.types import FSInputFile

    kwargs = dict(extra_kwargs or {})
    records: list[dict] = []
    raw_hist = await app_repo.get(history_key)
    if raw_hist:
        try:
            parsed = json.loads(raw_hist)
            if isinstance(parsed, list):
                records = [r for r in parsed if isinstance(r, dict)]
        except Exception:
            records = []
    if not records and history_key == "admin_backup_msg_history":
        legacy_raw = await app_repo.get("last_admin_backup_msg_record")
        if legacy_raw:
            try:
                legacy = json.loads(legacy_raw)
                if isinstance(legacy, dict) and legacy.get("message_id"):
                    records.append(legacy)
            except Exception:
                pass

    sent_msg = await bot.send_document(
        chat_id=chat_id,
        document=FSInputFile(backup_path, filename=backup_path.name),
        caption=caption,
        **kwargs,
    )
    if sent_msg and getattr(sent_msg, "message_id", None):
        records.append({"chat_id": chat_id, "message_id": sent_msg.message_id})
        max_keep = max(1, min(20, int(keep_count or 5)))
        while len(records) > max_keep:
            oldest = records.pop(0)
            old_cid, old_mid = oldest.get("chat_id"), oldest.get("message_id")
            if old_cid and old_mid:
                try:
                    await bot.delete_message(chat_id=old_cid, message_id=old_mid)
                except Exception:
                    pass
        await app_repo.set(history_key, json.dumps(records))
        if history_key == "admin_backup_msg_history":
            await app_repo.set("last_admin_backup_msg_record", json.dumps(records[-1]))


async def auto_backup_loop(bot, session_factory) -> None:
    """Daily automated backup loop sending encrypted database export to admin chat/topic at 01:30 AM."""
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
                keep_cnt = int(getattr(store, "backup_telegram_keep_count", 5) or 5)

                backup_time_str = now_tz(getattr(settings, "TIMEZONE", "Asia/Tehran")).strftime("%Y-%m-%d %H:%M:%S")
                caption = (
                    "💾 <b>نسخه پشتیبان خودکار دیتابیس (ساعت 01:30 بامداد)</b>\n\n"
                    f"📅 تاریخ: <code>{backup_time_str}</code>\n"
                    f"🔐 وضعیت رمزگذاری: <b>{'رمزدار (AES-256)' if backup_pwd else 'فشرده‌سازی استاندارد'}</b>\n"
                    "📦 فایل شامل نسخه پشتیبان جداول ضروری (کاربران، کیف پول، سفارشات، سرویس‌ها، کدهای تخفیف، تنظیمات) می‌باشد."
                )
                await _send_and_rotate_backup(
                    bot,
                    app_repo,
                    backup_path,
                    admin_chat_id,
                    caption,
                    history_key="admin_backup_msg_history",
                    keep_count=keep_cnt,
                    extra_kwargs=thread_kwargs,
                )

                sec_channel = str(getattr(store, "secondary_backup_channel", "") or "").strip()
                if sec_channel:
                    sec_target: int | str = (
                        int(sec_channel)
                        if sec_channel.lstrip("-").isdigit()
                        else (sec_channel if sec_channel.startswith("@") else f"@{sec_channel}")
                    )
                    try:
                        await _send_and_rotate_backup(
                            bot,
                            app_repo,
                            backup_path,
                            sec_target,
                            caption,
                            history_key="secondary_backup_msg_history",
                            keep_count=keep_cnt,
                        )
                    except Exception as sec_err:
                        logger.warning("Failed sending backup to secondary channel %s: %s", sec_target, sec_err)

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
    "_send_and_rotate_backup",
    "_validate_backup_payload",
    "auto_backup_loop",
    "create_database_backup",
    "create_encrypted_backup_archive",
    "restore_database_backup",
]
