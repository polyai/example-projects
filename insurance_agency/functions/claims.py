"""Claim reports (first notice of loss): loss types, what to ask, the question and the call
state. Shared by start_claim, the report_claim entry step, update_claim and confirm_claim.

The rules live here, not in the prompts:
- the flow's switch, then strict client verification before anything is read from a policy
  (gate; functions/clients.py);
- the claim goes on the verified policyholder's policy of the matching kind (car or home);
- what to ask, by loss type, skipping what the caller has said (next_ask): when it happened
  always, and where for car losses (one question when both are missing); a police report for
  thefts and break-ins; whether the home can be lived in tonight for home losses. A police
  report after a crash, the other driver's details and whether the car can be driven are kept
  when the caller says them, never asked;
- urgent when the home can't be lived in tonight or the damage is still happening;
- the contact number is the one on the policy unless the caller gives another.
Nothing is connected (CONNECTED = False): nobody is alerted, and the caller is never told
anyone will call tonight. Nothing here says or decides whether a loss is covered.
"""

from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import clients, confirm, connector_flows, dates, idnv

KEY = "claim"
MAX_UNCLEAR_PHONE = 3
CONNECTED = False  # TEMPLATE: set True once reports reach the on-call claims handler.

LOSS_TYPES = {
    "auto_accident": "car accident",
    "auto_theft_vandalism": "car theft or vandalism",
    "auto_glass": "car glass damage",
    "auto_other": "car damage",
    "home_water": "water damage",
    "home_fire_smoke": "fire damage",
    "home_storm": "storm damage",
    "home_theft": "home break-in",
    "home_other": "home damage",
}
ASK_HURT = {
    "auto_accident",
    "auto_theft_vandalism",
    "home_fire_smoke",
    "home_storm",
    "home_theft",
}
ASK_POLICE = {"auto_theft_vandalism", "home_theft"}

URGENT_LINE = (
    "I've flagged your report as urgent; our claims team sees it during office hours. For help "
    "tonight, like emergency repairs or somewhere to stay, please call the 24-hour claims number "
    "on your insurance card or policy documents, and keep your receipts."
)
ON_YES = (
    "When they agree (a yes, or 'okay' or 'sure' in answer), call confirm_claim with "
    "caller_confirmed='true'."
)


@func_description("[UTIL] Claim report helpers, not callable directly")
def claims(conv: Conversation):
    return "Claim report helpers module."


def new_claim() -> dict:
    return {
        "loss_type": "",
        "what_happened": "",
        "anyone_hurt": None,
        "still_happening": None,
        "loss_date": "",
        "loss_time": "",
        "location": "",
        "police_report": None,
        "other_driver": "",
        "usable_tonight": None,
        "callback": "",
        "callback_given": False,
        "callback_unclear": 0,
        "policy_number": "",
        "reference": "",
    }


def claim(conv) -> dict:
    c = conv.state.claim
    return {**new_claim(), **c} if isinstance(c, dict) else new_claim()


def save(conv, c: dict) -> None:
    conv.state.claim = c


def tri(value) -> bool | None:
    """'true'/'yes' -> True, 'false'/'no' -> False, anything else (not said) -> None."""
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in ("true", "yes", "y", "1"):
        return True
    if text in ("false", "no", "n", "0"):
        return False
    return None


def kind(loss_type: str) -> str:
    return loss_type.split("_", 1)[0] if loss_type else ""


def label(loss_type: str) -> str:
    return LOSS_TYPES.get(loss_type, "loss")


# --- The gate and the policy ---------------------------------------------------


def gate(conv):
    """The claim's gate: the transfer when claims are switched off, else the strict client
    check. None when the caller is verified."""
    return connector_flows.gate(conv, "report_claim", verify=True)


def policyholder(conv) -> dict | None:
    return clients.policyholder(conv)


def matching_policy(conv, c: dict, household: list[dict]) -> dict | None:
    """The verified caller's policy for this kind of loss, preferring the one they verified."""
    want = kind(c["loss_type"])
    holder = policyholder(conv) or {}
    same = [p for p in household if p.get("policy_type") == want]
    first = [p for p in same if p.get("policy_number") == holder.get("policy_number")]
    return (first or same or [None])[0]


# --- What to ask -----------------------------------------------------------------


def next_ask(c: dict) -> tuple[str, str]:
    """(field, instruction) for the next thing to ask, or ('', '') when the claim is complete."""
    lt = c["loss_type"]
    car = kind(lt) == "auto"
    if not c["loss_date"]:
        if car and not c["location"]:
            return "loss_date", "Ask when and where it happened, in one short question."
        return (
            "loss_date",
            "Ask when it happened: the day, and roughly what time if they know.",
        )
    if car and not c["location"]:
        return "location", "Ask where it happened."
    if lt in ASK_POLICE and c["police_report"] is None:
        return "police_report", "Ask whether they've reported it to the police."
    if not car and c["usable_tonight"] is None:
        return "usable_tonight", "Ask whether they can stay in the home tonight."
    return "", ""


