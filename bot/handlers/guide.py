"""Connection Guide section.

Per-platform pages with recommended client apps (download buttons),
step-by-step import instructions and the user's own subscription
link(s) for quick copying.
"""
import json
import logging
from html import escape

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import SEPARATOR
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.app_settings import get_store_settings, parse_telegram_proxies
from bot.services.menu import render_menu
from bot.services.remnawave import RemnawaveClient

logger = logging.getLogger(__name__)
router = Router(name="guide")

APP_DISPLAY_NAMES: dict[str, str] = {
    "v2rayng": "v2rayNG",
    "v2rayn": "v2rayN",
    "happ": "Happ",
    "hiddify": "Hiddify",
    "incy": "INCY",
    "onexray": "OneXray",
    "shadowrocket": "Shadowrocket",
    "streisand": "Streisand",
    "v2box": "V2Box",
    "nekoray": "NekoRay",
    "v2raya": "v2rayA",
    "karing": "Karing",
    "pattn": "PattN",
    "pattng": "PattNG",
    "zedsecure": "Zedsecure",
    "v2raytun": "v2RayTun",
    "byp": "Byp",
    "dodo": "DoDo APP",
    "tunray": "TunRay",
    "rawline": "Rawline",
    "ghostlane": "Ghostlane",
    "gatygo": "gatygo",
    "anywhere": "Anywhere",
    "rabbithole": "RabbitHole",
    "stash": "Stash",
    "nimb": "Nimb",
    "flowvy": "Flowvy",
    "v2open": "V2Open",
    "gozarbin": "Gozarbin",
    "zirgozar": "Zirgozar",
}


def _get_platform_apps_from_json(client_apps_json: str, platform: str) -> list[tuple[str, str]]:
    if not client_apps_json:
        return []
    try:
        data = json.loads(client_apps_json) if isinstance(client_apps_json, str) else client_apps_json
        if not isinstance(data, dict):
            return []
        platform_data = data.get(platform)
        if not platform_data and platform == "windows":
            platform_data = data.get("desktop")
        if not isinstance(platform_data, dict):
            return []

        rec_app = str((data.get("recommended") or {}).get(platform, "")).lower()
        if not rec_app and platform == "windows":
            rec_app = str((data.get("recommended") or {}).get("desktop", "")).lower()
        alt_app = str((data.get("alternative") or {}).get(platform, "")).lower()
        if not alt_app and platform == "windows":
            alt_app = str((data.get("alternative") or {}).get("desktop", "")).lower()
        third_app = str((data.get("third") or {}).get(platform, "")).lower()
        if not third_app and platform == "windows":
            third_app = str((data.get("third") or {}).get("desktop", "")).lower()

        apps: list[tuple[str, str, int]] = []
        for app_id, cfg in platform_data.items():
            if not isinstance(cfg, dict):
                continue
            if cfg.get("enabled") is False:
                continue
            url = (
                cfg.get("download_url")
                or cfg.get("download_portable_url")
                or cfg.get("download_extra_url")
                or ""
            ).strip()
            if not url:
                continue
            name = APP_DISPLAY_NAMES.get(app_id.lower(), app_id.capitalize())
            version = str(cfg.get("version") or "").strip()
            label = f"{name} ({version})" if version else name
            app_key = app_id.lower()
            rank = 0 if (rec_app and rec_app == app_key) else (1 if (alt_app and alt_app == app_key) else (2 if (third_app and third_app == app_key) else 3))
            apps.append((label, url, rank))

        apps.sort(key=lambda x: x[2])
        return [(label, url) for label, url, _ in apps]
    except Exception:
        logger.exception("Failed to parse client_apps_json for guide")
        return []


