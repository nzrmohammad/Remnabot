"""Background device monitoring: notify user when a new HWID connects."""
import asyncio
import logging
import re
import time
from html import escape

from aiogram import Bot
from aiogram.exceptions import TelegramAPIError
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.common.helpers import get_used_bytes
from bot.db.repositories.device_repo import DeviceRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)

DEVICE_CHECK_INTERVAL_SECONDS = 300
_FULL_DEVICE_SWEEP_INTERVAL = 1800
_LAST_DEVICE_ACTIVITY_FP: dict[str, tuple[str, float]] = {}


_UA_OS_PATTERNS = (
    (re.compile(r"android", re.I), "Android"),
    (re.compile(r"\b(ios|iphone|ipad|ipod)\b", re.I), "iOS"),
    (re.compile(r"windows|win64|win32", re.I), "Windows"),
    (re.compile(r"macos|mac\s*os|darwin|macintosh", re.I), "macOS"),
    (re.compile(r"linux", re.I), "Linux"),
)
_UA_APP_RE = re.compile(
    r"(hiddify(?:next)?|v2rayng|v2rayn|streisand|happ|shadowrocket|nekobox|nekoray|clash(?:\s*verge|\s*meta)?|sing-?box|flclash|karing|v2box|foxray|npv\s*tunnel)(?:/([0-9]+(?:\.[0-9]+){0,2}))?",
    re.I,
)


def extract_device_display_meta(device: dict) -> tuple[str, str, str]:
    """Extract (platform, model, ip) with User-Agent fallback for apps like Hiddify."""
    ua = str(device.get("userAgent") or device.get("user_agent") or "").strip()
    raw_platform = (
        device.get("platform")
        or device.get("deviceOs")
        or device.get("os")
        or ""
    )
    platform = str(raw_platform).strip()
    os_ver = str(device.get("osVersion") or device.get("verOs") or "").strip()
    if not platform and ua:
        for pat, os_name in _UA_OS_PATTERNS:
            if pat.search(ua):
                platform = os_name
                break
    if platform and os_ver and os_ver.lower() not in platform.lower():
        platform = f"{platform} {os_ver}"

    raw_model = (
        device.get("deviceModel")
        or device.get("device_model")
        or device.get("model")
        or device.get("app")
        or ""
    )
    model = str(raw_model).strip()
    if not model and ua:
        m_app = _UA_APP_RE.search(ua)
        if m_app:
            app_name = m_app.group(1)
            app_ver = m_app.group(2)
            model = f"{app_name} {app_ver}" if app_ver else app_name
        else:
            model = ua[:48]

    ip = str(device.get("requestIp") or device.get("ip") or device.get("clientIp") or "").strip()
    return (platform or "—"), (model or "—"), (ip or "—")


async def _send_new_device_alert(
    bot: Bot,
    repo: DeviceRepository,
    *,
    telegram_id: int,
    account_id: str,
    username: str,
    device: dict,
    lang: str = "fa",
) -> bool:
    """Persist and send a single new-device Telegram alert. Returns True if sent."""
    hwid = str(device.get("hwid") or "").strip()
    if not hwid:
        return False
    platform_raw, model_raw, ip_raw = extract_device_display_meta(device)
    platform = escape(platform_raw)
    model = escape(model_raw)
    ip = escape(ip_raw)
    hwid_safe = escape(hwid)

    text = t(
        lang,
        "device_new_connected",
        username=username,
        platform=platform,
        model=model,
        ip=ip,
        hwid=hwid_safe,
    )

    dev_row = await repo.add_device(
        telegram_id=telegram_id,
        account_id=account_id,
        hwid=hwid,
        platform=None if platform_raw == "—" else platform_raw,
        device_model=None if model_raw == "—" else model_raw,
    )

    from bot.services.menu import append_tma_open_button

    kb = InlineKeyboardBuilder()
    panic_label = "🚫 حذف دستگاه + تعویض لینک" if lang == "fa" else "🚫 Remove Device + Revoke Link"
    kb.button(text=panic_label, callback_data=f"acc:devkill:{dev_row.id}")
    kb.button(text=t(lang, "btn_devices"), callback_data=f"acc:devices:{account_id}")
    append_tma_open_button(kb, lang, path="/app")
    menu_label = "🏠 منوی اصلی" if lang == "fa" else "🏠 Main Menu"
    kb.button(text=menu_label, callback_data="nav:main_menu")
    kb.adjust(1)

    try:
        await bot.send_message(telegram_id, text, reply_markup=kb.as_markup())
        logger.info(
            "New device alert sent to %s for account %s (hwid: %s)",
            telegram_id,
            account_id,
            hwid,
        )
        return True
    except TelegramAPIError as exc:
        await repo.remove_device(account_id, hwid)
        logger.warning(
            "Failed to send new device notification to %s: %s (will retry on next cycle)", telegram_id, exc
        )
        return False


