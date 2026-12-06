"""Admin Service Wizard: FSM steps for creating and editing services."""
import logging

from aiogram import Bot, F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from bot.common import authorize_callback, is_admin, parse_int
from bot.db.repositories.service_repo import ServiceRepository
from bot.db.repositories.user_repo import UserRepository
from bot.locales.texts import t
from bot.services.menu import delete_message_silently, render_menu
from bot.services.service_display import service_block
from bot.states.service_admin import ServiceAdminStates

logger = logging.getLogger(__name__)
wizard_router = Router(name="admin_services_wizard")

_is_admin = is_admin
_parse_int = parse_int

# field key -> (prompt text key, kind)
EDIT_FIELDS = {
    "name": ("svc_prompt_name", "text"),
    "price": ("svc_prompt_price", "int"),
    "duration": ("svc_prompt_duration", "int"),
    "traffic": ("svc_prompt_traffic", "int"),
    "strategy": ("svc_prompt_strategy", "strategy"),
    "hwid": ("svc_prompt_hwid", "opt_int"),
    "squad": ("svc_prompt_squad", "text"),
    "description": ("svc_prompt_description", "opt_text"),
}

# UI field key -> real DB column on Service
FIELD_TO_COLUMN = {
    "name": "name",
    "price": "price",
    "duration": "duration_days",
    "traffic": "traffic_gb",
    "strategy": "traffic_strategy",
    "hwid": "hwid_limit",
    "squad": "squad_uuid",
    "description": "description",
}

ADMIN_EMOJI = {
    "name": "🏷", "price": "💰", "duration": "📅", "traffic": "📊",
    "strategy": "🔁", "hwid": "📱", "squad": "🧩", "description": "📝",
}

STRATEGY_KEYS = ["NO_RESET", "DAY", "WEEK", "MONTH"]


def _cancel_kb(lang: str, target: str = "adm:svc:cancel") -> InlineKeyboardBuilder:
    kb = InlineKeyboardBuilder()
    kb.button(text=t(lang, "btn_cancel"), callback_data=target)
    return kb


