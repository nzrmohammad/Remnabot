<p align="center">
  <img src="docs/assets/banner.png" alt="Remnabot — Enterprise Remnawave Telegram Bot & Mini App Ecosystem" width="100%">
</p>

# 🚀 Remnabot — Enterprise Remnawave Telegram Bot

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-blue.svg?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.12+" />
  <img src="https://img.shields.io/badge/Framework-aiogram%203.33%2B-2C8EBB.svg?style=for-the-badge&logo=telegram" alt="aiogram 3.33+" />
  <img src="https://img.shields.io/badge/Panel-Remnawave%20v3%2B%20Only-8A2BE2.svg?style=for-the-badge" alt="Remnawave v3+ Only" />
  <img src="https://img.shields.io/badge/Database-PostgreSQL%2016%20%7C%20Redis-blueviolet.svg?style=for-the-badge&logo=postgresql" alt="PostgreSQL & Redis" />
  <img src="https://img.shields.io/badge/Architecture-AsyncIO%20%7C%20Zero--Conflict-success.svg?style=for-the-badge" alt="Zero-Conflict Architecture" />
  <img src="https://img.shields.io/badge/Channel-@Nzrmohammad-brightgreen.svg?style=for-the-badge&logo=telegram" alt="Telegram" />
</p>

<p align="center">
  <b>Enterprise-Grade, Asynchronous Telegram Automation & Client Portal exclusively engineered for Remnawave v3+ Panels.</b>
</p>

---

