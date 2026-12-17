"""The caller's name and contact number, shared by the hold, tour and message tools.

A number the caller says is kept only when the phone validator takes it as a full number. A partial one counts
as a miss: the tool says "attempt N of M" and to call it again with whatever the caller says;
the last miss hands over. A number the caller gives is read back in the yes-or-no question; the
number they're calling from is never read out.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv

MAX_UNCLEAR_PHONE = 3


@func_description("[UTIL] Contact details helpers, not callable directly")
def contact(conv: Conversation):
    return "Contact helpers module."


def fresh() -> dict:
    return {"name": "", "phone": "", "phone_from_caller_id": False, "phone_unclear": 0}


def calling_number(conv) -> str:
    digits = conv.state.caller_phone or ""  # read by idnv.read_phone at call start
    return digits if idnv.is_valid_phone(digits) else ""


def take_name(rec: dict, name) -> None:
    name = " ".join(str(name or "").split())
    if not dates.blank(name) and name.lower() not in ("caller", "unknown", "not given"):
        rec["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )


def take_phone(conv, rec: dict, phone_number, use_calling_number) -> int:
    """Store the number. Returns the miss count when the caller said an unusable number, else 0."""
    calling = calling_number(conv)
    if confirm.is_true(use_calling_number) and calling:
        rec["phone"], rec["phone_from_caller_id"] = calling, True
        return 0
    if dates.blank(phone_number) or not idnv.digits_of(phone_number):
        return 0
    digits = idnv.read_phone(conv, phone_number)
    if idnv.is_valid_phone(digits):
        rec["phone"], rec["phone_from_caller_id"] = digits, False
        return 0
    rec["phone_unclear"] += 1
    return rec["phone_unclear"]


def unclear_line(misses: int, tool: str) -> str:
    return (
        f"NOT A FULL NUMBER (attempt {misses} of {MAX_UNCLEAR_PHONE}): ask for the full "
        f"number, including the area code. Then call {tool} again with whatever they say, "
        "even if it's the same."
    )


def ask_number(conv) -> str:
    if calling_number(conv):
        return (
            "the best number to reach them (offer the number they're calling from, without "
            "reading it out)"
        )
    return "the best number to reach them"


def say_contact(rec: dict) -> str:
    if not rec["phone"]:
        return ""
    if rec["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(rec["phone"])


def on_number(rec: dict) -> str:
    """', on two zero one, ...' for the yes-or-no question; '' for the calling number."""
    if rec["phone"] and not rec["phone_from_caller_id"]:
        return f", on {idnv.spell_phone(rec['phone'])}"
    return ""
