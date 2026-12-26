---
title: کارت‌به‌کارت خودکار (پیامک بانکی)
description: راه‌اندازی تایید خودکار واریزهای بانکی با ForApp یا SMS Forwarder
---

در حالت کارت‌به‌کارت خودکار، برای هر فاکتور یک **مبلغ یکتا** (مبلغ پایه + پسوند تصادفی کوچک) ساخته می‌شود. وقتی پیامک واریز از گوشی متصل به حساب بانکی به وبهوک ارسال شود، سیستم مبلغ را تطبیق داده و کیف پول را به‌صورت آنی و اتمیک شارژ می‌کند.

## ۱. فعال‌سازی در تنظیمات پنل ادمین

1. گزینه **`card_auto_enabled`** را روشن کنید.
2. **`card_number`** و **`card_holder`** را دقیق وارد کنید.
3. یک کلید مخفی قوی برای **`sms_webhook_secret`** بسازید و ذخیره کنید.
4. نوع اپلیکیشن فورواردر (`sms_forwarder_app`) را روی `auto`، `forapp` یا `sms_forwarder` قرار دهید.
5. *(توصیه‌شده)* شناسه تاپیک‌های `topic_sms_logs` و `topic_sms_manual` را ست کنید.

## ۲. تنظیم اپلیکیشن فورواردر روی گوشی

- **آدرس وبهوک (POST):**
  ```text
  https://app.yourdomain.com/api/webhooks/sms
  ```
- **هدرهای احراز هویت پشتیبانی‌شده** (یکی کافی است):
  - `Authorization: Bearer <sms_webhook_secret>`
  - `X-SMS-Token: <sms_webhook_secret>`
  - `X-API-Key: <sms_webhook_secret>`
  - `X-Auth-Token: <sms_webhook_secret>`
  - یا فیلد `api_key` / `token` داخل بدنه JSON

## ۳. نمونه Payload و تست سریع با `curl`

وبهوک `POST /api/webhooks/sms` با فیلدهای متنوع ForApp و SMS Forwarder سازگار است:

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

| فیلد JSON | نام‌های جایگزین پشتیبانی‌شده | توضیح |
| :--- | :--- | :--- |
| `sender` | `from`, `phone`, `bank` | سرشماره یا نام بانک ارسال‌کننده |
| `body` | `message`, `text`, `content`, `msg` | متن کامل پیامک بانکی |
| `id` | هدر `Idempotency-Key` | شناسه یکتا برای جلوگیری از ثبت تکراری |
| `amount` + `unit` | `rial` (پیش‌فرض) یا `toman` | مقدار عددی مستقیم (مناسب ForApp) |
| `api_key` | `token` | توکن احراز هویت در بدنه JSON (جایگزین هدر) |
| `test` | `true` / `1` | ارسال درخواست تست بدون شارژ کیف پول |

تست اتصال وبهوک از ترمینال سرور:

```bash
curl -i -X POST https://app.yourdomain.com/api/webhooks/sms \
  -H "Content-Type: application/json" \
  -H "X-SMS-Token: YOUR_SMS_WEBHOOK_SECRET" \
  -d '{"sender":"blubank","body":"تست اتصال وبهوک","test":true}'
```

## ۴. رفتارهای امنیتی و ضدتقلب

- **Idempotency Key:** پیامک‌های تکراری با کلید یکسان نادیده گرفته می‌شوند (`action=duplicate_ignored`).
- **واریزهای بدون فاکتور منطبق:** با وضعیت `unmatched_deposit` در جدول `bank_sms_logs` و تاپیک `topic_sms_logs` ثبت می‌شوند تا ادمین بررسی کند.
- **محدودیت نرخ (Rate Limit):** درخواست‌ها به ازای هر IP در Redis محدود می‌شوند (`rl:sms_webhook_req:<ip>`).
- **احراز شماره همراه:** در صورت فعال بودن `card_require_phone_verification` و `card_phone_iran_only`، کاربر باید شماره `+98` متعلق به همان اکانت تلگرام را به اشتراک بگذارد.

## پیش‌نمایش کارت‌به‌کارت خودکار در مینی‌اپ

<div class="shot-grid">
  <img src="/images/screenshot-card-auto.png" alt="صفحه پرداخت کارت‌به‌کارت خودکار" loading="lazy" />
</div>
