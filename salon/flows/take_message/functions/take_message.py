import functools
import importlib.resources
import logging
import pathlib
import zoneinfo

from _gen import *  # <AUTO GENERATED>
from functions import api_client, bookings, idnv
from functions.handoff import handoff

REASONS = ("reaction", "complaint", "fee_review", "other")
REASON_WORDS = {
    "complaint": "a message about your visit",
    "fee_review": "a note about the fee",
    "other": "a message",
}
READBACK_KEY = "message"
MAX_UNCLEAR_PHONE = 3
ON_YES = "On a yes or an 'okay', call take_message again with caller_confirmed='true'."
US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER_ELSEWHERE = "112"  # the EU and everywhere else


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


def message_request(conv) -> dict:
    msg = conv.state.message
    if not isinstance(msg, dict):
        msg = {
            "reason": "other",
            "name": "",
            "phone": "",
            "phone_from_caller_id": False,
            "text": "",
            "phone_unclear": 0,
            "saved": False,
        }
    return dict(msg)


def _contact(msg: dict) -> str:
    if not msg["phone"]:
        return ""
    if msg["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(msg["phone"])


def message_fields(msg: dict) -> list[tuple[str, str]]:
    return [
        ("reason", msg["reason"]),
        ("name", msg["name"]),
        ("contact", _contact(msg)),
        ("text", msg["text"]),
    ]


def message_question(msg: dict) -> str:
    """'Shall I pass a message about your visit to the manager for Maria Lopez, on five zero
    three, five five five, zero one four two'."""
    question = (
        f"Shall I pass {REASON_WORDS[msg['reason']]} to the manager for {msg['name']}"
    )
    if msg["phone"] and not msg["phone_from_caller_id"]:
        question += f", on {idnv.spell_phone(msg['phone'])}"
    return question


def _missing(msg: dict) -> str:
    if not msg["name"]:
        return "their name"
    if not msg["phone"]:
        return "the best number to reach them"
    if not msg["text"] and msg["reason"] != "reaction":
        return "what the message is"
    return ""


def message_state(conv) -> str:
    msg = message_request(conv)
    missing = _missing(msg)
    nxt = (
        f"Ask for {missing}, then call take_message with it."
        if missing
        else "Wait for the answer to saving the message. A yes or an 'okay' is a yes. A hedge or a "
        "question back: answer it, then call take_message with caller_confirmed='false' and ask "
        "the question it gives."
    )
    lines = [
        f"Task: take a message ({msg['reason']})",
        "Name: " + (msg["name"] or "not given"),
        "Number: " + (_contact(msg) or "not given"),
        "Message: " + (msg["text"] or "not given"),
    ]
    return bookings.call_state(conv, lines, nxt)


@func_description(
    "Save a message for the manager, or flag a reaction after a visit as urgent for the salon team. Call it whenever the caller gives or corrects their name, number or message; it gives you the question, and saves the message when called again after a yes."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '5035550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "reason", "One of: reaction, complaint, fee_review, other. Empty if unchanged."
)
@func_parameter(
    "message", "The message, briefly, in the caller's words. Empty if not given."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
def take_message(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    reason: str,
    message: str,
    caller_confirmed: str,
):
    msg = message_request(conv)
    if msg["saved"] and msg["reason"] != "reaction":
        return "The message is already saved; don't save it again. Ask if there's anything else."

    name = " ".join(str(name or "").split())
    if name and name.lower() not in ("na", "none", "unknown"):
        msg["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    wanted = str(reason or "").strip().lower()
    if wanted in REASONS:
        msg["reason"] = wanted
    text = " ".join(str(message or "").split())
    if text and text.lower() not in ("na", "none"):
        msg["text"] = text
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            msg["phone"], msg["phone_from_caller_id"] = digits, False
        elif not bookings.blank(phone_number):
            msg["phone_unclear"] += 1
            conv.state.message = msg
            if msg["phone_unclear"] >= MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "MESSAGE_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the salon team. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {msg['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask "
                "for the full number, starting with the area code. Then call take_message "
                f"again with whatever they say, even if it's the same.\n\n{message_state(conv)}"
            )
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not msg["phone"] and msg["name"] and calling:
        msg["phone"], msg["phone_from_caller_id"] = calling, True
    conv.state.message = msg

    missing = _missing(msg)
    if missing:
        return f"Saved so far. Ask for {missing}, then call take_message with it.\n\n{message_state(conv)}"

    if msg["reason"] == "reaction":
        # A reaction: the caller has been told to call the emergency number or see a doctor. The note is flagged
        # at once, with no question; a number they gave is read back with it so they
        # can correct it.
        if msg["saved"] == dict(message_fields(msg)):
            return (
                "Already flagged; don't flag it again. Repeat the emergency or doctor advice: "
                f"call {emergency_number(conv)} now for swelling or any trouble breathing or "
                "swallowing; otherwise see a doctor or pharmacist today."
            )
        return _save(conv, msg)

    question = message_question(msg)
    fields = message_fields(msg)
    if not bookings.readback_is_current(conv, READBACK_KEY, fields):
        changed, mode = bookings.readback_changes(conv, READBACK_KEY, fields)
        extra = changed.get("text", "") if mode == "changes" else ""
        ask = bookings.ask_yes_no(question, f"the message: {extra}" if extra else "")
        return f"NOT SAVED YET. {ask} {ON_YES}\n\n{message_state(conv)}"
    if not bookings.is_true(caller_confirmed):
        return bookings.ask_again(question, ON_YES)

    return _save(conv, msg)


def _save(conv, msg: dict):
    try:
        api_client.save_message(
            conv,
            {
                "reason": msg["reason"],
                "name": msg["name"],
                "phone": msg["phone"],
                "message": msg["text"],
                "urgent": msg["reason"] == "reaction",
            },
        )
    except Exception:
        conv.log.error("save_message failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't save that just now. Let me put you through to the salon team. "
            "One moment please.",
        )
    msg["saved"] = dict(message_fields(msg))
    conv.state.message = msg
    bookings.forget_readback(conv, READBACK_KEY)
    conv.write_metric("MESSAGE_SAVED", msg["reason"])
    if msg["reason"] == "reaction":
        under = (
            f", under {idnv.spell_phone(msg['phone'])}"
            if msg["phone"] and not msg["phone_from_caller_id"]
            else ""
        )
        return (
            "Flagged. Tell the caller, using the words 'flagged as urgent', that their message has "
            f"been flagged as urgent for the salon team{under}. Don't say anyone will call back. "
            f"Then repeat the emergency or doctor step: call {emergency_number(conv)} now for "
            "swelling or any trouble "
            "breathing or swallowing; otherwise see a doctor or pharmacist today. If they correct "
            "the number, call take_message again with it."
        )
    conv.exit_flow()
    return (
        'SAVED: the message is with the manager. Say: "Your message is with the manager." Then '
        "ask if there's anything else. Never promise when, or whether, anyone will call back."
    )
