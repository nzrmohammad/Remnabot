"""Common text parsing and sanitization utilities."""

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def normalize_phone_number(raw: str | None) -> str:
    """Normalize phone numbers to canonical E.164-like form so UNIQUE checks match reliably.

    - Converts Persian/Arabic digits to ASCII
    - Strips spaces, dashes, parentheses
    - Converts leading ``00`` to ``+`` and Iranian ``09xxxxxxxxx`` to ``+989xxxxxxxxx``
    - Ensures leading ``+`` on digit strings
    """
    if not raw:
        return ""
    cleaned = re.sub(r"[\s\-()]+", "", str(raw).translate(_DIGIT_MAP).strip())
    if not cleaned:
        return ""
    if cleaned.startswith("00"):
        cleaned = "+" + cleaned[2:]
    elif re.match(r"^09\d{9}$", cleaned):
        cleaned = "+98" + cleaned[1:]
    elif re.match(r"^98\d{10}$", cleaned):
        cleaned = "+" + cleaned
    elif not cleaned.startswith("+"):
        cleaned = "+" + cleaned
    return cleaned


def is_iran_phone(normalized_phone: str) -> bool:
    """Return True only for strict Iranian mobile numbers (+989xxxxxxxxx)."""
    return bool(re.match(r"^\+989\d{9}$", normalized_phone or ""))


def phone_lookup_variants(raw_or_norm: str | None) -> list[str]:
    """Return equivalent phone representations so UNIQUE checks also catch legacy un-normalized rows."""
    norm = normalize_phone_number(raw_or_norm)
    if not norm:
        return []
    variants = [norm]
    digits = norm.lstrip("+")
    if digits and digits != norm:
        variants.append(digits)
    if re.match(r"^\+989\d{9}$", norm):
        variants.append("0" + norm[3:])
    return list(dict.fromkeys(variants))


def parse_int(text: str) -> int | None:
    """Parse integer from Persian/Arabic/English text, stripping commas and whitespace."""
    if not text:
        return None
    cleaned = text.translate(_DIGIT_MAP).replace(",", "").replace("،", "").strip()
    if not cleaned.isdigit() and not (cleaned.startswith("-") and cleaned[1:].isdigit()):
        return None
    try:
        return int(cleaned)
    except ValueError:
        return None



def get_used_bytes(u: dict | None) -> int:
    """Safely extract used traffic bytes from a panel user payload."""
    if not isinstance(u, dict):
        return 0
    if isinstance(u.get("userTraffic"), dict):
        try:
            val = int(u["userTraffic"].get("usedTrafficBytes") or 0)
            if val > 0:
                return val
        except (ValueError, TypeError):
            pass
    try:
        return int(u.get("usedTrafficBytes") or 0)
    except (ValueError, TypeError):
        return 0


def get_limit_bytes(u: dict) -> int:
    """Safely extract traffic limit bytes from a panel user payload."""
    try:
        return int(u.get("trafficLimitBytes") or 0)
    except (ValueError, TypeError):
        return 0


def get_online_at(u: dict):
    """Safely parse onlineAt ISO timestamp from a panel user payload."""
    from datetime import datetime
    online_str = None
    if isinstance(u.get("userTraffic"), dict):
        online_str = u["userTraffic"].get("onlineAt")
    if not online_str:
        online_str = u.get("onlineAt")
    if not online_str:
        return None
    try:
        return datetime.fromisoformat(str(online_str).replace("Z", "+00:00"))
    except Exception:
        return None


async def check_channel_membership(bot, channel: str, user_id: int) -> bool:
    """Check if user is a member of the specified channel.

    Returns True if member or if check cannot be performed (failsafe).
    Note: Telegram requires the bot to be an administrator of the channel to query membership.
    """
    if not bot or not channel:
        return True
    clean_channel = channel.strip()
    if clean_channel.startswith("https://t.me/"):
        clean_channel = "@" + clean_channel.removeprefix("https://t.me/").strip("/")
    try:
        member = await bot.get_chat_member(chat_id=clean_channel, user_id=user_id)
        status = getattr(member, "status", None)
        return status in ("creator", "administrator", "member", "restricted")
    except Exception as e:
        err_msg = str(e).lower()
        if any(term in err_msg for term in ("user_not_participant", "user not found", "participant_id_invalid", "member not found")):
            return False
        logger.warning("check_channel_membership failed for %s in %s: %s", user_id, clean_channel, e)
        # If bot is not in channel or channel is unreachable, allow user through
        return True


