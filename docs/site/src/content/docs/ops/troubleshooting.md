---
title: رفع خطاهای رایج
description: راهنمای سریع عیب‌یابی مشکلات پرتکرار در ربات، وبهوک، دیتابیس و پرداخت‌ها
---

## ماتریس عیب‌یابی سریع

| نشانه / خطا | علت محتمل | راه‌حل |
| :--- | :--- | :--- |
| هیچ پیامی (نه `/start` و نه دکمه‌ها) جواب نمی‌دهد ولی مینی‌اپ کار می‌کند | در حالت `webhook` آدرس `url` روی تلگرام خالی (`""`) شده یا Nginx مسیر `/webhook/telegram` را فوروارد نمی‌کند | `getWebhookInfo` را چک کنید، `docker compose restart bot` بزنید و مطمئن شوید نمونه دیگری با همان `BOT_TOKEN` در حالت `polling` روشن نیست |
| `curl` روی `/webhook/telegram` کد `404` یا `502` برمی‌گرداند | مسیر در Nginx فوروارد نشده یا کانتینر روی پورت `8080` بالا نیست | کانفیگ Nginx را بررسی و `docker compose ps` را چک کنید (`401 Unauthorized` یعنی مسیر سالم است و منتظر `secret_token` است) |
| `/start` چند ثانیه یا زیاد طول می‌کشد | کندی پنل Remnawave در استعلام خودکار (`try_auto_verify_from_panel`) | از نسخه جدید استفاده کنید که تایم‌اوت **۵ ثانیه‌ای** دارد؛ ارتباط سرور با `REMNAWAVE_BASE_URL` را چک کنید |
| `PendingRollbackError` روی `ix_users_telegram_id` | تداخل درج هم‌زمان دو `/start` در نسخه‌های قدیمی‌تر | روی آخرین نسخه آپدیت کنید (`UserRepository` و `WalletRepository` اکنون از `ON CONFLICT DO NOTHING` استفاده می‌کنند) |
| واریز بلوبانک با وضعیت `unmatched_deposit` ثبت می‌شود | کاربر مبلغ را بدون پسوند یکتا واریز کرده یا فاکتور منقضی شده | تاپیک `topic_sms_logs` و بخش لاگ پیامک‌های پنل ادمین را بررسی کنید |
| `STARTUP ABORTED: Another bot instance` | نمونه دیگری با همان `BOT_TOKEN` در حال اجراست | کانتینر/پروسه قبلی را متوقف کنید (`docker ps`) |
| خطای بکاپ (`BACKUP_PASSWORD is not set`) | متغیر `BACKUP_PASSWORD` در `.env` خالی است | یک رمز قوی با `openssl rand -hex 16` در `.env` قرار دهید |

## دستورات مفید روی سرور

بررسی اینکه آیا کانتینر دیگری همان `BOT_TOKEN` را دارد (بدون نمایش خود توکن):

```bash
MY_HASH=$(grep '^BOT_TOKEN=' /opt/remnawave-bot/.env | cut -d= -f2- | tr -d "\r\"'" | tr -d '\n' | sha256sum | cut -c1-12)
for c in $(docker ps -q); do
  name=$(docker inspect --format '{{.Name}}' "$c" | tr -d '/')
  h=$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$c" | grep '^BOT_TOKEN=' | cut -d= -f2- | tr -d "\r\"'" | tr -d '\n' | sha256sum | cut -c1-12)
  [ "$h" = "$MY_HASH" ] && echo "SAME TOKEN: $name"
done
```

اجرای تست‌های رگرسیون داخل کانتینر:

```bash
docker compose exec bot pytest tests/test_start_handler.py tests/test_minor_bugs_and_ui_polish.py
```
