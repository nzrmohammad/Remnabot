---
title: متغیرهای محیطی (.env)
description: مرجع متغیرهای اصلی و اختیاری در فایل .env پروژه Remnabot
---

تمام تنظیمات زیر از فایل `.env` در ریشه پروژه خوانده می‌شوند. پس از هر تغییر در `.env`، سرویس ربات را با `docker compose up -d bot` ری‌استارت کنید.

## متغیرهای ضروری

| متغیر | توضیح |
| :--- | :--- |
| `BOT_TOKEN` | توکن دریافت‌شده از `@BotFather` |
| `ADMIN_IDS` | شناسه تلگرام ادمین(ها) — تکی، با کاما (`111, 222`) یا آرایه JSON |
| `ADMIN_CHAT_ID` | شناسه سوپرگروه/کانال ادمین (با `-100` شروع می‌شود) |
| `REMNAWAVE_BASE_URL` | آدرس پنل Remnawave بدون اسلش انتهایی |
| `REMNAWAVE_TOKEN` | توکن API ساخته‌شده در پنل Remnawave |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | مشخصات PostgreSQL در Docker Compose |
| `DATABASE_URL` | رشته اتصال `postgresql+asyncpg://...` |
| `REDIS_PASSWORD` / `REDIS_URL` | رمز و آدرس اتصال Redis برای FSM و FastCache |
| `BACKUP_PASSWORD` | رمز AES برای بک‌آپ‌های روزانه رمزنگاری‌شده |

## مینی‌اپ و حالت دریافت آپدیت‌ها

| متغیر | پیش‌فرض | توضیح |
| :--- | :--- | :--- |
| `WEB_APP_URL` | خالی | آدرس HTTPS عمومی مینی‌اپ |
| `WEB_HOST` | `127.0.0.1` | در Dockerfile روی `0.0.0.0` تنظیم شده |
| `BOT_UPDATE_MODE` | `polling` | `polling` یا `webhook` |
| `TELEGRAM_WEBHOOK_PATH` | `/webhook/telegram` | مسیر دریافت آپدیت‌های تلگرام در حالت وبهوک |
| `TELEGRAM_WEBHOOK_URL` | `WEB_APP_URL + path` | آدرس کامل وبهوک تلگرام (اختیاری) |
| `TELEGRAM_WEBHOOK_SECRET` | مشتق خودکار | توکن هدر `X-Telegram-Bot-Api-Secret-Token` |
| `TELEGRAM_WEBHOOK_DROP_PENDING` | `false` | حذف آپدیت‌های صف هنگام استارت |

## وبهوک Remnawave و لاگ‌گذاری

| متغیر | پیش‌فرض | توضیح |
| :--- | :--- | :--- |
| `REMNAWAVE_WEBHOOK_ENABLED` | `false` | فعال‌سازی دریافت رویدادهای لحظه‌ای از پنل |
| `REMNAWAVE_WEBHOOK_PATH` | `/api/webhooks/remnawave` | مسیر وبهوک پنل |
| `REMNAWAVE_WEBHOOK_SECRET` | خالی | مطابق با `WEBHOOK_SECRET_HEADER` در پنل |
| `TIMEZONE` | `Asia/Tehran` | منطقه زمانی گزارش‌ها و تاریخ‌ها |
| `LOG_LEVEL` | `INFO` | سطح لاگ (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `LOG_FILE` | خالی | مسیر اختیاری فایل لاگ چرخشی (مثلاً `logs/bot.log`) |
| `IRAN_PROXY` | خالی | پروکسی اختیاری برای استعلام صرافی ایرانی از سرور خارج |
| `REMNAWAVE_DOCKER_NETWORK` | `remnawave-network` | نام شبکه خارجی Docker پنل |
