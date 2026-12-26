---
title: Backups & Restore
description: Daily AES-256 encrypted database backups and retention settings
---

Every night at **`01:30`** (`TIMEZONE`), Remnabot exports the database into an **AES-256 encrypted ZIP** archive and delivers it to your backups topic.

## Required Configuration

```ini
# AES-256 ZIP password (REQUIRED — backups abort if unset)
BACKUP_PASSWORD=generate_a_strong_backup_password_here

# Dedicated backup forum topic ID
ADMIN_TOPIC_BACKUPS=123
```

:::caution[Keep Your Backup Password Safe]
If `BACKUP_PASSWORD` is missing, the scheduler intentionally refuses to create an unencrypted dump and logs a `CRITICAL` alert. Always store a copy of the password off-server.
:::

## Additional Admin Controls

- **`secondary_backup_channel`:** Mirror encrypted backups to a secondary Telegram channel.
- **`backup_telegram_keep_count`:** Number of recent Telegram backup archives to keep (`1`–`20`, default `5`).

## Storage Location

Archives persist inside the `botbackups` Docker volume (`/app/backups` inside the container).
