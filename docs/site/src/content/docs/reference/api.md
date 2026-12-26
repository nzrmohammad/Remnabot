---
title: مسیرهای API و وبهوک‌ها
description: مرجع اندپوینت‌های عمومی، کاربری، ادمین و وبهوک‌های وب‌سرور داخلی Remnabot
---

وب‌سرور داخلی (`aiohttp`) روی پورت `8080` هم مینی‌اپ، هم APIهای کاربری/ادمین و هم تمام وبهوک‌ها را سرو می‌کند.

## ۱. اندپوینت‌های عمومی و مانیتورینگ

| متد و مسیر | توضیح |
| :--- | :--- |
| `GET /` و `GET /app` | رابط کاربری Telegram Mini App |
| `GET /admin` | پنل مدیریت وب (RBAC) |
| `GET /health` | بررسی سلامت سرویس برای مانیتورینگ خارجی |
| `GET /metrics` | متریک‌های سیستم (محافظت‌شده با `metrics_token`) |
| `POST /api/auth/session` | اعتبارسنجی `initData` و ایجاد سشن |

## ۲. وبهوک‌ها

| متد و مسیر | احراز هویت | کاربرد |
| :--- | :--- | :--- |
| `POST /webhook/telegram` | هدر `X-Telegram-Bot-Api-Secret-Token` | دریافت آپدیت‌های تلگرام در حالت `webhook` |
| `POST /api/webhooks/remnawave` | هدر `X-Remnawave-Signature` (`HMAC-SHA256`) | دریافت آنی رویدادهای `user.*` و `node.*` از پنل |
| `POST /api/webhooks/sms` | `Authorization: Bearer` / `X-SMS-Token` / `X-API-Key` | دریافت پیامک واریز بانکی برای کارت‌به‌کارت خودکار |

## ۳. دسته‌های API کاربری (`/api/user/*`)

تمام درخواست‌های `/api/user/*` باید هدر معتبر `X-Telegram-Init-Data` (یا سشن معتبر) داشته باشند و توسط `api_ban_check_middleware` و `api_rate_limit_middleware` محافظت می‌شوند:

- پروفایل و حساب: `/api/user/me`، `/api/user/transactions`، `/api/user/leaderboard`، `/api/user/avatar`، `/api/user/qr`
- کیف پول و شارژ: `/api/user/topup_info`، `/api/user/topup/card`، `/api/user/topup/card-auto/*`، `/api/user/topup/crypto/*`، `/api/user/topup/{trx,pol,bnb,doge,sol,xrp,xlm}/*`
- فروشگاه، هدیه، گردونه و پشتیبانی: خرید پلن، پلن دلخواه، اعتبارسنجی کوپن، قرعه‌کشی، لینک پرداخت اشتراکی و تیکت‌ها

## ۴. دسته‌های API مدیریت (`/api/admin/*`)

دسترسی بر اساس نقش RBAC (`superadmin`، `finance`، `support`) کنترل می‌شود:

- `overview` — آمار کلی و نمودارها
- `users_read` / `users` — جستجو، مشاهده، تغییر، بن، دستگاه‌های HWID و ریست تست
- `wallet` / `topups` — مدیریت موجودی، تایید فیش و حسابداری
- `plans` / `coupons` / `campaigns` — مدیریت سرویس‌ها، کدهای تخفیف و ارسال همگانی
- `tickets` / `logs` — پشتیبانی و گزارش‌های ادمین
- `superadmin_only` — تنظیمات، بک‌آپ، بازگردانی، زیرساخت و سلامت سیستم
