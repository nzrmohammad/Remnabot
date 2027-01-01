---
title: Quick Install with Docker
description: Deploy Remnabot with Docker Compose in 4 steps
---

The repository `docker-compose.yml` starts three services: `db` (PostgreSQL 16), `redis` (Redis 7), and `bot`.

## 1. Clone the repository

```bash
git clone https://github.com/nzrmohammad/Remnabot.git /opt/remnawave-bot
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

## 3. Docker Network Setup for Remnawave

- **Same server as Remnawave panel:** `remnawave-network` already exists from the panel stack (set `REMNAWAVE_DOCKER_NETWORK` in `.env` if you use a custom name). Do **not** remove this network if `remnawave-nginx` proxies to `remnawave-bot:8080`, otherwise Nginx will return `502`.
- **Separate server (standalone):** Set `external: false` under `networks.remnawave-network` in `docker-compose.yml` (recommended), or create the network once:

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
