from datetime import datetime
from zoneinfo import ZoneInfo

from _gen import *  # <AUTO GENERATED>

DEFAULT_TIMEZONE = "America/New_York"


def local_now(conv, timezone=None) -> datetime:
    if timezone is None:
        variant = getattr(conv, "variant", None)
        name = getattr(variant, "timezone", None) if variant else None
        try:
            timezone = ZoneInfo(
                name if isinstance(name, str) and name else DEFAULT_TIMEZONE
            )
        except (ValueError, KeyError):
            timezone = ZoneInfo(DEFAULT_TIMEZONE)
    clock = getattr(conv, "clock", None)
    now = clock.now() if clock is not None else None
    if isinstance(now, datetime) and now.tzinfo is not None:
        return now.astimezone(timezone)
    # Legacy callers and local test doubles may not expose a conversation clock.
    return datetime.now(timezone)


@func_description("[UTIL] Conversation clock helpers, not callable directly")
def clock(conv: Conversation):
    return "Conversation clock helpers module."
