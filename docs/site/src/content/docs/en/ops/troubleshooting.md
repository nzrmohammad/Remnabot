---
title: Common Issues & Fixes
description: Quick troubleshooting matrix for webhooks, /start, database races, payments, and backups
---

## Troubleshooting Matrix

| Symptom / Error | Likely Cause | Fix |
| :--- | :--- | :--- |
| Bot ignores `/start` & buttons, but Mini App works | Webhook `url` on Telegram is empty (`""`) or Nginx does not proxy `/webhook/telegram` | Check `getWebhookInfo`, run `docker compose restart bot`, and confirm no other instance runs with the same `BOT_TOKEN` in `polling` mode |
| `curl` to `/webhook/telegram` returns `404` or `502` | Nginx missing route or container down on port `8080` | Check Nginx config and `docker compose ps` (a healthy route returns `401 Unauthorized` without the secret header) |
| `/start` hangs when Remnawave panel is slow | Auto-verify API call delaying response | Upgrade to the latest version (uses a **5s timeout** fallback) and check connectivity to `REMNAWAVE_BASE_URL` |
| `PendingRollbackError` on `ix_users_telegram_id` | Concurrent `/start` insert race in older builds | Upgrade to latest (`UserRepository` and `WalletRepository` now use atomic `ON CONFLICT DO NOTHING`) |
| Bank deposit logged as `unmatched_deposit` | User transferred without exact suffix or invoice expired | Review `topic_sms_logs` and SMS logs in the admin console |
| `STARTUP ABORTED: Another bot instance` | Duplicate bot process using the same `BOT_TOKEN` | Stop the old container/process (`docker ps`) |
| `BACKUP_PASSWORD is not set` | Empty backup password in `.env` | Set a strong secret generated with `openssl rand -hex 16` |

## Helpful Server Checks

Check whether another running container shares the same `BOT_TOKEN` (compares SHA-256 hashes without printing tokens):

```bash
MY_HASH=$(grep '^BOT_TOKEN=' /opt/remnawave-bot/.env | cut -d= -f2- | tr -d "\r\"'" | tr -d '\n' | sha256sum | cut -c1-12)
for c in $(docker ps -q); do
  name=$(docker inspect --format '{{.Name}}' "$c" | tr -d '/')
  h=$(docker inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$c" | grep '^BOT_TOKEN=' | cut -d= -f2- | tr -d "\r\"'" | tr -d '\n' | sha256sum | cut -c1-12)
  [ "$h" = "$MY_HASH" ] && echo "SAME TOKEN: $name"
done
```

Run targeted regression tests inside the container:

```bash
docker compose exec bot pytest tests/test_start_handler.py tests/test_minor_bugs_and_ui_polish.py
```
