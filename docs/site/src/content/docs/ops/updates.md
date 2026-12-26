---
title: آپدیت، مایگریشن و مانیتورینگ
description: فرآیند به‌روزرسانی امن، بررسی سلامت سرویس‌ها و قفل تک‌نمونه‌ای
---

## به‌روزرسانی استاندارد ربات

```bash
cd /opt/remnawave-bot
git pull
docker compose up -d --build bot
docker compose logs --tail=80 bot
```

:::note[مایگریشن خودکار دیتابیس]
هنگام بالا آمدن کانتینر، `init_db` و Alembic به‌صورت خودکار ساختار جداول را بررسی و مایگریشن‌های جدید را اعمال می‌کنند.
:::

## اندپوینت‌های مانیتورینگ

| اندپوینت | کاربرد |
| :--- | :--- |
| `GET /health` | بررسی زنده بودن ربات برای سرویس‌هایی مثل UptimeRobot / BetterUptime |
| `GET /metrics` | خروجی متریک‌های سیستم (محافظت‌شده با `metrics_token`) |

## قفل تک‌نمونه‌ای (Anti-Conflict)

برای جلوگیری از تداخل دو نمونه هم‌زمان از ربات (`TelegramConflictError` یا پاک شدن وبهوک)، Remnabot موقع استارت **دو قفل هم‌زمان** می‌گیرد:
1. قفل فایل سیستمی (OS lock روی `/app/data/remnabot_<hash>.lock`)
2. قفل توزیع‌شده Redis (`remnabot:instance_lock:<hash>` با تمدید خودکار)

اگر نمونه دومی با همان `BOT_TOKEN` روی همان هاست یا Redis اجرا شود، بلافاصله با لاگ `CRITICAL` متوقف می‌شود.
