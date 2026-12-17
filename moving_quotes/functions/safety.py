"""Urgent reports: the safety steps, the flagged line and the report's state.

Shared by start_urgent, report_urgent and end_call. The safety steps are fixed here, not
variant attributes: a scraped sentence must never change what a caller who smells gas is told.
A gas smell, an injury or a crash with the truck is flagged at once, in the same reply as the
safety step, with or without a number: the caller is never kept on the line for details. A
crew that is late or missing today is flagged once there's a name and number.
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, idnv, policy

DANGERS = ("gas", "injury", "vehicle_accident")
KINDS = DANGERS + ("crew_late",)
# Alerting the dispatcher. TEMPLATE: set True once api_client.flag_urgent sends the alert.
ALERTS_CONNECTED = False
MAX_UNCLEAR_PHONE = 3

SAFETY = {
    "gas": (
        "Please leave the house now without switching anything on or off, and once you're "
        "outside call {emergency} or the gas company."
    ),
    "injury": "Please call {emergency}.",
    "vehicle_accident": "Please call {emergency}.",
}
# Said again after the flagged line and before the goodbye, so the safety step is the last
# thing heard.
REPEAT = {
    "gas": (
        "Please leave the house now, and call {emergency} or the gas company once you're outside."
    ),
    "injury": "Please call {emergency}.",
    "vehicle_accident": "Please call {emergency}.",
}
KIND_WORDS = {
    "gas": "a gas smell",
    "injury": "an injury",
    "vehicle_accident": "a crash with the truck",
    "crew_late": "a crew that's late or hasn't arrived",
}
NO_PROMISES = (
    "For the rest of the call, never say or imply that anyone (a crew, a dispatcher, a manager) "
    "knows, was told, will call, call back or come, or is on the way."
)


@func_description("[UTIL] Urgent report helpers, not callable directly")
def safety(conv: Conversation):
    return "Urgent report helpers module."


def safety_step(conv, kind: str) -> str:
    """The safety step for a danger, with the emergency number; '' for anything else."""
    return SAFETY.get(kind, "").format(emergency=policy.emergency_number(conv))


def repeat_step(conv, kind: str) -> str:
    """The safety step said again last; '' for anything else."""
    return REPEAT.get(kind, "").format(emergency=policy.emergency_number(conv))


def norm_kind(value) -> str | None:
    """One of KINDS (any case); None for anything else."""
    v = str(value or "").strip().lower()
    return v if v in KINDS else None


def new_report(kind: str) -> dict:
    return {
        "kind": kind if kind in KINDS else "injury",
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "phone_given_up": False,
        "details": "",
        "flagged": None,
    }


def report(conv) -> dict | None:
    rep = conv.state.urgent_report
    return dict(rep) if isinstance(rep, dict) else None


def save(conv, rep: dict) -> None:
    conv.state.urgent_report = rep


def missing(rep: dict) -> str:
    """What a crew-late report still needs. A danger is flagged without waiting."""
    if rep["kind"] in DANGERS:
        return ""
    if not rep["name"]:
        return "their name"
    if not rep["phone"] and not rep["phone_given_up"]:
        return "the best number to reach them"
    return ""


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


def flagged_line(conv, rep: dict, updated: bool = False) -> str:
    """'I've flagged this as urgent.' then the safety step again. Nobody is said to know."""
    said = (
        "I've added that to the urgent flag"
        if updated
        else "I've flagged this as urgent"
    )
    if rep["phone"] and not rep["phone_from_caller_id"]:
        said += f", with the number {idnv.spell_phone(rep['phone'])}"
    said += "."
    again = repeat_step(conv, rep["kind"])
    return f"{said} {again}".strip()


def report_state(conv) -> str:
    rep = report(conv) or new_report("injury")
    gap = missing(rep)
    if rep["flagged"]:
        nxt = (
            "Flagged. Answer follow-ups only with what is true, then ask if there's anything else. "
            + NO_PROMISES
        )
    elif gap:
        nxt = f"Ask for {gap}, then call report_urgent with it."
    else:
        nxt = "Call report_urgent now."
    contact = (
        "the number they're calling from"
        if rep["phone_from_caller_id"]
        else (rep["phone"] and idnv.spell_phone(rep["phone"])) or "not given"
    )
    lines = [
        f"Task: urgent report ({KIND_WORDS[rep['kind']]})",
        "Safety step: " + (safety_step(conv, rep["kind"]) or "none"),
        "Name: " + (rep["name"] or "not given"),
        "Number: " + contact,
        "Flagged: " + ("yes" if rep["flagged"] else "not yet"),
    ]
    return confirm.call_state(lines, nxt)
