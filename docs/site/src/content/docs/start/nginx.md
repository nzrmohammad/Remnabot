---
title: تنظیم Nginx و HTTPS
description: پیکربندی کامل Reverse Proxy با Nginx برای مینی‌اپ، وبهوک تلگرام، وبهوک Remnawave و پیامک بانکی
---

برای فعال‌سازی **مینی‌اپ تلگرام**، حالت **webhook**، وبهوک لحظه‌ای **Remnawave** و وبهوک **پیامک بانکی**، سرور وب داخلی ربات (پورت `8080`) باید پشت یک Reverse Proxy با گواهی SSL معتبر قرار بگیرد.

## پیکربندی پیشنهادی Nginx

یک فایل تنظیمات جدید (مثلاً `/etc/nginx/sites-available/remnabot.conf`) بسازید:

```nginx
server {
    listen 80;
    server_name app.yourdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name app.yourdomain.com;

    ssl_certificate     /etc/letsencrypt/live/app.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.yourdomain.com/privkey.pem;

    client_max_body_size 32m;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_read_timeout 60s;
        proxy_send_timeout 60s;
    }
}
```

## فعال‌سازی و صدور SSL

```bash
ln -s /etc/nginx/sites-available/remnabot.conf /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
certbot --nginx -d app.yourdomain.com
```

## مسیرهایی که باید از Nginx عبور کنند

| مسیر | کاربرد |
| :--- | :--- |
| `/app` و `/admin` | مینی‌اپ کاربری و پنل مدیریت وب |
| `/webhook/telegram` | دریافت آپدیت‌های تلگرام در حالت `webhook` |
| `/api/webhooks/remnawave` | دریافت رویدادهای لحظه‌ای پنل Remnawave |
| `/api/webhooks/sms` | دریافت پیامک‌های واریز بانکی (ForApp / SMS Forwarder) |
| `/health` و `/metrics` | مانیتورینگ خارجی و متریک‌ها |

:::caution[محدودیت WAF در Cloudflare]
اگر دامنه پشت Cloudflare است، مطمئن شوید قوانین Bot Fight Mode یا WAF مسیرهای `/webhook/telegram`، `/api/webhooks/remnawave` و `/api/webhooks/sms` را مسدود (Challenge/403) نمی‌کنند.
:::

## ثبت دکمه دائمی مینی‌اپ در `@BotFather`

پس از بالا آمدن Nginx و SSL، برای نمایش دکمه دائمی مینی‌اپ کنار کادر تایپ پیام:

1. در تلگرام به [`@BotFather`](https://t.me/BotFather) پیام بدهید و دستور `/setmenubutton` را بزنید.
2. ربات خود را انتخاب کنید.
3. آدرس مینی‌اپ را وارد کنید: `https://app.yourdomain.com/app`
4. یک عنوان کوتاه برای دکمه بگذارید (مثلاً `داشبورد 📱`).
