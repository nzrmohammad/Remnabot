---
title: Access Modes & Deep Links
description: Control bot access modes, mandatory channel join gate, and /start deep links
---

## Access Modes (`access_mode`)

Editable live from Admin Settings without restarting the bot:

| Value | Behavior |
| :--- | :--- |
| `open` | Anyone can start and register (default). |
| `invite_only` | New users must enter via a valid referral, campaign, gift, drop, giveaway, or pay-link deep link. |
| `closed` | Maintenance mode; non-admins receive `MAINTENANCE_NOTICE`. |

:::note[Admin Bypass]
Superadmins (`ADMIN_IDS`) and delegated RBAC admins (`admin_roles_json`) always retain full access even during maintenance mode.
:::

## Mandatory Channel Join Gate

Enable `join_gate_enabled` and set `join_gate_channel` (`@YourChannel` or `-100...`):
- Users must join the channel before claiming a trial or spinning the lucky wheel.
- Real-time `chat_member` tracking pauses access if a user leaves and automatically resumes pending trial/wheel flows when they rejoin.

## Supported `/start` Deep Links

| Pattern | Action |
| :--- | :--- |
| `?start=ref_<telegram_id>` | Attach referral inviter |
| `?start=ad_<code>` | Attribute advertising campaign |
| `?start=gift_<code>` | Claim a gift card |
| `?start=drop_<code>` | Claim a share from a group Red Packet |
| `?start=gw_<code>` | Enter a scheduled giveaway |
| `?start=pay_<code>` | Pay a shared `Pay for Me` link from wallet |
| `?start=verify_phone` | Prompt immediately for phone-number verification |