## 📖 Table of Contents
- [⚡ Key Features](#-key-features)
- [📱 UI & Mini App Showcase](#-ui--mini-app-showcase)
- [📱 Supported Client Applications & OS Compatibility](#-supported-client-applications--os-compatibility)
- [🏛 Project Architecture](#-project-architecture)
- [⚡ Zero-Conflict Deployment Model](#-zero-conflict-deployment-model)
- [📦 Prerequisites & Compatibility](#-prerequisites--compatibility)
- [🚀 Production Deployment & Installation Guide](#-production-deployment--installation-guide)
  - [Stage 1: Telegram Supergroup & Forum Topics Setup](#stage-1-telegram-supergroup--forum-topics-setup)
  - [Stage 2: Telegram Bot & Administrator Credentials](#stage-2-telegram-bot--administrator-credentials)
  - [Stage 3: Remnawave v3 Panel Connection](#stage-3-remnawave-v3-panel-connection)
  - [Stage 4: Clone Repository & Configure Environment (`.env`)](#stage-4-clone-repository--configure-environment-env)
  - [Stage 5: Telegram Mini App (TMA) & Nginx Reverse Proxy](#stage-5-telegram-mini-app-tma--nginx-reverse-proxy)
  - [Stage 5b: Dual Update Mode & Real-Time Webhooks (Optional)](#-stage-5b-dual-update-mode--real-time-webhooks-optional)
  - [Stage 5c: Same-Server Hairpin NAT Fix & Isolated DNS Leak Responder (Optional)](#-stage-5c-same-server-hairpin-nat-fix--isolated-dns-leak-responder-optional)
  - [Stage 6: Orchestration Launch & Verification](#stage-6-orchestration-launch--verification)
  - [Stage 7: Telegram Menu Button Registration](#stage-7-telegram-menu-button-registration)
- [🔄 Updating Guide](#-updating-guide)
- [⚡ Redis Verification & Operational Monitoring](#-redis-verification--operational-monitoring)
- [📜 Logging & Diagnostics](#-logging-diagnostics--real-time-auditing)
- [🔍 Troubleshooting & Conflict Resolution](#-troubleshooting--conflict-resolution)
- [💾 Migration & Server Relocation](#-migration--server-relocation)
- [⚙️ Configuration Guide (`.env`)](#-configuration-guide-env)
- [💎 Crypto Gateways & Recommended Wallets](#-crypto-gateways--recommended-wallets)
- [⏰ Background Schedulers & Lifecycle Engine](#-background-schedulers--lifecycle-engine)
- [🧪 Testing & Quality Assurance](#-testing--quality-assurance)
- [👨‍💻 Community & License](#-community--license)

---

## ⚡ Key Features

Remnabot provides a production-grade Telegram client portal and administrative operations suite:

- **👤 Unified Client Hub, Reseller Mode & 4-Tier Partner Program**: Multi-subscription management under a single Telegram ID with per-account auto-renew overrides, one-step free trial provisioning, forced channel **Join-Gate Verification & Auto-Resume** on join (`on_channel_member_updated`), HWID device monitoring with 1-tap panic revoke, smart protocol config filtering, custom username creation, persistent bilingual localization (Persian & English), live **Telegram Avatar & Profile Name Sync**, integrated **Reseller Mode** (wholesale discounts & custom white-label receipt branding), and configurable **4-Tier Affiliate / Partner Commissions** (automatic tiered sales commission progression up to `50%` with optional paying-invite qualification).
- **📱 Next-Gen Telegram Mini App (TMA)**: High-performance, mobile-native client web application with lazy endpoint hydration (`/api/user/me?mode=fast` + `/api/user/transactions` + `/api/user/leaderboard`), FastCache (in-memory + Redis cache-aside), native haptics, tokenized dark/light themes (`tokens.css`), **6 switchable UI icon packs** (**Telegram iOS Squircle** default with custom ranked medals + mono CTA glyphs, **Fluent 3D**, **Solar Duotone**, **Lucide**, **Phosphor Duotone**, **MingCute** via `scripts/build_icon_packs.py`), **Dastkhat / Vazirmatn** typography switcher, customizable **Chart & Leaderboard Color Swatches**, Toman equivalent sub-labels, **Shared Pay-for-a-Friend Payment Links**, contextual 1-tap **Upgrade / Add-on Upsell** recommendations, offline **Iranian Shetab Card BIN Lookup** badges, and adaptive bilingual dates (**Jalali** in FA / **Gregorian** in EN).
- **🚀 Real-Time Speedtest & Privacy / Leak Diagnostics**: Zero-bloat client-server speedtest benchmark (median Ping, RFC 3550 Jitter, Download/Upload) paired with a built-in **Whoer/IPLeak-style Privacy & Leak Checker** (public IP geolocation, ISP/ASN, active Remnawave node verification, WebRTC STUN probe, browser timezone mismatch, and optional isolated self-hosted DNS leak probe via `scripts/dns_leak_responder.py`), plus a **Connection Tools** tab (`Whoer.net`, `Whox.com`, `IPLeak.net`, `BrowserLeaks`, `1.1.1.1/help`, `Speedtest.net`).
- **⚡ Flash Sale Engine, Gamified Lucky Wheel & VIP Perks**: Scheduled countdown **Flash Sales** with optional minimum-GB qualification across Shop, Custom Plans, and Telegram Bot checkout, daily bilingual wheel spins with streak bonuses, VIP tier perks (extra grace days, monthly free wheel tickets, VIP priority support), scheduled **Giveaways**, and **Weekly Missions** (`300,000` Toman top-up & `5x` weekly spins).
- **🎁 Group Red Packets, P2P Wallet Transfers & Gifts**: Share group Red Packets with claimer breakdown, transfer wallet credits, or gift prepaid plans with personalized cards.
- **📚 Visual Connection Guides CMS, Telegram Proxies & App Showcase**: Admin media uploader (`/app/data/uploads/` served at `/media/uploads/`), step-by-step OS visual guides (`Android`, `iOS`, `Windows`, `macOS`, `Linux`, `TV`, `OpenWrt`) with interactive zoom lightbox, built-in **Telegram MTProto Proxies** tab, app download versions, and `/open-client` smart OS launcher (`Streisand`, `v2rayNG`, `Hiddify`, `Happ`, etc.).
- **🎂 Birthday Rewards & Smart Renewal Advisor**: Jalali birthday picker, automated VIP discount codes, and data-driven burn-rate **Early Depletion Advisor** respecting Custom Plan min/max GB bounds and squad authorization.
- **📊 Deep Analytics, Per-User Clean Scopes & Interactive Visualizations**: Country/node donut charts, per-user hourly country traffic tracking (`UserHourlyTrafficSnapshot`), download vs. upload splits, 24-hour diurnal peak usage curves, OS/device platform breakdowns, and customizable per-category **Clean Report Scopes** (`reports`, `alerts`, `invoices`, `maintenance`, `wheel`, `promotions`).
- **🎛️ Dynamic Custom Plan Builder**: Two-way slider allowing customers to design custom volume (GB) and duration (Days) plans with real-time tiered volume & loyalty discounts.
- **💬 Persistent Support Desk**: Bidirectional user-to-admin support chat backed by **PostgreSQL** (`support_chat_messages`) with Redis fast-cache warm-up and backup/restore inclusion.
- **💳 Automated Card-to-Card SMS & Wallet Integrity**: Dedicated **ForApp** & **SMS Forwarder** webhook matching (`SMS_WEBHOOK_SECRET`), unique micro-deposit verification, Blubank & Minimalist templates, SHA-256 duplicate slip prevention, and Telegram Supergroup Forum Topic routing.
- **💎 Multi-Chain On-Chain Crypto, Stars & TxID Inspector**:
  - **8 Supported Chains**: **TON**, **TRX (Tron)**, **POL (Polygon)**, **BNB (BSC BEP-20)**, **DOGE (Dogecoin)**, **SOL (Solana)**, **XRP (Ripple XRPL)**, and **XLM (Stellar Lumens)** with autonomous background chain watching (`multi_chain_watcher_loop`), destination-change stale invoice auto-expiry, XRPL 1 XRP reserve pre-checks, invoice conversion funnel diagnostics, and dedicated Admin **TxID Inspector**.
  - **Telegram Stars (XTR)**: Native Telegram Stars invoices directly in the Mini App and bot.
  - **Multi-Source Rate Engine**: Real-time rates from domestic exchanges (Nobitex, Bitpin, Wallex, Tetherland, Ramzinex) and Binance benchmarks, with optional anti-spike auto-rate synchronization.
- **👑 Multi-Admin RBAC, User Country Flags, Audit Trail & Prometheus Observability**: Delegated sub-admin role scoping (`superadmin`, `finance`, `support` via `admin_roles_json` enforced across both the Admin Mini App and Telegram bot handlers), real-time & last-seen **Connected Country Flags** per user in the Admin Users list/inspector, filterable **Admin Audit Log Explorer** (`/api/admin/logs`), in-app **Dry-Run Backup Restore Preview** (`/api/admin/backup/preview` & `/api/admin/backup/restore` with pre-restore safety snapshots), Internal & External Squad operations, **Squad Maintenance Banners**, daily/weekly/monthly executive reports with rolling **2-day nightly comparison history**, optional IP-free public status channel, checkpointed Redis broadcast queue (`task_queue.py`), readiness probe (`/health`), and Prometheus OpenMetrics telemetry (`/metrics`).
- **🤖 Intelligent Lifecycle Engine**: Autonomous workers handling pre-expiry warnings (`3,1,0` days), per-account auto-renewals with discounted shortfall top-up shortcuts, VIP grace periods, quota threshold alerts, **per-node offline/recovery & Infra Billing alert deduplication** in the admin topic, 2-stage user-bound win-back retention offers, transient `TelegramNetworkError` retry resilience, race-safe `ReportSettings` upserts, and **optional real-time Remnawave panel webhooks** (`user.*` & `node.*`).
- **🐳 Zero-Conflict & Dual-Mode Production Architecture**: Supports both **outbound Long-Polling** (default) and **HTTPS Telegram Webhooks** (`BOT_UPDATE_MODE=polling|webhook`) sharing Nginx port `443` with the Mini App, isolated PostgreSQL 16 and Redis 7 containers, multi-stage Node 20 ➔ Python 3.12-slim container builds, rolling 5-backup Telegram rotation + pre-restore safety snapshots (`secondary_backup_channel`), and automated Alembic startup migrations (`0001`–`0010` via `bot/db/migrate.py`).

---

## 📱 UI & Mini App Showcase

<details>
<summary><b>📸 Click to expand UI &amp; Mini App Screenshots (12 Views)</b></summary>

<div align="center">
  <table>
    <tr>
      <td align="center" width="50%"><b>📱 Main Dashboard</b></td>
      <td align="center" width="50%"><b>📊 Usage Analytics & Sessions</b></td>
    </tr>
    <tr>
      <td align="center"><img src="docs/assets/screenshot-dashboard.png" width="220" alt="Main Dashboard" /></td>
      <td align="center"><img src="docs/assets/screenshot-reports.png" width="220" alt="Usage Analytics & Sessions" /></td>
    </tr>
    <tr>
      <td align="center" width="50%"><b>🛒 Smart Shop & Dynamic Plans</b></td>
      <td align="center" width="50%"><b>🎛️ Custom Plan Builder</b></td>
    </tr>
    <tr>
      <td align="center"><img src="docs/assets/screenshot-shop.png" width="220" alt="Smart Shop & Plans" /></td>
      <td align="center"><img src="docs/assets/screenshot-custom-plan.png" width="220" alt="Custom Plan Builder" /></td>
    </tr>
    <tr>
      <td align="center" width="50%"><b>👛 Digital Wallet & 3D Card</b></td>
      <td align="center" width="50%"><b>⚡️ Instant Card-to-Card Invoice</b></td>
    </tr>
    <tr>
      <td align="center"><img src="docs/assets/screenshot-wallet.png" width="220" alt="Digital Wallet & 3D Interactive Card" /></td>
      <td align="center"><img src="docs/assets/screenshot-card-auto.png" width="220" alt="Instant Card-to-Card Smart Verification" /></td>
    </tr>
    <tr>
      <td align="center" width="50%"><b>👤 User Profile & Referrals</b></td>
      <td align="center" width="50%"><b>🎡 Daily Lucky Wheel</b></td>
    </tr>
    <tr>
      <td align="center"><img src="docs/assets/screenshot-profile.png" width="220" alt="User Profile, Loyalty Tier & Referrals" /></td>
      <td align="center"><img src="docs/assets/screenshot-wheel.png" width="220" alt="Daily Lucky Wheel & Spin Rewards" /></td>
    </tr>
    <tr>
      <td align="center" width="50%"><b>🚀 Live Speed & Ping Test</b></td>
      <td align="center" width="50%"><b>🎂 Birthday Rewards & Countdown</b></td>
    </tr>
    <tr>
      <td align="center"><img src="docs/assets/screenshot-speedtest.png" width="220" alt="Real-Time Network Speedtest & Latency" /></td>
      <td align="center"><img src="docs/assets/screenshot-birthday.png" width="220" alt="Birthday Gift Card & Live Countdown" /></td>
    </tr>
    <tr>
      <td align="center" width="50%"><b>💻 Admin Overview & Analytics</b></td>
      <td align="center" width="50%"><b>💻 Admin Users & Nodes Control</b></td>
    </tr>
    <tr>
      <td align="center"><img src="docs/assets/screenshot-admin.png" width="310" alt="Admin Overview & Analytics" /></td>
      <td align="center"><img src="docs/assets/screenshot-admin-users.png" width="310" alt="Admin Users & Nodes Control" /></td>
    </tr>
  </table>
</div>

</details>

---

## 📱 Supported Client Applications & OS Compatibility

Remnabot features a dynamic client app recommendation and sync engine. Administrators can set 🥇 **Recommended**, 🥈 **Alternative**, and 🥉 **3rd-Tier** applications per operating system, with automatic live version and download link extraction from official GitHub repositories and pre-linked Google Play and Apple App Store shortcuts.

<details>
<summary><b>📱 Click to expand Supported Client Applications &amp; OS Matrix (28 Clients)</b></summary>

| Client Application | Primary Core | Android | iOS | Windows | macOS | Linux | Apple TV / TV | OpenWrt | Highlights & Primary Use Case |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| **Hiddify** | Sing-box | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | Full cross-platform client with an ultra-modern UI, multi-protocol support, and automatic smart routing |
| **Karing** | Sing-box | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | High-speed, lightweight client with advanced routing rules and Apple TV / Android TV remote support |
| **Happ** | Sing-box | ✅ | ✅ | ✅ | ✅ | ❌ | ✅ | ❌ | Next-generation client optimized for strict censorship environments with mobile, desktop & TV support |
| **INCY** | Sing-box | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | Streamlined cross-platform client optimized for fast single-tap connections and TV setups |
| **Ghostlane** | Sing-box | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | Cross-platform censorship-resistant client covering mobile and all major desktop OSes |
| **Zedsecure** | Sing-box / Xray | ✅ | ❌ | ✅ | ✅ | ✅ | ❌ | ❌ | Multi-platform desktop and Android client with modern routing & split-tunnel profiles |
| **v2RayTun** | Sing-box | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | Smooth and intuitive client for mobile & desktop with instant deep-link subscription import |
| **OneXray** | Xray-core | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | Modern native Xray-core client across mobile & desktop platforms |
| **PattNG / PattN** | Xray / Sing-box | ✅ | ❌ | ✅ | ✅ | ✅ | ❌ | ❌ | Lightweight open-source family (`PattNG` on Android, `PattN` on Windows/macOS/Linux) |
| **DoDo APP** | Xray-core | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ | ❌ | Modern cross-platform client ([dodoproxy.app](https://dodoproxy.app)) with App Store iOS & [GitHub releases](https://github.com/Jaman003/dodo_program) |
| **v2rayNG** | Xray-core | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | Veteran, rock-solid Android client with proven stability across legacy and modern devices |
| **v2rayN** | Xray / Sing-box | ❌ | ❌ | ✅ | ❌ | ✅ | ❌ | ❌ | Feature-packed Windows & Linux GUI client with multi-core support and portable builds |
| **V2Box** | V2Ray / Xray | ✅ | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ | Elegant user interface with native support for iOS, macOS, and Android |
| **Shadowrocket** | Custom / Xray | ❌ | ✅ | ❌ | ❌ | ❌ | ✅ | ❌ | Comprehensive iOS & Apple TV rule-based proxy client with full packet rewriting capabilities |
| **Streisand** | Sing-box | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | Sleek, minimalist, and user-friendly client designed specifically for iPhone and iPad |
| **Stash** | Mihomo | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | Powerful Clash/Mihomo-compatible rule-based iOS proxy client |
| **Anywhere** | Xray / Sing-box | ❌ | ✅ | ❌ | ❌ | ❌ | ✅ | ❌ | Clean iOS and Apple TV proxy client with instant subscription import |
| **RabbitHole** | Xray / Sing-box | ❌ | ✅ | ❌ | ✅ | ❌ | ❌ | ❌ | Native Apple ecosystem client for iOS and macOS |
| **FlClash** | Mihomo | ✅ | ❌ | ✅ | ✅ | ✅ | ❌ | ❌ | Modern Flutter-based cross-platform UI for Mihomo (Clash Meta) core |
| **Blackwall** | Sing-box | ✅ | ❌ | ✅ | ✅ | ✅ | ❌ | ❌ | Modern, minimalist client for Android, Windows, macOS, and Linux |
| **Byp** | Xray-core | ❌ | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | Ultra-lightweight Windows client featuring per-process split tunneling and low gaming latency |
| **TunRay** | Xray / TUN | ❌ | ❌ | ✅ | ❌ | ❌ | ❌ | ❌ | Dedicated Windows TUN-mode desktop client for system-wide routing |
| **Rawline** | Xray / Sing-box | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | Focused Android client built for reliable mobile tunneling |
| **Nekoray / v2rayA** | Xray / Sing-box | ❌ | ❌ | ✅ | ❌ | ✅ | ❌ | ❌ | Power-user desktop & web-UI Linux/Windows proxy clients |
| **Flowvy** | Sing-box | ❌ | ❌ | ❌ | ❌ | ✅ | ❌ | ❌ | Clean desktop Linux proxy client with automated subscription syncing |
| **Sing-box** | Sing-box | ✅ | ✅ | ✅ | ✅ | ✅ | ❌ | ❌ | Official reference Sing-box client with minimal battery drain and maximum throughput |
| **MahsaNG** | Xray-core | ✅ | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | Specialized Android client engineered to circumvent severe censorship and traffic throttling |
| **gatygo** | OpenWrt | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | Dedicated OpenWrt router client for whole-network gateway routing |

</details>

---

## 🏛 Project Architecture

Remnabot is engineered with a clean, decoupled layer architecture ensuring high concurrency, fault tolerance, and clear separation of concerns:

<p align="center">

[![Architecture diagram of nzrmohammad/remnabot](https://gitdiagram.com/nzrmohammad/remnabot/diagram.png)](https://gitdiagram.com/nzrmohammad/remnabot?utm_source=readme&utm_medium=picture)

</p>

```text
remnawave-bot/
├── alembic/                        # Incremental DB migrations (0001_baseline .. 0010_user_hourly_snapshots)
├── alembic.ini                     # Alembic CLI configuration
├── deploy/
│   └── nginx.conf.example          # Production Nginx TLS proxy (gzip, fonts/media caching & 16m upload limit)
├── scripts/
│   └── build_assets.mjs            # Zero-dependency JS minifier producing bot/web/static/js/dist/*.min.js
├── bot/
│   ├── db/                         # Data Layer: Async SQLAlchemy engine, migrations & repositories
│   │   ├── repositories/           # Isolated domain data access objects
│   │   ├── base.py                 # Async sessionmaker & non-destructive schema helpers
│   │   ├── migrate.py              # Container-startup Alembic auto-stamp & upgrade runner
│   │   └── models.py               # Relational database schema models
│   ├── handlers/                   # Presentation Layer: Modular aiogram 3.33+ routers
│   │   ├── account.py              # Subscription manager & user dashboard
│   │   ├── admin.py                # Admin control panel, store settings, & broadcaster
│   │   ├── admin_ops.py            # Financial transaction approval & coupon operations
│   │   ├── admin_users.py          # User management, balance adjustments, & search
│   │   ├── configs.py              # 1-tap clipboard single-config extraction
│   │   ├── service_request.py      # Plan purchase workflows
│   │   ├── shop_purchase.py        # Direct/account plan purchase flow & squad selection
│   │   ├── shop_renew.py           # Account renewal & 1-click expiry quick-renew
│   │   ├── start.py                # Deep-link referral capture & onboarding
│   │   └── wallet.py               # Card-to-card, Crypto & Stars top-up workflows
│   ├── keyboards/                  # UI Components: Inline keyboard builders (RTL-aware)
│   ├── locales/                    # Bilingual localization dictionaries (Persian & English)
│   ├── middlewares/                # Processing Pipeline: Ban check, DB session injection, rate limit
│   ├── services/                   # Domain Logic & Asynchronous Automation Workers
│   │   ├── crypto/                 # Multi-exchange rates, TON/TRX/POL/BNB/DOGE/SOL/XRP/XLM engines & tx_inspector
│   │   ├── payment/                # Card-to-card auto SMS verification & micro-deposit router
│   │   ├── reports/                # Nightly, weekly, & monthly executive summary generators
│   │   ├── remnawave.py            # Remnawave v3+ REST API client & cluster adapter
│   │   ├── remnawave_webhook.py    # HMAC-SHA256 verified real-time Remnawave panel webhook dispatcher
│   │   ├── backup.py               # Encrypted snapshot creation, Telegram dispatch, & JSON restore
│   │   ├── configs.py              # Subscription URI decoder & node parser
│   │   ├── engagement_service.py   # Lucky wheel, weekly missions, group red packets & P2P transfers
│   │   ├── expiry.py               # Expiration warnings, auto-renew & deactivation
│   │   ├── panel_snapshot.py       # Bulk panel user snapshot caching (avoids N+1 panel scans)
│   │   ├── support_chat.py         # Dual PostgreSQL + Redis support transcript store
│   │   └── task_queue.py           # Checkpointed Redis broadcast queue with restart recovery
│   ├── web/                        # Web Presentation Layer: Aiohttp TMA Server & REST APIs
│   │   ├── static/css/             # Layered design tokens (tokens, base, components, app, tailwind.min.css)
│   │   ├── static/js/              # Modular domain JS & minified dist/*.min.js bundles
│   │   ├── templates/              # Semantic HTML templates & lazy partials (User TMA & Admin Suite)
│   │   ├── server.py               # Aiohttp entrypoint, /media/uploads serving & /open-client router
│   │   ├── routes_user.py          # User REST bindings (user_shop*, user_topup*, user_engagement, ...)
│   │   ├── routes_admin.py         # Admin REST bindings (admin_infra*, admin_panel_api, admin_finance, ...)
│   │   └── cache.py                # FastCache with SWR, Redis locks & cache invalidation
│   ├── config.py                   # Strongly-typed Pydantic v2 application settings
│   └── main.py                     # Bot entrypoint, router binding, & scheduler launcher
├── tests/                          # Automated Python & Node.js test suites (832 Python + 41 JS tests)
├── docker-compose.yml              # Production orchestration (Bot, Postgres 16, Redis 7 + persistent media/backups)
├── Dockerfile                      # Multi-stage Node 20 -> Python 3.12-slim image w/ auto-migrate
├── requirements.txt                # Pinned production dependencies
└── .env.example                    # Environment variable template
```

### Unified System Architecture & Zero-Conflict Deployment Topology

When hosting the bot on the same virtual server as **Remnawave v3**, Remnabot eliminates port collisions, database contention, and resource starvation using an isolated virtual network topology:

```text
 ┌────────────────────────────────────────────────────────────────────────────────────────┐
 │                                      HOST SERVER                                       │
 │                                                                                        │
 │   ┌───────────────────────────┐                     ┌──────────────────────────────┐   │
 │   │    Remnawave v3 Panel     │                     │      Web Reverse Proxy       │   │
 │   │   (Cluster REST API v3)   │                     │   (Nginx / Caddy / Traefik)  │   │
 │   │    Port 3000 (Internal)   │                     │     Ports 80 & 443 (Host)    │   │
 │   └─────────────▲─────────────┘                     └──────────────▲───────────────┘   │
 │                 │ REST API                                         │ Reverse Proxy     │
 │                 │ (Internal/Loopback)                              │ (app.yourdomain)  │
 │   ┌─────────────┴──────────────────────────────────────────────────┴───────────────┐   │
 │   │             Isolated Docker Virtual Network (`remnawave-network`)              │   │
 │   │                                                                                │   │
 │   │   ┌────────────────────────────────────────────────────────────────────────┐   │   │
 │   │   │                     remnawave-bot (Main Service)                       │   │   │
 │   │   │   • AsyncIO / aiogram 3.33+ Long-Polling Engine (Portless)             │   │   │
 │   │   │   • Embedded Aiohttp Web Server (Port 8080 - Mini App & REST APIs)     │   │   │
 │   │   │   • Autonomous Background Schedulers & Telemetry Workers               │   │   │
 │   │   └──────────────────────┬──────────────────────────┬──────────────────────┘   │   │
 │   │                          │                          │                          │   │
 │   │                          ▼                          ▼                          │   │
 │   │              ┌───────────────────────┐  ┌───────────────────────┐              │   │
 │   │              │   remnawave-bot-db    │  │  remnawave-bot-redis  │              │   │
 │   │              │    (PostgreSQL 16)    │  │   (Redis 7 Alpine)    │              │   │
 │   │              │ Internal Port 5432    │  │ Internal Port 6379    │              │   │
 │   │              └───────────────────────┘  └───────────────────────┘              │   │
 │   └──────────────────────────┬─────────────────────────────────────────────────────┘   │
 └──────────────────────────────┼─────────────────────────────────────────────────────────┘
                                │ Outbound HTTPS Long-Polling (No open ingress bot ports)
                                ▼
                    ┌───────────────────────┐
                    │   Telegram Bot API    │
                    └───────────────────────┘
```

### Key Co-existence Safeguards:
- **Dual Telegram Delivery (`polling` & `webhook`)**: Defaults to outbound HTTPS long-polling with zero open host ports; when `BOT_UPDATE_MODE=webhook` is enabled, it reuses the existing embedded aiohttp server (`WEB_PORT=8080`) and Nginx HTTPS port `443` without spinning up extra containers or ports.
- **Completely Isolated Storage**: PostgreSQL 16 and Redis 7 services live in an isolated internal bridge network with **no host port mappings**. They will never collide with existing PostgreSQL or Redis instances used by Remnawave v3.
- **Local Loopback Resolution**: Connects to your local Remnawave v3 container via `http://host.docker.internal:3000` or via your external domain URL with full TLS validation.

---

## 📦 Prerequisites & Compatibility

> [!IMPORTANT]
> **Remnawave v3+ Exclusive**: Remnabot is engineered specifically for **Remnawave v3.0.0 or higher**. Remnawave v2 is **NOT** supported.

### System Requirements:
- **Operating System**: Linux (Ubuntu 22.04+ / Debian 12+), macOS, or Windows Server.
- **Runtime**: Docker Engine 24.0+ and Docker Compose v2 (Recommended), or Python 3.12+.
- **Hardware**: Minimum 1 vCPU, 512MB RAM available for bot containers.

---

## 🚀 Production Deployment & Installation Guide

A complete, battle-tested installation workflow for deploying Remnabot alongside Remnawave v3 on a fresh Linux server.

```text
 ┌────────────────────────────────────────────────────────────────────────────────────────┐
 │                                   DEPLOYMENT PIPELINE                                  │
 │                                                                                        │
 │  [Stage 1] Telegram Supergroup ──► [Stage 2] Bot & Admin IDs ──► [Stage 3] Remnawave  │
 │  (Forum Topics & Permissions)      (@BotFather & @userinfobot)   (v3 Panel REST API)  │
 │                                                                                        │
 │  [Stage 4] Clone & Configure   ──► [Stage 5] Reverse Proxy   ──► [Stage 6] Launch Bot │
 │  (.env credentials)                (Nginx SSL & 502 Fix)         (Docker Compose Up)  │
 └────────────────────────────────────────────────────────────────────────────────────────┘
```

---

### Stage 1: Telegram Supergroup & Forum Topics Setup

To keep financial transactions, error traces, automated backups, and user support cleanly separated, Remnabot organizes operations into a **Telegram Supergroup with Forum Topics enabled**.

#### 1. Create Supergroup & Enable Topics:
1. In Telegram, create a new Group (Recommended name: **`🏢 Remnabot Operations Hub`**).
2. Open **Group Settings (Edit Group) ➔ Permissions ➔ Topics** and turn **ON** (enables Forum mode).
3. Add your bot into the Supergroup and promote it to **Administrator** with these rights:
   - ✅ Manage Topics
   - ✅ Delete Messages
   - ✅ Pin Messages
   - ✅ Send Messages

#### 2. Recommended Topics Architecture:
Create the following 11 topics inside your supergroup. Use the suggested short topic names and icons below for instant operational clarity:

| # | Purpose | Suggested Name | Icon | Environment Variable | In-Bot / Web Setting | Automated Responsibility |
| :-: | :--- | :--- | :-: | :--- | :--- | :--- |
| **1** | **Top-ups & Banking Receipts** | `Topups` | 💳 | `ADMIN_TOPIC_TOPUPS` | `adm:set:topic_topups` | Card deposit slips, SHA-256 duplicate guards, 1-tap Approve/Reject buttons, and TON/TRX/POL logs. |
| **2** | **Orders & Renewals** | `Orders` | 🛒 | `ADMIN_TOPIC_ORDERS` | `adm:set:topic_orders` | Real-time purchase alerts, renewals, plan upgrades, and free trial issuances. |
| **3** | **Support & User Inquiries** | `Support` | 🎧 | `ADMIN_TOPIC_SUPPORT` | `adm:set:topic_support` | Live 2-way support desk. Admins reply directly inside this topic to forward answers to users. |
| **4** | **Server Nodes & Health** | `Nodes` | 🖥️ | `ADMIN_TOPIC_NODES` | `adm:set:topic_nodes` | Remnawave node status, offline/online triggers, CPU/RAM telemetry, and core versions. |
| **5** | **Fiscal & Bandwidth Reports** | `Reports` | 📊 | `ADMIN_TOPIC_REPORTS` | `adm:set:topic_reports` | Daily (23:59), weekly, and monthly fiscal summaries, node traffic breakdown by country flags, and top users. |
| **6** | **System & Expiry Alerts** | `Alerts` | 🚨 | `ADMIN_TOPIC_ALERTS` | `adm:set:topic_alerts` | Bandwidth consumption warnings (80%, 90%, 100%), pre-expiry countdowns, and grace-period enforcements. |
| **7** | **Automated Database Backups** | `Backups` | 💾 | `ADMIN_TOPIC_BACKUPS` | `adm:set:topic_backups` | Encrypted daily PostgreSQL snapshot dispatch with auto-pruning of older dumps. |
| **8** | **Crypto & Live Market Rates** | `Crypto` | 💎 | `ADMIN_TOPIC_CRYPTO` | `adm:set:topic_crypto` | 4x daily market rate updates (TON/USDT/TRX/POL/BNB/DOGE/SOL/XRP/XLM) & payment alerts. |
| **9** | **System Error Logs** | `Errors` | ⚠️ | `ADMIN_TOPIC_ERRORS` | `adm:set:topic_errors` | Real-time traceback dumps and runtime alerts for rapid diagnostics. |
| **10** | **Manual Bank SMS Parsing** | `SmsManual` | 📥 | `ADMIN_TOPIC_SMS_MANUAL` | `topic_sms_manual` | Paste bank SMS texts manually inside this topic for instant parsing and matching against pending invoices. |
| **11** | **SMS Webhook Logs & Decisions** | `SmsLogs` | 📡 | `ADMIN_TOPIC_SMS_LOGS` | `topic_sms_logs` | Real-time audit feed of incoming SMS forwarder webhooks, extracted amounts, and automated approval decisions. |

#### 3. Extracting `ADMIN_CHAT_ID` and Topic IDs:
- **`ADMIN_CHAT_ID`**: Add `@RawDataBot` or `@userinfobot` to the group, or copy the link of any message in the group (`https://t.me/c/2456789012/123`). Prefix the ID with `-100` (e.g., `-1002456789012`).
- **Topic IDs (`ADMIN_TOPIC_*`)**:
  - In Telegram Desktop or Mobile, right-click (or tap & hold) on the topic and choose **"Copy Link to Topic"**.
  - Example link: `https://t.me/c/2456789012/35` ➔ Topic ID is `35`.
  - *Tip: You can either define these in `.env`, or configure them on the fly inside Telegram via `👑 Admin Panel ➔ ⚙️ Store Settings ➔ 📁 Topic Settings`.*

---

### Stage 2: Telegram Bot & Administrator Credentials

1. Open Telegram and message [@BotFather](https://t.me/BotFather):
   - Send `/newbot`, choose a title and username ending in `bot`.
   - Copy your **API Token** (e.g. `789123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11`).
2. Get your numeric Admin Telegram ID:
   - Message [@userinfobot](https://t.me/userinfobot) to get your numeric ID (e.g. `123456789`).
   - If you have multiple admins, separate IDs with commas: `123456789, 987654321`.

---

### Stage 3: Remnawave v3 Panel Connection

1. Log in to your Remnawave v3 Panel as an Administrator.
2. Go to **Admin ➔ API Tokens** and generate a new token with full management rights.
3. Determine your connection URL:
   - **Same Server (Recommended)**: `http://host.docker.internal:3000`
   - **Remote Server**: Your public HTTPS panel domain (e.g. `https://panel.yourdomain.com`).

---

### Stage 4: Clone Repository & Configure Environment (`.env`)

```bash
# 1. Clone the repository
git clone https://github.com/nzrmohammad/Remnabot.git remnawave-bot
cd remnawave-bot

# 2. Generate strong secrets for DB, Redis, and Backups
openssl rand -hex 16  # run 3x for POSTGRES_PASSWORD, REDIS_PASSWORD, BACKUP_PASSWORD

# 3. Create your environment configuration file
cp .env.example .env
nano .env
```

Set your complete production variables in `.env` (for the full reference table of all optional crypto, SMS, and tuning flags see [Configuration Guide (`.env`)](#-configuration-guide-env)):
```env
# --- 1. Telegram Credentials (Required) ---
BOT_TOKEN=123456789:ABCDefghIJKlmnoPQRstuvWXyz
ADMIN_IDS=123456789
ADMIN_CHAT_ID=-1001234567890

# --- 2. Remnawave Panel Connection (Required) ---
# Use your panel's HTTPS domain (recommended) or direct internal URL if unproxied HTTP is accepted:
REMNAWAVE_BASE_URL=https://panel.yourdomain.com
REMNAWAVE_TOKEN=your_remnawave_api_token_here

# --- 3. Database, Redis & Backup Security (Required) ---
POSTGRES_USER=remnabot
POSTGRES_PASSWORD=your_strong_postgres_password
POSTGRES_DB=remnabot
DATABASE_URL=postgresql+asyncpg://remnabot:your_strong_postgres_password@db:5432/remnabot
REDIS_PASSWORD=your_strong_redis_password
REDIS_URL=redis://:your_strong_redis_password@redis:6379/0
BACKUP_PASSWORD=your_strong_backup_password

# --- 4. Mini App & Web Server Configuration ---
WEB_ENABLED=true
WEB_PORT=8080
WEB_APP_URL=https://app.yourdomain.com
TIMEZONE=Asia/Tehran

# Restrict host binding (keep WEB_HOST unset in Docker so Dockerfile uses 0.0.0.0 internally)
WEB_BIND_IP=127.0.0.1

# --- 5. Dual Bot Delivery & Real-Time Panel Webhooks (Optional) ---
# Outbound "polling" (default) or HTTPS "webhook" sharing port 443 with the Mini App:
BOT_UPDATE_MODE=polling
TELEGRAM_WEBHOOK_PATH=/webhook/telegram
# TELEGRAM_WEBHOOK_URL=https://app.yourdomain.com/webhook/telegram
# TELEGRAM_WEBHOOK_SECRET=                # auto-derived securely from BOT_TOKEN if omitted
TELEGRAM_WEBHOOK_DROP_PENDING=false

# Real-time Remnawave Panel webhooks (instant quota, expiry, and node alerts):
REMNAWAVE_WEBHOOK_ENABLED=false
REMNAWAVE_WEBHOOK_PATH=/api/webhooks/remnawave
REMNAWAVE_WEBHOOK_SECRET=your_64_char_alphanumeric_secret

# --- 6. Lifecycle Defaults, Optional Domestic Proxy & Docker Network ---
# ALERT_CHECK_INTERVAL_MINUTES=180
# EXPIRY_CHECK_INTERVAL_MINUTES=60
# EXPIRY_GRACE_DAYS=3
# EXPIRY_REMIND_DAYS=3,1,0
# LOG_LEVEL=INFO
# LOG_FILE=data/bot.log
# IRAN_PROXY=http://user:pass@proxy-host:port
# REMNAWAVE_DOCKER_NETWORK=remnawave-network
```

> [!TIP]
> **Persistent Clean-Install Volumes**: `docker-compose.yml` creates four persistent named volumes automatically (`pgdata`, `redisdata`, `botbackups`, and `botdata`). Uploaded visual guide screenshots and store logos reside in `/app/data/uploads` (and manual card receipt backups in `/app/data/receipts`) inside `botdata`, keeping all media safe across rebuilds.

---

### Stage 5: Telegram Mini App (TMA) & Nginx Reverse Proxy

Remnabot features a built-in, asynchronous, high-performance web service delivering **two dedicated Telegram Mini Apps** (a ready-to-use TLS reverse-proxy template is also available in [`deploy/nginx.conf.example`](deploy/nginx.conf.example)):
1. **👤 Client Portal WebApp (`/app`)**: Circular traffic dashboard, multi-account switcher, collapsible per-country reports, interactive Lucky Wheel & Weekly Missions, Visual Connection Guides with clickable image zoom, Red Packets & P2P transfers, speed/latency benchmark, and 1-tap client deep-links (`/open-client`).
2. **👑 Cluster Admin Suite (`/admin`)**: Real-time KPIs, node telemetry, Internal & External Squad user management, visual tutorial CMS uploader (`/media/uploads/`), on-chain TxID inspector (`TON/TRX/POL/BNB/DOGE/SOL/XRP/XLM`), instant user modifier (`+GB`, `+Days`, Kill HWID sessions), support desk, and live broadcasts.

#### 1. WebSocket Upgrade Mapping (`nginx.conf`):
Ensure your Nginx configuration contains the `$connection_upgrade` map inside the top-level `http {}` block:

```nginx
http {
    # WebSocket connection upgrade mapping
    map $http_upgrade $connection_upgrade {
        default upgrade;
        '' close;
    }
    ...
}
```

#### 2. Nginx Upstream & Server Block:
Add the upstream and server block to your Nginx configuration (e.g. `/etc/nginx/conf.d/remnabot.conf` or inside `/opt/remnawave/nginx/nginx.conf`):

```nginx
# --- Remnabot Web Upstream ---
upstream remnabot {
    # 1. Recommended (Zero-Exposure): Direct internal Docker network connection
    server remnawave-bot:8080;

    # 2. Alternative (via host gateway; requires WEB_BIND_IP=0.0.0.0 in .env):
    # server host.docker.internal:8080;

    # 3. If Nginx is installed directly on Host OS (outside Docker):
    # server 127.0.0.1:8080;

    keepalive 32;
}

# --- Telegram Mini App & Webhooks (Remnabot) ---
server {
    server_name app.yourdomain.com;
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;

    ssl_certificate "/etc/nginx/ssl/app.yourdomain.com_fullchain.pem";
    ssl_certificate_key "/etc/nginx/ssl/app.yourdomain.com_privkey.key";
    ssl_trusted_certificate "/etc/nginx/ssl/app.yourdomain.com_fullchain.pem";

    # Omit SSL protocol/gzip blocks below if already configured globally inside your http {} block
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 1d;

    # Allow receipt & visual tutorial screenshot uploads up to 16 MB
    client_max_body_size 16m;

    # Compression for HTML/JS/CSS/JSON/SVG
    gzip on;
    gzip_vary on;
    gzip_min_length 512;
    gzip_proxied any;
    gzip_types text/plain text/css text/javascript application/javascript application/json application/xml image/svg+xml;

    # Security headers (Content-Security-Policy with frame-ancestors is managed exclusively by aiohttp)
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "no-referrer-when-downgrade" always;

    # Cache Persian fonts & icons immutably
    location /static/fonts/ {
        proxy_pass http://remnabot;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        expires 30d;
        add_header Cache-Control "public, max-age=2592000, immutable";
        add_header X-Content-Type-Options "nosniff" always;
    }

    # Cache uploaded connection-guide & logo media
    location /media/uploads/ {
        proxy_pass http://remnabot;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Proto $scheme;
        expires 7d;
    }

    # Disable Nginx buffering on /api/user/speedtest/ for accurate bandwidth benchmarks
    location /api/user/speedtest/ {
        proxy_pass http://remnabot;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_buffering off;
        proxy_request_buffering off;
        proxy_read_timeout 60s;
    }

    # Serves Mini App (/app, /admin), REST APIs, and Webhooks:
    # /webhook/telegram  |  /api/webhooks/remnawave  |  /api/webhooks/sms
    location / {
        proxy_pass http://remnabot;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_connect_timeout 15s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
        tcp_nodelay on;
    }
}
```

> [!TIP]
> **Zero-Exposure Direct Container Networking (Recommended):**
> Remnabot's `docker-compose.yml` automatically connects the bot to `remnawave-network`.
> In your Nginx upstream, setting `server remnawave-bot:8080;` routes traffic entirely over Docker's internal virtual bridge with zero port exposure on the public host, completely preventing 502 Bad Gateway!
> 
> *If you instead use `host.docker.internal:8080`, ensure `WEB_BIND_IP=0.0.0.0` is set in `remnawave-bot/.env`.*

#### 3. SSL Certificate Mounts in `/opt/remnawave/nginx/docker-compose.yml`:

When the Mini App reverse proxy or Nginx runs on the **same server as the Remnawave panel** inside `/opt/remnawave/nginx`, open `/opt/remnawave/nginx/docker-compose.yml` and mount your SSL certificate files as read-only (`:ro`) under the `volumes:` section (replace `app.yourdomain.com` with your Mini App domain):

```yaml
services:
  remnawave-nginx:
    volumes:
      - /etc/nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - /etc/nginx/conf.d:/etc/nginx/conf.d:ro
      # Mount your Mini App SSL certificate files into the Nginx container:
      - ./app.yourdomain.com_fullchain.pem:/etc/nginx/ssl/app.yourdomain.com_fullchain.pem:ro
      - ./app.yourdomain.com_privkey.key:/etc/nginx/ssl/app.yourdomain.com_privkey.key:ro
```

Then verify those exact container paths are referenced in your Nginx site configuration (`/etc/nginx/conf.d/remnabot.conf`):

```nginx
server {
    server_name app.yourdomain.com;
    listen 443 ssl;
    listen [::]:443 ssl;
    http2 on;

    ssl_certificate "/etc/nginx/ssl/app.yourdomain.com_fullchain.pem";
    ssl_certificate_key "/etc/nginx/ssl/app.yourdomain.com_privkey.key";
    ssl_trusted_certificate "/etc/nginx/ssl/app.yourdomain.com_fullchain.pem";
    ...
}
```

---

### ⚡ Stage 5b: Dual Update Mode & Real-Time Webhooks (Optional)

Remnabot supports **both** traditional polling and event-driven HTTPS webhooks cleanly, sharing the existing `aiohttp` server (`8080`) and Nginx TLS port `443`:

#### Option A: Telegram Bot Update Mode (`polling` vs `webhook`)
Choose how the bot receives user messages and callbacks from Telegram:

1. **Long-Polling (Default — `BOT_UPDATE_MODE=polling`)**:
   - No domain or public HTTPS URL required (`bot.delete_webhook(drop_pending_updates=False)` runs automatically on startup).
2. **Telegram Webhook (`BOT_UPDATE_MODE=webhook`)**:
   - Eliminates constant outbound `getUpdates` polling, reuses the Mini App's Nginx `443` `location /` proxy, and validates every incoming update with `X-Telegram-Bot-Api-Secret-Token`.
   - Add to `remnawave-bot/.env`:
     ```env
     BOT_UPDATE_MODE=webhook
     WEB_ENABLED=true
     WEB_APP_URL=https://app.yourdomain.com
     # Optional overrides:
     TELEGRAM_WEBHOOK_PATH=/webhook/telegram
     # TELEGRAM_WEBHOOK_URL=https://app.yourdomain.com/webhook/telegram
     # TELEGRAM_WEBHOOK_SECRET=custom_secret_token_here   # auto-derived securely from BOT_TOKEN if left blank
     # TELEGRAM_WEBHOOK_DROP_PENDING=false
     ```
   - Switching back to `BOT_UPDATE_MODE=polling` automatically removes the webhook on Telegram (`drop_pending_updates=False`) without losing queued user messages.

---

#### Option B: Real-Time Remnawave Panel Webhooks (Instant Quota, Expiry & Node Alerts)
By default, `alerts_loop` (`180m`) and `expiry_loop` (`60m`) scan users periodically. Enabling **Remnawave Webhooks** gives you **instant (real-time)** Telegram notifications when a user's traffic finishes (`user.limited`), reaches thresholds (`bandwidth_usage_threshold_reached`), resets (`user.traffic_reset`), expires (`user.expired` / `user.expiration`), or when a cluster node disconnects/recovers (`node.connection_lost` / `node.connection_restored`), while also refreshing Mini App caches immediately and keeping existing PostgreSQL alert/expiry state deduplicated against duplicate messages.

1. **Generate a 64-character alphanumeric secret** (Remnawave requires `a-zA-Z0-9` only in `WEBHOOK_SECRET_HEADER`):
   ```bash
   openssl rand -hex 32
   ```

2. **Enable Webhooks inside Remnawave Panel (`/opt/remnawave/.env`)**:
   Open your Remnawave server `.env` and configure:
   ```env
   WEBHOOK_ENABLED=true
   # Recommended when Remnawave and Remnabot run on the same server/Docker network
   # (zero SSL/DNS overhead and immune to VPS Hairpin NAT timeouts):
   WEBHOOK_URL=http://remnawave-bot:8080/api/webhooks/remnawave
   # Or, when Remnawave runs on a separate remote server, use your public HTTPS Nginx domain:
   # WEBHOOK_URL=https://app.yourdomain.com/api/webhooks/remnawave
   WEBHOOK_SECRET_HEADER=<PASTE_YOUR_64_CHAR_HEX_SECRET>

   # Recommended real-time user notifications in Remnawave (max 5 ascending ints 25-95, no trailing comma):
   BANDWIDTH_USAGE_NOTIFICATIONS_ENABLED=true
   BANDWIDTH_USAGE_NOTIFICATIONS_THRESHOLD=[70, 75, 80, 90, 95]
   EXPIRATION_NOTIFICATIONS_ENABLED=true
   # Optional: keep false unless an external tool consumes it (ignored harmlessly by Remnabot):
   NOT_CONNECTED_USERS_NOTIFICATIONS_ENABLED=false
   ```
   Then recreate/restart the Remnawave panel container to apply the `.env` changes:
   ```bash
   cd /opt/remnawave && docker compose up -d
   ```

3. **Enable the Listener inside Remnabot (`remnawave-bot/.env`)**:
   ```env
   WEB_ENABLED=true
   REMNAWAVE_WEBHOOK_ENABLED=true
   REMNAWAVE_WEBHOOK_PATH=/api/webhooks/remnawave
   REMNAWAVE_WEBHOOK_SECRET=<PASTE_THE_EXACT_SAME_SECRET>
   ```
   Restart the bot (`docker compose up -d`) and verify incoming signed events in logs:
   ```bash
   docker compose logs -f bot | grep -i -E "webhook|remnawave_webhook"
   ```

> [!TIP]
> **Cloudflare DNS Mode for `app.yourdomain.com`**: Keep the Mini App / Speedtest / Webhook subdomain on **DNS Only (grey cloud)** rather than Cloudflare Proxy (orange cloud) when possible. Direct TLS avoids Cloudflare edge buffering/throttling during live Speedtest benchmarks and prevents proxy-timeout issues on webhook deliveries.

> [!TIP]
> **Full Hybrid Safety**: Even with `REMNAWAVE_WEBHOOK_ENABLED=true`, periodic schedulers (`alerts_loop`, `expiry_loop`) remain active as a safety net and share the exact same PostgreSQL `alert_state` / `expiry_state` deduplication tables—so users receive alerts instantaneously via webhook with zero duplicate messages.

---

### Stage 5c: Same-Server Hairpin NAT Fix & Isolated DNS Leak Responder (Optional)

When **Remnabot**, **Remnawave Panel**, **Docker Nginx**, and an **Xray node (`remnanode`)** all live on the **same VPS**, two optional helper scripts handle co-hosted networking and self-hosted DNS leak testing cleanly:

#### 1. Same-Server Hairpin NAT Fix (`scripts/setup_hairpin_fix.sh`)
If `app.yourdomain.com` uses **DNS Only (grey cloud)** in Cloudflare and `remnanode` (`network_mode: host`) or host tools time out (`Connection timed out`) when connecting back to the VPS's own public IPv4 on ports `80`/`443` behind `docker-proxy`, run:
```bash
sudo bash /opt/remnawave-bot/scripts/setup_hairpin_fix.sh
# Optional flags: --ip <PUBLIC_IPV4> --ports 80,443
# To revert cleanly:
sudo bash /opt/remnawave-bot/scripts/setup_hairpin_fix.sh --uninstall
```
**What it does:** Enables `net.ipv4.conf.all.route_localnet = 1` (`/etc/sysctl.d/99-remna-loopback.conf`) and installs an idempotent `remna-hairpin-fix.service` systemd unit that DNATs `OUTPUT` packets aimed at your VPS's own public IPv4 (`80,443`) to `127.0.0.1` without touching Docker's dynamic NAT chains.
*(Pair with `map $remote_addr $real_client_ip` in `nginx.conf` so Mini App Speedtest & Privacy Check display your server's public IP instead of Docker gateway `172.17/18.0.1`.)*

#### 2. Isolated Self-Hosted DNS Leak Responder (`scripts/setup_dns_leak.sh`)
Enables **real DNS resolver leak detection** inside the Mini App's **Privacy & Leak Check** modal (`Whoer`/`IPLeak` style) without exposing bot secrets or colliding with `systemd-resolved` (`127.0.0.53:53`):
1. **Cloudflare DNS**: Add an **`A`** record `ns-leak` ➔ `<VPS_PUBLIC_IPV4>` (**DNS Only / Grey Cloud**) and an **`NS`** record `leak` ➔ `ns-leak.yourdomain.com` *(preferably on a non-`.ir` domain so client bypass rules do not trigger false leaks)*.
2. **Firewall**: Allow UDP & TCP port `53` (`sudo ufw allow 53/udp && sudo ufw allow 53/tcp`). Do **not** expose port `8053` publicly.
3. **Install isolated systemd service**:
   ```bash
   sudo bash /opt/remnawave-bot/scripts/setup_dns_leak.sh --domain leak.yourdomain.com
   # Optional flags: --ip <PUBLIC_IPV4> --http-host 172.17.0.1 --http-port 8053
   # To revert cleanly:
   sudo bash /opt/remnawave-bot/scripts/setup_dns_leak.sh --uninstall
   ```
   **What it does:** Copies `scripts/dns_leak_responder.py` into `/opt/remna-dns-leak/` (isolated from `.env` and PostgreSQL), runs under unprivileged `nobody` (`CAP_NET_BIND_SERVICE`, `ProtectSystem=strict`, `ProtectHome=true`), binds DNS strictly to `<VPS_PUBLIC_IPV4>:53`, answers **only** queries matching `*.<token>.<DNS_LEAK_DOMAIN>` (`NXDOMAIN` for everything else so it cannot be an open resolver), and binds its lookup API on the Docker gateway/loopback port `8053`.
4. **Enable in `.env`** and restart `bot`:
   ```env
   DNS_LEAK_DOMAIN=leak.yourdomain.com
   DNS_LEAK_LOCAL_URL=http://host.docker.internal:8053   # Use http://127.0.0.1:8053 if running outside Docker
   # Optional: Enable IP blacklist / abuse score inside the Privacy Check modal (Free tier: 1,000 checks/day rolling reset; cached 6h in Redis)
   # ABUSEIPDB_API_KEY=your_abuseipdb_v2_api_key
   ```
   ```bash
   cd /opt/remnawave-bot && docker compose up -d bot
   ```

---

### Stage 6: Orchestration Launch & Verification

Launch the stack using Docker Compose (the multi-stage `Dockerfile` builds CSS & JS bundles automatically before launching Python):

```bash
# 1. Ensure external Remnawave docker network exists before first start
docker network create remnawave-network 2>/dev/null || true

# 2. Build frontend assets & start containers in the background
docker compose up -d --build

# 3. Check container health status
docker compose ps
# 'remnawave-bot', 'remnawave-bot-db', and 'remnawave-bot-redis' should show 'Up' / 'healthy'.

# 4. Follow live startup logs
docker compose logs -f bot
```

> [!NOTE]
> **Automated Alembic Startup Migrations**: On every container boot, `python -m bot.db.migrate` runs automatically before `bot.main`, provisioning fresh schemas cleanly from scratch or advancing existing databases through all revisions (`0001_baseline` ➔ `0010_user_hourly_snapshots`) with zero manual SQL steps.

#### Verify Healthcheck & Prometheus Metrics Endpoints:
Run on your server:
```bash
curl -s https://app.yourdomain.com/health
curl -s -H "Authorization: Bearer <metrics_token>" https://app.yourdomain.com/metrics
```
`/health` probes PostgreSQL, Redis, and cached watcher heartbeats (`HTTP 200` with `"status": "ok"`, or `503` with `"status": "degraded"` when a critical dependency fails), while `/metrics` exposes OpenMetrics gauges (`remnabot_db_up`, `remnabot_panel_nodes_online`, `remnabot_invoice_funnel_total`, `remnabot_watcher_up`, etc.).

> [!IMPORTANT]
> **Protect `/metrics` in Production**: `/metrics` fails closed (`HTTP 403`) in production until you configure a strong `metrics_token` inside **Admin Mini App ➔ System Settings** (you can also restrict `/metrics` to internal/VPN IPs in Nginx).

---

### Stage 7: Telegram Menu Button Registration

Once deployed, make the Mini App directly accessible to every user with one tap:

1. **Inline Dashboard Buttons**: Send `/start` to your bot in Telegram. The **`🚀 Mini App`** button appears automatically for users, and **`🔐 Admin Panel`** (with the **`👑 Admin Panel`** Web App button inside it) appears for admins.
2. **Permanent Bot Menu Button**:
   - Message [@BotFather](https://t.me/BotFather).
   - Send `/setmenubutton` and select your bot.
   - Enter your Mini App URL: `https://app.yourdomain.com/app`
   - Set the button title (e.g. `Dashboard 📱` or `App 🚀`).
   - The Mini App is now pinned permanently beside the user's chat input field.

---

## 🔄 Updating Guide

Upgrading to the latest release does not require reinstalling or changing your configuration:

```bash
# 1. Navigate to the bot directory
cd remnawave-bot

# 2. Pull the latest release from GitHub
git pull origin main

# 3. Rebuild and restart the containers (zero database loss)
docker compose up -d --build

# 4. View live deployment logs
docker compose logs -f bot
```

> [!TIP]
> **Automatic Alembic Migrations**: Container startup runs `python -m bot.db.migrate && exec python -m bot.main`, automatically bringing your PostgreSQL schema up to the latest Alembic revision (`head`) on every upgrade. You can also trigger it manually anytime via `docker compose exec bot python -m bot.db.migrate`.

---

## ⚡ Redis Verification & Operational Monitoring

Remnabot leverages **Redis 7** for:
1. **FSM State Preservation**: Retains user conversation states across bot restarts (checkout, admin wizards, top-up receipts).
2. **FastCache & SWR**: Delivers sub-millisecond response times for Mini App endpoints (active plans, node health, subscription configs).
3. **Distributed Instance Lock**: Prevents multiple bot containers or processes from polling simultaneously (`remnabot:instance_lock`).
4. **Anti-Flood & Rate Limiting**: Redis counters protecting spin-wheel, speedtest, and coupon redemption against brute-force abuse.

### How to verify that Redis is active and being used:

#### Method 1: Check Bot Startup Logs (Fastest)
Run the following command on your server:
```bash
docker compose logs bot | grep -i "redis"
```
When Redis is properly connected, you will see:
```text
INFO | bot.main | Using RedisStorage for FSM.
```
*(If Redis is not configured or connection fails, it falls back to `Using MemoryStorage for FSM`)*.

#### Method 2: Ping Redis CLI inside Container
Verify that the Redis service is healthy and responding to authentication (uses `REDIS_PASSWORD` from `.env`):
```bash
docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" ping'
# Expected output: PONG
```

#### Method 3: Inspect Stored Keys
Check keys currently active in Redis (FSM state, Mini App caches, instance lock):
```bash
docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" keys "*"'
```
Typical keys you will observe:
* `fsm:*` — Active Telegram state machine contexts.
* `tma:*` — Cached Telegram Mini App user profiles and subscription configs.
* `remnabot:instance_lock:*` — Single-instance polling lock.

#### Method 4: Real-Time Command Monitor
Watch live database commands processed by Redis in real-time as users interact with the bot and Mini App:
```bash
docker compose exec -T redis sh -c 'redis-cli -a "$REDIS_PASSWORD" monitor'
```

---

## 📜 Logging, Diagnostics & Real-Time Auditing

Remnabot provides a multi-tier logging architecture designed for enterprise monitoring, auditability, and immediate incident response:

### 1. Live Container Logs (Docker)
The primary and fastest method to inspect real-time application behavior, incoming webhooks, background tasks, and error traces:

```bash
# Stream live logs in real time (follow mode)
docker compose logs -f bot

# View the latest 200 log entries with exact timestamps
docker compose logs --tail=200 -t bot

# Filter specifically for errors or warnings
docker compose logs bot | grep -E "ERROR|WARNING|CRITICAL"

# Monitor incoming SMS forwarder and bank deposit webhooks
docker compose logs -f bot | grep -i "webhook"
```

### 2. Persistent Log File on Disk (`LOG_FILE`)
Remnabot has built-in support for persisting logs to disk with an automated **RotatingFileHandler** (20 MB maximum per file with 5 backup archives, ensuring zero disk exhaustion):

1. Add the following variables to your `.env` file:
   ```env
   LOG_FILE=data/bot.log
   LOG_LEVEL=INFO   # Options: DEBUG, INFO, WARNING, ERROR, CRITICAL
   ```
2. Because the `botdata` volume maps to `/app/data` (or the `./data` directory on host), logs are safely preserved across container restarts and builds:
   ```bash
   # Follow the log file live on the host
   tail -f data/bot.log

   # Search for a specific Telegram ID or transaction
   grep "123456789" data/bot.log
   ```

### 3. Real-Time Telegram Forum Topics (Zero-CLI Monitoring)
Admins do not need SSH terminal access for everyday operational monitoring. Remnabot automatically streams categorized runtime events directly into designated Telegram Supergroup Forum Topics:

* **System Errors (`ADMIN_TOPIC_ERRORS`)**: Full stack traces, unhandled exceptions, and traceback dumps dispatched instantaneously.
* **SMS Webhook Logs (`ADMIN_TOPIC_SMS_LOGS`)**: Complete audit trail of incoming SMS webhooks, extracted bank card numbers, amounts, and automatic approval/rejection decisions.
* **Fiscal & Bandwidth Reports (`ADMIN_TOPIC_REPORTS`)**: Nightly (23:59), weekly, and monthly consolidated financial and server traffic summaries.
* **Nodes & Health Alerts (`ADMIN_TOPIC_NODES`)**: Server node offline/online notifications, CPU/RAM telemetry spikes, and panel sync statuses.

### 4. Linux Systemd Service (Non-Docker Deployments)
If running Remnabot as a native systemd unit:
```bash
# Follow live systemd journal logs
journalctl -u remnabot -f

# View the latest 100 log lines without paging
journalctl -u remnabot -n 100 --no-pager
```

---

## 🔍 Troubleshooting & Conflict Resolution

### 1. Hairpin NAT / Same-Server Loopback Timeout (`Connection timed out` on Port 443)
* **Symptom**: Browsers and Telegram servers reach `https://app.yourdomain.com` instantaneously from the internet, **but** running `curl -4 -i --max-time 8 -X POST https://app.yourdomain.com/api/webhooks/remnawave` (or firing Remnawave panel webhooks) from the **same VPS** hangs and fails with `Connection timed out`.
* **Cause**: Many VPS providers and firewalls block or misroute **Hairpin NAT** packets sent from a server to its own public IPv4/IPv6 interface.
* **Solution**:
  - **Telegram Bot Webhook** (`BOT_UPDATE_MODE=webhook`) is unaffected because Telegram's external servers connect from the internet.
  - For **Remnawave Panel ➔ Remnabot** on the same server, configure Remnawave's `.env` to use the internal `remnawave-network` Docker hostname instead of the public domain:
    ```env
    WEBHOOK_URL=http://remnawave-bot:8080/api/webhooks/remnawave
    ```
  - Keep `REMNAWAVE_BASE_URL` on your working panel HTTPS domain (`https://panel.yourdomain.com`) if hitting `http://remnawave:3000` directly disconnects without a response (some panel configs enforce Nginx-injected `Host` / `X-Forwarded-Proto` headers or TLS validation). Only switch `REMNAWAVE_BASE_URL` to `http://remnawave:3000` if direct container HTTP requests return `HTTP 200` in your environment.
  - For **co-hosted Xray (`remnanode` in `network_mode: host`) + Docker Nginx** when your Mini App domain uses DNS-Only (non-proxied) and times out from the same VPN node, either enable Cloudflare Proxy (**Full Strict**) or run the bundled idempotent hairpin-NAT installer (writes a persistent `systemd` unit without touching Docker's dynamic iptables rules):
    ```bash
    sudo bash scripts/setup_hairpin_fix.sh          # Auto-detects server IPv4 (or pass --ip <IPV4>)
    # To cleanly revert:
    sudo bash scripts/setup_hairpin_fix.sh --uninstall
    ```
    To ensure the Mini App's Privacy Check and Speedtest still show the real node IP (instead of the Docker bridge gateway `172.18.0.1`) on loopback requests, map local gateway IPs to your VPS public IP in `nginx.conf` via `map $remote_addr $real_client_ip` and pass `proxy_set_header X-Real-IP $real_client_ip;` inside your Mini App `server` block.
  - Verify direct container connectivity (`401 Invalid X-Remnawave-Signature` confirms live routing):
    ```bash
    docker exec remnawave node -e "fetch('http://remnawave-bot:8080/api/webhooks/remnawave',{method:'POST',body:'{}'}).then(async r=>console.log(r.status, await r.text()))"
    ```

### 2. IPv6 Slow DNS Fallback or Unreachable `curl` Hangs
* **Symptom**: Server-side `curl` commands hang on domains that advertise an IPv6 (`AAAA`) record when the VPS or Docker bridge lacks outbound IPv6 routing (often followed by timeouts or delayed IPv4 fallback).
* **Diagnosis & Fix**:
  - Test explicitly over IPv4 (`curl -4 -v --max-time 8 https://app.yourdomain.com/health`).
  - Prefer internal Docker DNS (`http://remnawave-bot:8080`, `http://remnawave:3000`) for container-to-container webhooks and API calls, or ensure IPv6 connectivity matches your DNS `AAAA` record (remove stale `AAAA` records if the host does not route IPv6).

### 3. `502 Bad Gateway` After Rebuilding or Restarting `remnawave-bot`
* **Cause 1 (Stale Nginx Upstream IP Cache)**: Nginx resolves `upstream remnabot { server remnawave-bot:8080; }` once at startup. Recreating `remnawave-bot` assigns a new internal container IP while Nginx still points at the old IP.
  ```bash
  docker exec remnawave-nginx nginx -t && docker restart remnawave-nginx
  ```
* **Cause 2 (`WEB_HOST=127.0.0.1` in `.env`)**: Never set `WEB_HOST=127.0.0.1` when running inside Docker; it binds aiohttp strictly to the container loopback interface. Keep `WEB_HOST` unset (defaults to `0.0.0.0` in `Dockerfile`) and use `WEB_BIND_IP=127.0.0.1` in `docker-compose.yml` to restrict host port exposure safely.

### 4. Webhook `405 Method Not Allowed` vs `404 Not Found` & Threshold Array Rules
* **`405 Method Not Allowed` in browser**: Normal! Both `/webhook/telegram` and `/api/webhooks/remnawave` accept `POST` requests only; browsers send `GET`. Always verify with `POST`.
* **`404 Not Found`**: Check that the latest code was pulled and the image rebuilt (`git pull && docker compose up -d --build`).
* **Remnawave `BANDWIDTH_USAGE_NOTIFICATIONS_THRESHOLD`**: Must be a valid JSON array with **no trailing comma** and **at most 5 integers** in ascending order (`25`–`95`), e.g. `[70, 75, 80, 90, 95]`.

---

## 💾 Migration & Server Relocation

To migrate Remnabot and all user balances, orders, and configurations to a new server, choose either the **Native JSON Backup (Recommended)** or the **PostgreSQL SQL Dump**.

### Method 1: Native JSON / Encrypted ZIP Backup (Recommended)

Remnabot includes an integrated backup engine (`bot/services/backup.py`) that exports all operational data (users, wallets, services, coupons, orders, settings, and logs) into a schema-agnostic, portable JSON format — compressed into an **AES-256 encrypted `.zip`** archive when `BACKUP_PASSWORD` is configured.

#### Step 1: Generate Backup on Current Server
You can generate a backup in two ways:
- **Via Telegram Bot**: Go to Admin Dashboard ➔ System Settings ➔ Tap **"💾 Backup Database"**. The bot will immediately send the encrypted `.zip` file to your Telegram chat.
- **Via Server CLI**:
  ```bash
  # Generate encrypted database backup inside the container
  docker compose exec bot python -c "
  import asyncio
  from bot.config import get_settings
  from bot.db.base import create_engine_and_sessionmaker
  from bot.services.backup import create_database_backup
  async def main():
      engine, sf = create_engine_and_sessionmaker()
      try:
          async with sf() as s:
              p = await create_database_backup(s, password=get_settings().BACKUP_PASSWORD, require_password=True)
              print('Created:', p)
      finally:
          await engine.dispose()
  asyncio.run(main())
  "

  # Copy generated backup from the container volume to host ./backups
  mkdir -p backups
  docker compose cp bot:/app/backups/. ./backups/
  ```
  The generated file is saved under `./backups/remnabot_backup_YYYYMMDD_HHMMSS.zip` (or `.json` if created without a password).

#### Step 2: Transfer Backup & Environment to New Server
```bash
scp backups/remnabot_backup_* .env root@NEW_SERVER_IP:/root/
```

#### Step 3: Setup & Restore on New Server
```bash
# 1. SSH into the new server and clone the repository
ssh root@NEW_SERVER_IP
git clone https://github.com/nzrmohammad/Remnabot.git remnawave-bot
cd remnawave-bot

# 2. Move your .env and backup file into place
mv /root/.env .env
mkdir -p backups
mv /root/remnabot_backup_* backups/

# 3. Start the containers (PostgreSQL schema is automatically provisioned on boot)
docker compose up -d

# 4. Copy the backup file into the container and restore (auto-uses BACKUP_PASSWORD from .env for .zip)
BACKUP_FILE=$(ls -t backups/remnabot_backup_* | head -n 1)
docker compose cp "$BACKUP_FILE" bot:/app/backups/
CONTAINER_BACKUP="/app/backups/$(basename "$BACKUP_FILE")"
docker compose exec -e CONTAINER_BACKUP="$CONTAINER_BACKUP" bot python -c "
import asyncio, os
from bot.config import get_settings
from bot.db.base import create_engine_and_sessionmaker
from bot.services.backup import restore_database_backup
async def main():
    engine, sf = create_engine_and_sessionmaker()
    try:
        async with sf() as s:
            await restore_database_backup(s, os.environ['CONTAINER_BACKUP'], password=get_settings().BACKUP_PASSWORD, replace_existing=True)
    finally:
        await engine.dispose()
asyncio.run(main())
"

# 5. Restart the bot container to refresh caches
docker compose restart bot
```

---

### Method 2: Standard PostgreSQL SQL Dump

Alternatively, you can perform a raw PostgreSQL dump:

```bash
# On Old Server:
docker compose exec -t db pg_dump -U remnabot remnabot > remnabot_backup.sql
scp remnabot_backup.sql .env root@NEW_SERVER_IP:/root/

# On New Server:
cd remnawave-bot
mv /root/.env .env
docker compose up -d
cat /root/remnabot_backup.sql | docker compose exec -T db psql -U remnabot remnabot
docker compose restart bot
```

---

## ⚙️ Configuration Guide (`.env`)

All primary credentials are configuration-driven via `.env` (see `.env.example`). Wallet gateways, card numbers, crypto wallets, rates, visual guides, and quotas can also be configured interactively from Telegram or the Admin Mini App.

| Variable | Required | Default | Description |
| :--- | :---: | :---: | :--- |
| `BOT_TOKEN` | **Yes** | — | Telegram Bot API token obtained from [@BotFather](https://t.me/BotFather). |
| `BOT_UPDATE_MODE` | No | `polling` | Telegram update delivery mode: `polling` (outbound) or `webhook` (HTTPS behind Nginx `443`). |
| `TELEGRAM_WEBHOOK_PATH` | No | `/webhook/telegram` | Local HTTP route path registered on aiohttp when `BOT_UPDATE_MODE=webhook`. |
| `TELEGRAM_WEBHOOK_URL` | No | *(auto)* | Optional full public HTTPS URL; automatically defaults to `WEB_APP_URL + TELEGRAM_WEBHOOK_PATH`. |
| `TELEGRAM_WEBHOOK_SECRET` | No | *(auto)* | Optional `X-Telegram-Bot-Api-Secret-Token`; auto-derived from `BOT_TOKEN` if empty. |
| `TELEGRAM_WEBHOOK_DROP_PENDING` | No | `false` | Set `true` to discard queued Telegram updates when registering the webhook on boot. |
| `ADMIN_IDS` | **Yes** | — | Numeric Telegram IDs of super-administrators (e.g. `123456789` or `[111,222]`). |
| `ADMIN_CHAT_ID` | **Yes** | — | Target Admin Supergroup or Channel ID for receipts, logs, and backups (e.g. `-1001234567890`). |
| `REMNAWAVE_BASE_URL` | **Yes** | — | Base URL of your Remnawave v3+ Panel (e.g. `http://host.docker.internal:3000`). |
| `REMNAWAVE_TOKEN` | **Yes** | — | API Token generated in Remnawave Panel (`Admin ➔ API Tokens`). |
| `REMNAWAVE_WEBHOOK_ENABLED` | No | `false` | Enables real-time signed webhook ingestion from Remnawave Panel (`user.*` / `node.*`). |
| `REMNAWAVE_WEBHOOK_PATH` | No | `/api/webhooks/remnawave` | Webhook listener route path registered on the aiohttp server. |
| `REMNAWAVE_WEBHOOK_SECRET` | No | *(empty)* | HMAC-SHA256 shared secret matching Remnawave Panel's `WEBHOOK_SECRET_HEADER`. |
| `POSTGRES_USER` | **Yes** (Docker) | `remnabot` | PostgreSQL database role used by `docker-compose.yml`. |
| `POSTGRES_PASSWORD` | **Yes** | — | Required strong password for the isolated PostgreSQL 16 container. |
| `POSTGRES_DB` | **Yes** (Docker) | `remnabot` | PostgreSQL database name created on initial startup. |
| `DATABASE_URL` | **Yes** | — | PostgreSQL async connection string (`postgresql+asyncpg://user:pass@host:5432/dbname`). |
| `REDIS_PASSWORD` | **Yes** | — | Required strong authentication password for the Redis 7 container (`--requirepass`). |
| `REDIS_URL` | No | *(empty)* | Redis connection URL (`redis://:pass@redis:6379/0`) for FSM persistence, FastCache & locks. |
| `BACKUP_PASSWORD` | **Yes** | — | Strong encryption key for daily automated database backups (AES-encrypted ZIP). |
| `WEB_ENABLED` | No | `true` | Enables the built-in aiohttp TMA & REST server. |
| `WEB_HOST` | No | `127.0.0.1` | Server bind host (`Dockerfile` automatically sets `WEB_HOST=0.0.0.0` inside Docker). |
| `WEB_PORT` | No | `8080` | Internal container/host HTTP port for the TMA server behind your reverse proxy. |
| `WEB_BIND_IP` | No | `127.0.0.1` | Host interface binding in `docker-compose.yml` (`127.0.0.1` recommended, or `0.0.0.0`). |
| `WEB_APP_URL` | No | *(empty)* | Public HTTPS URL of your Mini App (enables WebApp buttons & `/open-client` smart links). |
| `DNS_LEAK_DOMAIN` | No | *(empty)* | Optional delegated subdomain for self-hosted DNS leak detection (e.g. `leak.yourdomain.com`, installed via `sudo bash scripts/setup_dns_leak.sh --domain leak.yourdomain.com`). |
| `DNS_LEAK_LOCAL_URL` | No | `http://127.0.0.1:8053` | Internal endpoint of `scripts/dns_leak_responder.py` (`http://host.docker.internal:8053` inside Docker; never exposed publicly). |
| `ABUSEIPDB_API_KEY` | No | *(empty)* | Optional AbuseIPDB v2 API key to show real IP blacklist risk (`0–100%`) in Connection Check (free tier: 1,000 checks/day rolling limit, cached 6h per IP in Redis). |
| `REMNAWAVE_DOCKER_NETWORK` | No | `remnawave-network` | Name of the external Docker bridge network shared with Remnawave / Nginx. |
| `ADMIN_TOPIC_TOPUPS`..`SMS_LOGS` | No | *(empty)* | 11 optional Forum Topic IDs (`TOPUPS`, `ORDERS`, `SUPPORT`, `ALERTS`, `REPORTS`, `NODES`, `CRYPTO`, `ERRORS`, `BACKUPS`, `SMS_MANUAL`, `SMS_LOGS`). |
| `CRYPTO_ENABLED` / `TON_*` | No | `false` | Enable TON payments (`TON_WALLET_ADDRESS`, `TON_RATE_TOMAN`). |
| `TRX_ENABLED` / `TRX_*` | No | `false` | Enable Tron (TRX) payments (`TRX_WALLET_ADDRESS`, `TRX_RATE_TOMAN`). |
| `POL_ENABLED` / `POL_*` | No | `false` | Enable Polygon (POL) payments (`POL_WALLET_ADDRESS`, `POL_RATE_TOMAN`). |
| `BNB_ENABLED` / `BNB_*` | No | `false` | Enable BNB Smart Chain BEP-20 (`BNB_WALLET_ADDRESS`, `BNB_RATE_TOMAN`). |
| `DOGE_ENABLED` / `DOGE_*` | No | `false` | Enable Dogecoin (`DOGE_WALLET_ADDRESS`, `DOGE_RATE_TOMAN`). |
| `SOL_ENABLED` / `SOL_*` | No | `false` | Enable Solana (`SOL_WALLET_ADDRESS`, `SOL_RATE_TOMAN`). |
| `XRP_ENABLED` / `XRP_*` | No | `false` | Enable Ripple (`XRP_WALLET_ADDRESS`, `XRP_RATE_TOMAN`). |
| `XLM_ENABLED` / `XLM_*` | No | `false` | Enable Stellar (`XLM_WALLET_ADDRESS`, `XLM_RATE_TOMAN`). |
| `USDT_RATE_TOMAN` / `EUR_RATE_TOMAN` | No | `0` | Reference USDT & EUR prices in Toman used for rate conversions & fallback pricing. |
| `IRAN_PROXY` | No | *(empty)* | Optional HTTP/SOCKS5 proxy for querying Iranian crypto exchanges from a foreign VPS. |
| `TONCENTER_API_KEY` | No | *(empty)* | Optional TonCenter v2 API key sent via `X-API-Key` to prevent public rate limiting. |
| `POLYGON_RPC_URLS` / `BSC_RPC_URLS` / `SOLANA_RPC_URLS` | No | *(empty)* | Optional comma-separated custom RPC endpoints prioritized ahead of public RPC fallbacks. |
| `CARD_NUMBER` / `CARD_HOLDER` | No | *(empty)* | Bank card number and holder name for card-to-card top-ups. |
| `CARD_AUTO_ENABLED` | No | `false` | Enables automated SMS forwarder card-to-card approval (`SMS_WEBHOOK_SECRET`, `SMS_FORWARDER_APP=auto\|forapp\|sms_forwarder`). |
| `TOPUP_MIN_AMOUNT` / `TOPUP_MAX_AMOUNT` | No | `10000` / `50000000` | Minimum & maximum wallet top-up bounds in Toman. |
| `EXPIRY_GRACE_DAYS` / `EXPIRY_REMIND_DAYS` | No | `3` / `"3,1,0"` | Grace days after expiry & reminder milestones (`EXPIRY_CHECK_INTERVAL_MINUTES=60`, `ALERT_CHECK_INTERVAL_MINUTES=180`). |
| `TIMEZONE` | No | `Asia/Tehran` | IANA timezone for scheduled reports, billing cycles, and Jalali dates. |
| `LOG_LEVEL` / `LOG_FILE` / `SENTRY_DSN` | No | `INFO` / *(empty)* | Logging verbosity, persistent rotating log path (e.g. `data/bot.log`), and optional Sentry DSN. |

---

## 💎 Crypto Gateways & Recommended Wallets

Always configure **non-custodial (self-custody)** receiving wallet addresses in Admin Settings rather than custodial exchange deposit wallets:

> [!IMPORTANT]
> **Why Self-Custody Receiving Wallets?**
> Automated amount-matched chains (`TRX`, `POL`, `BNB`, `DOGE`, `SOL`, `XRP`, `XLM`) identify user invoices by exact decimal suffixes without needing exchange Destination Tags or Memos. Using a personal non-custodial wallet ensures funds never freeze due to missing Tags/Memos and prevents exchange internal sweeps or dynamic deposit-address rotation.

| Coin | Network | Address Prefix | Destination Tag / Memo | Best Recommended Wallets |
| :--- | :--- | :--- | :--- | :--- |
| **TON** | The Open Network | `UQ...` / `EQ...` | Comment (`memo`) auto-filled | **Tonkeeper** (Best), **MyTonWallet**, **Trust Wallet** |
| **TRX** | TRON Mainnet | `T...` (34 chars) | Not required | **TronLink** (Best dApp support), **Trust Wallet**, **Exodus** |
| **POL** | Polygon PoS (EVM) | `0x...` (42 chars) | Not required | **MetaMask** (Best dApp/Web3), **Trust Wallet**, **Rabby** |
| **BNB** | BNB Smart Chain (`BEP-20`) | `0x...` (42 chars, NOT `bnb1`) | Not required | **Trust Wallet**, **MetaMask**, **Binance Web3 Wallet** |
| **DOGE** | Dogecoin Mainnet | `D...` (NOT `0x`) | Not required | **Trust Wallet**, **Exodus**, **MyDoge** |
| **SOL** | Solana Mainnet | Base58 (`32-44` chars) | Not required | **Phantom** (Best), **Solflare** (`Solana Pay`), **Trust Wallet** |
| **XRP** | XRP Ledger (`XRPL`) | `r...` (`25-35` chars) | Optional / Leave blank (`>= 1 XRP` reserve on new XRPL wallets) | **Xaman (Xumm)** (Dedicated XRPL gold standard), **Trust Wallet**, **Exodus** |
| **XLM** | Stellar Mainnet | `G...` (56 chars uppercase) | Not required / Leave blank | **LOBSTR** (Dedicated Stellar gold standard), **Trust Wallet**, **Exodus** |

> [!TIP]
> **Multi-Chain Convenience**: If you prefer one mobile app to hold and monitor **TRX, POL, BNB, DOGE, SOL, XRP, and XLM** under a single 12-word recovery phrase, **Trust Wallet** or **Exodus** works cleanly across all of them. For dedicated Web3/network power features, pair **Tonkeeper** (TON), **Phantom** (SOL), **Xaman** (XRP), and **LOBSTR** (XLM).

---

## ⏰ Background Schedulers & Lifecycle Engine

Remnabot executes asynchronous automation routines using internal non-blocking schedulers (`bot/main.py`):

| Task Name | Responsibility |
| :--- | :--- |
| `reconcile_loop` | Synchronizes Remnawave subscribers with PostgreSQL, links Telegram IDs, and recovers stale orders. |
| `remnawave_snapshot_loop` | Caches bulk panel user telemetry in FastCache to avoid N+1 panel scans. |
| `nodes_monitor_loop` | Monitors cluster node connect/disconnect states (auto-deleting prior alerts per node), CPU/RAM load, SSL expirations, and dispatches Infra Billing due reminders. |
| `traffic_monitor_loop` | Tracks periodic traffic deltas for analytics charts and top consumer stats. |
| `devices_loop` | Inspects active HWID sessions and alerts users when newly connected devices appear. |
| `expiry_loop` & `auto_renew_sweep_loop` | Sends pre-expiry reminders, runs auto-renewals, enforces grace periods, and disables expired accounts. |
| `alerts_loop` | Evaluates bandwidth thresholds (`80%`, `90%`, `100%`) and sends renewal nudges. |
| `nobitex_rate_loop`, `ton_watcher_loop` & `multi_chain_watcher_loop` | Polls crypto exchange rates (`TON/USDT/TRX/POL/BNB/DOGE/SOL/XRP/XLM`), optionally auto-syncs rates with anti-spike guards, and watches incoming transfers across all chains. |
| `birthday_sweep_loop` & `wheel_reminder_loop` | Dispatches birthday perks and lucky-wheel streak/spin reminders. |
| `retention_loop` | Runs 2-stage win-back retention campaigns minting personalized single-use user-bound coupons. |
| `auto_backup_loop` | Creates daily encrypted JSON backups (`BACKUP_PASSWORD`), rotates rolling Telegram history, and supports secondary off-site channels. |
| `nightly_report_loop` / `weekly_report_loop` / `monthly_report_loop` | Compiles executive bandwidth, fiscal, and country breakdown reports (retaining rolling 2-day nightly comparison reports in the admin topic). |
| `heartbeat_loop` | Touches temporary heartbeat file every 60s for Docker `HEALTHCHECK` liveness. |

---

## 🧪 Testing & Quality Assurance

Remnabot includes **887 automated Python tests + 51 JavaScript tests (938 total)** covering database migrations, security guards, CSS specificity & `!important` budget (`tests/test_css_guard.py`), asset build integrity, REST APIs, and aiogram handlers, backed by bounded CI (`timeout-minutes: 20`, per-test timeout, and PostgreSQL lock timeouts):

```bash
# Build production CSS & minified JS bundles (tailwind.min.css + dist/*.min.js)
npm run build:assets

# Run Node.js frontend helper & regression tests
npm run test:js

# Verify JavaScript syntax across all static modules
for f in bot/web/static/js/*.js; do node --check "$f"; done

# Perform Python lint & import checks (matches CI)
ruff check bot/ alembic/ tests/

# Run static security scan (matches CI)
bandit -r bot/ -ll -q -x bot/web/static/

# Execute full pytest suite
pytest tests/ -q
```

---

## 👨‍💻 Community & License

- **Author**: Mohammad
- **Telegram Channel**: [@Nzrmohammad](https://t.me/Nzrmohammad)
- **License**: [MIT License](LICENSE)
