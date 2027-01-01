"""Single-message ("clean menu") helpers.

The bot keeps exactly ONE menu message per chat and always edits it.
Any message the user sends is deleted after processing.
"""
import asyncio
import contextlib
import json
import logging
import re
from html.parser import HTMLParser
from typing import Any

from aiogram import Bot
from aiogram.exceptions import (
    TelegramBadRequest,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
)
from aiogram.types import InlineKeyboardMarkup, Message

from bot.db.models import User
from bot.db.repositories.user_repo import UserRepository

logger = logging.getLogger(__name__)

_VOID_HTML_TAGS = frozenset({"br", "hr", "img"})


class _OpenHtmlTagTracker(HTMLParser):
    """Track unclosed formatting tags so truncated Telegram HTML never raises entity parse errors."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.stack: list[str] = []

    def handle_starttag(self, tag: str, attrs) -> None:
        tl = tag.lower()
        if tl not in _VOID_HTML_TAGS:
            self.stack.append(tl)

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        for idx in range(len(self.stack) - 1, -1, -1):
            if self.stack[idx] == tl:
                del self.stack[idx]
                break


def _truncate_telegram_html(text: str, limit: int = 4000) -> str:
    """Safely truncate HTML text without cutting tags/entities mid-token or leaving open tags."""
    if len(text) <= limit:
        return text
    cutoff = max(0, limit - 20)
    truncated = re.sub(r"<[^>]*$", "", text[:cutoff])
    truncated = re.sub(r"&[a-zA-Z0-9#]{0,8}$", "", truncated)
    tracker = _OpenHtmlTagTracker()
    try:
        tracker.feed(truncated)
    except Exception:
        tracker.stack.clear()
    closing = "".join(f"</{tag}>" for tag in reversed(tracker.stack))
    return f"{truncated}{closing}\n..."


async def delete_message_silently(bot: Bot, chat_id: int, message_id: int | None) -> None:
    if message_id is None:
        return
    with contextlib.suppress(TelegramBadRequest, TelegramForbiddenError, TelegramNetworkError, ConnectionError, TimeoutError):
        await bot.delete_message(chat_id=chat_id, message_id=message_id)


async def _call_tg_with_retry(fn: Any, *args: Any, retry_delay: float = 0.35, **kwargs: Any) -> Any:
    """Execute a Telegram Bot API call with 1 automatic retry on rate limits or transient socket resets."""
    try:
        return await fn(*args, **kwargs)
    except TelegramRetryAfter as exc:
        await asyncio.sleep(exc.retry_after)
        return await fn(*args, **kwargs)
    except (TelegramNetworkError, ConnectionError, TimeoutError, OSError):
        await asyncio.sleep(retry_delay)
        return await fn(*args, **kwargs)


async def render_menu(
    bot: Bot,
    user: User,
    user_repo: UserRepository,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Edit the stored menu message; if it no longer exists, send a fresh one."""
    text = _truncate_telegram_html(text, limit=4000)

    if user.menu_message_id is not None:
        try:
            await _call_tg_with_retry(
                bot.edit_message_text,
                chat_id=user.telegram_id,
                message_id=user.menu_message_id,
                text=text,
                reply_markup=reply_markup,
            )
            return
        except TelegramForbiddenError:
            logger.debug("Cannot edit menu for %s: user blocked bot", user.telegram_id)
            return
        except TelegramBadRequest as exc:
            # "message is not modified" → nothing to do
            if "message is not modified" in str(exc):
                return
            # message was deleted / too old → fall through and resend
        except (TelegramNetworkError, TelegramRetryAfter, ConnectionError, TimeoutError, OSError) as exc:
            logger.warning("Transient network failure editing menu for %s: %s", user.telegram_id, exc)
            return

    try:
        msg: Message = await _call_tg_with_retry(
            bot.send_message,
            chat_id=user.telegram_id,
            text=text,
            reply_markup=reply_markup,
        )
        await user_repo.set_menu_message_id(user, msg.message_id)
    except TelegramForbiddenError:
        logger.debug("Cannot send menu to %s: user blocked bot", user.telegram_id)
    except (TelegramNetworkError, TelegramRetryAfter, ConnectionError, TimeoutError, OSError) as exc:
        logger.warning("Transient network failure sending menu to %s: %s", user.telegram_id, exc)


