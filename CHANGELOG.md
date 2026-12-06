# Changelog

All notable changes to **Remnabot** are documented in this file.

## [Unreleased]

### Added
- **Unified Bot & Mini App RBAC**: Extended `admin_roles_json` (`superadmin`, `finance`, `support`) enforcement across Telegram bot handlers and dynamic admin menu filtering.
- **Connection Troubleshooter (`support:diagnose`)**: Self-service diagnostics inside Support inspecting account status, quota, expiry, HWID device slots, and live node health before opening a ticket.
- **TMA Deep-Link Buttons & Clean Lifecycle Notices**: Added `?tab=shop` WebApp shortcuts on expiry/alert notifications and automatic cleanup of prior expiry/alert messages when `clean_reports` is active.
- **1-Click `metrics_token` Generator & Prometheus Config**: Added random token generation & copy buttons in Admin Mini App System Settings plus `deploy/prometheus.yml.example`.
- **Configurable Blockchain RPCs & TonCenter Key**: Added optional `.env` overrides (`TONCENTER_API_KEY`, `POLYGON_RPC_URLS`, `BSC_RPC_URLS`, `SOLANA_RPC_URLS`).
- **Per-User Hourly Traffic & Country Attribution**: Added `UserHourlyTrafficSnapshot` (`alembic` `0010`) and cluster/user chart attribution.

### Security & Fixes
- **Fail-Closed `/metrics`**: Returns `HTTP 403` in production until `metrics_token` is configured; added `/metrics` rate limiting and `XRP`/`XLM` routes to the sensitive top-up rate-limit bucket.
- **`FastCache.clear()` & Error Sanitization**: Implemented post-restore cache invalidation preserving rate limits/FSM, fixed DNS rebinding window and exception sanitization in `admin_infra_tools.py` & `admin_health_api.py`.
- **Card-Auto & Expiry Polish**: Added 30-minute unique-only grace window for late bank SMS, removed `(grace)` and `(یک کلیک)` jargon in user notices, and excluded disabled/stale expired accounts from nightly/periodic spam.