# platform key -> (locale key of the button, [(app name, download url), ...])
PLATFORMS: dict[str, tuple[str, list[tuple[str, str]]]] = {
    "android": (
        "btn_platform_android",
        [
            ("INCY", "https://play.google.com/store/apps/details?id=llc.itdev.incy"),
            ("Happ", "https://play.google.com/store/apps/details?id=com.happproxy"),
            ("v2rayNG", "https://github.com/2dust/v2rayNG/releases/latest"),
            ("PattNG", "https://github.com/patterniha/PattNG/releases/latest"),
            ("Hiddify", "https://github.com/hiddify/hiddify-next/releases/latest"),
            ("Karing", "https://github.com/KaringX/karing/releases/latest"),
            ("Zedsecure", "https://github.com/CluvexStudio/ZedSecure/releases/latest"),
            ("OneXray", "https://github.com/YuanDevTeam/OneXray/releases/latest"),
            ("v2RayTun", "https://play.google.com/store/apps/details?id=com.v2raytun.android"),
            ("DoDo APP", "https://github.com/Jaman003/dodo_program/releases/tag/android-v2.2.0-2107"),
            ("Rawline", "https://github.com/ttrroyy/RawlineMobile/releases/latest"),
            ("Ghostlane", "https://play.google.com/store/apps/details?id=org.proofkit.app"),
        ],
    ),
    "ios": (
        "btn_platform_ios",
        [
            ("INCY", "https://apps.apple.com/app/incy/id6756943388"),
            ("Happ", "https://apps.apple.com/us/app/happ-proxy-utility/id6504287215"),
            ("Streisand", "https://apps.apple.com/us/app/streisand/id6450534064"),
            ("V2Box", "https://apps.apple.com/us/app/v2box-v2ray-client/id6446814690"),
            ("Karing", "https://github.com/KaringX/karing/releases/latest"),
            ("OneXray", "https://apps.apple.com/us/app/onexray/id6745748773"),
            ("v2RayTun", "https://apps.apple.com/app/id6476628951"),
            ("DoDo APP", "https://apps.apple.com/us/app/dodo-app/id6759006686"),
            ("Ghostlane", "https://apps.apple.com/app/id6795355210"),
            ("Anywhere", "https://apps.apple.com/us/app/anywhere-proxy/id6758235178"),
            ("RabbitHole", "https://apps.apple.com/us/app/rabbithole-vpn-client/id6683309629"),
            ("Stash", "https://apps.apple.com/us/app/stash-rule-based-proxy/id1596063349"),
            ("Nimb", "https://apps.apple.com/us/app/nimb-vless-xray-client/id6835415042"),
        ],
    ),
    "windows": (
        "btn_platform_windows",
        [
            ("INCY", "https://github.com/INCY-DEV/incy-platforms/releases/latest"),
            ("Happ", "https://github.com/Happ-proxy/happ-desktop/releases/latest"),
            ("v2rayN", "https://github.com/2dust/v2rayN/releases/latest"),
            ("PattN", "https://github.com/patterniha/PattN/releases"),
            ("Hiddify", "https://github.com/hiddify/hiddify-next/releases/latest"),
            ("Karing", "https://github.com/KaringX/karing/releases/latest"),
            ("Zedsecure", "https://github.com/CluvexStudio/ZedSecure/releases/latest"),
            ("OneXray", "https://github.com/YuanDevTeam/OneXray/releases/latest"),
            ("v2RayTun", "https://v2raytun.com/"),
            ("Byp", "https://github.com/devlsam/byp/releases/latest"),
            ("DoDo APP", "https://github.com/Jaman003/dodo_program/releases/download/windows-v1.0.2/dodo-setup-1.0.2.exe"),
            ("TunRay", "https://github.com/Mahan-Imanian/tunray/releases/latest"),
            ("Ghostlane", "https://github.com/ghostlane-project/ghostlane/releases/latest"),
        ],
    ),
    "macos": (
        "btn_platform_macos",
        [
            ("INCY", "https://apps.apple.com/app/incy/id6756943388"),
            ("Happ", "https://apps.apple.com/us/app/happ-proxy-utility/id6504287215"),
            ("Hiddify", "https://github.com/hiddify/hiddify-next/releases/latest"),
            ("Karing", "https://github.com/KaringX/karing/releases/latest"),
            ("PattN", "https://github.com/patterniha/PattN/releases"),
            ("Zedsecure", "https://github.com/CluvexStudio/ZedSecure/releases/latest"),
            ("V2Box", "https://apps.apple.com/us/app/v2box-v2ray-client/id6446814690"),
            ("OneXray", "https://apps.apple.com/us/app/onexray/id6745748773"),
            ("v2RayTun", "https://apps.apple.com/app/id6476628951"),
            ("Ghostlane", "https://apps.apple.com/app/id6795355210"),
            ("RabbitHole", "https://apps.apple.com/us/app/rabbithole-vpn-client/id6683309629"),
        ],
    ),
    "linux": (
        "btn_platform_linux",
        [
            ("Hiddify", "https://github.com/hiddify/hiddify-next/releases/latest"),
            ("Karing", "https://github.com/KaringX/karing/releases/latest"),
            ("PattN", "https://github.com/patterniha/PattN/releases"),
            ("Zedsecure", "https://github.com/CluvexStudio/ZedSecure/releases/latest"),
            ("v2rayN", "https://github.com/2dust/v2rayN/releases/latest"),
            ("OneXray", "https://apps.apple.com/us/app/onexray/id6745748773"),
            ("Ghostlane", "https://github.com/ghostlane-project/ghostlane/releases/latest"),
            ("Flowvy", "https://github.com/flowvy/desktop/releases/latest"),
        ],
    ),
    "tv": (
        "btn_platform_tv",
        [
            ("Karing", "https://github.com/KaringX/karing/releases/latest"),
            ("Hiddify", "https://github.com/hiddify/hiddify-next/releases/latest"),
            ("Shadowrocket", "https://apps.apple.com/app/shadowrocket/id932747118"),
            ("Anywhere", "https://apps.apple.com/us/app/anywhere-proxy/id6758235178"),
        ],
    ),
    "openwrt": (
        "btn_platform_openwrt",
        [
            ("gatygo", "https://github.com/id-filatov/gatygo/releases/latest"),
        ],
    ),
}


