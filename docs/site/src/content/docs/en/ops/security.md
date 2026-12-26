---
title: Security & Hardening
description: Production security checklist, secret management, Mini App HMAC validation, and webhook protection
---

Review these items before exposing Remnabot to live traffic:

## Pre-Launch Security Checklist

- [ ] **Unique Strong Secrets:** Generate `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, and `BACKUP_PASSWORD` with `openssl rand -hex 16`.
- [ ] **Never Commit `.env`:** Keep `BOT_TOKEN`, API keys, and passwords strictly out of Git.
- [ ] **Localhost Web Binding:** `docker-compose.yml` binds port `8080` to `127.0.0.1`; expose only HTTPS through Nginx / Caddy.
- [ ] **Configure `TRUSTED_PROXY_IPS`:** Specify proxy IPs/CIDRs when running behind custom proxies so rate-limiting resolves real client IPs accurately.
- [ ] **Authenticate Every Webhook:**
  - Keep `TELEGRAM_WEBHOOK_SECRET` (or the auto-derived secret) enabled.
  - Match `REMNAWAVE_WEBHOOK_SECRET` with Remnawave's `WEBHOOK_SECRET_HEADER`.
  - Use a dedicated random `sms_webhook_secret` for automated card-to-card top-ups.
- [ ] **Protect `/metrics`:** Set `metrics_token` in Admin Settings so metrics endpoints require bearer auth.
- [ ] **Verify `topic_errors`:** Send a test message to the error topic so critical alerts and webhook watchdog warnings reach you immediately.
- [ ] **Off-Server Backups:** Store a copy of `BACKUP_PASSWORD` outside the VPS and enable `secondary_backup_channel`.

## Built-In Security Controls

- **Server-Side Mini App Auth:** Validates `HMAC-SHA256` signatures on `window.Telegram.WebApp.initData` using the bot token; never trusts client-supplied `user_id`.
- **Multi-Layer Rate Limiting:** `RateLimitMiddleware` for bot updates and `api_rate_limit_middleware` (Redis-backed) for Mini App & admin APIs.
- **Atomic Financial Safety:** Conditional SQL updates, transactions, and idempotency keys guard balances, purchases, coupons, gifts, and payment webhooks against double-spends and replay attacks.
- **Dual Instance Locks:** OS file lock + Redis distributed lock prevent split-brain polling or duplicate jobs.
