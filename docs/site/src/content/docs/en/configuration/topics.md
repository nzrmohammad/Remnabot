---
title: Admin Forum Topics
description: Route receipts, orders, alerts, error logs, and backups into dedicated Telegram forum topics
---

Remnabot separates operational notifications into **Telegram Supergroup Forum Topics**. Set `ADMIN_CHAT_ID` to your supergroup ID (`-100...`), then assign each `message_thread_id` in `.env` or Admin Settings.

## Topic Reference

| `.env` Variable | Admin Setting Key | Purpose |
| :--- | :--- | :--- |
| `ADMIN_TOPIC_TOPUPS` | `topic_topups` | Manual card receipts, Stars top-ups, and deposit approvals |
| `ADMIN_TOPIC_ORDERS` | `topic_orders` | Purchases and subscription renewals |
| `ADMIN_TOPIC_SUPPORT` | `topic_support` | User support messages and tickets |
| `ADMIN_TOPIC_ALERTS` | `topic_alerts` | System alerts and `reconcile` reports |
| `ADMIN_TOPIC_REPORTS` | `topic_reports` | Nightly, weekly, and monthly executive reports |
| `ADMIN_TOPIC_NODES` | `topic_nodes` | Node up/down events, resource limits, SSL & billing reminders |
| `ADMIN_TOPIC_CRYPTO` | `topic_crypto` | Exchange rate alerts and confirmed crypto deposits |
| `ADMIN_TOPIC_ERRORS` | `topic_errors` | Exceptions, tracebacks, and webhook watchdog alerts |
| `ADMIN_TOPIC_BACKUPS` | `topic_backups` | Daily AES-256 encrypted database backups |
| `ADMIN_TOPIC_SMS_MANUAL` | `topic_sms_manual` | Manual bank SMS paste channel for admins |
| `ADMIN_TOPIC_SMS_LOGS` | `topic_sms_logs` | Incoming SMS webhook logs (`credited` / `unmatched_deposit`) |

:::tip[Automatic Duplicate Alert Cleanup]
When `auto_clean_reports` is enabled, repeated alerts with matching signatures are replaced in-place so the error topic stays clean.
:::
