"""Urgent flags for the owner: which situations count, the safety lines and the report's state.

Shared by start_urgent, flag_urgent and end_call. Only three situations are urgent: danger at
or near the premises, something needed within 24 hours that has gone wrong or isn't ready (an
order, a job, a booking), and someone waiting at a closed door (a delivery, a contractor, a
customer with a booking). Billing, invoices, refunds and complaints with no 24-hour deadline are
never urgent: they become a message for the owner.

The safety lines are fixed here, not variant attributes: a scraped sentence must never change
what a caller reporting smoke or a gas smell is told. Only the emergency number comes from
policy_emergency_number ({num} below; blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise). A flag reaches
the owner only when a messaging connector and message_channel are set (connectors_message);
either way nobody is promised a call, a visit or a fix. TEMPLATE: have the safety lines
checked.
"""

import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, idnv

SITUATIONS = ("premises_emergency", "needed_within_24_hours", "someone_waiting")
DANGER = "premises_emergency"
NOT_URGENT = "not_urgent"
MAX_UNCLEAR_PHONE = 3
US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER_ELSEWHERE = "112"  # the EU and everywhere else
READBACK_KEY = "urgent"
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call flag_urgent again with "
    "caller_confirmed='true'."
)
CALL_EMERGENCY = (
    "Please call {num} now if you haven't already, and keep away from the building."
)
GAS = (
    "Please get away from the building now, and call {num} or the gas company from outside, not "
    "from a phone near the smell."
)
FLAGGED = "I've flagged this as urgent for the owner."
NOT_FLAGGED = "I couldn't flag this for the owner just now."
CANT_CONFIRM = (
    "It's flagged as urgent for the owner, but I can't say who will call or when."
)
NO_PROMISES = (
    "For the rest of the call, never say or imply that anyone was told, is coming, will call, "
    "call back or fix anything, and never give a time or day for it. Asked to be put "
    f'through or when someone will call: "{CANT_CONFIRM}"'
)


@func_description("[UTIL] Urgent flag helpers, not callable directly")
def urgent(conv: Conversation):
    return "Urgent flag helpers module."


def situation_of(value) -> str:
    """One of SITUATIONS or NOT_URGENT as the model passed it (case-insensitive); "" for
    anything else."""
    text = str(value or "").strip().lower()
    return text if text in (*SITUATIONS, NOT_URGENT) else ""


BAD_SITUATION = (
    "situation must be one of: premises_emergency, needed_within_24_hours, someone_waiting, "
    "not_urgent. Pick the one that fits what the caller said, then call start_urgent again at "
    "once."
)


UK_COUNTRIES = ("GB", "GG", "JE", "IM")
US_TERRITORIES = ("PR", "VI", "GU", "MP", "AS")
# Where 911 is the emergency number (Wikipedia, "List of emergency telephone numbers"): the US,
# its territories and Canada; the other NANP members that use it (not Jamaica, Barbados,
# Trinidad and Tobago or Dominica); Mexico, Central and South America; the Dutch Caribbean;
# the Philippines, Palau, Micronesia and Fiji; Jordan and Liberia.
COUNTRIES_ON_911 = (
    *("US", "CA", *US_TERRITORIES),
    *(
        "AG",
        "AI",
        "BM",
        "BS",
        "DO",
        "GD",
        "KN",
        "KY",
        "LC",
        "MS",
        "SX",
        "TC",
        "VC",
        "VG",
    ),
    *("MX", "BZ", "CR", "SV", "HN", "PA", "EC", "PY", "UY"),
    *("AW", "BQ", "CW", "PH", "PW", "FM", "FJ", "JO", "LR"),
)


def _read_zone_countries(files) -> dict[str, str]:
    countries = {}
    for line in (files / "zone.tab").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            country, _coordinates, zone = line.split("\t")[:3]
            countries[zone] = country
    try:
        links = (files / "tzdata.zi").read_text(encoding="utf-8").splitlines()
    except OSError:
        links = []  # a system zoneinfo may ship without tzdata.zi: no alias names then
    for line in links:
        if line.startswith("L "):
            _, zone, alias = line.split()
            # A name zone.tab lists keeps its own country: Europe/Jersey links to London but is JE.
            if zone in countries:
                countries.setdefault(alias, countries[zone])
    return countries


