---
title: Introduction & Features
description: Overview of Remnabot architecture and core capabilities
---

**Remnabot** is a production-ready Telegram ecosystem for selling, renewing, and managing **Remnawave** panel subscriptions, combining a Telegram bot, user Mini App, web admin console, and background monitoring services.

## Core Capabilities

- **Direct Remnawave API Integration:** Provision and renew accounts, query usage, manage HWID devices, and monitor node health.
- **Telegram Mini App:** Subscription dashboard, plan shop, custom plan builder, wallet, lucky wheel, gifts, and support tickets.
- **Multi-Admin RBAC Console:** Manage users, orders, plans, coupons, campaigns, broadcasts, and settings with `superadmin`, `finance`, and `support` roles.
- **Flexible Wallet Top-ups:**
  - Manual receipt & automated bank SMS card-to-card transfers
  - Telegram Stars (`XTR`)
  - Multi-chain crypto (`TON`, `TRX`, `POL`, `BNB`, `DOGE`, `SOL`, `XRP`, `XLM`)
- **Smart Trial Flow:** Direct vs Tunnel submenu, optional channel join gate, and automatic redirect to support for tunnel trials.
- **Operational Resilience:** Single-instance lock (OS + Redis), webhook watchdog, expiry/traffic alerts, and daily encrypted (`AES`) database backups.

## Prerequisites

| Requirement | Recommended |
| :--- | :--- |
| Server OS | Linux (Ubuntu 22.04 / 24.04) |
| Docker & Compose | Current Docker Engine with `docker compose` plugin |
| Remnawave Panel | Running instance with a valid API token |
| Domain & HTTPS | Required only for the Mini App and `webhook` mode |
