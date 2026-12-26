---
title: رمزارزها و نرخ خودکار
description: پیکربندی درگاه‌های چندزنجیره‌ای کریپتو، RPC اختصاصی و همگام‌سازی نرخ
---

Remnabot از **۸ شبکه رمزارزی** به‌صورت مستقیم و بدون واسطه پشتیبانی می‌کند. تمام فاکتورها توسط حلقه‌های پس‌زمینه (`ton_watcher_loop` و `multi_chain_watcher_loop`) بررسی و پس از تأیید تراکنش روی بلاک‌چین شارژ می‌شوند.

## شبکه‌های پشتیبانی‌شده

| نماد | شبکه | کلید فعال‌سازی |
| :--- | :--- | :--- |
| `TON` | The Open Network | `crypto_enabled` / `ton_wallet_address` |
| `TRX` | TRON (TRC20) | `trx_enabled` / `trx_wallet_address` |
| `POL` | Polygon | `pol_enabled` / `pol_wallet_address` |
| `BNB` | BNB Smart Chain (BEP-20) | `bnb_enabled` / `bnb_wallet_address` |
| `DOGE` | Dogecoin | `doge_enabled` / `doge_wallet_address` |
| `SOL` | Solana | `sol_enabled` / `sol_wallet_address` |
| `XRP` | Ripple | `xrp_enabled` / `xrp_wallet_address` |
| `XLM` | Stellar | `xlm_enabled` / `xlm_wallet_address` |

## کیف‌پول‌های پیشنهادی (Self-Custody)

همیشه از آدرس **کیف‌پول شخصی (غیرحضانتی)** استفاده کنید تا واریزها به‌خاطر نبود Destination Tag/Memo در صرافی‌ها قفل نشوند:

| ارز | پیشوند آدرس | Memo / Tag | کیف‌پول پیشنهادی |
| :--- | :--- | :--- | :--- |
| `TON` | `UQ...` / `EQ...` | خودکار پر می‌شود | **Tonkeeper**, MyTonWallet, Trust Wallet |
| `TRX` | `T...` (۳۴ کاراکتر) | لازم نیست | **TronLink**, Trust Wallet, Exodus |
| `POL` | `0x...` (۴۲ کاراکتر) | لازم نیست | **MetaMask**, Trust Wallet, Rabby |
| `BNB` | `0x...` (BEP-20) | لازم نیست | **Trust Wallet**, MetaMask, Binance Web3 |
| `DOGE` | `D...` | لازم نیست | **Trust Wallet**, Exodus, MyDoge |
| `SOL` | Base58 (۳۲ تا ۴۴ کاراکتر) | لازم نیست | **Phantom**, Solflare, Trust Wallet |
| `XRP` | `r...` (حداقل `1 XRP` رزرو) | خالی بگذارید | **Xaman (Xumm)**, Trust Wallet, Exodus |
| `XLM` | `G...` (۵۶ کاراکتر) | خالی بگذارید | **LOBSTR**, Trust Wallet, Exodus |

## کلیدهای RPC اختصاصی در `.env`

برای جلوگیری از خطای Rate Limit روی نودهای عمومی، کلیدهای اختصاصی خود را تنظیم کنید:

```ini
TONCENTER_API_KEY=your_toncenter_api_key
POLYGON_RPC_URLS=https://polygon-rpc.com,https://polygon-bor-rpc.publicnode.com
BSC_RPC_URLS=https://bsc-dataseed.binance.org,https://bsc-rpc.publicnode.com
SOLANA_RPC_URLS=https://api.mainnet-beta.solana.com,https://solana-rpc.publicnode.com
```

## همگام‌سازی نرخ و `IRAN_PROXY`

- با فعال کردن `crypto_auto_rate_sync_enabled` در پنل ادمین، نرخ ارزها به‌صورت دوره‌ای با محافظ نوسان (`crypto_auto_rate_max_delta_pct`) به‌روزرسانی می‌شود.
- اگر سرور خارج از ایران باشد و دسترسی مستقیم به صرافی داخلی محدود باشد، می‌توانید `IRAN_PROXY` را در `.env` تنظیم کنید:

```ini
IRAN_PROXY=http://user:pass@iran-proxy.example.com:8080
```
