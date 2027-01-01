---
title: وبهوک تلگرام و Remnawave
description: فعال‌سازی حالت Webhook تلگرام، نگهبان خودکار و وبهوک لحظه‌ای پنل Remnawave
---

Remnabot به‌صورت پیش‌فرض در حالت `polling` اجرا می‌شود، اما برای تأخیر کمتر و استفاده مشترک از پورت HTTPS مینی‌اپ می‌توانید آن را روی `webhook` بگذارید و هم‌زمان رویدادهای لحظه‌ای پنل Remnawave را هم دریافت کنید.

## ۱. تنظیم حالت Webhook تلگرام

```ini
WEB_ENABLED=true
WEB_APP_URL=https://app.yourdomain.com
BOT_UPDATE_MODE=webhook
TELEGRAM_WEBHOOK_PATH=/webhook/telegram
```

مطمئن شوید Nginx / Caddy مسیر `/webhook/telegram` را به `http://127.0.0.1:8080` فوروارد می‌کند.

## ۲. نگهبان خودکار وبهوک (`_webhook_watchdog_loop`)

در حالت `webhook`، ربات:
1. بلافاصله بعد از استارت، `get_webhook_info()` را بررسی و آدرس وبهوک و `allowed_updates` را لاگ می‌کند.
2. هر **۱۲۰ ثانیه** وضعیت وبهوک روی سرور تلگرام را چک می‌کند.
3. اگر `url` خالی یا متفاوت شده باشد، خطا را با سطح `ERROR` (ارسال به تاپیک لاگ خطاها) ثبت کرده و **خودکار** دوباره `set_webhook(..., drop_pending_updates=False)` را اجرا می‌کند.
4. اگر صف آپدیت‌ها (`pending_update_count`) به `10` یا بیشتر برسد، هشدار `ERROR` ثبت می‌شود.

:::caution[مراقب توکن مشترک باشید]
اگر یک کانتینر یا اسکریپت دیگر با همان `BOT_TOKEN` در حالت `polling` اجرا شود، هنگام استارت `delete_webhook()` می‌زند و وبهوک تلگرام را پاک می‌کند.
:::

## ۳. وبهوک لحظه‌ای پنل Remnawave

برای دریافت آنی هشدارهای اتمام حجم، انقضا، وضعیت نودها و **اتصال دستگاه جدید (`user_hwid_devices.added`)**، در `.env` ربات تنظیم کنید:

```ini
REMNAWAVE_WEBHOOK_ENABLED=true
REMNAWAVE_WEBHOOK_PATH=/api/webhooks/remnawave
REMNAWAVE_WEBHOOK_SECRET=your_remnawave_webhook_secret_header
```

و در تنظیمات `.env` پنل Remnawave، مقدار `WEBHOOK_URL` را برابر `https://app.yourdomain.com/api/webhooks/remnawave` و `WEBHOOK_SECRET_HEADER` را دقیقاً برابر همان کلید بگذارید. تمام درخواست‌ها با هدر `X-Remnawave-Signature` (الگوریتم `HMAC-SHA256`) اعتبارسنجی می‌شوند.

:::tip[هشدار فوری اتصال دستگاه جدید (HWID)]
با فعال‌سازی رویداد `user_hwid_devices.added` در پنل Remnawave، اعلان اتصال دستگاه جدید بدون انتظار برای حلقه polling به‌صورت لحظه‌ای (کمتر از ۱ ثانیه) برای کاربر ارسال می‌شود و نام برنامه/سیستم‌عامل کلاینت‌هایی مانند Hiddify از روی `User-Agent` هم استخراج می‌گردد.
:::

## ۴. دستورات سریع عیب‌یابی روی سرور

بررسی وضعیت واقعی وبهوک روی تلگرام (بدون نمایش توکن):

```bash
TOKEN=$(grep '^BOT_TOKEN=' /opt/remnawave-bot/.env | cut -d= -f2- | tr -d "\r\"'")
curl -s "https://api.telegram.org/bot${TOKEN}/getWebhookInfo" | python3 -m json.tool
```

تست مستقیم مسیر وبهوک (پاسخ صحیح باید `401 Unauthorized` باشد نه `404` یا `502`):

```bash
curl -i -s -X POST http://127.0.0.1:8080/webhook/telegram -H "Content-Type: application/json" -d '{}' | head -n 5
```

بررسی لاگ‌های مرتبط با وبهوک و خطاها:

```bash
docker compose logs --tail=100 bot | grep -iE "Verified Telegram webhook|webhook|ERROR|CRITICAL|Traceback"
```
