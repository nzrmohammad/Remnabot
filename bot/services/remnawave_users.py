"""Remnawave user and subscription operations mixin."""
import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class RemnawaveUsersMixin:
    """Mixin for Remnawave user and subscription lifecycle management."""

    _client: httpx.AsyncClient

    async def get_users_by_telegram_id(self, telegram_id: int) -> list[dict[str, Any]] | None:
        """Return all panel users whose `telegramId` equals the given ID.

        Remnawave endpoint: GET /api/users/stream?telegramId={telegramId}
        Returns [] when nothing was found, None when the panel is
        unreachable (so callers can tell "no account" apart from
        "panel down" and must NOT de-verify the user on None).
        """
        try:
            resp = await self._client.get(
                "/api/users/stream",
                params={"telegramId": str(telegram_id), "size": 1000},
            )
            if resp.status_code == 404:
                resp = await self._client.get(
                    "/api/users",
                    params={"telegramId": str(telegram_id), "size": 1000},
                )
            if resp.status_code == 404:
                return []
            resp.raise_for_status()
            data = resp.json().get("response") or {}
            raw_users = data if isinstance(data, list) else (data.get("users") or [])
            # Filter locally to guarantee no cross-user account leakage
            return [
                u for u in raw_users
                if str(u.get("telegramId") or u.get("telegram_id") or "") == str(telegram_id)
            ]
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 404:
                return []
            logger.warning("Remnawave API status error (telegram_id=%s, code=%s): %s", telegram_id, exc.response.status_code, exc)
            return None
        except httpx.HTTPError as exc:
            logger.warning("Remnawave API transient error (telegram_id=%s): %s", telegram_id, exc)
            return None
        except Exception as exc:
            logger.warning("Remnawave unexpected error (telegram_id=%s): %s", telegram_id, exc)
            return None

    async def get_user_connection_keys(
        self,
        user_id: int | str,
        short_uuid: str | None = None,
        user_uuid: str | None = None,
    ) -> list[str] | None:
        """Fetch connection keys for user via official Remnawave API:
        1. GET /api/subscriptions/connection-keys/{userId}
        2. GET /api/subscriptions/by-short-uuid/{shortUuid}/raw
        3. GET /api/subscriptions/by-short-uuid/{shortUuid}
        4. GET /api/subscriptions/connection-keys/{userUuid}
        Returns list of connection keys (base64 or plaintext strings) or None on error.
        """
        def _extract_keys(data: Any, raw_text: str = "") -> list[str]:
            if isinstance(data, list):
                extracted = []
                for item in data:
                    if isinstance(item, str) and item.strip():
                        extracted.append(item.strip())
                    elif isinstance(item, dict):
                        val = item.get("uri") or item.get("link") or item.get("key") or item.get("config")
                        if val:
                            extracted.append(str(val).strip())
                if extracted:
                    return extracted

            if isinstance(data, dict):
                candidates = (
                    data.get("enabledKeys")
                    or data.get("keys")
                    or data.get("connectionKeys")
                    or data.get("configs")
                )
                if isinstance(candidates, list) and candidates:
                    extracted = []
                    for item in candidates:
                        if isinstance(item, str) and item.strip():
                            extracted.append(item.strip())
                        elif isinstance(item, dict):
                            val = item.get("uri") or item.get("link") or item.get("key") or item.get("config")
                            if val:
                                extracted.append(str(val).strip())
                    if extracted:
                        return extracted

                raw_val = data.get("raw") or data.get("text") or data.get("subscription")
                if isinstance(raw_val, str) and raw_val.strip():
                    return [raw_val.strip()]

            if raw_text and any(proto in raw_text for proto in ("vless://", "vmess://", "trojan://", "ss://")):
                return [raw_text.strip()]

            return []

        endpoints: list[str] = [f"/api/subscriptions/connection-keys/{user_id}"]
        if short_uuid and str(short_uuid).strip():
            su = str(short_uuid).strip()
            endpoints.append(f"/api/subscriptions/by-short-uuid/{su}/raw")
            endpoints.append(f"/api/subscriptions/by-short-uuid/{su}")
            endpoints.append(f"/api/sub/{su}")
            endpoints.append(f"/sub/{su}")
        if user_uuid and str(user_uuid).strip() and str(user_uuid).strip() != str(user_id).strip():
            endpoints.append(f"/api/subscriptions/connection-keys/{str(user_uuid).strip()}")

        for ep in endpoints:
            try:
                headers = {"Accept": "application/json, text/plain, */*"}
                if "/sub/" in ep:
                    headers["User-Agent"] = "v2rayNG/1.8.5"
                resp = await self._client.get(ep, headers=headers)
                if resp.status_code == 200:
                    text_body = resp.text.strip()
                    try:
                        json_body = resp.json()
                        res_obj = json_body.get("response") if isinstance(json_body, dict) and "response" in json_body else json_body
                        keys = _extract_keys(res_obj, text_body)
                        if keys:
                            return keys
                    except Exception:
                        pass
                    if not text_body.lower().startswith(("<!doctype", "<html")) and len(text_body) > 10:
                        return [text_body]
            except Exception as exc:
                logger.debug("Remnawave connection keys endpoint %s error: %s", ep, exc)

        return None

    async def telegram_id_exists(self, telegram_id: int) -> bool | None:
        """True if registered, False if not found, None if panel is down."""
        users = await self.get_users_by_telegram_id(telegram_id)
        if users is None:
            return None
        return bool(users)

    async def get_all_panel_users(self, size: int = 1000) -> list[dict[str, Any]] | None:
        """Return all panel users with transparent deduplication and pagination support."""
        seen_keys: set[str] = set()
        all_users: list[dict[str, Any]] = []

        def _add_users(users_chunk: list[dict[str, Any]]) -> None:
            for u in users_chunk:
                if not isinstance(u, dict):
                    continue
                ukey = str(u.get("id") or u.get("uuid") or "")
                if ukey:
                    if ukey not in seen_keys:
                        seen_keys.add(ukey)
                        all_users.append(u)
                else:
                    all_users.append(u)

        try:
            resp = await self._client.get("/api/users/stream", params={"size": size})
            if resp.status_code == 200:
                data = resp.json().get("response") or {}
                users = data if isinstance(data, list) else (data.get("users") or [])
                _add_users(users)
                if len(users) < size:
                    self._consecutive_panel_errors = 0
                    return all_users

                page = 1
                while True:
                    p_resp = await self._client.get("/api/users", params={"page": page, "size": size})
                    if p_resp.status_code != 200:
                        break
                    p_data = p_resp.json().get("response") or {}
                    p_users = p_data if isinstance(p_data, list) else (p_data.get("users") or [])
                    if not p_users:
                        break
                    _add_users(p_users)
                    if len(p_users) < size:
                        break
                    page += 1
                self._consecutive_panel_errors = 0
                return all_users

            page = 1
            while True:
                resp = await self._client.get("/api/users", params={"page": page, "size": size})
                resp.raise_for_status()
                data = resp.json().get("response") or {}
                users = data if isinstance(data, list) else (data.get("users") or [])
                _add_users(users)
                if len(users) < size:
                    break
                page += 1
            self._consecutive_panel_errors = 0
            return all_users
        except Exception as exc:
            self._consecutive_panel_errors = getattr(self, "_consecutive_panel_errors", 0) + 1
            if self._consecutive_panel_errors >= 3:
                logger.error(
                    "CRITICAL: Remnawave panel is DOWN! get_all_panel_users failed %d times consecutively: %s",
                    self._consecutive_panel_errors,
                    exc,
                )
            else:
                logger.warning(
                    "Remnawave get_all_panel_users transient error (attempt %d/3): %s",
                    self._consecutive_panel_errors,
                    exc,
                )
            return all_users if all_users else None

    async def get_panel_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        """Return user details from the panel by user_id."""
        try:
            resp = await self._client.get(f"/api/users/{user_id}")
            if resp.status_code == 404:
                return None
            resp.raise_for_status()
            data = resp.json().get("response")
            return data if isinstance(data, dict) else None
        except httpx.HTTPError as exc:
            logger.error("Remnawave get_panel_user_by_id error (user_id=%s): %s", user_id, exc)
            return None

    async def reset_user_traffic(self, user_id: int) -> bool:
        """Reset consumed traffic for this user."""
        try:
            resp = await self._client.post(
                f"/api/users/{user_id}/actions/reset-traffic", json={}
            )
            if resp.status_code in (200, 201, 204):
                return True
            patch_resp = await self._client.patch(
                "/api/users",
                json={"id": user_id, "usedTrafficBytes": 0},
            )
            return patch_resp.status_code in (200, 201, 204)
        except httpx.HTTPError as exc:
            logger.error("Remnawave reset_user_traffic error (user_id=%s): %s", user_id, exc)
            return False

    async def revoke_user_subscription(self, user_id: int | str, user_uuid: str | None = None) -> dict[str, Any] | None:
        """Revoke subscription for user (generate new short UUID / sub link)."""
        endpoints = [
            f"/api/users/{user_id}/actions/revoke",
            f"/api/users/{user_uuid}/actions/revoke" if user_uuid else None,
            f"/api/users/{user_id}/actions/revoke-sub",
            f"/api/users/{user_id}/actions/revoke-subscription",
        ]
        payloads = [
            {"revokeOnlyPasswords": False},
            {},
        ]
        for ep in endpoints:
            if not ep:
                continue
            for p in payloads:
                try:
                    resp = await self._client.post(ep, json=p)
                    if resp.status_code in (200, 201):
                        data = resp.json().get("response") or resp.json()
                        return data if isinstance(data, dict) else {"success": True}
                except (httpx.HTTPError, ValueError) as exc:
                    logger.debug("Remnawave revoke_user_subscription endpoint %s failed: %s", ep, exc)
                    continue

        # Bulk fallback attempt
        if user_uuid or user_id:
            try:
                bulk_payload = {"uuids": [str(user_uuid)]} if user_uuid else {"userIds": [int(user_id)]}
                resp = await self._client.post("/api/users/bulk/revoke-subscription", json=bulk_payload)
                if resp.status_code in (200, 201):
                    data = resp.json().get("response") or resp.json()
                    return data if isinstance(data, dict) else {"success": True}
            except (httpx.HTTPError, ValueError) as exc:
                logger.debug("Remnawave bulk revoke-subscription failed: %s", exc)

        logger.warning("Remnawave revoke_user_subscription failed across all endpoints for user %s", user_id)
        return None

    async def get_internal_squads(self) -> list[dict[str, Any]]:
        """Fetch internal squads from Remnawave panel."""
        for path in ("/api/internal-squads", "/api/squads"):
            try:
                resp = await self._client.get(path)
                if resp.status_code == 200:
                    data = resp.json().get("response") or resp.json()
                    if isinstance(data, list):
                        return data
                    if isinstance(data, dict):
                        return data.get("internalSquads") or data.get("squads") or []
            except httpx.HTTPError as exc:
                logger.debug("Remnawave squad path %s failed: %s", path, exc)
        return []

    async def get_internal_squad_accessible_nodes(self, squad_uuid: str) -> list[dict[str, Any]]:
        """Fetch panel nodes accessible by a given internal squad UUID."""
        if not squad_uuid:
            return []
        for path in (
            f"/api/internal-squads/{squad_uuid}/accessible-nodes",
            f"/api/squads/{squad_uuid}/accessible-nodes",
        ):
            try:
                resp = await self._client.get(path)
                if resp.status_code == 200:
                    payload = resp.json()
                    data = payload.get("response") if isinstance(payload, dict) and "response" in payload else payload
                    if isinstance(data, list):
                        return data
                    if isinstance(data, dict):
                        for key in ("accessibleNodes", "activeNodes", "nodes"):
                            val = data.get(key)
                            if isinstance(val, list):
                                return val
            except httpx.HTTPError as exc:
                logger.debug("Remnawave accessible-nodes path %s failed: %s", path, exc)
        return []

    async def set_user_squads(self, user_id: int, squad_uuids: list[str]) -> dict[str, Any] | None:
        """Assign squad UUIDs to an existing user."""
        payload = {
            "id": user_id,
            "activeInternalSquads": squad_uuids,
        }
        try:
            resp = await self._client.patch("/api/users", json=payload)
            resp.raise_for_status()
            data = resp.json()
            result = data.get("response") if isinstance(data, dict) else data
            return result if result is not None else {}
        except httpx.HTTPError as exc:
            logger.error("Remnawave set_user_squads error (user_id=%s): %s", user_id, exc)
            return None

    async def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        """Look up a panel user by exact username.

        Returns user dict or None if not found or on error.
        """
        try:
            resp = await self._client.get(f"/api/users/by-username/{username}")
            if resp.status_code == 200:
                data = resp.json().get("response") or resp.json()
                if isinstance(data, dict):
                    return data
            elif resp.status_code == 404:
                # Try fallback query filter
                stream_resp = await self._client.get("/api/users", params={"username": username})
                if stream_resp.status_code == 200:
                    data = stream_resp.json().get("response") or stream_resp.json()
                    users = data if isinstance(data, list) else (data.get("users") or [])
                    for u in users:
                        if str(u.get("username", "")).lower() == username.lower():
                            return u
            return None
        except httpx.HTTPError as exc:
            logger.error("Remnawave get_user_by_username error (username=%s): %s", username, exc)
            return None

    async def delete_user(self, user_id: int) -> bool:
        """Delete a user in the panel."""
        try:
            resp = await self._client.delete(f"/api/users/{user_id}")
            resp.raise_for_status()
            return True
        except Exception as exc:
            logger.error("Remnawave delete_user error: %s", exc)
            return False

    async def create_user(
        self,
        username: str,
        expire_days: int | None = None,
        traffic_gb: int | None = None,
        telegram_id: int | None = None,
        squad_uuids: list[str] | None = None,
        expire_at_iso: str | None = None,
        traffic_limit_bytes: int | None = None,
        traffic_limit_strategy: str | None = None,
        hwid_device_limit: int | None = None,
        internal_squads: list[str] | None = None,
        **kwargs: Any,
    ) -> dict[str, Any] | None:
        """Create a new user in the panel.

        Supports both high-level arguments (expire_days, traffic_gb, squad_uuids)
        and exact panel arguments (expire_at_iso, traffic_limit_bytes, internal_squads).
        Returns user dict (including `subscriptionUrl`) or None on failure.
        """
        now = datetime.now(timezone.utc)

        # Calculate expireAt
        if expire_at_iso:
            final_expire = expire_at_iso
        elif expire_days is not None:
            final_expire = (now + timedelta(days=expire_days)).isoformat()
        else:
            final_expire = (now + timedelta(days=36500)).isoformat()

        # Calculate trafficLimitBytes
        if traffic_limit_bytes is not None:
            final_traffic = int(traffic_limit_bytes)
        elif traffic_gb is not None:
            final_traffic = int(traffic_gb * (1024**3))
        else:
            final_traffic = 0

        # Squads
        final_squads = internal_squads or squad_uuids or kwargs.get("activeInternalSquads")

        payload: dict[str, Any] = {
            "username": username,
            "expireAt": final_expire,
            "trafficLimitBytes": final_traffic,
        }
        if telegram_id:
            payload["telegramId"] = telegram_id
        if final_squads:
            payload["activeInternalSquads"] = final_squads
        if traffic_limit_strategy:
            payload["trafficLimitStrategy"] = traffic_limit_strategy
        if hwid_device_limit is not None:
            payload["hwidDeviceLimit"] = hwid_device_limit

        try:
            resp = await self._client.post("/api/users", json=payload)
            resp.raise_for_status()
            return resp.json().get("response")
        except httpx.HTTPError as exc:
            logger.error("Remnawave create_user error: %s", exc)
            return None

    async def update_user_subscription(
        self,
        user_id: int,
        expire_at: str | datetime | None = None,
        traffic_limit_bytes: int | None = None,
        status: str = "ACTIVE",
        traffic_limit_strategy: str | None = None,
        add_days: int = 0,
        add_traffic_gb: int = 0,
        expire_at_iso: str | None = None,
        **kwargs: Any,
    ) -> dict[str, Any] | None:
        """Update or extend a user's subscription in the Remnawave panel.

        Supports explicit targets (expire_at / expire_at_iso string/datetime, traffic_limit_bytes,
        traffic_limit_strategy, status) as well as relative increments (add_days, add_traffic_gb).
        """
        payload: dict[str, Any] = {"id": user_id}
        if status:
            payload["status"] = str(status).strip().upper()
        if traffic_limit_strategy:
            payload["trafficLimitStrategy"] = traffic_limit_strategy

        # Explicit expire date (supports expire_at and expire_at_iso)
        target_expire = expire_at if expire_at is not None else (expire_at_iso or kwargs.get("expire_at_iso"))
        if target_expire is not None:
            if isinstance(target_expire, datetime):
                payload["expireAt"] = target_expire.isoformat()
            elif isinstance(target_expire, str) and target_expire.strip():
                payload["expireAt"] = target_expire.strip()

        # Explicit traffic limit in bytes
        if traffic_limit_bytes is not None:
            payload["trafficLimitBytes"] = int(traffic_limit_bytes)

        # Handle incremental days / gb if provided
        if add_days > 0 or add_traffic_gb > 0:
            current = await self.get_panel_user_by_id(user_id)
            if not current:
                logger.error("Cannot update user %s: not found in panel", user_id)
                return None
            now = datetime.now(timezone.utc)
            if add_days > 0 and "expireAt" not in payload:
                current_expire = current.get("expireAt")
                if current_expire:
                    base_date = datetime.fromisoformat(str(current_expire).replace("Z", "+00:00"))
                    if base_date < now:
                        base_date = now
                else:
                    base_date = now
                new_expire = base_date + timedelta(days=add_days)
                payload["expireAt"] = new_expire.isoformat()

            if add_traffic_gb > 0 and "trafficLimitBytes" not in payload:
                current_limit = int(current.get("trafficLimitBytes", 0) or 0)
                new_limit = current_limit + (add_traffic_gb * (1024**3))
                payload["trafficLimitBytes"] = new_limit

        try:
            resp = await self._client.patch("/api/users", json=payload)
            if resp.status_code in (400, 404, 422):
                user_uuid = await self._resolve_user_uuid(user_id)
                if user_uuid:
                    uuid_payload = {k: v for k, v in payload.items() if k != "id"}
                    uuid_payload["uuid"] = user_uuid
                    retry_resp = await self._client.patch("/api/users", json=uuid_payload)
                    if retry_resp.is_success:
                        return retry_resp.json().get("response")
            resp.raise_for_status()
            return resp.json().get("response")
        except httpx.HTTPError as exc:
            logger.error("Remnawave update_user_subscription error (user_id=%s): %s", user_id, exc)
            return None

    async def _resolve_user_uuid(self, user_id: int | str) -> str | None:
        """Resolve panel user UUID from user_id (supports direct UUID, get_by_id, and panel scan)."""
        raw = str(user_id or "").strip()
        if not raw:
            return None
        if "-" in raw and len(raw) >= 32:
            return raw
        user_obj = await self.get_panel_user_by_id(user_id)
        if isinstance(user_obj, dict) and user_obj.get("uuid"):
            return str(user_obj["uuid"])
        if hasattr(self, "get_all_panel_users"):
            try:
                all_users = await self.get_all_panel_users() or []
                for u in all_users:
                    if str(u.get("id")) == raw and u.get("uuid"):
                        return str(u["uuid"])
            except Exception:
                pass
        return None

    async def set_user_status(self, user_id: int | str, status: str) -> dict[str, Any] | None:
        """Update a user's status in the Remnawave panel across v1/v2 API schemas.

        Allowed statuses: 'ACTIVE', 'DISABLED', 'LIMITED', 'EXPIRED'.
        """
        norm_status = str(status or "DISABLED").strip().upper()
        id_key = "uuid" if isinstance(user_id, str) and "-" in user_id and len(user_id) >= 32 else "id"
        payload = {id_key: user_id, "status": norm_status}

        last_exc: Exception | None = None
        last_body = ""
        try:
            resp = await self._client.patch("/api/users", json=payload)
            if resp.is_success:
                return resp.json().get("response")
            last_body = getattr(resp, "text", "")[:240]
            if resp.status_code not in (400, 404, 422):
                resp.raise_for_status()
        except httpx.HTTPError as exc:
            last_exc = exc

        # Remnawave v2 fallback: resolve UUID + try PATCH with uuid and /actions/{disable|enable}
        resolved_uuid = await self._resolve_user_uuid(user_id)
        targets: list[str] = []
        if resolved_uuid:
            targets.append(resolved_uuid)
        if str(user_id) not in targets:
            targets.append(str(user_id))

        if resolved_uuid and id_key != "uuid":
            try:
                resp_u = await self._client.patch("/api/users", json={"uuid": resolved_uuid, "status": norm_status})
                if resp_u.is_success:
                    return resp_u.json().get("response")
                last_body = getattr(resp_u, "text", "")[:240]
            except httpx.HTTPError as exc:
                last_exc = exc

        action_name = {"DISABLED": "disable", "ACTIVE": "enable"}.get(norm_status)
        if action_name:
            for target in targets:
                try:
                    act_resp = await self._client.post(f"/api/users/{target}/actions/{action_name}", json={})
                    if act_resp.is_success:
                        return act_resp.json().get("response") or {"id": user_id, "status": norm_status}
                    last_body = getattr(act_resp, "text", "")[:240]
                except httpx.HTTPError as exc:
                    last_exc = exc

        logger.error(
            "Remnawave set_user_status error (user_id=%s, status=%s): %s %s",
            user_id,
            norm_status,
            last_exc or "Panel rejected update",
            last_body,
        )
        return None

    async def update_user_fields(self, user_id: int, **fields: Any) -> dict[str, Any] | None:
        """Update arbitrary user fields in Remnawave panel."""
        payload: dict[str, Any] = {"id": user_id, **fields}
        try:
            resp = await self._client.patch("/api/users", json=payload)
            resp.raise_for_status()
            return resp.json().get("response")
        except httpx.HTTPError as exc:
            logger.error("Remnawave update_user_fields error (user_id=%s): %s", user_id, exc)
            return None

    async def bulk_update_users(
        self,
        users_list: list[dict[str, Any]],
        extra_gb: int = 0,
        extra_days: int = 0,
    ) -> dict[str, Any]:
        """Perform bulk credit or extension across users in safe concurrent batches."""
        now_utc = datetime.now(timezone.utc)
        success_count = 0
        failed_count = 0

        async def _update_single(user: dict[str, Any]) -> bool:
            u_id = user.get("id")
            if not u_id:
                return False

            payload: dict[str, Any] = {"id": u_id}

            if extra_gb > 0:
                current_limit = int(user.get("trafficLimitBytes") or 0)
                payload["trafficLimitBytes"] = current_limit + (extra_gb * (1024**3))

            if extra_days > 0:
                current_expire_raw = user.get("expireAt") or user.get("expire")
                base_dt = now_utc
                if current_expire_raw:
                    try:
                        parsed = datetime.fromisoformat(str(current_expire_raw).replace("Z", "+00:00"))
                        if parsed > now_utc:
                            base_dt = parsed
                    except Exception as exc:
                        logger.warning("Failed to parse expire date %s: %s", current_expire_raw, exc)
                new_expire = base_dt + timedelta(days=extra_days)
                payload["expireAt"] = new_expire.isoformat()

            try:
                resp = await self._client.patch("/api/users", json=payload)
                return resp.status_code in (200, 201, 204)
            except Exception as e:
                logger.warning("Bulk update failed for user %s: %s", u_id, e)
                return False

        chunk_size = 15
        for i in range(0, len(users_list), chunk_size):
            chunk = users_list[i : i + chunk_size]
            results = await asyncio.gather(*(_update_single(u) for u in chunk), return_exceptions=True)
            for res in results:
                if res is True:
                    success_count += 1
                else:
                    failed_count += 1
            if i + chunk_size < len(users_list):
                await asyncio.sleep(0.05)

        return {
            "success_count": success_count,
            "failed_count": failed_count,
            "total": len(users_list),
        }
