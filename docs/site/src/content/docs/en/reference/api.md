---
title: API & Webhook Payloads
description: Reference for public, user, admin, and webhook endpoints served by Remnabot
---

The built-in `aiohttp` server (port `8080`) serves the Mini App UI, user/admin REST APIs, and all incoming webhooks.

## 1. Public & Monitoring Endpoints

| Method & Path | Purpose |
| :--- | :--- |
| `GET /` & `GET /app` | Telegram Mini App frontend |
| `GET /admin` | Web Admin Console (RBAC) |
| `GET /health` | Liveness check for uptime monitors |
| `GET /metrics` | Runtime metrics (protected by `metrics_token`) |
| `POST /api/auth/session` | Validate `initData` and issue a session token |

## 2. Webhooks

| Method & Path | Authentication | Purpose |
| :--- | :--- | :--- |
| `POST /webhook/telegram` | `X-Telegram-Bot-Api-Secret-Token` | Telegram Bot API updates in `webhook` mode |
| `POST /api/webhooks/remnawave` | `X-Remnawave-Signature` (`HMAC-SHA256`) | Real-time `user.*` and `node.*` panel events |
| `POST /api/webhooks/sms` | `Authorization: Bearer` / `X-SMS-Token` / `X-API-Key` | Incoming bank SMS forwarder payloads |

## 3. User API Groups (`/api/user/*`)

All `/api/user/*` endpoints require a valid `X-Telegram-Init-Data` header (or session token) and pass through `api_ban_check_middleware` and `api_rate_limit_middleware`:

- Profile & Account: `/api/user/me`, `/api/user/transactions`, `/api/user/leaderboard`, `/api/user/avatar`, `/api/user/qr`
- Wallet & Top-ups: `/api/user/topup_info`, `/api/user/topup/card`, `/api/user/topup/card-auto/*`, `/api/user/topup/crypto/*`, `/api/user/topup/{trx,pol,bnb,doge,sol,xrp,xlm}/*`
- Shop, Engagement & Support: purchases, custom plans, coupons, giveaways, shared pay-links, and support tickets

## 4. Admin API Scopes (`/api/admin/*`)

Enforced per RBAC role (`superadmin`, `finance`, `support`):

- `overview` — dashboard summaries and charts
- `users_read` / `users` — search, inspect, edit, ban, HWID devices, trial reset
- `wallet` / `topups` — balance adjustments, receipt approval, accounting
- `plans` / `coupons` / `campaigns` — service management, promo codes, broadcasts
- `tickets` / `logs` — support tickets and admin audit logs
- `superadmin_only` — settings, backups, restore, infrastructure, and system health
