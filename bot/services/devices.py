"""Background device monitoring: notify user when a new HWID connects."""
import asyncio
import logging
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
                await repo.add_device(
                    telegram_id=telegram_id,
                    account_id=account_id,
                    hwid=hwid,
                    platform=d.get("platform"),
                    device_model=d.get("deviceModel"),
                )
        return []

    new_devices = []
    for d in devices:
        hwid = d.get("hwid")
        if not hwid or hwid in known:
            continue

        # Found a NEW device!
        platform = escape(str(d.get("platform") or "—"))
        model = escape(str(d.get("deviceModel") or "—"))
        ip = escape(str(d.get("requestIp") or "—"))
        hwid_safe = escape(str(hwid or "—"))

        text = t(
            lang,
            "device_new_connected",
            username=username,
            platform=platform,
            model=model,
            ip=ip,
            hwid=hwid_safe,
        )

        # Record device first to obtain persistent ID for 1-tap Telegram panic-revoke callback
        dev_row = await repo.add_device(
            telegram_id=telegram_id,
            account_id=account_id,
            hwid=hwid,
            platform=d.get("platform"),
            device_model=d.get("deviceModel"),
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
            new_devices.append(d)
            logger.info(
                "New device alert sent to %s for account %s (hwid: %s)",
                telegram_id,
                account_id,
                hwid,
            )
        except TelegramAPIError as exc:
            await repo.remove_device(account_id, hwid)
            logger.warning(
                "Failed to send new device notification to %s: %s (will retry on next cycle)", telegram_id, exc
            )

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
