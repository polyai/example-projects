"""Support tickets: what a ticket needs, how urgent it is, its question and its state.

Shared by start_support_ticket and log_ticket. The agent gives no technical advice and never
troubleshoots: every product problem, including a caller who can't log in, becomes a ticket
for the support team. It never asks for or accepts a password, a verification code or card
details, and never says whether an account exists or what is on it. Nobody is promised a fix,
a reply time or a call back.

TEMPLATE: URGENCY is how the helpdesk ranks tickets; rename it to the helpdesk's priorities.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, dates, leads

URGENCY = {
    "urgent": "the product is down, or they can't work at all (including can't log in)",
    "normal": "anything else: a bug, a question, something not working as expected",
}
MAX_UNCLEAR_EMAIL = 3
READBACK_KEY = "support_ticket"
ON_YES = "On a yes or an acknowledgement ('okay', 'sure'), call log_ticket with caller_confirmed='true'."


@func_description("[UTIL] Support ticket helpers, not callable directly")
def tickets(conv: Conversation):
    return "Support ticket helpers module."


def new_ticket() -> dict:
    return {
        "name": "",
        "email": "",
        "email_unclear": 0,
        "issue": "",
        "urgency": "",
        "saved": "",
    }


def ticket(conv) -> dict:
    current = conv.state.support_ticket
    return {**new_ticket(), **current} if isinstance(current, dict) else new_ticket()


def save(conv, current: dict) -> None:
    conv.state.support_ticket = current


def urgency_of(value) -> str:
    text = str(value or "").strip().lower()
    return text if text in URGENCY else ""


def bad_urgency(value) -> str:
    if not dates.blank(value) and not urgency_of(value):
        return "urgency must be 'urgent' or 'normal'. Pick the one that fits, then call again."
    return ""


def missing(current: dict) -> str:
    if not current["issue"]:
        return "what the problem is, in a sentence"
    if not current["name"]:
        return "their name"
    if not current["email"]:
        return "the email address on their account"
    if not current["urgency"]:
        return "whether it's stopping them working right now"
    return ""


def question(current: dict) -> str:
    """'Shall I log an urgent support ticket for Sam Rivera, on sam@acme.com'."""
    kind = (
        "an urgent support ticket"
        if current["urgency"] == "urgent"
        else "a support ticket"
    )
    return f"Shall I log {kind} for {current['name']}, on {current['email']}"


def fields(current: dict) -> list[tuple[str, str]]:
    return [
        ("name", current["name"]),
        ("email", current["email"]),
        ("issue", current["issue"]),
        ("urgency", current["urgency"]),
    ]


def say_reference(ref: str) -> str:
    """'T K, one zero zero one'."""
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    letters, _, digits = ref.partition("-")
    return (
        f"{' '.join(letters)}, {' '.join(words[int(d)] for d in digits if d.isdigit())}"
    )


def ticket_state(conv) -> str:
    current = ticket(conv)
    gap = missing(current)
    if current["saved"]:
        nxt = "Logged. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call log_ticket with it."
    else:
        nxt = (
            "Wait for the answer to logging the ticket. A yes or an acknowledgement ('okay', "
            "'sure') is a yes: call log_ticket with caller_confirmed='true'. A hedge or a "
            "question back: answer or wait, then call log_ticket with caller_confirmed='false'."
        )
    lines = [
        "Task: a support ticket",
        "Issue: " + (current["issue"] or "not given"),
        "Name: " + (current["name"] or "not given"),
        "Account email: " + (current["email"] or "not given"),
        "Urgency: " + (current["urgency"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)


def take(current: dict, name, email, issue, urgency) -> str:
    """Store what was said. Returns a retry line for an unusable email, "" otherwise."""
    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        current["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    text = " ".join(str(issue or "").split())
    if not dates.blank(text):
        current["issue"] = text
    if urgency_of(urgency):
        current["urgency"] = urgency_of(urgency)
    if str(email or "").strip() and not dates.blank(email):
        address = leads.norm_email(email)
        if not address:
            current["email_unclear"] += 1
            return (
                f"NOT A FULL EMAIL ADDRESS (attempt {current['email_unclear']} of "
                f"{MAX_UNCLEAR_EMAIL}): ask them to spell it out. Then call log_ticket again with "
                "it written as an address, even if it's the same."
            )
        current["email"] = address
    return ""


def start(conv, issue: str = "") -> str:
    """Open a ticket and enter the flow. Kept: anything already said on this call."""
    off = connector_flows.gate(conv, "support_ticket")
    if off:
        return off
    current = ticket(conv)
    if conv.current_flow == "support_ticket" and not current["saved"]:
        return f"You're already logging this ticket; carry on with log_ticket.\n\n{ticket_state(conv)}"
    fresh = new_ticket()
    if current["saved"]:
        fresh["name"], fresh["email"] = current["name"], current["email"]
    earlier = leads.lead(conv)
    fresh["name"] = fresh["name"] or earlier["name"]
    fresh["email"] = fresh["email"] or earlier["email"]
    text = " ".join(str(issue or "").split())
    if not dates.blank(text):
        fresh["issue"] = text
    save(conv, fresh)
    conv.goto_flow("support_ticket")
    return (
        "Log a support ticket. Give no technical advice or troubleshooting steps. If they've "
        "already said the problem, their name, account email or how urgent it is, call "
        "log_ticket with it now; otherwise ask for what the NEXT line says. Never ask for a "
        f"password or a code.\n\n{ticket_state(conv)}"
    )
