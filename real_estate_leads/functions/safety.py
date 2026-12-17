"""Urgent reports: the safety steps, the flagged line and the report's state.

Shared by start_urgent, report_urgent and end_call. The safety steps are fixed here, not
variant attributes: a scraped sentence must never change what a caller with new wiring
instructions is told. Wire fraud, money already wired and danger at a home are all flagged at
once, in the same reply as the safety step, with or without a name or number: the caller is
never kept on the line for details. A name or number offered afterwards is added to the flag.
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, idnv, policy

KINDS = ("wire_fraud", "wire_sent", "danger")
# Alerting the managing broker. TEMPLATE: set True once api_client.flag_urgent sends the alert.
ALERTS_CONNECTED = False
MAX_UNCLEAR_PHONE = 3

SAFETY = {
    "wire_fraud": (
        "Please don't send any money or reply. Call your title company on the number in your "
        "purchase contract, not one from the message."
    ),
    "wire_sent": (
        "Please call your bank right now and ask them to recall the wire. Then call your title "
        "company on the number in your purchase contract, not one from the message."
    ),
    "danger": "Please call {num}, and don't go inside.",
}
# Said again before the goodbye, so the safety step is the last thing heard.
REPEAT = {
    "wire_fraud": (
        "Remember, please don't send any money until you've called your title company on the "
        "number in your purchase contract."
    ),
    "wire_sent": "Remember, please call your bank right now to recall the wire.",
    "danger": "Please call {num}, and don't go inside.",
}
KIND_WORDS = {
    "wire_fraud": "new or changed wiring instructions",
    "wire_sent": "money wired after new wiring instructions",
    "danger": "danger at a home",
}
NO_PROMISES = (
    "For the rest of the call, never say or imply that anyone (an agent, the broker, the title "
    "company) knows, was told, will call, call back, follow up or be in touch, or is on the way."
)


@func_description("[UTIL] Urgent report helpers, not callable directly")
def safety(conv: Conversation):
    return "Urgent report helpers module."


def step(conv, kind: str) -> str:
    """The safety step, with the variant's emergency number (policy_emergency_number)."""
    return SAFETY[kind].replace("{num}", policy.emergency_number(conv))


def repeat(conv, kind: str) -> str:
    """The safety step said again before the goodbye."""
    return REPEAT[kind].replace("{num}", policy.emergency_number(conv))


REASONS = (*KINDS, "not_urgent")


def norm_kind(value) -> str:
    """The reason the model passed, one of REASONS (case-insensitive exact match); '' for
    anything else."""
    v = str(value or "").strip().lower()
    return v if v in REASONS else ""


def new_report(kind: str) -> dict:
    return {
        "kind": kind if kind in KINDS else "danger",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "details": "",
        "flagged": None,
    }


def report(conv) -> dict | None:
    rep = conv.state.urgent_report
    return dict(rep) if isinstance(rep, dict) else None


def save(conv, rep: dict) -> None:
    conv.state.urgent_report = rep


def flag(conv, rep: dict) -> None:
    try:
        api_client.flag_urgent(
            conv, {k: rep[k] for k in ("kind", "name", "phone", "details")}
        )
    except Exception:
        # Never stop at a failed flag: the caller still gets the safety step.
        conv.log.error("flag_urgent failed", exc_info=True)
    rep["flagged"] = {k: rep[k] for k in ("name", "phone")}
    save(conv, rep)
    conv.write_metric("URGENT_FLAGGED", rep["kind"])


def flagged_line(rep: dict, updated: bool = False) -> str:
    """'I've flagged this as urgent for our team.' Nobody is said to know or to call."""
    if updated:
        said = "I've added that to the urgent flag"
        if rep["phone"] and not rep["phone_from_caller_id"]:
            said += f", with the number {idnv.spell_phone(rep['phone'])}"
        return said + "."
    if ALERTS_CONNECTED:
        return "I've flagged this as urgent, and our managing broker has been alerted."
    return "I've flagged this as urgent for our team."


def report_state(conv) -> str:
    rep = report(conv) or new_report("danger")
    contact = (
        "the number they're calling from"
        if rep["phone_from_caller_id"]
        else (rep["phone"] and idnv.spell_phone(rep["phone"])) or "not given"
    )
    lines = [
        f"Task: urgent report ({KIND_WORDS[rep['kind']]})",
        "Safety step: " + step(conv, rep["kind"]),
        "Name: " + (rep["name"] or "not given"),
        "Number: " + contact,
        "Flagged: " + ("yes" if rep["flagged"] else "not yet"),
    ]
    nxt = (
        "Flagged. Ask for nothing more. Answer follow-ups only with what is true, then ask if "
        f"there's anything else. {NO_PROMISES}"
    )
    return confirm.call_state(lines, nxt)
