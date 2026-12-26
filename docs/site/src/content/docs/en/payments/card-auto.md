---
title: Automated Card (SMS)
description: Set up automatic bank deposit matching using ForApp or SMS Forwarder
---

Each automated card-to-card invoice allocates a **unique exact amount** (base amount plus a small suffix). When your phone forwards the incoming bank deposit SMS to Remnabot, the wallet is credited atomically and immediately.

## 1. Enable in Admin Settings

1. Turn on **`card_auto_enabled`**.
2. Set **`card_number`** and **`card_holder`**.
3. Generate a strong **`sms_webhook_secret`**.
4. Select `sms_forwarder_app` (`auto`, `forapp`, or `sms_forwarder`).
5. *(Recommended)* Configure `topic_sms_logs` and `topic_sms_manual`.

## 2. Configure the Forwarder App

- **Webhook URL (POST):**
  ```text
  https://app.yourdomain.com/api/webhooks/sms
  ```
- **Accepted Auth Headers** (use any one):
  - `Authorization: Bearer <sms_webhook_secret>`
  - `X-SMS-Token: <sms_webhook_secret>`
  - `X-API-Key: <sms_webhook_secret>`
  - `X-Auth-Token: <sms_webhook_secret>`
  - Or `api_key` / `token` inside the JSON payload

## 3. Sample Payload & Quick `curl` Test

`POST /api/webhooks/sms` accepts common JSON field aliases used by ForApp and SMS Forwarder:

```json
{
  "sender": "+989999987641",
  "body": "واریز 1,309,400 ریال به حساب شما",
  "amount": 1309400,
  "unit": "rial",
  "id": "unique-sms-id-001",
  "test": false
}
```

| JSON Field | Supported Aliases | Description |
| :--- | :--- | :--- |
| `sender` | `from`, `phone`, `bank` | Sender bank name or phone number |
| `body` | `message`, `text`, `content`, `msg` | Raw SMS text |
| `id` | `Idempotency-Key` header | Unique ID to deduplicate retries |
| `amount` + `unit` | `rial` (default) or `toman` | Direct numeric amount (ForApp friendly) |
| `api_key` | `token` | Auth secret in JSON body (alternative to headers) |
| `test` | `true` / `1` | Dry-run connectivity test without crediting wallets |

Verify connectivity from your server shell:

```bash
curl -i -X POST https://app.yourdomain.com/api/webhooks/sms \
  -H "Content-Type: application/json" \
  -H "X-SMS-Token: YOUR_SMS_WEBHOOK_SECRET" \
  -d '{"sender":"blubank","body":"webhook connectivity test","test":true}'
```

## 4. Anti-Fraud & Safety

- **Idempotency Keys:** Repeated SMS deliveries are safely ignored (`action=duplicate_ignored`).
- **Unmatched Deposits:** Deposits without a matching pending invoice are recorded as `unmatched_deposit` in `bank_sms_logs` and reported to `topic_sms_logs`.
- **Rate Limiting:** Incoming requests are rate-limited per client IP in Redis (`rl:sms_webhook_req:<ip>`).
- **Phone Verification:** Optionally require Iranian (`+98`) contact verification matching the acting Telegram user (`card_require_phone_verification`, `card_phone_iran_only`).

## Mini App Preview

<div class="shot-grid">
  <img src="/images/screenshot-card-auto.png" alt="Automated card-to-card payment screen" loading="lazy" />
</div>
