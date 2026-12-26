---
title: Mini App & Admin Panel
description: Overview of the Telegram Mini App dashboard and web admin console
---

Set `WEB_APP_URL` to your public HTTPS endpoint (proxied via Nginx / Caddy / Cloudflare with valid TLS) to enable the Mini App and web admin panel:

```ini
WEB_APP_URL=https://app.yourdomain.com
```

## Key Web Routes

| Path | Purpose |
| :--- | :--- |
| `/app` | User Mini App (dashboard, shop, wallet, profile, support) |
| `/admin` | Multi-role Admin Console (overview, users, plans, top-ups, settings) |
| `/health` | Healthcheck endpoint for uptime monitors |
| `/metrics` | Runtime metrics (protected by `metrics_token`) |

## Screenshots

<div class="shot-grid">
  <img src="/images/screenshot-dashboard.png" alt="User Mini App Dashboard" loading="lazy" />
  <img src="/images/screenshot-wallet.png" alt="Mini App Wallet" loading="lazy" />
  <img src="/images/screenshot-admin.png" alt="Web Admin Panel" loading="lazy" />
</div>

## Admin RBAC Roles

- **`superadmin`**: Full access to all endpoints and system settings (`.env` `ADMIN_IDS` are immutable superadmins).
- **`finance`**: Overview, read-only users, wallet, top-ups, plans, coupons, campaigns, and logs.
- **`support`**: Overview, user management, support tickets, and logs.