@functools.cache
def _loaded_zone_countries() -> dict[str, str]:
    """ISO 3166 code of each tz database zone name, alias names included, as Restaurant reads
    it: from the tzdata package, else the system's zoneinfo. Zones with no country (UTC) are
    left out. Raises LookupError when neither can be read, which functools.cache doesn't keep,
    so a later call tries again."""
    sources = [lambda: importlib.resources.files("tzdata.zoneinfo")]
    sources += [lambda path=path: pathlib.Path(path) for path in zoneinfo.TZPATH]
    for source in sources:
        # Broad on purpose: a missing or unreadable table must never stop a safety line.
        try:
            return _read_zone_countries(source())
        except Exception:
            continue
    raise LookupError("no readable zone table")


_ZONE_TABLE_WARNED = []


def _zone_countries() -> dict[str, str]:
    """The zone table, or {} when it can't be read (every number then falls back to 112),
    logged once per process."""
    try:
        return _loaded_zone_countries()
    except LookupError:
        if not _ZONE_TABLE_WARNED:
            _ZONE_TABLE_WARNED.append(True)
            logging.getLogger(__name__).warning(
                "No readable timezone country table; emergency numbers fall back to 112"
            )
        return {}


def site_country(conv) -> str | None:
    """The country of the variant's timezone; None when it is blank or has no country."""
    variant = getattr(conv, "variant", None)
    zone = getattr(variant, "timezone", "") if variant else ""
    return _zone_countries().get(zone.strip()) if isinstance(zone, str) else None


def emergency_number(conv) -> str:
    """policy_emergency_number when it has a digit; otherwise the site's timezone decides: 999
    in the UK and the Crown dependencies, 911 in COUNTRIES_ON_911 (the US, its territories,
    Canada and the others that use it), and 112 anywhere else, including a blank timezone or
    one with no country."""
    variant = getattr(conv, "variant", None)
    value = (
        str(getattr(variant, "policy_emergency_number", "") or "").strip()
        if variant
        else ""
    )
    if any(c.isdigit() for c in value):
        return value
    country = site_country(conv)
    if country in UK_COUNTRIES:
        return UK_EMERGENCY_NUMBER
    if country in COUNTRIES_ON_911:
        return US_EMERGENCY_NUMBER
    return EMERGENCY_NUMBER_ELSEWHERE


def danger_line(conv, gas: bool) -> str:
    """The safety line for danger at the premises, with the emergency number."""
    return (GAS if gas else CALL_EMERGENCY).replace("{num}", emergency_number(conv))


def safety_line(conv, rep: dict) -> str:
    if rep.get("situation") != DANGER:
        return ""
    return danger_line(conv, bool(rep.get("gas")))


def already_flagged(conv, rep: dict) -> str:
    """A second report of something already flagged: the safety line again, nothing new."""
    line = f"{safety_line(conv, rep)} {CANT_CONFIRM}".strip()
    return f'ALREADY FLAGGED: don\'t flag it again. Say: "{line}" {NO_PROMISES}'


def new_report(situation: str) -> dict:
    return {
        "situation": situation if situation in SITUATIONS else "needed_within_24_hours",
        "gas": False,
        "name": "",
        "name_asked": False,
        "phone": "",
        "phone_from_caller_id": False,
        "phone_asked": False,
        "phone_unclear": 0,
        "phone_given_up": False,
        "details": "",
        "flagged": None,
        "heard_contact": "",
    }


def report(conv) -> dict | None:
    rep = conv.state.urgent
    return {**new_report(DANGER), **rep} if isinstance(rep, dict) else None


def save(conv, rep: dict) -> None:
    conv.state.urgent = rep


def contact(rep: dict) -> str:
    if not rep["phone"]:
        return ""
    if rep["phone_from_caller_id"]:
        return "the number you're calling from"
    return idnv.spell_phone(rep["phone"])


