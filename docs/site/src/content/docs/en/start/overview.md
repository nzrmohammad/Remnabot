---
title: Overview
description: Complete overview of Remnabot, project layout, tech stack, features, and getting started path
---

Overview of the **Remnabot** project

**Remnabot** is a complete Telegram ecosystem for selling, renewing, and managing **Remnawave** panel subscriptions, unifying a Telegram bot, user Mini App, web admin console, and background automation services in one asynchronous architecture.

## What is Remnabot?

Remnabot handles the full subscription and billing lifecycle through:

- **Atomic Multi-Provider Payments:** Manual & automated bank-SMS card-to-card transfers, Telegram Stars (`XTR`), and 8 native crypto networks with duplicate protection.
- **User Management & Auth:** Server-side `HMAC-SHA256` validation of Mini App `initData`, mandatory channel join gate, `open`/`invite_only`/`closed` access modes, and multi-admin RBAC.
- **Smart Notifications & Monitoring:** Traffic/expiry alerts, nightly/weekly/Jalali-monthly reports, node health checks, and an automatic Telegram webhook watchdog.
- **Direct Remnawave Integration:** Account provisioning/renewal, connection keys, HWID device control, internal squads, and real-time panel webhooks.
- **Bilingual RTL/LTR Experience:** Full Persian RTL UI with self-hosted `Vazirmatn` alongside complete English LTR support.

## Project Structure

```text
remnawave-bot/
├── bot/
│   ├── main.py              # Entrypoint, bot bootstrap, web server & background loops
│   ├── config.py            # pydantic-settings configuration loaded from .env
│   ├── common/              # Shared helpers, links, guards & UI utilities
│   ├── db/                  # SQLAlchemy models, Alembic migrations & repositories
│   ├── handlers/            # aiogram 3 routers (start, shop, wallet, trial, admin)
│   ├── keyboards/           # Inline keyboards & RTL menu builders
│   ├── locales/             # Persian (fa.py) and English (en.py) translations
│   ├── middlewares/         # Rate limiting, DB session injection & ban checks
│   ├── services/            # Business logic, Remnawave client, backups & watchdogs
│   │   ├── crypto/          # 8-chain payment watchers & exchange rate sync
│   │   ├── payment/         # Bank SMS parser & automated card-to-card service
│   │   └── reports/         # Nightly, weekly & Jalali-monthly report schedulers
│   ├── states/              # FSM state definitions
│   └── web/                 # aiohttp server, user/admin REST APIs & Mini App assets
├── docs/
│   ├── assets/              # Project banner and real UI screenshots
│   └── site/                # Astro Starlight documentation site (FA + EN)
├── scripts/                 # Helper services (e.g. DNS leak responder)
├── tests/                   # pytest unit and regression suites
├── docker-compose.yml       # Orchestrates PostgreSQL, Redis & bot container
├── Dockerfile               # Multi-stage build (Node 20 assets + Python 3.12 runtime)
└── .env.example             # Environment variable template
```

## Tech Stack

- **Runtime:** Python `3.12` (with Node.js `20` for frontend asset builds in Dockerfile)
- **Bot & Web Framework:** [aiogram `3.33.0`](https://docs.aiogram.dev/) and `aiohttp 3.14.5`
- **Database & Cache:** PostgreSQL `16` via `SQLAlchemy[asyncio] 2.1.9`, `asyncpg 0.32.0`, `Alembic 1.19.1`, and Redis `7` (`redis 8.1.0`)
- **HTTP & Resilience:** `httpx 0.28.1`, `tenacity 9.2.1`, and `pydantic-settings 2.16.3`
- **Backups & Deployment:** `pyzipper 0.4.0` (`AES-256` encrypted archives), Docker, and Docker Compose

## Version & Runtime Requirements

| Component | Verified Version / Requirement |
| :--- | :--- |
| Python (container) | `3.12-slim` |
| Node.js (asset build stage) | `20-alpine` |
| PostgreSQL | `16-alpine` (or SQLite for development) |
| Redis | `7-alpine` (FSM storage & FastCache) |
| Deployment | Docker Compose attached to `remnawave-network` |

## Core Features

**💳 Payment Methods**
- Manual card-to-card receipts reviewed in the admin top-ups topic
- Automated card-to-card matching via bank SMS webhooks (`ForApp` / `SMS Forwarder`)
- Telegram Stars (`XTR`) with live-editable conversion rate
- Direct payments on 8 crypto chains (`TON`, `TRX`, `POL`, `BNB`, `DOGE`, `SOL`, `XRP`, `XLM`)
- Wallet vouchers and shared `Pay for Me` payment links

**📦 Subscription & Trial Flexibility**
- Trial service with **Direct** (auto-provisioned) and **Tunnel** (support-routed) submenu
- Dynamic custom plan builder (traffic, days, extra devices, volume tiers)
- Auto-renewal, account freeze, revoke, and HWID device management

**🔔 Smart Notifications & Automation**
- Scheduled nightly, weekly, and Jalali-monthly reports at `23:59`
- Traffic & expiry alerts with clean-chat replacement (`clean_reports`)
- Node health, SSL/billing checks, and automatic Telegram webhook watchdog

**🛠 Admin & Operational Tooling**
- Multi-role web admin console (`superadmin`, `finance`, `support`)
- 11 dedicated Telegram Supergroup forum topics for clean event routing
- Growth suite: lucky wheel, referrals, coupons, gift cards, red packets, giveaways, and birthday rewards
- Automated nightly `AES-256` encrypted backups at `01:30`

## Getting Started

Follow these guides to get Remnabot running in production:

- **Installation:** [Quick Install with Docker](/en/start/install/)
- **Configuration:** [Environment Variables (`.env`)](/en/reference/env/)
- **Payments:** [Automated Card (SMS)](/en/payments/card-auto/) and [Crypto Gateways](/en/payments/crypto/)
- **Operations & Menus:** [Telegram & Panel Webhooks](/en/ops/webhook/) and [Bot Menus & Panel Access](/en/reference/commands/)

## Support & Community

- **Release History:** `CHANGELOG.md` in the repository root
- **Contributing Guide:** `CONTRIBUTING.md` in the repository root
- **Architecture Conventions:** `AGENTS.md` in the repository root

## License

This project is distributed under the **MIT License** (see `LICENSE` in the repository root).
