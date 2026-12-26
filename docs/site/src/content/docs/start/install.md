---
title: نصب سریع با Docker
description: راه‌اندازی Remnabot با Docker Compose در ۴ مرحله ساده
---

با استفاده از `docker-compose.yml` موجود در ریشه پروژه، سه سرویس `db` (PostgreSQL 16)، `redis` (Redis 7) و `bot` به‌صورت خودکار بالا می‌آیند.

## ۱. دریافت سورس پروژه

```bash
git clone <YOUR_REPO_URL> /opt/remnawave-bot
cd /opt/remnawave-bot
```

## ۲. ساخت فایل تنظیمات `.env`

فایل `.env.example` را کپی کرده و مقادیر ضروری را جایگزین کنید:

```bash
cp .env.example .env
nano .env
```

حداقل مقادیر الزامی برای شروع:

```ini
BOT_TOKEN=123456789:ABCDefghIJKlmnoPQRstuvWXyz
ADMIN_IDS=123456789
ADMIN_CHAT_ID=-1001234567890

REMNAWAVE_BASE_URL=https://panel.example.com
REMNAWAVE_TOKEN=your_remnawave_api_token_here

POSTGRES_PASSWORD=change_me_strong_postgres_password
REDIS_PASSWORD=change_me_strong_redis_password
BACKUP_PASSWORD=generate_a_strong_backup_password_here
```

:::tip[تولید رمزهای تصادفی قوی]
برای `POSTGRES_PASSWORD`، `REDIS_PASSWORD` و `BACKUP_PASSWORD` می‌توانید از دستور `openssl rand -hex 16` استفاده کنید.
:::

## ۳. اطمینان از شبکه Docker برای Remnawave

`docker-compose.yml` به‌صورت پیش‌فرض به شبکه خارجی `remnawave-network` متصل می‌شود. اگر هنوز ساخته نشده است:

```bash
docker network create remnawave-network
```

## ۴. بیلد و اجرای سرویس‌ها

```bash
docker compose up -d --build
```

برای بررسی لاگ زنده و وضعیت سلامت:

```bash
docker compose ps
docker compose logs -f bot
```

:::note[به‌روزرسانی نسخه‌های بعدی]
برای دریافت آپدیت جدید و ریبیلد کانتینر ربات:
```bash
cd /opt/remnawave-bot && git pull && docker compose up -d --build bot
```
:::
