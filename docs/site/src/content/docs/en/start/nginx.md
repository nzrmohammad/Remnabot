---
title: Nginx & HTTPS Setup
description: Reverse proxy configuration with Nginx for the Mini App, Telegram webhook, Remnawave webhook, and bank SMS webhook
---

To serve the **Telegram Mini App**, **`webhook` mode**, **Remnawave real-time webhooks**, and **bank SMS webhooks**, place the bot web server (port `8080`) behind a TLS reverse proxy.

## Recommended Nginx Configuration

Create `/etc/nginx/sites-available/remnabot.conf`:

```nginx
server {
    listen 80;
    server_name app.yourdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name app.yourdomain.com;

    ssl_certificate     /etc/letsencrypt/live/app.yourdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/app.yourdomain.com/privkey.pem;

    client_max_body_size 32m;

    location / {
        proxy_pass http://127.0.0.1:8080;
        proxy_http_version 1.1;

        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_read_timeout 60s;
        proxy_send_timeout 60s;
    }
}
```

## Enable Site & Issue TLS Certificate

```bash
ln -s /etc/nginx/sites-available/remnabot.conf /etc/nginx/sites-enabled/
nginx -t && systemctl reload nginx
certbot --nginx -d app.yourdomain.com
```

## Endpoints Exposed Behind Nginx

| Path | Purpose |
| :--- | :--- |
| `/app` & `/admin` | User Mini App and Web Admin Console |
| `/webhook/telegram` | Telegram Bot API updates in `webhook` mode |
| `/api/webhooks/remnawave` | Real-time Remnawave panel events |
| `/api/webhooks/sms` | Incoming bank SMS forwarder webhooks |
| `/health` & `/metrics` | Uptime monitoring and runtime metrics |

:::caution[Cloudflare WAF Rules]
If proxied through Cloudflare, ensure Bot Fight Mode / WAF rules do not challenge or block `/webhook/telegram`, `/api/webhooks/remnawave`, or `/api/webhooks/sms`.
:::

## Register the Permanent Mini App Menu Button

Pin the Mini App beside the Telegram message input field:

1. Message [`@BotFather`](https://t.me/BotFather) and send `/setmenubutton`.
2. Select your bot.
3. Enter `https://app.yourdomain.com/app`.
4. Set a button title (e.g. `Dashboard 📱`).
