---
title: Environment Variables (.env)
description: Core and optional environment variables for Remnabot
---

All variables are loaded from `.env` in the repository root. Restart the bot container (`docker compose up -d bot`) after editing `.env`.

## Required Variables

| Variable | Description |
| :--- | :--- |
| `BOT_TOKEN` | Bot token from `@BotFather` |
| `ADMIN_IDS` | Admin Telegram ID(s): single, comma-separated (`111, 222`), or JSON list |
| `ADMIN_CHAT_ID` | Admin supergroup/channel ID (starts with `-100`) |
| `REMNAWAVE_BASE_URL` | Remnawave panel URL without trailing slash |
| `REMNAWAVE_TOKEN` | API token created in the Remnawave panel |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | PostgreSQL credentials for Docker Compose |
| `DATABASE_URL` | `postgresql+asyncpg://...` connection string |
| `REDIS_PASSWORD` / `REDIS_URL` | Redis password and URL for FSM and FastCache |
| `BACKUP_PASSWORD` | AES password for daily encrypted database backups |

## Mini App & Update Delivery

| Variable | Default | Description |
| :--- | :--- | :--- |
| `WEB_APP_URL` | empty | Public HTTPS URL for the Telegram Mini App |
| `WEB_HOST` | `127.0.0.1` | Set to `0.0.0.0` inside Docker |
| `BOT_UPDATE_MODE` | `polling` | `polling` or `webhook` |
| `TELEGRAM_WEBHOOK_PATH` | `/webhook/telegram` | Path for incoming Telegram updates |
| `TELEGRAM_WEBHOOK_URL` | `WEB_APP_URL + path` | Explicit full webhook URL (optional) |
| `TELEGRAM_WEBHOOK_SECRET` | auto-derived | Secret for `X-Telegram-Bot-Api-Secret-Token` |
| `TELEGRAM_WEBHOOK_DROP_PENDING` | `false` | Drop queued updates on startup |

## Remnawave Webhook & Logging

| Variable | Default | Description |
| :--- | :--- | :--- |
| `REMNAWAVE_WEBHOOK_ENABLED` | `false` | Enable real-time panel webhooks |
| `REMNAWAVE_WEBHOOK_PATH` | `/api/webhooks/remnawave` | Remnawave webhook endpoint path |
| `REMNAWAVE_WEBHOOK_SECRET` | empty | Matches panel `WEBHOOK_SECRET_HEADER` |
| `TIMEZONE` | `Asia/Tehran` | Timezone for reports and dates |
| `LOG_LEVEL` | `INFO` | Logging level (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `LOG_FILE` | empty | Optional rotating log file path (e.g. `logs/bot.log`) |
| `IRAN_PROXY` | empty | Optional proxy for querying Iranian exchanges from abroad |
| `REMNAWAVE_DOCKER_NETWORK` | `remnawave-network` | External Docker network name |