@router.callback_query(F.data == "menu:guide")
async def guide_entry(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    state: FSMContext | None = None,
    session: AsyncSession | None = None,
):
    if state is not None:
        await state.clear()
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    has_proxies = False
    if session is not None:
        try:
            store_settings = await get_store_settings(session)
            has_proxies = bool(parse_telegram_proxies(getattr(store_settings, "telegram_proxies_json", ""), active_only=True))
        except Exception:
            has_proxies = False

    kb = InlineKeyboardBuilder()
    for key, (btn_key, _apps) in PLATFORMS.items():
        kb.button(text=t(lang, btn_key), callback_data=f"guide:{key}")
    if has_proxies:
        kb.button(text=t(lang, "btn_telegram_proxies"), callback_data="guide:proxies")
    kb.button(text=t(lang, "btn_back"), callback_data="nav:main_menu")
    plat_rows = [2] * (len(PLATFORMS) // 2) + ([1] if len(PLATFORMS) % 2 else [])
    tail_rows = [1, 1] if has_proxies else [1]
    kb.adjust(*plat_rows, *tail_rows)

    text = f"{t(lang, 'guide_title')}\n{SEPARATOR}\n{t(lang, 'guide_pick')}"
    await render_menu(bot, user, user_repo, text, kb.as_markup())
    await call.answer()


@router.callback_query(F.data == "guide:proxies")
async def guide_telegram_proxies(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    session: AsyncSession | None = None,
):
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    proxies: list[dict] = []
    if session is not None:
        try:
            store_settings = await get_store_settings(session)
            proxies = parse_telegram_proxies(getattr(store_settings, "telegram_proxies_json", ""), active_only=True)
        except Exception:
            logger.exception("Failed to load Telegram proxies")

    kb = InlineKeyboardBuilder()
    lines = [t(lang, "guide_proxies_title"), SEPARATOR]
    if not proxies:
        lines.append(t(lang, "guide_proxies_empty"))
        kb.button(text=t(lang, "btn_back"), callback_data="menu:guide")
        kb.adjust(1)
    else:
        lines.append(t(lang, "guide_proxies_desc"))
        lines.append("")
        for p in proxies:
            title = escape(str(p.get("title") or "Telegram Proxy"))
            url = str(p.get("url") or "")
            lines.append(f"🌐 <b>{title}</b>\n<code>{escape(url)}</code>")
            kb.button(text=f"🌐 {p.get('title') or 'Connect'}", url=url)
        kb.button(text=t(lang, "btn_back"), callback_data="menu:guide")
        kb.adjust(*([1] * (len(proxies) + 1)))

    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())
    await call.answer()


@router.callback_query(F.data.startswith("guide:"))
async def guide_platform(
    call: CallbackQuery,
    bot: Bot,
    user_repo: UserRepository,
    remnawave: RemnawaveClient,
    session: AsyncSession | None = None,
):
    platform = call.data.split(":", 1)[1]
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    entry = PLATFORMS.get(platform)
    if entry is None:
        await call.answer()
        return
    btn_key, default_apps = entry

    apps = default_apps
    if session is not None:
        try:
            store_settings = await get_store_settings(session)
            if store_settings.client_apps_json:
                dynamic_apps = _get_platform_apps_from_json(store_settings.client_apps_json, platform)
                if dynamic_apps:
                    apps = dynamic_apps
        except Exception:
            logger.exception("Failed to load dynamic apps for guide:%s", platform)

    lines = [
        f"{t(lang, 'guide_title')} — {t(lang, btn_key)}",
        SEPARATOR,
        t(lang, "guide_steps"),
    ]

    # the user's own subscription link(s), ready to copy
    accounts = await remnawave.get_users_by_telegram_id(call.from_user.id) or []
    with_url = [a for a in accounts if a.get("subscriptionUrl")]
    if with_url:
        lines += ["", t(lang, "guide_your_link")]
        for account in with_url:
            prefix = ""
            if len(with_url) > 1:
                prefix = f"👤 {escape(str(account.get('username', '—')))} :\n"
            lines.append(f"{prefix}<code>{escape(account['subscriptionUrl'])}</code>")

    kb = InlineKeyboardBuilder()
    for name, url in apps:
        kb.button(text=f"⬇️ {name}", url=url)
    kb.button(text=t(lang, "btn_back"), callback_data="menu:guide")
    sizes = [2] * (len(apps) // 2) + ([1] if len(apps) % 2 else [])
    if sizes:
        kb.adjust(*sizes, 1)
    else:
        kb.adjust(1)

    await render_menu(bot, user, user_repo, "\n".join(lines), kb.as_markup())
    await call.answer()
