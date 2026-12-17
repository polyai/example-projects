"""Document checklists by email: which checklist, the email address, its question and its state.
Shared by start_checklist and send_document_checklist.

Three checklists, matching the three services: individual (a tax return), business and notice.
What goes in them is the `policy_documents_to_bring` attribute. The email address is read back in the
confirmation question; an address that can't be used is asked for again, up to three times.
"""

import re

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates

KINDS = {"individual": "tax return", "business": "business", "notice": "notice review"}
KEY = "checklist"
MAX_UNCLEAR_EMAIL = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call send_document_checklist with "
    "caller_confirmed='true'."
)
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.IGNORECASE)


@func_description("[UTIL] Checklist helpers, not callable directly")
def checklists(conv: Conversation):
    return "Checklist helpers module."


def new_request() -> dict:
    return {"kind": "", "email": "", "email_unclear": 0, "sent": False}


def request(conv) -> dict:
    req = conv.state.checklist
    return {**new_request(), **req} if isinstance(req, dict) else new_request()


def save(conv, req: dict) -> None:
    conv.state.checklist = req


def norm_kind(value) -> str | None:
    """'individual', 'business' or 'notice' as passed (any case); "" when empty, None otherwise."""
    v = str(value or "").strip().lower()
    if not v:
        return ""
    return v if v in KINDS else None


def norm_email(value) -> str:
    """The address as written ('sam.rivera@example.com'), or "" when it isn't one."""
    v = str(value or "").strip()
    return v if _EMAIL.match(v) else ""


def take(conv, req: dict, kind, email, tool: str) -> str:
    """Store what was said. Returns a retry line for an unusable email, "" otherwise."""
    k = norm_kind(kind)
    if k is None:
        return (
            "checklist must be one of: individual, business, notice (or empty). Work out which "
            f"the caller means, or ask them, then call {tool} again."
        )
    if k:
        req["kind"] = k
    said = str(email or "").strip()
    if said and not dates.blank(said):
        address = norm_email(said)
        if address:
            req["email"] = address
            return ""
        req["email_unclear"] += 1
        return (
            f"NOT A FULL EMAIL ADDRESS (attempt {req['email_unclear']} of {MAX_UNCLEAR_EMAIL}): pass "
            "the address written out ('sam.rivera@example.com', not 'sam dot rivera at ...'). If "
            f"it's incomplete, ask them to say it again, slowly. Then call {tool} again."
        )
    return ""


def question(req: dict) -> str:
    return f"Shall I email the {KINDS[req['kind']]} checklist to {req['email']}"


def missing(req: dict) -> str:
    if not req["kind"]:
        return "which checklist"
    if not req["email"]:
        return "email"
    return ""


def gap_line(gap: str) -> str:
    if gap == "which checklist":
        return (
            "Ask whether it's for a tax return, a business or a notice review, then call "
            "send_document_checklist with it."
        )
    return "Ask for their email address, then call send_document_checklist with it."


def state(conv, req: dict) -> str:
    lines = [
        "Task: emailing a document checklist"
        + (f" ({KINDS[req['kind']]})" if req["kind"] else ""),
        "Email: " + (req["email"] or "not given"),
        "Sent: " + ("yes" if req["sent"] else "no"),
    ]
    gap = missing(req)
    nxt = (
        gap_line(gap)
        if gap
        else "Wait for the answer to the email question. A yes or an acknowledgement ('okay', 'sure') is a "
        "yes: call send_document_checklist with caller_confirmed='true'. A hedge or a question back: "
        "answer or wait, then call send_document_checklist with caller_confirmed='false' and ask the "
        "question it gives."
    )
    return confirm.call_state(lines, nxt)


def next_step(conv, req: dict):
    save(conv, req)
    gap = missing(req)
    if gap:
        return f"Saved. Still needed: {gap}. {gap_line(gap)}\n\n{state(conv, req)}"
    confirm.readback_changes(
        conv, KEY, [("kind", req["kind"]), ("email", req["email"])]
    )
    return confirm.ask_yes_no(
        conv, question(req), f"NOT SENT YET. {ON_YES}\n\n{state(conv, req)}"
    )


def body(conv, req: dict) -> str:
    name = dates.attr(conv, "site_name")
    info = dates.attr(conv, "policy_documents_to_bring")
    return f"{name + ': ' if name else ''}your {KINDS[req['kind']]} checklist. {info}".strip()
