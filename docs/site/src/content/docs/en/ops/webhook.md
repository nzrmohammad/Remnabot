---
title: Telegram & Panel Webhooks
description: Configure Telegram webhook delivery, automatic watchdog recovery, and Remnawave panel webhooks
---

Remnabot defaults to `polling` mode, or you can switch to `webhook` mode to share your Mini App HTTPS endpoint and receive real-time events from the Remnawave panel.

## 1. Enable Telegram Webhook Mode

```ini
WEB_ENABLED=true
WEB_APP_URL=https://app.yourdomain.com
BOT_UPDATE_MODE=webhook
TELEGRAM_WEBHOOK_PATH=/webhook/telegram
```

Proxy `/webhook/telegram` to `http://127.0.0.1:8080` in Nginx / Caddy.

## 2. Automatic Webhook Watchdog (`_webhook_watchdog_loop`)

In `webhook` mode, the bot automatically:
1. Verifies `get_webhook_info()` right after startup and logs the URL, queue size, and `allowed_updates`.
2. Checks `get_webhook_info()` every **120 seconds**.
3. Logs an `ERROR` (forwarded to the admin error topic) and re-registers `set_webhook(..., drop_pending_updates=False)` if the URL is cleared or mismatched.
4. Logs an `ERROR` whenever `pending_update_count >= 10`.

:::caution[Avoid sharing a BOT_TOKEN across instances]
Running another container or script with the same `BOT_TOKEN` in `polling` mode calls `delete_webhook()` on startup and wipes the registered webhook URL.
:::

## 3. Real-Time Remnawave Panel Webhook

Receive instant traffic-depleted, expiry, node health, and **new-device (`user_hwid_devices.added`)** alerts by setting:

```ini
REMNAWAVE_WEBHOOK_ENABLED=true
REMNAWAVE_WEBHOOK_PATH=/api/webhooks/remnawave
REMNAWAVE_WEBHOOK_SECRET=your_remnawave_webhook_secret_header
```

In Remnawave's `.env`, set `WEBHOOK_URL=https://app.yourdomain.com/api/webhooks/remnawave` and match `WEBHOOK_SECRET_HEADER`. Requests are verified via `X-Remnawave-Signature` (`HMAC-SHA256`).

:::tip[Instant new-device (HWID) alerts]
Enabling `user_hwid_devices.added` in Remnawave delivers new-device alerts in under 1 second instead of waiting for the polling sweep, with `User-Agent` fallback parsing for apps like Hiddify.
:::

## 4. Quick Diagnostic Commands

Inspect Telegram webhook state without printing the token:

```bash
TOKEN=$(grep '^BOT_TOKEN=' /opt/remnawave-bot/.env | cut -d= -f2- | tr -d "\r\"'")
curl -s "https://api.telegram.org/bot${TOKEN}/getWebhookInfo" | python3 -m json.tool
```

Confirm the local webhook endpoint is active (should return `401 Unauthorized`, not `404` or `502`):

```bash
curl -i -s -X POST http://127.0.0.1:8080/webhook/telegram -H "Content-Type: application/json" -d '{}' | head -n 5
```

Filter bot logs for webhook and error events:

```bash
docker compose logs --tail=100 bot | grep -iE "Verified Telegram webhook|webhook|ERROR|CRITICAL|Traceback"
```