async def check_account_new_devices(
    bot: Bot,
    session: AsyncSession,
    remnawave: RemnawaveClient,
    account: dict,
    telegram_id: int,
    lang: str = "fa",
) -> list[dict]:
    account_id = str(account.get("id"))
    account_uuid = str(account.get("uuid") or "").strip() or None
    username = escape(str(account.get("username") or "—"))
    uid_arg = int(account_id) if account_id.isdigit() else account_id
    devices = await remnawave.get_user_hwid_devices(uid_arg, user_uuid=account_uuid)
    if not devices:
        return []

    repo = DeviceRepository(session)
    known = await repo.get_known_hwids(account_id)

    # First time seeing this account: seed existing devices silently so we don't spam
    if not known:
        for d in devices:
            hwid = d.get("hwid")
            if hwid:
                p_raw, m_raw, _ = extract_device_display_meta(d)
                await repo.add_device(
                    telegram_id=telegram_id,
                    account_id=account_id,
                    hwid=hwid,
                    platform=None if p_raw == "—" else p_raw,
                    device_model=None if m_raw == "—" else m_raw,
                )
        return []

    new_devices = []
    for d in devices:
        hwid = d.get("hwid")
        if not hwid or hwid in known:
            continue

        if await _send_new_device_alert(
            bot,
            repo,
            telegram_id=telegram_id,
            account_id=account_id,
            username=username,
            device=d,
            lang=lang,
        ):
            new_devices.append(d)

    return new_devices


async def run_devices_check(
    bot: Bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
) -> None:
    panel_users = await remnawave.get_all_panel_users()
    sem = asyncio.Semaphore(5)

    async with session_factory() as session:
        user_repo = UserRepository(session)
        users = await user_repo.all_users()
        user_map = {u.telegram_id: u for u in users}

        async def _check_account(account, tg_id, lang):
            async with sem:
                try:
                    async with session_factory() as item_session:
                        await check_account_new_devices(
                            bot, item_session, remnawave, account, tg_id, lang
                        )
                        await item_session.commit()
                except Exception as exc:
                    logger.exception("device check error for user %s: %s", tg_id, exc)

        tasks = []
        now_mono = time.monotonic()
        if panel_users is not None:
            # Efficient batch mode: 1 API call to get all users + activity fingerprint filtering
            for account in panel_users:
                # Only check active accounts to avoid flooding Remnawave API for expired/disabled users
                if str(account.get("status", "")).upper() != "ACTIVE":
                    continue
                acc_key = str(account.get("id") or "")
                fp = f"{account.get('onlineAt') or account.get('subLastOpenedAt') or ''}:{get_used_bytes(account)}"
                prev = _LAST_DEVICE_ACTIVITY_FP.get(acc_key)
                if prev and prev[0] == fp and (now_mono - prev[1]) < _FULL_DEVICE_SWEEP_INTERVAL:
                    continue
                if acc_key:
                    _LAST_DEVICE_ACTIVITY_FP[acc_key] = (fp, now_mono)

                tg_id = account.get("telegramId") or account.get("telegram_id")
                if not tg_id:
                    continue
                try:
                    tg_id = int(tg_id)
                except (ValueError, TypeError):
                    continue

                user = user_map.get(tg_id)
                if not user:
                    continue

                tasks.append(_check_account(account, tg_id, user.language or "fa"))
        else:
            # Fallback with concurrency limiter
            for user in users:
                async def _fallback(u):
                    async with sem:
                        try:
                            accounts = await remnawave.get_users_by_telegram_id(u.telegram_id)
                            if accounts:
                                async with session_factory() as item_session:
                                    for acc in accounts:
                                        if str(acc.get("status", "")).upper() != "ACTIVE":
                                            continue
                                        await check_account_new_devices(
                                            bot, item_session, remnawave, acc, u.telegram_id, u.language or "fa"
                                        )
                                    await item_session.commit()
                        except Exception as exc:
                            logger.exception("device check error for user %s: %s", u.telegram_id, exc)
                tasks.append(_fallback(user))

        if tasks:
            await asyncio.gather(*tasks)
        await session.commit()


async def devices_loop(
    bot: Bot,
    session_factory: async_sessionmaker,
    remnawave: RemnawaveClient,
) -> None:
    await asyncio.sleep(15)  # let startup finish
    logger.info("devices loop started (every %s s)", DEVICE_CHECK_INTERVAL_SECONDS)
    while True:
        try:
            await run_devices_check(bot, session_factory, remnawave)
        except Exception as exc:  # noqa: BLE001
            logger.exception("devices sweep failed: %s", exc)
        await asyncio.sleep(DEVICE_CHECK_INTERVAL_SECONDS)