async def reset_menu(
    bot: Bot,
    user: User,
    user_repo: UserRepository,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
) -> None:
    """Delete the old menu message (if any) and send a brand-new one.

    Used on /start so the menu is always the latest message in the chat.
    """
    text = _truncate_telegram_html(text, limit=4000)
    await delete_message_silently(bot, user.telegram_id, user.menu_message_id)
    try:
        msg = await _call_tg_with_retry(
            bot.send_message,
            chat_id=user.telegram_id,
            text=text,
            reply_markup=reply_markup,
        )
        await user_repo.set_menu_message_id(user, msg.message_id)
    except TelegramForbiddenError:
        logger.debug("Cannot reset menu for %s: user blocked bot", user.telegram_id)
    except (TelegramNetworkError, TelegramRetryAfter, ConnectionError, TimeoutError, OSError) as exc:
        logger.warning("Transient network failure resetting menu for %s: %s", user.telegram_id, exc)


CLEAN_REPORT_SCOPES: tuple[str, ...] = (
    "reports",
    "alerts",
    "invoices",
    "maintenance",
    "wheel",
    "promotions",
)


def parse_clean_scopes(raw: str | dict[str, Any] | None) -> dict[str, bool]:
    """Return normalized clean-report scope switches (defaults to True for backward compatibility)."""
    scopes = dict.fromkeys(CLEAN_REPORT_SCOPES, True)
    if not raw:
        return scopes
    parsed: Any = raw
    if isinstance(raw, str):
        with contextlib.suppress(Exception):
            parsed = json.loads(raw)
    if isinstance(parsed, dict):
        for key in CLEAN_REPORT_SCOPES:
            if key in parsed:
                scopes[key] = bool(parsed[key])
    return scopes


def is_clean_scope_enabled(rep_settings: Any, scope: str) -> bool:
    """Return True when master clean_reports switch AND requested category scope are enabled."""
    if rep_settings is None:
        return True
    if not bool(getattr(rep_settings, "clean_reports", True)):
        return False
    raw_scopes = getattr(rep_settings, "clean_scopes_json", None)
    return parse_clean_scopes(raw_scopes).get(scope, True)


async def _delete_cached_notice(bot: Bot, chat_id: int, cache: Any, cache_key: str | None) -> None:
    if cache and cache_key and hasattr(cache, "get"):
        with contextlib.suppress(Exception):
            prev_id = await cache.get(cache_key)
            if isinstance(prev_id, int) or (isinstance(prev_id, str) and prev_id.isdigit()):
                await delete_message_silently(bot, chat_id, int(prev_id))


async def _save_cached_notice(msg: Any, cache: Any, cache_key: str | None, ttl_seconds: int) -> None:
    if cache and cache_key and msg and hasattr(cache, "set"):
        msg_id = getattr(msg, "message_id", None)
        if type(msg_id) is int:
            with contextlib.suppress(Exception):
                await cache.set(cache_key, msg_id, ttl_seconds=ttl_seconds)


async def is_silent_alert_user(cache: Any, bot: Any, chat_id: int) -> bool:
    """Return True when the user enabled silent Telegram delivery for reports & alerts."""
    eff_cache = cache if cache is not None else getattr(bot, "cache", None)
    if not eff_cache or not hasattr(eff_cache, "get"):
        return False
    with contextlib.suppress(Exception):
        val = await eff_cache.get(f"silent_alerts:{int(chat_id)}")
        return val in (True, 1, "1", "true", "True")
    return False


