<p align="center">
  <img src="docs/assets/banner.png" alt="Remnabot — Remnawave Telegram Bot & Mini App Ecosystem" width="100%">
</p>

# 🚀 Remnabot

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-blue.svg?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/aiogram-3.33%2B-2C8EBB.svg?style=for-the-badge&logo=telegram" alt="aiogram 3.33+" />
  <img src="https://img.shields.io/badge/Panel-Remnawave%20v3%2B-8A2BE2.svg?style=for-the-badge" alt="Remnawave v3+" />
  <img src="https://img.shields.io/badge/PostgreSQL%2016-%7C%20Redis%207-blueviolet.svg?style=for-the-badge&logo=postgresql" alt="PostgreSQL & Redis" />
  <img src="https://img.shields.io/badge/Channel-@Nzrmohammad-brightgreen.svg?style=for-the-badge&logo=telegram" alt="Telegram" />
  <a href="https://wiki.cloudvibe.ir"><img src="https://img.shields.io/badge/Docs-wiki.cloudvibe.ir-5f8ff7.svg?style=for-the-badge&logo=astro&logoColor=white" alt="Docs" /></a>
</p>

<p align="center">
  <b>Asynchronous Telegram bot, user Mini App, web admin console, and automated billing ecosystem for Remnawave v3+ panels.</b>
</p>

---

## ✨ Highlights

- **Telegram Bot & Clean-Menu UI** — `aiogram 3` with Persian (`RTL`) & English (`LTR`), Direct/Tunnel trial submenu, channel join gate, and deep links.
- **Telegram Mini App & Web Admin (RBAC)** — subscription dashboard, shop, custom plan builder, wallet, lucky wheel, gifts, reports, and `superadmin` / `finance` / `support` roles.
- **Atomic Payments** — manual & automated bank-SMS card-to-card (`ForApp` / `SMS Forwarder`), Telegram Stars (`XTR`), and 8 native crypto chains (`TON`, `TRX`, `POL`, `BNB`, `DOGE`, `SOL`, `XRP`, `XLM`).
- **Production Operations** — dual `polling` / `webhook` delivery with automatic webhook watchdog, real-time Remnawave panel webhooks, daily `AES-256` encrypted backups, and dual OS/Redis instance locks.
- **28 Supported Clients** — dynamic recommendation & GitHub release syncing across Android, iOS, Windows, macOS, Linux, Apple TV, and OpenWrt.

---

## 📱 Mini App Showcase

<p align="center">
  <img src="docs/assets/screenshot-dashboard.png" alt="User Dashboard" width="24%" />
  <img src="docs/assets/screenshot-shop.png" alt="Plan Shop" width="24%" />
  <img src="docs/assets/screenshot-wallet.png" alt="Wallet & Top-ups" width="24%" />
  <img src="docs/assets/screenshot-reports.png" alt="Usage Reports" width="24%" />
</p>

---

## ⚡ Quick Start (Docker Compose)

```bash
git clone https://github.com/nzrmohammad/Remnabot.git /opt/remnawave-bot
cd /opt/remnawave-bot
cp .env.example .env && nano .env
```

Choose the option that matches your deployment:

- **Same server as Remnawave panel (Docker):** `remnawave-network` already exists from the panel stack (set `REMNAWAVE_DOCKER_NETWORK` in `.env` if you used a custom name). Just start the bot:

  ```bash
  docker compose up -d --build
  ```

- **Separate server (standalone):** Because [`docker-compose.yml`](docker-compose.yml) declares `remnawave-network` as `external: true`, either set `external: false` under `networks.remnawave-network` in `docker-compose.yml` (recommended) or create the network once before starting:

  ```bash
  docker network create remnawave-network
  docker compose up -d --build
  ```

Check health and logs:

```bash
docker compose ps
docker compose logs -f bot
```

Update to the latest version:

```bash
cd /opt/remnawave-bot && git pull && docker compose up -d --build bot
```

> **Production tips:** Set `TONCENTER_API_KEY` in `.env` if enabling TON payments (avoids TonCenter public 1 req/s rate limits), and enable `REMNAWAVE_WEBHOOK_ENABLED=true` with `user_hwid_devices.added` for instant new-device alerts.

---

## 📚 Full Documentation

Complete bilingual documentation (**[فارسی RTL](https://wiki.cloudvibe.ir)** & **[English LTR](https://wiki.cloudvibe.ir/en/)**, built with **Astro Starlight** and Pagefind `Ctrl+K` search) lives in [`docs/site/`](docs/site/):

| Section | Persian (`fa`) | English (`en`) |
| :--- | :--- | :--- |
| Overview & Stack | [`start/overview.md`](docs/site/src/content/docs/start/overview.md) | [`en/start/overview.md`](docs/site/src/content/docs/en/start/overview.md) |
| Docker Install | [`start/install.md`](docs/site/src/content/docs/start/install.md) | [`en/start/install.md`](docs/site/src/content/docs/en/start/install.md) |
| Nginx, HTTPS & Menu Button | [`start/nginx.md`](docs/site/src/content/docs/start/nginx.md) | [`en/start/nginx.md`](docs/site/src/content/docs/en/start/nginx.md) |
| Environment Variables (`.env`) | [`reference/env.md`](docs/site/src/content/docs/reference/env.md) | [`en/reference/env.md`](docs/site/src/content/docs/en/reference/env.md) |
| Admin Topics & Access Modes | [`configuration/topics.md`](docs/site/src/content/docs/configuration/topics.md) | [`en/configuration/topics.md`](docs/site/src/content/docs/en/configuration/topics.md) |
| Automated Card (SMS) & Crypto | [`payments/card-auto.md`](docs/site/src/content/docs/payments/card-auto.md) | [`en/payments/card-auto.md`](docs/site/src/content/docs/en/payments/card-auto.md) |
| Supported Clients (28 Apps) | [`features/clients.md`](docs/site/src/content/docs/features/clients.md) | [`en/features/clients.md`](docs/site/src/content/docs/en/features/clients.md) |
| Webhooks, Backups & Security | [`ops/webhook.md`](docs/site/src/content/docs/ops/webhook.md) | [`en/ops/webhook.md`](docs/site/src/content/docs/en/ops/webhook.md) |
| Migration, Hairpin NAT & DNS Leak | [`ops/migration.md`](docs/site/src/content/docs/ops/migration.md) | [`en/ops/migration.md`](docs/site/src/content/docs/en/ops/migration.md) |
| API Reference & Troubleshooting | [`reference/api.md`](docs/site/src/content/docs/reference/api.md) | [`en/reference/api.md`](docs/site/src/content/docs/en/reference/api.md) |

Preview the docs site locally:

```bash
cd docs/site
npm install
npm run dev
```

*(Hosted on Cloudflare Pages at [`https://wiki.cloudvibe.ir`](https://wiki.cloudvibe.ir) — update `SITE_URL` in [`docs/site/astro.config.mjs`](docs/site/astro.config.mjs) if you ever change domains.)*

---

## 🧪 Testing & Quality Checks

```bash
npm run build:assets
npm run test:js
ruff check bot/ alembic/ tests/
bandit -r bot/ -ll -q -x bot/web/static/
pytest tests/ -q
```

---

## 👨‍💻 Community & License

- **Author**: Mohammad
- **Telegram Channel**: [@Nzrmohammad](https://t.me/Nzrmohammad)
- **Changelog**: [`CHANGELOG.md`](CHANGELOG.md)
- **Contributing**: [`CONTRIBUTING.md`](CONTRIBUTING.md)
- **License**: [MIT License](LICENSE)