def fields(rep: dict) -> list[tuple[str, str]]:
    return [
        ("name", rep["name"]),
        ("contact", contact(rep)),
        ("details", rep["details"]),
    ]


def question(rep: dict) -> str:
    """'Shall I flag this as urgent for the owner, for Jane Smith, on three one five, ...'"""
    q = "Shall I flag this as urgent for the owner"
    if rep["name"]:
        q += f", for {rep['name']}"
    said = contact(rep)
    if said and said != rep.get("heard_contact"):
        q += f", on {said}"
    return q


def missing(rep: dict) -> str:
    """What to ask for next. In danger nothing waits: a name or number the caller won't give,
    once asked, is skipped."""
    danger = rep["situation"] == DANGER
    if not rep["name"] and not (danger and rep["name_asked"]):
        return "their name"
    if (
        not rep["phone"]
        and not rep["phone_given_up"]
        and not (danger and rep["phone_asked"])
    ):
        return "the best number to reach them"
    if not rep["details"] and not danger:
        return "what's wrong and when they need it"
    return ""


def report_state(conv) -> str:
    rep = report(conv) or new_report(DANGER)
    gap = missing(rep)
    if rep["flagged"]:
        nxt = f'Flagged. If asked who will call, when, or to be put through: "{CANT_CONFIRM}"'
    elif gap:
        nxt = f"Ask for {gap}, then call flag_urgent with it."
    elif rep["situation"] == DANGER:
        nxt = "Call flag_urgent now."
    else:
        nxt = (
            "Wait for the answer to the flag. A yes or an acknowledgement ('okay', 'sure') is a "
            "yes: call flag_urgent with caller_confirmed='true'. A hedge or a question back: "
            "answer or wait, then call flag_urgent with caller_confirmed='false' and ask the "
            "question it gives."
        )
    number = contact(rep) or ("not taken" if rep["phone_given_up"] else "not given")
    lines = [
        f"Task: urgent flag ({rep['situation'].replace('_', ' ')})",
        "Name: " + (rep["name"] or "not given"),
        "Number: " + number,
        "What's wrong: " + (rep["details"] or "not given"),
        "Flagged: " + ("yes" if rep["flagged"] else "not yet"),
    ]
    return confirm.call_state(lines, nxt)


def start(conv, situation: str, details: str, gas: bool = False):
    """Open an urgent report and enter the flow. In danger the first reply is the safety line,
    given by the tool so nothing comes before it. With the flow switched off, the call ends on
    it."""
    off = connector_flows.flow_enabled(conv, "urgent") is False
    if off and situation == DANGER:
        conv.write_metric("CONNECTOR_FLOW_OFF", "urgent")
        line = danger_line(conv, gas)
        return {"utterance": line, "hangup": True}
    if off:
        return connector_flows.switched_off(conv, "urgent")
    rep = report(conv)
    if rep and rep["flagged"]:
        conv.goto_flow("urgent")
        return already_flagged(conv, rep)
    rep = new_report(situation)
    text = " ".join(str(details or "").split())
    if text:
        rep["details"] = text
    rep["gas"] = rep["situation"] == DANGER and gas
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if calling:
        rep["phone"], rep["phone_from_caller_id"] = calling, True
    if rep["situation"] == DANGER:
        rep["name_asked"] = True
    save(conv, rep)
    conv.write_metric("PRIMARY_INTENT", "URGENT_FLAG")
    conv.goto_flow("urgent")
    if rep["situation"] == DANGER:
        return (
            f'SAFETY FIRST: nothing comes before this line. Say: "{safety_line(conv, rep)} Can I take '
            'your name?" Then wait for the answer, and call flag_urgent with their name (empty if '
            f"they won't give it). {NO_PROMISES}\n\n{report_state(conv)}"
        )
    return (
        "Nothing is flagged yet: don't say it's flagged or being flagged until flag_urgent says "
        "so. If they've already given their name, number or what's wrong, call flag_urgent with "
        "it now; otherwise ask for what the NEXT line says. "
        f"{NO_PROMISES}\n\n{report_state(conv)}"
    )
