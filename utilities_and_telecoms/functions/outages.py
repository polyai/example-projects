"""Outage and fault reports: the known-outage check by ZIP code (or postcode) comes first; a
fault report is taken only when nothing is known in the area. No ID&V: anyone can report a
fault, a neighbour included. Danger (a gas smell, exposed cables, sparking) never comes here:
report_hazard gives the emergency line instead of a ticket.
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, billing, moves

KEY = "fault"
QUESTION = "Shall I report that?"
SERVICES = ("power", "gas", "water", "broadband", "phone line", "mobile")
NOT_A_SERVICE = (
    "NOT CHECKED: service must be one of power, gas, water, broadband, phone line or mobile, or "
    "empty if the caller hasn't said. Pick the one that matches what isn't working (the "
    "internet or wifi is broadband; no signal is mobile), then call again."
)


@func_description("[UTIL] Outage and fault helpers, not callable directly")
def outages(conv: Conversation):
    return "Outage helpers module."


def service_name(value: str) -> str | None:
    """The service the model passed, one of SERVICES; '' when empty; None for anything else."""
    text = " ".join(str(value or "").split()).lower()
    if not text:
        return ""
    return text if text in SERVICES else None


def entry_instruction(conv) -> str:
    label = billing.postcode_label(conv)
    return (
        f"If they've already said the {label} where the problem is, call check_outage with it "
        f"now, before you reply. Otherwise say: \"I'm sorry about that. What's the {label} "
        'where the problem is?"'
    )


def checked_area(conv) -> str:
    return conv.state.outage_area or ""


def known(conv, postcode: str, service: str) -> tuple[str, dict | None]:
    """(area key, known outage or None). Remembers the area checked."""
    area = api_client.area_key(postcode)
    if not area:
        return "", None
    conv.state.outage_area = area
    conv.state.outage_service = service_name(service) or ""
    return area, api_client.known_outage(conv, postcode, conv.state.outage_service)


def readback_sentence(
    service: str, street: str, postcode: str, problem: str, number: str
) -> str:
    what = f"a {service} fault" if service else "a fault"
    return (
        f"So that's {what} at {street}, {moves.spell_postcode(postcode)}: {problem}. We'll call "
        f"you back on {number}."
    )
