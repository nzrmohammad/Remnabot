---
title: Quick Install with Docker
description: Deploy Remnabot with Docker Compose in 4 steps
---

The repository `docker-compose.yml` starts three services: `db` (PostgreSQL 16), `redis` (Redis 7), and `bot`.

## 1. Clone the repository

```bash
git clone <YOUR_REPO_URL> /opt/remnawave-bot
cd /opt/remnawave-bot
```

## 2. Create `.env`

```bash
cp .env.example .env
nano .env
```

Minimum required values:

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

:::tip[Generate strong secrets]
Use `openssl rand -hex 16` for `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, and `BACKUP_PASSWORD`.
:::

## 3. Ensure the Docker network exists

`docker-compose.yml` attaches to the external `remnawave-network` by default:

```bash
docker network create remnawave-network
```

## 4. Build and start

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f bot
```

:::note[Updating later]
```bash
cd /opt/remnawave-bot && git pull && docker compose up -d --build bot
```
:::
