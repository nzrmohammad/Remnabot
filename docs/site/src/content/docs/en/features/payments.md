---
title: Payments & Wallet
description: Manual & automated card top-ups, Telegram Stars, and multi-chain crypto
---

Every financial mutation executes inside an atomic database transaction with idempotency keys and conditional SQL updates to prevent double-spends or duplicate credits.

## 1. Card-to-Card (Manual & Automated)

- **Manual receipt:** Users upload a transfer receipt routed to `topic_topups` for admin approval.
- **Automated bank SMS:** Incoming SMS webhooks at `POST /api/webhooks/sms` match unique-amount pending invoices and credit balances automatically.
- Optional phone-number verification can be enforced before enabling card top-ups.

## 2. Multi-Chain Crypto

Supported networks monitored by background watchers:

`TON` · `TRX` · `POL` · `BNB` · `DOGE` · `SOL` · `XRP` · `XLM`

Configure dedicated RPC/API keys in `.env` to avoid public rate limits:

```ini
TONCENTER_API_KEY=your_toncenter_api_key
POLYGON_RPC_URLS=https://polygon-rpc.com,https://polygon-bor-rpc.publicnode.com
BSC_RPC_URLS=https://bsc-dataseed.binance.org,https://bsc-rpc.publicnode.com
SOLANA_RPC_URLS=https://api.mainnet-beta.solana.com,https://solana-rpc.publicnode.com
```

## 3. Telegram Stars (XTR)

Enable `stars_enabled` in Admin Settings and configure `stars_rate_toman` dynamically without restarting the bot.