def is_urgent(c: dict) -> bool:
    home_unusable = kind(c["loss_type"]) == "home" and c["usable_tonight"] is False
    return home_unusable or c["still_happening"] is True


# --- The question ----------------------------------------------------------------


def recent_days(day: date) -> str:
    """The last week, so the model can turn "Sunday" or "yesterday" (a loss) into YYYY-MM-DD
    without doing calendar arithmetic."""
    back = [day - timedelta(days=n) for n in range(1, 8)]
    listing = ", ".join(
        f"{d.strftime('%A %B')} {d.day} = {d.isoformat()}" for d in back
    )
    return f"The last 7 days: {listing}."


def take_loss_date(conv, c: dict, value) -> str:
    """Store the loss date the model passed as YYYY-MM-DD: a real date, today or earlier.
    Returns what to do for any other value, "" otherwise."""
    day, error = dates.check_day(conv, value, past_ok=True)
    if error:
        return error
    if day > dates.today(conv):
        return (
            f"{dates.say_date(conv, day)} hasn't happened yet. Ask the caller again which day it "
            "happened."
        )
    c["loss_date"] = day.isoformat()
    return ""


def fields(conv, c: dict) -> list[tuple[str, str]]:
    day = dates.iso(c["loss_date"])
    return [
        ("loss", label(c["loss_type"])),
        ("date", _say_loss_day(conv, day) if day else ""),
        ("contact", idnv.spell_phone(c["callback"]) if c["callback"] else ""),
    ]


def _say_loss_day(conv, day) -> str:
    """'yesterday, Tuesday, October 20th': the caller hears the day the way they said it, too."""
    gap = (dates.today(conv) - day).days
    lead = {0: "today, ", 1: "yesterday, "}.get(gap, "")
    return f"{lead}{dates.say_date(conv, day)}"


def question(conv, c: dict, changed: list[str] | None = None) -> str:
    """'Shall I report your car accident from Friday, October 30th, with contact number six one
    four, five five five, zero one seven one'. After a change, only what changed: 'Shall I
    report it from Sunday, October 25th instead'."""
    f = dict(fields(conv, c))
    if changed is None:
        q = f"Shall I report your {f['loss']} from {f['date']}"
        return q + (f", with contact number {f['contact']}" if f["contact"] else "")
    if changed == ["contact"]:
        return f"Shall I use contact number {f['contact']} instead"
    parts = [f"your {f['loss']}" if "loss" in changed else "it"]
    if "date" in changed:
        parts.append(f"from {f['date']}")
    if "contact" in changed:
        parts.append(f"with contact number {f['contact']}")
    return f"Shall I report {' '.join(parts)} instead"


def spell_reference(reference: str) -> str:
    """'CLM-20417' -> 'C-L-M-2-0-4-1-7'."""
    return "-".join(ch for ch in reference if ch != "-")


def done_line(conv, c: dict) -> str:
    parts = [
        f"That's reported. Your claim reference is {spell_reference(c['reference'])}."
    ]
    if is_urgent(c):
        parts.append(URGENT_LINE)
    return " ".join(parts)


# --- Call state ------------------------------------------------------------------


def _yes_no(value) -> str:
    return {True: "yes", False: "no"}.get(value, "not said")


def claim_state(conv) -> str:
    c = claim(conv)
    _field, ask = next_ask(c)
    if c["reference"]:
        nxt = "The claim is reported. Ask if there's anything else."
    elif ask:
        nxt = f"{ask} Then call update_claim with the answer."
    else:
        nxt = (
            "Wait for their answer to the claim question. A yes or an acknowledgement in answer "
            "is agreement: call confirm_claim with caller_confirmed='true'."
        )
    day = dates.iso(c["loss_date"])
    lines = [
        idnv.state_line(conv).replace("member ID", "policy number"),
        f"Task: report a {label(c['loss_type'])}",
        "Policy: " + (c["policy_number"] or "not chosen yet"),
        "When: "
        + (
            f"{dates.say_date(conv, day)} {c['loss_time']}".strip()
            if day
            else "not said"
        ),
        "Where: " + (c["location"] or "not said"),
        "Police report: " + _yes_no(c["police_report"]),
        "Other driver: " + (c["other_driver"] or "not said"),
        "Usable tonight: " + _yes_no(c["usable_tonight"]),
        "Contact number: "
        + (idnv.spell_phone(c["callback"]) if c["callback"] else "not set"),
    ]
    if is_urgent(c):
        lines.append("Urgent: yes (the tool says so when it's reported)")
    return confirm.call_state(lines, nxt)
