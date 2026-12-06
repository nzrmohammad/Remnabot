def is_admin(user_id: int) -> bool:
    from bot.common import guards
    return guards.is_admin(user_id)


async def is_authorized_admin(
    user_id: int | None,
    scope: str = "superadmin_only",
    *,
    session=None,
    session_factory=None,
    cache=None,
    sync_check=None,
) -> bool:
    from bot.common import guards
    return await guards.is_authorized_admin(
        user_id,
        scope,
        session=session,
        session_factory=session_factory,
        cache=cache,
        sync_check=sync_check,
    )


async def authorize_callback(
    call,
    scope: str = "superadmin_only",
    *,
    session=None,
    session_factory=None,
    bot=None,
    cache=None,
    sync_check=None,
    lang: str = "fa",
) -> bool:
    from bot.common import guards
    return await guards.authorize_callback(
        call,
        scope,
        session=session,
        session_factory=session_factory,
        bot=bot,
        cache=cache,
        sync_check=sync_check,
        lang=lang,
    )


def safe_split_cb(data: str | None, min_parts: int, separator: str = ":") -> list[str] | None:
    from bot.common import guards
    return guards.safe_split_cb(data, min_parts, separator)


from bot.common.helpers import get_limit_bytes, get_online_at, get_used_bytes, parse_int
from bot.common.links import ad_link, ref_link
from bot.common.ui import (
    SEPARATOR,
    _back_admin,
    admin_thread_kwargs,
    back_admin_builder,
    fmt,
)

__all__ = [
    "is_admin",
    "is_authorized_admin",
    "authorize_callback",
    "safe_split_cb",
    "SEPARATOR",
    "parse_int",
    "fmt",
    "admin_thread_kwargs",
    "get_used_bytes",
    "get_limit_bytes",
    "get_online_at",
    "ref_link",
    "ad_link",
    "back_admin_builder",
    "_back_admin",
]
