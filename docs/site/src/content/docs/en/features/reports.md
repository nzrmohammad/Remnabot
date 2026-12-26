---
title: Reports & Node Monitoring
description: Nightly, weekly, and Jalali monthly reports, clean_reports scopes, and node health loops
---

Remnabot ships with automated user and executive report schedulers plus continuous Remnawave node monitoring. All schedules follow `TIMEZONE` (default `Asia/Tehran`).

## Report Schedule

| Report | Schedule | Notes |
| :--- | :--- | :--- |
| **Nightly** | Daily at `23:59` | Usage & account summary (merged into weekly/monthly on Fridays and month-end) |
| **Weekly** | Fridays at `23:59` | 7-day usage summary (skipped on the last day of a Jalali month) |
| **Monthly** | Last day of Jalali month at `23:59` | Full monthly digest with automatic leap-year Esfand handling (`29`/`30` days) |
| **Wheel Reminder** | Every `60s` | Notifies eligible users after the 24h spin cooldown expires |

## Clean Report Scopes (`clean_reports`)

New lifecycle notices replace the previous message in the same scope to keep chats tidy:

- `reports` — periodic digests
- `alerts` — traffic and expiry alerts
- `invoices` — payment receipts and invoices
- `maintenance` — maintenance & service status notices
- `wheel` — lucky wheel reminders
- `promotions` — flash sales & campaigns

## Node Monitoring & Snapshot Caching

- `nodes_monitor_loop` checks node online/offline state, resource limits, billing renewals, and SSL expiry, reporting to `topic_nodes`.
- `remnawave_snapshot_loop` refreshes cluster state every **`90s`** and warms bandwidth chart caches (`bandwidth-stats`) every **`10m`** to avoid overloading the Remnawave panel.

## Screenshots

<div class="shot-grid">
  <img src="/images/screenshot-reports.png" alt="Mini App reports view" loading="lazy" />
  <img src="/images/screenshot-admin-users.png" alt="Admin users management" loading="lazy" />
</div>
