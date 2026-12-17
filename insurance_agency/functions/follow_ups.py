"""A follow-up request: someone who isn't ready for a quote today asks a licensed agent to get in
touch later (around their renewal, after a move, next month). Shared by start_follow_up and
save_follow_up.

It needs the kind of insurance, when to get in touch, the caller's name and number, and
permission to be contacted; then one question, and the follow-up is saved as a lead when they
agree. Nothing is booked for a set time, and nothing is quoted.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv, policy

KEY = "follow_up"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "When they agree (a yes, or 'okay' or 'sure' in answer), call save_follow_up with "
    "caller_confirmed='true'."
)


@func_description("[UTIL] Follow-up request helpers, not callable directly")
def follow_ups(conv: Conversation):
    return "Follow-up request helpers module."


def new_follow_up() -> dict:
    return {
        "line": "",
        "when": "",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "consent": None,
        "saved": False,
    }


def follow_up(conv) -> dict:
    f = conv.state.follow_up
    return {**new_follow_up(), **f} if isinstance(f, dict) else new_follow_up()


def save(conv, f: dict) -> None:
    conv.state.follow_up = f


def clean(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if dates.blank(text) else text


def take(conv, f: dict, line, when, name, phone_number, consent) -> str:
    """Store what was given; returns the retry line for an unusable number, else ""."""
    key = str(line or "").strip().lower()
    if key in policy.LINES:
        f["line"] = key
    if clean(when):
        f["when"] = clean(when)
    if clean(name):
        f["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in clean(name).split()
        )
    answer = str(consent or "").strip().lower()
    if answer in ("yes", "true"):
        f["consent"] = True
    elif answer in ("no", "false"):
        f["consent"] = False
    retry = ""
    if clean(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if idnv.is_valid_phone(digits):
            f["phone"], f["phone_from_caller_id"] = digits, False
        else:
            f["phone_unclear"] += 1
            retry = (
                f"NOT A FULL NUMBER (attempt {f['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask "
                "for the full number, starting with the area code. Then call save_follow_up "
                "again with whatever they say, even if it's the same."
            )
    calling = conv.state.caller_phone or ""  # the caller ID, read by idnv.read_phone
    if not f["phone"] and idnv.is_valid_phone(calling):
        f["phone"], f["phone_from_caller_id"] = calling, True
    return retry


def missing(f: dict) -> str:
    if not f["line"]:
        return "what kind of insurance it's about"
    if not f["when"]:
        return "when they'd like a licensed agent to get in touch (e.g. a month before renewal)"
    if not f["name"]:
        return "their name"
    if not f["phone"]:
        return "the best number to reach them"
    if f["consent"] is None:
        number = contact(f)
        on = f"on {number}" if number else "at the number they're calling from"
        return (
            f"permission, in these words: 'May a licensed agent call or text you {on}?' Pass the "
            "answer as consent_to_contact"
        )
    return ""


def contact(f: dict) -> str:
    if not f["phone"] or f["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(f["phone"])


def label(f: dict) -> str:
    return policy.LINES.get(f["line"], "insurance")


def fields(f: dict) -> list[tuple[str, str]]:
    return [
        ("cover", label(f)),
        ("when", f["when"]),
        ("name", f["name"]),
        ("number", contact(f)),
    ]


def question(f: dict) -> str:
    """'Shall I ask a licensed agent to get in touch about your home insurance in March, on ...'"""
    q = f"Shall I ask a licensed agent to get in touch about your {label(f)} {f['when']}"
    number = contact(f)
    return f"{q}, on {number}" if number else q


def follow_up_state(conv) -> str:
    f = follow_up(conv)
    consent = {None: "not asked", True: "yes", False: "no"}[f["consent"]]
    number = (
        "the number they're calling from" if f["phone_from_caller_id"] else contact(f)
    )
    return confirm.call_state(
        [
            "Task: a licensed agent to get in touch later",
            "Cover: " + (label(f) if f["line"] else "not given"),
            "When: " + (f["when"] or "not given"),
            "Name: " + (f["name"] or "not given"),
            "Number: " + (number or "not given"),
            "May a licensed agent call or text: " + consent,
            "Saved: " + ("yes" if f["saved"] else "no"),
        ],
        _next(f),
    )


def _next(f: dict) -> str:
    if f["saved"]:
        return "It's saved. Ask if there's anything else."
    gap = missing(f)
    if gap:
        return f"Ask for {gap}, then call save_follow_up with it."
    if f["consent"] is False:
        return "They don't want to be contacted, so save nothing. Ask if there's anything else."
    return "Call save_follow_up to ask the question."