def format_channel_link(channel: str) -> str:
    """Normalize a channel username, numeric chat ID, or URL into an https://t.me link."""
    channel_str = (channel or "").strip()
    if not channel_str:
        return ""
    if channel_str.startswith(("http://", "https://")):
        return channel_str
    if channel_str.startswith("-100"):
        return f"https://t.me/c/{channel_str[4:]}"
    return f"https://t.me/{channel_str.lstrip('@')}"


def matches_channel(chat, configured_channel: str) -> bool:
    """Return True when a Telegram Chat object matches the configured @username, link, or ID."""
    if chat is None or not configured_channel:
        return False
    cfg = configured_channel.strip()
    if cfg.startswith(("http://", "https://")):
        cfg = cfg.rstrip("/").rsplit("/", 1)[-1]
    chat_id = str(getattr(chat, "id", "") or "")
    if cfg.lstrip("-").isdigit():
        return chat_id == cfg
    chat_username = (getattr(chat, "username", None) or "").strip().lower()
    return bool(chat_username and chat_username == cfg.lstrip("@").lower())


_PENDING_JOIN_GATES: dict[int, str] = {}


async def set_pending_join_gate(cache: Any, user_id: int, scope: str, ttl_seconds: int = 1800) -> None:
    """Remember why a user was paused at the join gate so joining the channel auto-resumes their flow."""
    _PENDING_JOIN_GATES[int(user_id)] = scope
    if len(_PENDING_JOIN_GATES) > 2048:
        _PENDING_JOIN_GATES.pop(next(iter(_PENDING_JOIN_GATES)), None)
    if cache and hasattr(cache, "set"):
        try:
            await cache.set(f"join_gate_pending:{int(user_id)}", scope, ttl_seconds=ttl_seconds)
        except Exception:
            pass


async def pop_pending_join_gate(cache: Any, user_id: int) -> str | None:
    """Retrieve and clear any pending join-gate action for user_id."""
    uid = int(user_id)
    val = _PENDING_JOIN_GATES.pop(uid, None)
    if cache and hasattr(cache, "get"):
        try:
            cached = await cache.get(f"join_gate_pending:{uid}")
            if isinstance(cached, str) and cached:
                val = cached
            if hasattr(cache, "delete"):
                await cache.delete(f"join_gate_pending:{uid}")
        except Exception:
            pass
    return val


def build_join_gate_keyboard(
    channel: str,
    lang: str,
    *,
    check_cb: str,
    back_cb: str,
    back_label: str,
):
    """Build standard forced-channel keyboard: Join URL, Verify button, and Back."""
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    is_en = (lang or "fa").lower().startswith("en")
    kb = InlineKeyboardBuilder()
    kb.button(text="📢 Join Channel" if is_en else "📢 عضویت در کانال", url=format_channel_link(channel))
    kb.button(
        text="✅ Joined — Verify" if is_en else "✅ عضو شدم و بررسی عضویت",
        callback_data=check_cb,
    )
    kb.button(text=back_label, callback_data=back_cb)
    kb.adjust(1)
    return kb.as_markup()


def get_node_daily_bytes(n: dict) -> int:
    """Safely extract today's traffic bytes from a node payload without cumulative fallback."""
    if not isinstance(n, dict):
        return 0
    val = (
        n.get("trafficDailyBytes")
        or n.get("dailyTrafficBytes")
        or n.get("todayTrafficBytes")
        or 0
    )
    try:
        return max(0, int(val))
    except (ValueError, TypeError):
        return 0
