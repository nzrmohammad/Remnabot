---
title: Frequently Asked Questions
description: Answers to common setup, webhook, Unicode, and operations questions for Remnabot
---

### Can fancy Unicode names or emojis (like `Λ M I R Я Ξ Z Λ`) break the database?
No. PostgreSQL runs UTF-8, and `full_name` is `VARCHAR(128)` (counted in characters, not bytes). User-supplied strings rendered in Telegram HTML messages are escaped via `html.escape()`.

### Should I use `polling` or `webhook` mode?
- **`polling`:** Default and zero-ingress; great for quick testing or servers without a domain.
- **`webhook`:** Lower latency and shares your Mini App HTTPS endpoint, protected by `_webhook_watchdog_loop` (recommended for production).

### Do other Docker bot containers on the same server interfere with this bot?
Not if each bot uses its own distinct `BOT_TOKEN` and separate Nginx route/port. Conflicts only happen if two running services accidentally share the same `BOT_TOKEN` (a `polling` instance calls `delete_webhook()` on startup and clears the webhook).

### Why didn't a Telegram network blip appear in the error topic?
`error_reporter.py` intentionally filters transient Telegram polling/network errors from the error topic to avoid alert storms. Check `docker compose logs -f bot` for raw transport errors.

### Which settings apply live without restarting the container?
Most store settings — card details, limits, crypto/Stars rates, `access_mode` (`open`/`invite_only`/`closed`), join gate, trial settings, and forum topics — are stored in `AppSetting` and take effect immediately.

### How do I change the documentation site domain?
Update `SITE_URL` on line 5 of `docs/site/astro.config.mjs` and rebuild with `npm run build`.