async def send_clean_user_notice(
    bot: Bot,
    chat_id: int,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    cache: Any = None,
    cache_key: str | None = None,
    clean_enabled: bool = True,
    ttl_seconds: int = 86400 * 30,
    parse_mode: str | None = None,
    positional: bool = False,
    silent: bool | None = None,
) -> Message | None:
    """Send a user notification, deleting the prior lifecycle notice first when clean_reports is enabled."""
    text = _truncate_telegram_html(text, limit=4000)
    if clean_enabled:
        await _delete_cached_notice(bot, chat_id, cache, cache_key)

    is_silent = silent if silent is not None else await is_silent_alert_user(cache, bot, chat_id)
    send_kwargs: dict[str, Any] = {"reply_markup": reply_markup}
    if parse_mode is not None:
        send_kwargs["parse_mode"] = parse_mode
    if is_silent:
        send_kwargs["disable_notification"] = True
    msg = (
        await bot.send_message(chat_id, text, **send_kwargs)
        if positional
        else await bot.send_message(chat_id=chat_id, text=text, **send_kwargs)
    )
    if clean_enabled:
        await _save_cached_notice(msg, cache, cache_key, ttl_seconds)
    return msg


async def send_clean_user_photo(
    bot: Bot,
    chat_id: int,
    photo: Any,
    *,
    caption: str | None = None,
    reply_markup: InlineKeyboardMarkup | None = None,
    cache: Any = None,
    cache_key: str | None = None,
    clean_enabled: bool = True,
    ttl_seconds: int = 86400 * 30,
    parse_mode: str | None = "HTML",
    silent: bool | None = None,
) -> Message | None:
    """Send a photo notice to a user, optionally cleaning prior cached notice when enabled."""
    if clean_enabled:
        await _delete_cached_notice(bot, chat_id, cache, cache_key)
    is_silent = silent if silent is not None else await is_silent_alert_user(cache, bot, chat_id)
    photo_kwargs: dict[str, Any] = {
        "chat_id": chat_id,
        "photo": photo,
        "caption": caption,
        "reply_markup": reply_markup,
        "parse_mode": parse_mode,
    }
    if is_silent:
        photo_kwargs["disable_notification"] = True
    msg = await bot.send_photo(**photo_kwargs)
    if clean_enabled:
        await _save_cached_notice(msg, cache, cache_key, ttl_seconds)
    return msg


_BACKGROUND_DELETE_TASKS: set[asyncio.Task[Any]] = set()
_VERIFY_PHONE_PROMPT_KEY_PREFIX = "verify_phone_prompt:"


def schedule_auto_delete_message(bot: Bot, chat_id: int, msg: Any, delay: float = 3.5) -> None:
    """Delete a temporary bot message after a short delay without blocking handlers."""
    msg_id = getattr(msg, "message_id", None)
    if type(msg_id) is not int:
        return

    async def _worker() -> None:
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.sleep(max(0.0, float(delay)))
            await delete_message_silently(bot, chat_id, msg_id)

    with contextlib.suppress(RuntimeError):
        task = asyncio.create_task(_worker())
        _BACKGROUND_DELETE_TASKS.add(task)
        task.add_done_callback(_BACKGROUND_DELETE_TASKS.discard)


