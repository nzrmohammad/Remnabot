---
title: Updates & Monitoring
description: Safe upgrades, automatic Alembic migrations, health endpoints, and single-instance locking
---

## Standard Upgrade Workflow

```bash
cd /opt/remnawave-bot
git pull
docker compose up -d --build bot
docker compose logs --tail=80 bot
```

:::note[Automatic Migrations]
On startup, `init_db` and Alembic automatically check the database schema and apply pending migrations.
:::

## Monitoring Endpoints

| Endpoint | Purpose |
| :--- | :--- |
| `GET /health` | Liveness probe for UptimeRobot / BetterUptime / Docker healthchecks |
| `GET /metrics` | Runtime metrics (protected by `metrics_token`) |

## Single-Instance Protection

To prevent `TelegramConflictError` or duplicate jobs, startup enforces two locks:
1. OS file lock (`/app/data/remnabot_<hash>.lock`)
2. Distributed Redis lock (`remnabot:instance_lock:<hash>` with automatic renewal)

A second instance using the same `BOT_TOKEN` aborts immediately with a `CRITICAL` log.