@wizard_router.callback_query(F.data == "adm:svc:add")
async def add_service_start(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, state: FSMContext,
    session: AsyncSession | None = None,
):
    if not await authorize_callback(call, "plans", session=session, bot=bot, sync_check=_is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    await state.set_state(ServiceAdminStates.create_name)
    await state.update_data(mode="create")
    kb = _cancel_kb(lang)
    await render_menu(
        bot, user, user_repo,
        t(lang, "svc_prompt_name"),
        kb.as_markup(),
    )
    await call.answer()


@wizard_router.message(ServiceAdminStates.create_name, F.text)
async def create_name(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    name = message.text.strip()
    if not name:
        await render_menu(
            bot, user, user_repo, t(lang, "svc_invalid_name"), _cancel_kb(lang).as_markup()
        )
        return
    await state.update_data(name=name)
    await state.set_state(ServiceAdminStates.create_price)
    await render_menu(
        bot, user, user_repo, t(lang, "svc_prompt_price"), _cancel_kb(lang).as_markup()
    )


@wizard_router.message(ServiceAdminStates.create_price, F.text)
async def create_price(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    value = _parse_int(message.text)
    if value is None or value < 0:
        await render_menu(
            bot, user, user_repo, t(lang, "svc_invalid_number"), _cancel_kb(lang).as_markup()
        )
        return
    await state.update_data(price=value)
    await state.set_state(ServiceAdminStates.create_duration)
    await render_menu(
        bot, user, user_repo, t(lang, "svc_prompt_duration"), _cancel_kb(lang).as_markup()
    )


@wizard_router.message(ServiceAdminStates.create_duration, F.text)
async def create_duration(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    value = _parse_int(message.text)
    if value is None or value < 0:
        await render_menu(
            bot, user, user_repo, t(lang, "svc_invalid_number"), _cancel_kb(lang).as_markup()
        )
        return
    await state.update_data(duration=value)
    await state.set_state(ServiceAdminStates.create_traffic)
    await render_menu(
        bot, user, user_repo, t(lang, "svc_prompt_traffic"), _cancel_kb(lang).as_markup()
    )


@wizard_router.message(ServiceAdminStates.create_traffic, F.text)
async def create_traffic(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    value = _parse_int(message.text)
    if value is None or value < 0:
        await render_menu(
            bot, user, user_repo, t(lang, "svc_invalid_number"), _cancel_kb(lang).as_markup()
        )
        return
    await state.update_data(traffic=value)
    await state.set_state(ServiceAdminStates.create_strategy)

    kb = InlineKeyboardBuilder()
    for stgy in STRATEGY_KEYS:
        key = {"NO_RESET": "stgy_no_reset", "DAY": "stgy_day",
               "WEEK": "stgy_week", "MONTH": "stgy_month"}[stgy]
        kb.button(text=t(lang, key), callback_data=f"adm:stgy:{stgy}")
    kb.adjust(2, 2)
    await render_menu(bot, user, user_repo, t(lang, "svc_prompt_strategy"), kb.as_markup())


@wizard_router.callback_query(ServiceAdminStates.create_strategy, F.data.startswith("adm:stgy:"))
async def create_strategy_pick(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository, state: FSMContext,
    session: AsyncSession | None = None,
):
    if not await authorize_callback(call, "plans", session=session, bot=bot, sync_check=_is_admin):
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    value = call.data.split(":", 2)[2]
    if value not in STRATEGY_KEYS:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return

    await state.update_data(strategy=value)
    await state.set_state(ServiceAdminStates.create_hwid)
    await render_menu(
        bot, user, user_repo, t(lang, "svc_prompt_hwid"), _cancel_kb(lang).as_markup()
    )
    await call.answer()


@wizard_router.message(ServiceAdminStates.create_hwid, F.text)
async def create_hwid(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    raw = message.text.strip()
    if raw in ("/skip", "-", "—"):
        await state.update_data(hwid=None)
    else:
        value = _parse_int(raw)
        if value is None or value < 0:
            await render_menu(
                bot, user, user_repo, t(lang, "svc_invalid_number"), _cancel_kb(lang).as_markup()
            )
            return
        await state.update_data(hwid=value)
    await state.set_state(ServiceAdminStates.create_squad)
    await render_menu(
        bot, user, user_repo, t(lang, "svc_prompt_squad"), _cancel_kb(lang).as_markup()
    )


@wizard_router.message(ServiceAdminStates.create_squad, F.text)
async def create_squad(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext
):
    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    raw = message.text.strip()
    if not raw or raw in ("/skip", "-", "—"):
        await render_menu(
            bot, user, user_repo,
            "⚠️ <b>تعیین اسکواد (UUID دسته سرور) الزامی است:</b>\nلطفاً شناسه اسکواد را ارسال نمایید (امکان رد کردن وجود ندارد):",
            _cancel_kb(lang).as_markup(),
        )
        return
    await state.update_data(squad=raw)
    await state.set_state(ServiceAdminStates.create_description)
    await render_menu(
        bot, user, user_repo, t(lang, "svc_prompt_description"), _cancel_kb(lang).as_markup()
    )


@wizard_router.message(ServiceAdminStates.create_description, F.text)
async def create_description(
    message: Message, bot: Bot, user_repo: UserRepository, state: FSMContext
):
    from bot.handlers.admin_services_mgmt import _render_service_detail

    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    text = message.text.strip()
    description = None if text in ("", "/skip", "-", "—") else text
    await state.update_data(description=description)

    data = await state.get_data()
    service = await ServiceRepository(user_repo.session).create(
        name=str(data.get("name", "")),
        price=int(data.get("price", 0)),
        duration_days=int(data.get("duration", 0)),
        traffic_gb=int(data.get("traffic", 0)),
        description=description,
        traffic_strategy=str(data.get("strategy", "NO_RESET")),
        hwid_limit=data.get("hwid"),
        squad_uuid=data.get("squad"),
    )
    await state.clear()
    await _render_service_detail(
        bot, user, user_repo, user_repo.session, service.id,
        toast=t(lang, "svc_created", name=service.name),
    )


@wizard_router.callback_query(F.data.startswith("adm:svc:edit:"))
async def edit_service_pick(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
):
    import bot.handlers.admin_services_mgmt as mgmt

    if not await authorize_callback(call, "plans", session=session, bot=bot, sync_check=_is_admin):
        return
    try:
        service_id = int(call.data.rsplit(":", 1)[1])
    except (ValueError, TypeError):
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    service = await mgmt.ServiceRepository(session).get(service_id)
    if service is None:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return

    try:
        await state.clear()
    except (TypeError, AttributeError):
        pass
    await state.update_data(service_id=service_id)

    kb = InlineKeyboardBuilder()
    if lang == "fa":
        field_pairs = [
            ("price", "name"),
            ("traffic", "duration"),
            ("hwid", "strategy"),
            ("description", "squad"),
        ]
    else:
        field_pairs = [
            ("name", "price"),
            ("duration", "traffic"),
            ("strategy", "hwid"),
            ("squad", "description"),
        ]

    for left_f, right_f in field_pairs:
        kb.button(
            text=f"{ADMIN_EMOJI[left_f]} {t(lang, f'svc_field_{left_f}')}",
            callback_data=f"adm:svc:edf:{service_id}:{left_f}",
        )
        kb.button(
            text=f"{ADMIN_EMOJI[right_f]} {t(lang, f'svc_field_{right_f}')}",
            callback_data=f"adm:svc:edf:{service_id}:{right_f}",
        )
    kb.button(text=t(lang, "btn_cancel"), callback_data=f"adm:svc:view:{service_id}")
    kb.adjust(2, 2, 2, 2, 1)

    await mgmt.render_menu(
        bot, user, user_repo,
        f"{t(lang, 'svc_edit_title')}\n\n{service_block(service, lang)}",
        kb.as_markup(),
    )
    await call.answer()


@wizard_router.callback_query(F.data.startswith("adm:svc:edf:"))
async def edit_service_field(
    call: CallbackQuery, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
):
    if not await authorize_callback(call, "plans", session=session, bot=bot, sync_check=_is_admin):
        return
    try:
        _, _, _, service_id_s, field = call.data.split(":", 4)
        service_id = int(service_id_s)
    except (ValueError, TypeError):
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return
    if field not in EDIT_FIELDS:
        await call.answer(t("fa", "acc_error"), show_alert=True)
        return

    user = await user_repo.get_or_create(call.from_user.id, call.from_user.username)
    lang = user.language

    await state.set_state(ServiceAdminStates.edit_value)
    await state.update_data(service_id=int(service_id), field=field)

    prompt_key = EDIT_FIELDS[field][0]
    await render_menu(
        bot, user, user_repo,
        t(lang, prompt_key),
        _cancel_kb(lang, target=f"adm:svc:edit:{service_id}").as_markup(),
    )
    await call.answer()


@wizard_router.message(ServiceAdminStates.edit_value, F.text)
async def edit_value_save(
    message: Message, bot: Bot, user_repo: UserRepository,
    session: AsyncSession, state: FSMContext,
):
    from bot.handlers.admin_services_mgmt import _render_admin_services, _render_service_detail

    user = await user_repo.get_or_create(message.from_user.id, message.from_user.username)
    lang = user.language
    await delete_message_silently(bot, message.chat.id, message.message_id)

    data = await state.get_data()
    service_id = int(data.get("service_id", 0))
    field = data.get("field", "name")
    kind = EDIT_FIELDS[field][1]
    SKIP_WORDS = ("", "/skip", "-", "—")

    raw = message.text.strip()
    value: str | int | None
    if kind == "int":
        parsed = _parse_int(raw)
        if parsed is None or parsed < 0:
            await render_menu(
                bot, user, user_repo, t(lang, "svc_invalid_number"),
                _cancel_kb(lang, target=f"adm:svc:edit:{service_id}").as_markup(),
            )
            return
        value = parsed
    elif kind == "opt_int":
        if raw in SKIP_WORDS:
            value = None
        else:
            parsed = _parse_int(raw)
            if parsed is None or parsed < 0:
                await render_menu(
                    bot, user, user_repo, t(lang, "svc_invalid_number"),
                    _cancel_kb(lang, target=f"adm:svc:edit:{service_id}").as_markup(),
                )
                return
            value = parsed
    elif kind == "strategy":
        value = raw.upper()
        if value not in STRATEGY_KEYS:
            await render_menu(
                bot, user, user_repo, t(lang, "svc_invalid_strategy"),
                _cancel_kb(lang, target=f"adm:svc:edit:{service_id}").as_markup(),
            )
            return
    else:  # "text" | "opt_text"
        value = None if raw in SKIP_WORDS else raw
        if field == "name" and not value:
            await render_menu(
                bot, user, user_repo, t(lang, "svc_invalid_name"),
                _cancel_kb(lang, target=f"adm:svc:edit:{service_id}").as_markup(),
            )
            return

    repo = ServiceRepository(session)
    service = await repo.update(service_id, **{FIELD_TO_COLUMN[field]: value})
    await state.clear()

    if service is None:
        await _render_admin_services(bot, user, user_repo, session)
        return
    await _render_service_detail(
        bot, user, user_repo, session, service.id,
        toast=t(lang, "svc_updated", name=service.name),
    )
