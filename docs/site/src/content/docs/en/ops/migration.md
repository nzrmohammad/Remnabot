---
title: Server Migration & Networking Scripts
description: Migrate Remnabot to a new VPS, fix same-server Hairpin NAT, and deploy the isolated DNS Leak Responder
---

## 1. Migrate Remnabot to a New Server

### Recommended: Encrypted JSON Backup (`AES-256`)

**On the old server:**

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

**On the new server:**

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

### Alternative: Raw PostgreSQL Dump

```bash
# Old server
docker compose exec -t db pg_dump -U remnabot remnabot > remnabot_backup.sql
scp remnabot_backup.sql .env root@NEW_SERVER_IP:/root/

# New server
cd /opt/remnawave-bot && mv /root/.env .env && docker compose up -d
cat /root/remnabot_backup.sql | docker compose exec -T db psql -U remnabot remnabot
docker compose restart bot
```

## 2. Same-Server Hairpin NAT Fix (`remnanode`)

When Remnabot, the panel, Docker Nginx, and `remnanode` share one VPS and loopback calls to your public IPv4 on ports `80/443` time out:

```bash
sudo bash /opt/remnawave-bot/scripts/setup_hairpin_fix.sh
# Cleanly revert:
sudo bash /opt/remnawave-bot/scripts/setup_hairpin_fix.sh --uninstall
```

## 3. Isolated Self-Hosted DNS Leak Responder

Enable real DNS leak detection inside the Mini App's **Privacy Check** modal:

1. In Cloudflare DNS, add an `A` record `ns-leak` → `<VPS_PUBLIC_IPV4>` (**DNS Only / grey cloud**) and an `NS` record `leak` → `ns-leak.yourdomain.com`.
2. Open port `53` (UDP/TCP) — do **not** expose `8053` publicly:
   ```bash
   sudo ufw allow 53/udp && sudo ufw allow 53/tcp
   ```
3. Install the isolated service:
   ```bash
   sudo bash /opt/remnawave-bot/scripts/setup_dns_leak.sh --domain leak.yourdomain.com
   ```
4. Add to `.env` and restart `bot`:
   ```ini
   DNS_LEAK_DOMAIN=leak.yourdomain.com
   DNS_LEAK_LOCAL_URL=http://host.docker.internal:8053
   # Optional IP blacklist / abuse score:
   # ABUSEIPDB_API_KEY=your_abuseipdb_v2_api_key
   ```
