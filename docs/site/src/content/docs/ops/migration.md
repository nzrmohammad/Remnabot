---
title: انتقال سرور و اسکریپت‌های شبکه
description: مهاجرت کامل دیتابیس به سرور جدید، رفع Hairpin NAT هم‌سرور و راه‌اندازی DNS Leak Responder اختصاصی
---

## ۱. انتقال Remnabot به سرور جدید

### روش پیشنهادی: بک‌آپ JSON رمزنگاری‌شده (`AES-256`)

**روی سرور قدیم:**

```bash
docker compose exec bot python -c "
import asyncio
from bot.config import get_settings
from bot.db.base import create_engine_and_sessionmaker
from bot.services.backup import create_database_backup
async def main():
    engine, sf = create_engine_and_sessionmaker()
    try:
        async with sf() as s:
            p = await create_database_backup(s, password=get_settings().BACKUP_PASSWORD, require_password=True)
            print('Created:', p)
    finally:
        await engine.dispose()
asyncio.run(main())
"
mkdir -p backups
docker compose cp bot:/app/backups/. ./backups/
scp backups/remnabot_backup_* .env root@NEW_SERVER_IP:/root/
```

**روی سرور جدید:**

```bash
git clone https://github.com/nzrmohammad/Remnabot.git /opt/remnawave-bot
cd /opt/remnawave-bot
mv /root/.env .env
mkdir -p backups && mv /root/remnabot_backup_* backups/
docker compose up -d

BACKUP_FILE=$(ls -t backups/remnabot_backup_* | head -n 1)
docker compose cp "$BACKUP_FILE" bot:/app/backups/
CONTAINER_BACKUP="/app/backups/$(basename "$BACKUP_FILE")"
docker compose exec -e CONTAINER_BACKUP="$CONTAINER_BACKUP" bot python -c "
import asyncio, os
from bot.config import get_settings
from bot.db.base import create_engine_and_sessionmaker
from bot.services.backup import restore_database_backup
async def main():
    engine, sf = create_engine_and_sessionmaker()
    try:
        async with sf() as s:
            await restore_database_backup(s, os.environ['CONTAINER_BACKUP'], password=get_settings().BACKUP_PASSWORD, replace_existing=True)
    finally:
        await engine.dispose()
asyncio.run(main())
"
docker compose restart bot
```

### روش جایگزین: Dump مستقیم PostgreSQL

```bash
# سرور قدیم
docker compose exec -t db pg_dump -U remnabot remnabot > remnabot_backup.sql
scp remnabot_backup.sql .env root@NEW_SERVER_IP:/root/

# سرور جدید
cd /opt/remnawave-bot && mv /root/.env .env && docker compose up -d
cat /root/remnabot_backup.sql | docker compose exec -T db psql -U remnabot remnabot
docker compose restart bot
```

## ۲. رفع مشکل Hairpin NAT (اجرای هم‌سرور با `remnanode`)

اگر ربات، پنل، Nginx و `remnanode` همگی روی **یک VPS** هستند و اتصال داخلی به IP عمومی سرور روی پورت‌های `80/443` تایم‌اوت می‌شود:

```bash
sudo bash /opt/remnawave-bot/scripts/setup_hairpin_fix.sh
# حذف تمیز:
sudo bash /opt/remnawave-bot/scripts/setup_hairpin_fix.sh --uninstall
```

## ۳. راه‌اندازی DNS Leak Responder اختصاصی

برای تست واقعی نشت DNS داخل بخش **بررسی حریم خصوصی** مینی‌اپ:

1. در DNS کلودفلر یک رکورد `A` برای `ns-leak` به IP عمومی VPS (**DNS Only / ابر خاکستری**) و یک رکورد `NS` برای `leak` به `ns-leak.yourdomain.com` بسازید.
2. پورت `53` (UDP/TCP) را باز کنید (پورت `8053` را عمومی نکنید):
   ```bash
   sudo ufw allow 53/udp && sudo ufw allow 53/tcp
   ```
3. سرویس ایزوله را نصب کنید:
   ```bash
   sudo bash /opt/remnawave-bot/scripts/setup_dns_leak.sh --domain leak.yourdomain.com
   ```
4. مقادیر زیر را در `.env` اضافه و `bot` را ریستارت کنید:
   ```ini
   DNS_LEAK_DOMAIN=leak.yourdomain.com
   DNS_LEAK_LOCAL_URL=http://host.docker.internal:8053
   # اختیاری برای بررسی امتیاز ریسک IP:
   # ABUSEIPDB_API_KEY=your_abuseipdb_v2_api_key
   ```