async def send_verify_phone_prompt(bot: Bot, user_id: int, cache: Any = None) -> Message | None:
    """Send the shared phone verification prompt and track it for cleanup on completion."""
    from aiogram.types import KeyboardButton, ReplyKeyboardMarkup

    cache_key = f"{_VERIFY_PHONE_PROMPT_KEY_PREFIX}{int(user_id)}"
    await _delete_cached_notice(bot, user_id, cache or getattr(bot, "cache", None), cache_key)
    phone_kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 اشتراک‌گذاری شماره تماس من", request_contact=True)]],
        resize_keyboard=True,
        is_persistent=True,
        one_time_keyboard=False,
    )
    msg = await bot.send_message(
        chat_id=user_id,
        text=(
            "🔒 <b>احراز هویت شماره همراه</b>\n\n"
            "جهت فعال‌سازی درگاه پرداخت کارت‌به‌کارت و جلوگیری از سوءاستفاده‌های بانکی (فیشینگ)، تأیید شماره تماس الزامی است.\n\n"
            "👇 <b>دکمه «📱 اشتراک‌گذاری شماره تماس من» در پایین صفحه (روی کیبورد تایپ پیام) نمایان شد:</b>\n"
            "لطفاً روی آن ضربه بزنید تا شماره شما تأیید و درگاه کارت‌به‌کارت فعال گردد.\n\n"
            "(شماره شما صرفاً برای تأیید بانکی ذخیره شده و کاملاً محرمانه نزد ما محفوظ می‌ماند)"
        ),
        reply_markup=phone_kb,
        parse_mode="HTML",
    )
    await _save_cached_notice(msg, cache or getattr(bot, "cache", None), cache_key, 3600)
    return msg


async def cleanup_verify_phone_prompt(bot: Bot, user_id: int, incoming_msg: Any = None, cache: Any = None) -> None:
    """Remove tracked phone-verification prompt and the user's shared contact bubble."""
    eff_cache = cache or getattr(bot, "cache", None)
    await _delete_cached_notice(bot, user_id, eff_cache, f"{_VERIFY_PHONE_PROMPT_KEY_PREFIX}{int(user_id)}")
    msg_id = getattr(incoming_msg, "message_id", None)
    if type(msg_id) is int:
        await delete_message_silently(bot, user_id, msg_id)


async def show(
    bot: Bot,
    user: User,
    user_repo: UserRepository,
    lines: str | list[str] | tuple[str, ...],
    kb: InlineKeyboardMarkup | None = None,
) -> None:
    """Convenience helper to render menu from a text string or list of lines joined by newline."""
    text = "\n".join(lines) if isinstance(lines, (list, tuple)) else str(lines)
    await render_menu(bot, user, user_repo, text, kb)


def resolve_tma_webapp_url(web_app_url: str | None = None, path: str = "/app") -> str | None:
    """Build versioned Mini App URL from explicit URL or Settings.WEBAPP_URL."""
    base = str(web_app_url or "").strip()
    if not base:
        try:
            from bot.config import get_settings

            base = str(getattr(get_settings(), "WEBAPP_URL", "") or "").strip()
        except Exception:
            base = ""
    if not base:
        return None
    try:
        from bot.web.server import build_versioned_tma_url

        return build_versioned_tma_url(base, path) or None
    except Exception:
        return f"{base.rstrip('/')}{path}"


def append_tma_open_button(
    kb: Any,
    lang: str = "fa",
    *,
    web_app_url: str | None = None,
    path: str = "/app",
    label: str | None = None,
) -> bool:
    """Append a Mini App WebApp button onto an InlineKeyboardBuilder when WEBAPP_URL is configured."""
    tma_url = resolve_tma_webapp_url(web_app_url, path=path)
    if not tma_url:
        return False
    from aiogram.types import WebAppInfo

    btn_text = label or ("📱 مشاهده در مینی‌اپ" if (lang or "fa") == "fa" else "📱 Open in Mini App")
    kb.button(text=btn_text, web_app=WebAppInfo(url=tma_url), style="primary")
    return True


def build_tma_open_markup(
    lang: str = "fa",
    *,
    web_app_url: str | None = None,
    path: str = "/app",
    label: str | None = None,
) -> InlineKeyboardMarkup | None:
    """Build a single-button InlineKeyboardMarkup opening the Mini App when configured."""
    from aiogram.utils.keyboard import InlineKeyboardBuilder

    kb = InlineKeyboardBuilder()
    if not append_tma_open_button(kb, lang, web_app_url=web_app_url, path=path, label=label):
        return None
    kb.adjust(1)
    return kb.as_markup()

