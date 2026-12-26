from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from bot.db.repositories.user_repo import UserRepository
from bot.handlers.start import cmd_start


@pytest.mark.anyio
async def test_cmd_start_no_unbound_local_error(session_factory):
    async with session_factory() as session:
        user_repo = UserRepository(session)

        # Mock message
        message = MagicMock()
        message.from_user = MagicMock(id=987654321, username="testuser", full_name="Test User")
        message.text = "/start"
        message.answer = AsyncMock()

        # Mock Bot
        bot = AsyncMock()

        # Mock FSMContext
        state = AsyncMock()

        # Call cmd_start
        await cmd_start(
            message=message,
            bot=bot,
            user_repo=user_repo,
            session=session,
            state=state,
        )

        # Confirm answer was called (e.g. choose language or welcome)
        assert message.answer.called or bot.send_message.called


@pytest.mark.anyio
async def test_cmd_start_auto_verifies_existing_panel_user_and_hides_login_button(session_factory):
    """If Telegram ID exists in panel, /start silently verifies user and opens main menu directly;
    otherwise welcome keyboard offers only trial service (no login button)."""
    from types import SimpleNamespace

    from bot.db.models import AppSetting
    from bot.handlers.start import on_channel_member_updated
    from bot.keyboards.inline import welcome_keyboard

    # 1. welcome_keyboard has no auth:login button
    kb_unverified = welcome_keyboard("fa")
    cb_data = [btn.callback_data for row in kb_unverified.inline_keyboard for btn in row]
    assert "auth:login" not in cb_data
    assert "service:new" in cb_data

    async with session_factory() as session:
        user_repo = UserRepository(session)
        u = await user_repo.get_or_create(11223344, "auto_user", "Auto User")
        await user_repo.set_language(u, "fa")
        assert u.is_verified is False

        remnawave = AsyncMock()
        remnawave.telegram_id_exists = AsyncMock(return_value=True)

        msg = MagicMock()
        msg.from_user = MagicMock(id=11223344, username="auto_user", full_name="Auto User")
        msg.text = "/start"
        msg.answer = AsyncMock(return_value=MagicMock(delete=AsyncMock()))

        bot = AsyncMock()
        bot.send_message = AsyncMock(return_value=MagicMock(message_id=101))
        state = AsyncMock()

        await cmd_start(
            message=msg,
            bot=bot,
            user_repo=user_repo,
            session=session,
            state=state,
            remnawave=remnawave,
        )
        assert u.is_verified is True
        remnawave.telegram_id_exists.assert_awaited_once_with(11223344)

        # 2. Leaving join-gate channel triggers DM notification
        session.add(AppSetting(key="join_gate_enabled", value="1"))
        session.add(AppSetting(key="join_gate_channel", value="@RemnaTestChannel"))
        await session.flush()

        leave_event = SimpleNamespace(
            chat=SimpleNamespace(id=-100999888, username="RemnaTestChannel"),
            old_chat_member=SimpleNamespace(status="member"),
            new_chat_member=SimpleNamespace(
                status="left",
                user=SimpleNamespace(id=11223344, is_bot=False),
            ),
        )
        bot.send_message.reset_mock()
        await on_channel_member_updated(leave_event, bot=bot, user_repo=user_repo, session=session)
        bot.send_message.assert_awaited_once()
        sent_args = bot.send_message.call_args
        assert sent_args.args[0] == 11223344
        assert "خروج از کانال" in sent_args.args[1]

        # 3. Trial button opens Direct/Tunnel submenu; Direct runs join gate and auto-advances on channel join
        from bot.handlers.shop_trial import (
            ServiceRequestStates,
            service_check_join,
            service_new_request,
            service_trial_direct,
            service_trial_tunnel,
        )

        session.add(AppSetting(key="trial_enabled", value="1"))
        session.add(AppSetting(key="support_contact", value="@TestSupport"))
        await session.flush()

        call = MagicMock()
        call.from_user = MagicMock(id=11223344, username="auto_user")
        call.answer = AsyncMock()
        trial_state = MagicMock()
        trial_state.clear = AsyncMock()
        trial_state.set_state = AsyncMock()
        trial_state.storage = MagicMock()
        trial_state.storage.set_state = AsyncMock()

        bot.edit_message_text = AsyncMock()
        await service_new_request(call=call, bot=bot, user_repo=user_repo, session=session, state=trial_state)
        submenu_kb = bot.edit_message_text.call_args.kwargs["reply_markup"]
        submenu_cbs = [b.callback_data for row in submenu_kb.inline_keyboard for b in row if b.callback_data]
        assert "service:trial:direct" in submenu_cbs
        assert "service:trial:tunnel" in submenu_cbs

        # Tunnel choice directs user to contact support with link button
        bot.edit_message_text.reset_mock()
        await service_trial_tunnel(call=call, bot=bot, user_repo=user_repo, session=session, state=trial_state)
        tunnel_text = bot.edit_message_text.call_args.kwargs["text"]
        tunnel_kb = bot.edit_message_text.call_args.kwargs["reply_markup"]
        assert "پشتیبانی" in tunnel_text
        tunnel_urls = [b.url for row in tunnel_kb.inline_keyboard for b in row if b.url]
        assert "https://t.me/TestSupport" in tunnel_urls

        # Direct choice proceeds to existing join gate & trial flow
        bot.edit_message_text.reset_mock()
        with patch("bot.common.helpers.check_channel_membership", AsyncMock(return_value=False)):
            await service_trial_direct(call=call, bot=bot, user_repo=user_repo, session=session, state=trial_state)
            gate_kb = bot.edit_message_text.call_args.kwargs["reply_markup"]
            gate_cbs = [b.callback_data for row in gate_kb.inline_keyboard for b in row if b.callback_data]
            assert "service:check_join" in gate_cbs

            # Clicking verify while still not joined shows alert
            call.answer.reset_mock()
            await service_check_join(call=call, bot=bot, user_repo=user_repo, session=session, state=trial_state)
            assert call.answer.call_args.kwargs.get("show_alert") is True

        # Joining the channel via chat_member automatically advances trial menu & private FSM state
        bot.edit_message_text.reset_mock()
        bot.id = 999
        join_event = SimpleNamespace(
            chat=SimpleNamespace(id=-100999888, username="RemnaTestChannel"),
            old_chat_member=SimpleNamespace(status="left"),
            new_chat_member=SimpleNamespace(
                status="member",
                user=SimpleNamespace(id=11223344, is_bot=False),
            ),
        )
        await on_channel_member_updated(
            join_event, bot=bot, user_repo=user_repo, session=session, state=trial_state
        )
        assert bot.edit_message_text.called
        trial_state.storage.set_state.assert_awaited()
        set_key = trial_state.storage.set_state.call_args.kwargs["key"]
        assert set_key.chat_id == 11223344 and set_key.user_id == 11223344

        # Manual verify after joining also transitions cleanly into waiting_trial_username
        trial_state.set_state.reset_mock()
        with patch("bot.common.helpers.check_channel_membership", AsyncMock(return_value=True)):
            await service_check_join(call=call, bot=bot, user_repo=user_repo, session=session, state=trial_state)
        trial_state.set_state.assert_awaited_once_with(ServiceRequestStates.waiting_trial_username)

