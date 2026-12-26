---
title: Bot Menus & Panel Access
description: Overview of bot commands, clean-menu navigation, and required Remnawave API access
---

Remnabot follows the **single-message Clean Menu** pattern: each private chat maintains one active menu message edited in place to keep conversations clutter-free.

## Core Command

| Command | Behavior |
| :--- | :--- |
| `/start` | Clears FSM state, removes stray reply keyboards, checks ban/maintenance/invite-only rules, handles deep links (`ref_`, `ad_`, `gift_`, `drop_`, `gw_`, `pay_`, `verify_phone`), and opens a fresh menu |

## Welcome Screen (Unverified Users)

- **🎁 Trial Service** (`service:new`) → submenu with **⚡ Direct** (`service:trial:direct`) and **🚇 Tunnel** (`service:trial:tunnel`)

## Main Menu (Verified Users)

| Section | `callback_data` | Description |
| :--- | :--- | :--- |
| Quick Stats | `menu:stats` | Traffic, expiry, and status summary |
| Account Management | `menu:account` | QR code, configs, HWID devices, revoke, and freeze |
| Wallet | `menu:wallet` | Balance, card, crypto, Stars, and vouchers |
| Services | `menu:services` | Purchase and renew plans |
| Lucky Wheel | `menu:wheel` | Daily spin and ticket balance |
| Send Gift | `menu:gift` | Create and manage gift cards |
| Guide | `menu:guide` | Client apps and connection tutorials |
| Settings | `menu:settings` | Language, notifications, and auto-renew |
| My Account | `menu:profile` | Profile, referral link, birth date, and details |
| Support | `menu:support` | Send tickets/messages to support |
| Mini App | `WebAppInfo` (`/app`) | Open the full graphical dashboard |
| Admin Panel | `menu:admin` | Shown only to admins and delegated sub-admins |

## Required Remnawave API Permissions

Ensure `REMNAWAVE_TOKEN` can access:
- Users (`/api/users`, `/api/users/stream`)
- Subscriptions & connection keys (`/api/subscriptions/*`)
- HWID devices (`/api/hwid/devices/*`)
- Internal squads (`/api/internal-squads`)
- Nodes, bandwidth stats & infra billing (`/api/nodes`, `/api/bandwidth-stats/*`, `/api/infra-billing/nodes`)

## Background Loops (`bot/main.py`)

| Task Name | Responsibility |
| :--- | :--- |
| `reconcile_loop` | Syncs Remnawave subscribers with PostgreSQL and recovers stale orders |
| `remnawave_snapshot_loop` | Caches cluster snapshots (`90s`) and bandwidth charts (`10m`) |
| `nodes_monitor_loop` | Monitors node health, CPU/RAM, SSL expirations, and billing dates |
| `traffic_monitor_loop` | Captures hourly traffic deltas for analytics charts |
| `devices_loop` | Watches HWID devices and alerts users on new connections |
| `expiry_loop` / `auto_renew_sweep_loop` | Pre-expiry alerts, auto-renewals, and grace periods |
| `alerts_loop` | Bandwidth threshold nudges (`80%`, `90%`, `100%`) |
| `nobitex_rate_loop` / `ton_watcher_loop` / `multi_chain_watcher_loop` | Exchange rates and on-chain transfer watchers |
| `birthday_sweep_loop` / `wheel_reminder_loop` | Birthday perks and lucky-wheel cooldown reminders |
| `retention_loop` | 2-stage win-back campaigns with single-use coupons |
| `auto_backup_loop` | Nightly `AES-256` encrypted backups (`01:30`) |
| `nightly_report_loop` / `weekly_report_loop` / `monthly_report_loop` | Nightly, weekly, and Jalali-monthly reports |
| `_webhook_watchdog_loop` | Checks Telegram webhook health (`120s`) and auto-heals cleared URLs |
| `heartbeat_loop` | Touches healthcheck heartbeat file for Docker |

## Testing & Quality Checks

```bash
npm run build:assets
npm run test:js
ruff check bot/ alembic/ tests/
bandit -r bot/ -ll -q -x bot/web/static/
pytest tests/ -q
```
