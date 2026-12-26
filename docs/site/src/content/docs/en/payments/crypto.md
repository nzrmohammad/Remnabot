---
title: Crypto Gateways & Rates
description: Configure 8 native blockchain payment gateways, dedicated RPC URLs, and auto rate sync
---

Remnabot supports **8 blockchain networks** directly, monitored by `ton_watcher_loop` and `multi_chain_watcher_loop`.

## Supported Networks

| Symbol | Network | Admin Settings |
| :--- | :--- | :--- |
| `TON` | The Open Network | `crypto_enabled` / `ton_wallet_address` |
| `TRX` | TRON (TRC20) | `trx_enabled` / `trx_wallet_address` |
| `POL` | Polygon | `pol_enabled` / `pol_wallet_address` |
| `BNB` | BNB Smart Chain (BEP-20) | `bnb_enabled` / `bnb_wallet_address` |
| `DOGE` | Dogecoin | `doge_enabled` / `doge_wallet_address` |
| `SOL` | Solana | `sol_enabled` / `sol_wallet_address` |
| `XRP` | Ripple | `xrp_enabled` / `xrp_wallet_address` |
| `XLM` | Stellar | `xlm_enabled` / `xlm_wallet_address` |

## Recommended Self-Custody Wallets

Always use **non-custodial receiving addresses** so amount-matched payments never freeze due to missing exchange Destination Tags or Memos:

| Coin | Address Prefix | Memo / Tag | Recommended Wallets |
| :--- | :--- | :--- | :--- |
| `TON` | `UQ...` / `EQ...` | Auto-filled comment | **Tonkeeper**, MyTonWallet, Trust Wallet |
| `TRX` | `T...` (34 chars) | Not required | **TronLink**, Trust Wallet, Exodus |
| `POL` | `0x...` (42 chars) | Not required | **MetaMask**, Trust Wallet, Rabby |
| `BNB` | `0x...` (BEP-20) | Not required | **Trust Wallet**, MetaMask, Binance Web3 |
| `DOGE` | `D...` | Not required | **Trust Wallet**, Exodus, MyDoge |
| `SOL` | Base58 (32–44 chars) | Not required | **Phantom**, Solflare, Trust Wallet |
| `XRP` | `r...` (`>= 1 XRP` reserve) | Leave blank | **Xaman (Xumm)**, Trust Wallet, Exodus |
| `XLM` | `G...` (56 chars) | Leave blank | **LOBSTR**, Trust Wallet, Exodus |

## Dedicated RPC & API Keys (`.env`)

Avoid public rate limiting under load by supplying dedicated endpoints:

```ini
TONCENTER_API_KEY=your_toncenter_api_key
POLYGON_RPC_URLS=https://polygon-rpc.com,https://polygon-bor-rpc.publicnode.com
BSC_RPC_URLS=https://bsc-dataseed.binance.org,https://bsc-rpc.publicnode.com
SOLANA_RPC_URLS=https://api.mainnet-beta.solana.com,https://solana-rpc.publicnode.com
```

## Auto Rate Sync & `IRAN_PROXY`

- Enable `crypto_auto_rate_sync_enabled` with a volatility guard (`crypto_auto_rate_max_delta_pct`).
- If hosted outside Iran, set `IRAN_PROXY` in `.env` when querying domestic exchange APIs:

```ini
IRAN_PROXY=http://user:pass@iran-proxy.example.com:8080
```
