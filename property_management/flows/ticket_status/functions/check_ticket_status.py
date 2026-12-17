import re

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, idnv, repairs
from functions.handoff import required_handoff as handoff

MAX_MISSES = 2


def _say_day(conv, day) -> str:
    """'tomorrow, Thursday, October 15th'; 'today, ...' likewise."""
    ahead = (day - dates.today(conv)).days
    lead = {0: "today, ", 1: "tomorrow, "}.get(ahead, "")
    return lead + dates.say_date(conv, day)


def _status(conv, t: dict) -> str:
    """What the caller hears about one work order."""
    head = f"Ticket {repairs.say_ticket(t['ticket'])}, for {t['issue']}"
    if t["status"] == "booked":
        return (
            f"{head}: a technician is booked for {_say_day(conv, t['visit_day'])}, "
            f"{t['visit_window']}; {t['note']}."
        )
    if t["status"] == "waiting_for_part":
        return f"{head}: we're waiting for a part due {_say_day(conv, t['part_due'])}; {t['note']}."
    if t["status"] == "completed":
        return (
            f"{head}: it was completed {_say_day(conv, t['done_day'])}; {t['note']}. If "
            "the problem is back, offer to open a new work order (start_repair)."
        )
    return f"{head}: it's open and with the maintenance team."


def ticket_id(value) -> str:
    """'LR-20417' from the model's 'LR-20417', 'lr20417' or '20417'; "" when it isn't LR and
    five digits."""
    m = re.fullmatch(r"(?:LR-?)?(\d{5})", str(value or "").strip().upper())
    return f"LR-{m.group(1)}" if m else ""


def _pick(tickets: list[dict], wanted: str) -> list[dict]:
    return [t for t in tickets if t["ticket"].upper() == wanted]


@func_description(
    "Read the verified caller's work orders. Call it with the ticket number they're asking about, or empty to hear what they have."
)
@func_parameter(
    "ticket_number",
    "The ticket number as LR- and its five digits, e.g. 'LR-20417' ('L R two zero four one seven'). If they describe the problem instead, leave it empty: the tool lists their work orders, then call again with the one they mean. Empty if not given.",
)
def check_ticket_status(conv: Conversation, flow: Flow, ticket_number: str):
    gate = idnv.require(conv, "ticket_status")
    if gate:
        return gate
    tenant = idnv.customer(conv)
    try:
        tickets = api_client.tickets_for(conv, tenant)
    except Exception:
        conv.log.error("tickets_for failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I can't look up work orders right now. Let me put you through to the "
            "office. One moment please.",
        )
    said = str(ticket_number or "").strip() or str(conv.state.ticket_wanted or "")
    conv.state.ticket_wanted = ""
    wanted = ticket_id(said)
    if not dates.blank(said) and not wanted:
        return (
            "ticket_number must be LR- and five digits, e.g. 'LR-20417'. If the caller described "
            "the problem instead, call check_ticket_status with it empty to list their work "
            "orders; otherwise ask them for the ticket number."
        )
    conv.write_metric("TICKET_STATUS_CHECKED")
    if not tickets:
        return (
            "There are no work orders on their record. Tell them, and offer to open one "
            "(start_repair) if something needs fixing."
        )
    if dates.blank(said):
        if len(tickets) == 1:
            return f"Tell the caller, briefly: {_status(conv, tickets[0])} Then ask if there's anything else."
        listing = "; ".join(
            f"{repairs.say_ticket(t['ticket'])}, {t['issue']}" for t in tickets
        )
        return (
            f"They have {len(tickets)} work orders: {listing}. Ask which one they mean, then "
            "call check_ticket_status with its ticket number (pick it from this list if they "
            "describe the problem)."
        )
    found = _pick(tickets, wanted)
    if len(found) == 1:
        conv.state.ticket_misses = 0
        return f"Tell the caller, briefly: {_status(conv, found[0])} Then ask if there's anything else."
    if len(found) > 1:
        listing = "; ".join(
            f"{repairs.say_ticket(t['ticket'])}, {t['issue']}" for t in found
        )
        return f"More than one matches: {listing}. Ask which one, then call check_ticket_status again."
    misses = int(conv.state.ticket_misses or 0) + 1
    conv.state.ticket_misses = misses
    if misses >= MAX_MISSES:
        return handoff(
            conv,
            "TICKET_NOT_FOUND",
            "I'm sorry, I can't find that work order on your record. Let me put you through to "
            "the office. One moment please.",
        )
    return (
        f"NOT FOUND on their record (attempt {misses} of {MAX_MISSES}): don't say whether that "
        "ticket exists or whose it is. Ask them to check the ticket number, then call "
        "check_ticket_status again with whatever they say, even if it's the same."
    )
