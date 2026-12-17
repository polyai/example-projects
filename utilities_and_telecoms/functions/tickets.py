"""The readback-then-yes rule for requests the agent sends on (a fault report, a home move,
a message), shared by their write tools.

A write tool called without the caller's yes sends nothing: it returns the readback, in the
words to say, and remembers exactly what was read back and the turn it was asked in. Called
with caller_confirmed 'true', it sends only when the caller heard that exact readback in an
earlier turn. After a change the whole readback is said again. Callback numbers are never read out:
the number the caller is calling from is "the number you're calling from", and a number they
gave is said back digit by digit so a slip can be caught.
"""

from _gen import *  # <AUTO GENERATED>
from functions import idnv

CALLING_NUMBER = (
    "calling number"  # the callback_number value for the number they're calling from
)


@func_description("[UTIL] Readback helpers for requests, not callable directly")
def tickets(conv: Conversation):
    return "Request readback helpers module."


def callback_number(conv, value: str) -> tuple[str, str]:
    """(digits, how it's read back) for the callback number the model passed, or ('', '').
    The value is digits (or E.164), or exactly CALLING_NUMBER for the caller ID, which is read
    back only as "the number you're calling from"."""
    text = str(value or "").strip()
    if not text:
        return "", ""
    if text.lower() == CALLING_NUMBER:
        calling = conv.state.caller_phone or idnv.read_phone(
            conv, conv.caller_number or ""
        )
        if idnv.is_valid_phone(calling):
            return calling, "the number you're calling from"
        return "", ""
    digits = idnv.read_phone(conv, text)
    if idnv.is_valid_phone(digits):
        return digits, idnv.spell_phone(digits)
    return "", ""


def _store(conv) -> dict:
    return dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}


def heard(conv, key: str) -> dict | None:
    return _store(conv).get(key)


def readback(conv, key: str, fields: dict, sentence: str, question: str) -> str:
    """Remember the readback and return the instruction to say it."""
    said = sentence
    store = _store(conv)
    store[key] = fields
    conv.state.readbacks = store
    return (
        f'NOT SENT YET. Say, in these words: "{said} {question}" Then wait for their answer. A '
        "yes or an acknowledgement to that question means call again with the same details and "
        "caller_confirmed 'true'; a change means call again with the change and "
        "caller_confirmed 'false'."
    )


def agreed(conv, key: str, fields: dict, caller_confirmed: str) -> bool:
    """True only for a yes to the exact readback. Whether the caller said yes is the model's
    call; the caller's turns are never counted."""
    if str(caller_confirmed or "").strip().lower() != "true":
        return False
    return heard(conv, key) == fields


def done(conv, key: str) -> None:
    store = _store(conv)
    store.pop(key, None)
    conv.state.readbacks = store
    sent = (
        list(conv.state.sent_requests or [])
        if isinstance(conv.state.sent_requests, list)
        else []
    )
    conv.state.sent_requests = sent + [key]


def already_sent(conv, key: str) -> bool:
    sent = (
        conv.state.sent_requests if isinstance(conv.state.sent_requests, list) else []
    )
    return key in sent
