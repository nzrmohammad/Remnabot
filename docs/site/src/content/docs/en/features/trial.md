---
title: Trial Service (Direct & Tunnel)
description: How the Direct/Tunnel trial submenu and channel join gate work
---

When a user taps **Trial Service** (`service:new`) on the welcome screen, Remnabot presents a two-option submenu:

- **⚡ Direct** (`service:trial:direct`): Runs the standard automated free-trial provisioning flow.
- **🚇 Tunnel** (`service:trial:tunnel`): Prompts the user to contact support, automatically attaching a support link button when `support_contact` is configured in Admin Settings.

## Direct Trial Flow

1. If `join_gate_enabled` is on and `join_gate_channel` is set, the bot checks channel membership first.
2. Non-members receive a **Verify** button and automatically advance once they join the channel.
3. Users enter a username (`3`–`32` alphanumeric/underscore characters), and the trial account is provisioned using `trial_traffic_gb` and `trial_duration_days`.
4. Users who already claimed a trial (`has_claimed_trial`) are routed to the Services menu.

## Disabling Free Trials

If `trial_enabled` is turned off in Admin Settings, the button falls back to the free-text service request prompt.
