from _gen import *  # <AUTO GENERATED>
from functions.utils import now_local, open_now, variant_opening_hours


@func_description("[UTIL] Whether the store is open now, not callable directly")
def in_hours(conv: Conversation) -> bool:
    """True when the variant's opening_hours say the store is open right now.

    Hours and timezone come from the variant (opening_hours, timezone), so the per-site values
    onboarding writes are the ones used. Split hours count in full, and a close at or before the
    open runs past midnight ("00:00-00:00" is open all day); see utils.day_ranges. Blank or
    unreadable hours count as open; a day missing from a filled-in list is closed. Onboarding
    leaves the hours
    blank when it can't check them, and the only thing this gates is whether a caller can be put
    through, so a guessed schedule would turn away callers the team could take.
    """
    hours = variant_opening_hours(conv)
    if not hours:
        conv.log.warning("No readable opening_hours on the variant, treating as open")
        return True

    return open_now(hours, now_local(conv)) is not None
