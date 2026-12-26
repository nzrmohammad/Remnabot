---
title: تاپیک‌های سوپرگروه ادمین
description: جداسازی کامل اعلان‌ها، رسیدها، سفارش‌ها، خطاها و بک‌آپ‌ها در تاپیک‌های تلگرام
---

Remnabot می‌تواند تمام رویدادها را در یک **سوپرگروه دارای Topics** تفکیک کند تا اعلان‌ها روی هم انباشته نشوند. ابتدا شناسه سوپرگروه را در `ADMIN_CHAT_ID` قرار دهید و سپس `message_thread_id` هر تاپیک را در `.env` یا تنظیمات پنل ادمین وارد کنید.

## فهرست کامل تاپیک‌ها

| متغیر `.env` | کلید پنل | محتوای ارسال‌شده |
| :--- | :--- | :--- |
| `ADMIN_TOPIC_TOPUPS` | `topic_topups` | رسیدهای کارت‌به‌کارت دستی، شارژهای استارز و تأیید واریزها |
| `ADMIN_TOPIC_ORDERS` | `topic_orders` | گزارش خریدها و تمدید اشتراک‌ها |
| `ADMIN_TOPIC_SUPPORT` | `topic_support` | پیام‌ها و تیکت‌های پشتیبانی کاربران |
| `ADMIN_TOPIC_ALERTS` | `topic_alerts` | هشدارهای سیستمی و گزارش `reconcile` |
| `ADMIN_TOPIC_REPORTS` | `topic_reports` | گزارش‌های دوره‌ای شبانه، هفتگی و ماهانه |
| `ADMIN_TOPIC_NODES` | `topic_nodes` | قطع/وصل شدن سرورها (نودها)، هشدار منابع و سررسید SSL/بیلینگ |
| `ADMIN_TOPIC_CRYPTO` | `topic_crypto` | نرخ‌های ارز و واریزهای تاییدشده رمزارزی |
| `ADMIN_TOPIC_ERRORS` | `topic_errors` | خطاها، استثنائات، کرش‌ها و هشدارهای نگهبان وبهوک |
| `ADMIN_TOPIC_BACKUPS` | `topic_backups` | فایل‌های بک‌آپ روزانه رمزنگاری‌شده (`ZIP / AES-256`) |
| `ADMIN_TOPIC_SMS_MANUAL` | `topic_sms_manual` | محل پیست کردن دستی پیامک بانکی توسط ادمین |
| `ADMIN_TOPIC_SMS_LOGS` | `topic_sms_logs` | لاگ وبهوک پیامک بانکی و تصمیم‌های تطبیق (`credited` / `unmatched_deposit`) |

:::tip[پاک‌سازی هوشمند اعلان‌های تکراری]
با فعال بودن `auto_clean_reports`، پیام‌های تکراری مثل هشدارهای یکسان در تاپیک خطاها به‌صورت خودکار با پیام جدید جایگزین می‌شوند تا تاپیک مرتب بماند.
:::
