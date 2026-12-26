---
title: مینی‌اپ و پنل مدیریت
description: آشنایی با داشبورد کاربری Telegram Mini App و پنل ادمین
---

برای فعال‌سازی مینی‌اپ کاربری و پنل ادمین وب، کافی است آدرس HTTPS عمومی سرور را در متغیر `WEB_APP_URL` قرار دهید (پشت Nginx / Caddy / Cloudflare با گواهی SSL معتبر).

```ini
WEB_APP_URL=https://app.yourdomain.com
```

## مسیرهای اصلی وب‌سرور

| مسیر | کاربرد |
| :--- | :--- |
| `/app` | مینی‌اپ کاربری (داشبورد اشتراک، فروشگاه، کیف پول، پروفایل، پشتیبانی) |
| `/admin` | پنل مدیریت چندسطحی (آمار، کاربران، پلن‌ها، واریزی‌ها، تنظیمات) |
| `/health` | اندپوینت سلامت برای مانیتورینگ خارجی (UptimeRobot / BetterUptime) |
| `/metrics` | متریک‌های سرور (محافظت‌شده با `metrics_token`) |

## تصاویر محیط واقعی

<div class="shot-grid">
  <img src="/images/screenshot-dashboard.png" alt="داشبورد کاربری مینی‌اپ" loading="lazy" />
  <img src="/images/screenshot-wallet.png" alt="بخش کیف پول مینی‌اپ" loading="lazy" />
  <img src="/images/screenshot-admin.png" alt="پنل مدیریت وب" loading="lazy" />
</div>

## سطوح دسترسی پنل ادمین (RBAC)

- **`superadmin`**: دسترسی کامل به تمام بخش‌ها و تنظیمات سیستمی (آی‌دی‌های داخل `ADMIN_IDS` همیشه سوپرادمین هستند).
- **`finance`**: دسترسی به داشبورد، مشاهده کاربران، کیف پول، واریزی‌ها، پلن‌ها، کوپن‌ها، کمپین‌ها و لاگ‌ها.
- **`support`**: دسترسی به داشبورد، مشاهده و مدیریت کاربران، تیکت‌های پشتیبانی و لاگ‌ها.
