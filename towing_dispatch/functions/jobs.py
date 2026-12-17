"""Roadside job rules, the job's state, its question and the CALL STATE block.

Shared by start_dispatch and the Roadside Job step's tools (update_job, update_location,
update_contact, create_dispatch). The step stays one prompt and four tools because the rules
live here:
- what a job needs, asked one thing at a time: the service, a usable spare for a tire change,
  whether the caller is off the road and safe (unless they've said where they are), where the
  vehicle is and the city, the vehicle, for a tow the destination and rough miles, then the
  caller's name and number;
- the service area, the vehicles not handled (policy_vehicles_not_handled, against the
  vehicle_type the model sets), tows over policy_tow_max_miles (a message), a flat with no
  spare (a tow: a tire change needs one);
- the price: only from the `policy_*` attributes (functions/policy.py) plus the night and
  weekend charge, in the company's local time; a blank price means no quote, never a guess;
- the question, which names the service, where the vehicle is and the price, and reads
  back any number the caller gave, so the location is confirmed before the job is logged.
"""

import re

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv, policy

# --- Dispatch rules (prices, the service area, the vehicles not handled and the longest tow
# are policy_* attributes) ------------------------------------------------------------------
VEHICLE_TYPES = (
    "car", "suv", "minivan", "pickup", "van", "motorcycle", "rv", "box_truck", "semi", "trailer",
    "other",
)  # fmt: skip
TOW_RANGE_EXTRA_MILES = 5
NIGHT_START_HOUR = 19
NIGHT_END_HOUR = 7
MAX_UNCLEAR_PHONE = 3
# The dispatch board. TEMPLATE: set True once log_job in functions/api_client.py is
# connected; the done line then says the driver calls when close.
CONNECTED = False

SERVICES = ("tow", "jump_start", "lockout", "tire_change")
SERVICE_WORDS = {
    "tow": "a tow",
    "jump_start": "a jump start",
    "lockout": "a lockout",
    "tire_change": "a tire change",
}
LOCATION_TYPES = ("street", "parking_lot", "highway")
NO_SPARE = "A tire change needs a usable spare, so without one it'll need a tow."
NOT_ANSWERED = (
    "Never say or imply that a truck or driver is on the way, give an arrival time, or promise "
    "anyone will call."
)
READBACK_KEY = "job"
ON_YES = "On a yes or an 'okay', call create_dispatch with caller_confirmed='true'."


@func_description("[UTIL] Roadside job rules and helpers, not callable directly")
def jobs(conv: Conversation):
    return "Roadside job helpers module."


# --- The job -------------------------------------------------------------------------


def new_job() -> dict:
    return {
        "service": "",
        "has_spare": "",
        "vehicle_type": "",
        "vehicle": "",
        "safety": "",
        "location": "",
        "location_type": "",
        "city": "",
        "destination": "",
        "miles": None,  # an int, or "unknown" once the caller says they don't know
        "no_spare_said": False,
        "no_spare_due": False,  # the no-spare line, for the next offer_next to give once
        "miles_asked": False,
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "logged": None,
    }


def job(conv) -> dict:
    j = conv.state.roadside_job
    return {**new_job(), **j} if isinstance(j, dict) else new_job()


def save(conv, j: dict) -> None:
    conv.state.roadside_job = j


def clean(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if dates.blank(text) else text


# --- Reading what the model passed ---------------------------------------------------


def _exact(value, allowed) -> str:
    """The value the model passed when it's one of `allowed` (case-insensitive); else ""."""
    text = str(value or "").strip().lower()
    return text if text in allowed else ""


def service_of(value) -> str:
    return _exact(value, SERVICES)


def yes_no(value) -> str:
    """'yes' or 'no' as the model passed it; "" for anything else."""
    return _exact(value, ("yes", "no"))


def not_served(conv, vehicle_type: str) -> str:
    """The kind of vehicle policy_vehicles_not_handled lists, from the vehicle_type the model
    set, or ""."""
    vt = _exact(vehicle_type, VEHICLE_TYPES)
    return vt if vt in policy.vehicles_not_handled(conv) else ""


def bad_values(**given) -> str:
    """What to fix when a non-empty value isn't one of its allowed values; "" when all fit."""
    for name, (value, allowed) in given.items():
        if not dates.blank(value) and not _exact(value, allowed):
            return (
                f"{name} must be one of: {', '.join(allowed)}. Pick the one that fits what the "
                "caller said (ask if it isn't clear), then call again."
            )
    return ""


def _bare_city(city: str) -> str:
    """'Elk Grove, CA' -> 'elk grove'."""
    c = str(city or "").strip().lower().rstrip(".")
    c = re.sub(r",?\s*\b[a-z]{2}$", "", c) if "," in c else c
    return " ".join(c.replace(",", " ").split())


def area_city(conv, city: str) -> str:
    """The served city as the area list writes it, or "" when it isn't in the list."""
    c = _bare_city(city)
    return next((x for x in policy.service_area(conv) if _bare_city(x) == c), "")


def in_area(conv, city: str) -> bool:
    """In the service area (policy_service_area); every city is served when it is blank."""
    return not policy.service_area(conv) or bool(area_city(conv, city))


def city_name(conv, city: str) -> str:
    return area_city(conv, city) or clean(city)


def miles_of(value):
    """Rough miles as an int, "unknown" if the model passed that, None if empty, and "bad" for
    anything that isn't digits or 'unknown'."""
    text = str(value or "").strip().lower()
    if dates.blank(text) and text != "unknown":
        return None
    if text == "unknown":
        return "unknown"
    text = text.removesuffix(".0")
    if not text.isdigit():
        return "bad"
    return int(text) or "unknown"


# --- Rules ---------------------------------------------------------------------------


def surcharge_applies(conv) -> bool:
    now = dates.now(conv)
    return (
        now.weekday() >= 5 or now.hour >= NIGHT_START_HOUR or now.hour < NIGHT_END_HOUR
    )


def tow_price(conv, miles: int) -> int | None:
    base, per_mile = policy.tow_base(conv), policy.tow_per_mile(conv)
    extra_miles = max(0, miles - policy.tow_included_miles(conv))
    if base is None or (per_mile is None and extra_miles):
        return None
    return base + (per_mile or 0) * extra_miles


def has_price(conv, j: dict) -> bool:
    """False when the business hasn't set a price for this service (no quote is given)."""
    if not j["service"]:
        return True
    if (
        j["service"] == "tow"
        and j["miles"] is None
        and policy.tow_base(conv) is not None
    ):
        return True  # The miles decide it: asked for before any quote.
    return bool(price(conv, j))


def item(j: dict) -> str:
    """'a tow of about 8 miles', 'a jump start'."""
    if j["service"] == "tow" and isinstance(j["miles"], int) and j["miles"] > 0:
        return f"a tow of about {j['miles']} miles"
    return SERVICE_WORDS.get(j["service"], "the job")


def price(conv, j: dict) -> str:
    """'<low> to <high>', '<flat price>', '<base> for <n> miles, then <rate> a mile', plus the after-hours rate.
    "" when the business hasn't set the price (policy_* blank): no quote."""
    extra = policy.after_hours_surcharge(conv) if surcharge_applies(conv) else 0
    if j["service"] == "tow":
        base, per_mile = policy.tow_base(conv), policy.tow_per_mile(conv)
        included = policy.tow_included_miles(conv)
        if base is None:
            return ""
        if isinstance(j["miles"], int) and j["miles"] > 0:
            low = tow_price(conv, j["miles"])
            high = tow_price(conv, j["miles"] + TOW_RANGE_EXTRA_MILES)
            if high is None and per_mile is None:
                high = low  # No per-mile rate: a tow within the included miles is the base price.
            if low is None or high is None:
                return ""
            said = (
                f"${low + extra}"
                if low == high
                else f"${low + extra} to ${high + extra}"
            )
        elif per_mile is None:
            said = f"${base + extra}" if not included else ""
            if not said:
                return ""
        elif included:
            said = f"${base + extra} for {included} miles, then ${per_mile} a mile"
        else:
            said = f"${base + extra}, then ${per_mile} a mile"
    else:
        flat = policy.service_price(conv, j["service"])
        if flat is None:
            return ""
        said = f"${flat + extra}"
    return said + (" with the after-hours rate" if extra else "")


def urgent(j: dict) -> bool:
    return j["safety"] not in ("", "none") or j["location_type"] == "highway"


def blocked(conv, j: dict) -> str:
    """Why this job can't be logged, as an instruction, or ""."""
    kind = not_served(conv, j["vehicle_type"])
    if kind:
        what = {"box_truck": "box trucks", "rv": "RVs", "semi": "semis"}.get(
            kind, kind + "s"
        )
        return (
            f"We don't handle {what}. Tell the caller so plainly, and suggest the roadside "
            "assistance on their insurance or vehicle warranty. Log nothing; ask if there's "
            "anything else."
        )
    if j["city"] and not in_area(conv, j["city"]):
        return (
            f"{j['city']} is outside our service area. Tell the caller so plainly, and suggest "
            "the roadside assistance on their insurance or vehicle warranty. Log nothing, and don't "
            "ask for another city; ask if there's anything else. If they give another city, call "
            "update_location with it."
        )
    longest = policy.tow_max_miles(conv)
    if (
        j["service"] == "tow"
        and isinstance(j["miles"], int)
        and longest
        and j["miles"] > longest
    ):
        return (
            f"Tows over {longest} miles are quoted by a dispatcher. Tell the caller so and "
            "offer to take a message for the dispatch team; if they want one, call start_message "
            "with topic long_tow. Log nothing."
        )
    if j["service"] and not has_price(conv, j):
        return (
            f"We don't have a set price for {SERVICE_WORDS[j['service']]} to give by phone. Tell "
            "the caller so plainly, and never guess a price. Offer to take a message for the "
            "dispatch team; if they want one, call start_message with topic other. Log nothing."
        )
    return ""


def missing(j: dict) -> str:
    if not j["service"]:
        return "what they need: a tow, a jump start, a lockout or a tire change"
    if j["service"] == "tire_change" and not j["has_spare"]:
        return "whether they have a usable spare"
    if not j["safety"] and not j["location"]:
        return "whether they're off the road and safe"
    if not j["location"]:
        return (
            "where the vehicle is: the street address or cross streets, or the highway, "
            "direction and nearest exit"
        )
    if not j["city"]:
        return "the city the vehicle is in"
    if not j["vehicle"]:
        return "the vehicle's year, make, model and color"
    if j["service"] == "tow" and not j["destination"]:
        return "where they'd like it towed: the street address and city"
    if j["service"] == "tow" and j["miles"] is None:
        return "roughly how many miles the tow is ('don't know' is fine)"
    if not j["name"]:
        return "their name"
    if not j["phone"]:
        return "the best number to reach them"
    return ""


def take_miles(conv, j: dict, value) -> str:
    """Rough miles. "Don't know" counts only once the miles have been asked for: 'unknown'
    before that would quote a tow without asking. Returns what to fix when the value isn't
    digits or 'unknown', "" otherwise."""
    miles = miles_of(value)
    if miles == "bad":
        return (
            "miles must be a whole number as digits (e.g. '12'), or 'unknown' if the caller "
            "doesn't know. Call again with that."
        )
    if miles is None:
        return ""
    if miles == "unknown":
        if not j["miles_asked"]:
            return ""
    j["miles"] = miles
    return ""


def take_phone(conv, j: dict, phone_number) -> str:
    """Store a number the caller gave. An unusable one counts as a miss: returns the re-ask
    (with 'attempt N of M'), or "" when the number was taken or none was given."""
    if not str(phone_number or "").strip() or dates.blank(phone_number):
        return ""
    digits = idnv.read_phone(conv, phone_number)
    if digits:
        j["phone"], j["phone_from_caller_id"] = digits, False
        return ""
    j["phone_unclear"] += 1
    return (
        f"NOT A FULL NUMBER (attempt {j['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask for the "
        "full number, starting with the area code. Then call update_contact again with "
        "whatever they say, even if it's the same."
    )


def use_caller_id(conv, j: dict) -> None:
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not j["phone"] and j["name"] and calling:
        j["phone"], j["phone_from_caller_id"] = calling, True


def contact(j: dict) -> str:
    if not j["phone"]:
        return ""
    if j["phone_from_caller_id"]:
        return "the number they're calling from"
    return idnv.spell_phone(j["phone"])


def location_said(j: dict) -> str:
    """The location and city as read back, exactly as the model passed them."""
    if not j["location"] or not j["city"]:
        return ""
    return f"{j['location']}, {j['city']}"


def question(conv, j: dict) -> str:
    """'Shall I log a tow of about 8 miles from <location>, <city>, for <low> to <high>,
    on nine one six, ...'."""
    where = "from" if j["service"] == "tow" else "at"
    q = f"Shall I log {item(j)} {where} {location_said(j)}, for {price(conv, j)}"
    if j["phone"] and not j["phone_from_caller_id"]:
        q += f", on {idnv.spell_phone(j['phone'])}"
    return q


def fields(conv, j: dict) -> list[tuple[str, str]]:
    return [
        ("item", item(j)),
        ("price", price(conv, j)),
        ("contact", contact(j)),
        ("location", location_said(j)),
    ]


def say_reference(ref: str) -> str:
    """'TD-4127' -> 'T D, four one two seven'."""
    letters, _, digits = ref.partition("-")
    return f"{' '.join(letters)}, {idnv.spell_phone(digits)}"


# --- What to say next ----------------------------------------------------------------


def _no_spare_lead(conv, j: dict) -> str:
    """Why a flat with no spare is a tow, given once by the next offer_next."""
    if not j["no_spare_due"]:
        return ""
    j["no_spare_due"] = False
    return f'Start your reply with, word for word: "{NO_SPARE}"'


def job_state(conv, j: dict | None = None) -> str:
    j = j or job(conv)
    gap = missing(j)
    stop = blocked(conv, j)
    if j["logged"]:
        nxt = f"Job {j['logged']['ref']} is logged. {NOT_ANSWERED}"
    elif stop:
        nxt = stop
    elif gap:
        nxt = (
            f"Ask for {gap}, then pass the answer to its tool. Don't give the price or ask "
            "to log the job yet."
        )
    else:
        nxt = (
            "Wait for the answer to the question. A yes or an 'okay' is a yes. A hedge or a "
            "question back: answer it, then call create_dispatch with caller_confirmed='false' "
            "and ask the question it gives."
        )
    priced = j["service"] and (j["service"] != "tow" or j["miles"] is not None)
    lines = [
        "Task: a roadside job" + (" (urgent)" if urgent(j) else ""),
        "Service: " + (j["service"].replace("_", " ") or "not given"),
        "Vehicle: " + (j["vehicle"] or "not given"),
        "Location: " + (location_said(j) or j["location"] or "not given"),
        ("Destination: " + (j["destination"] or "not given"))
        if j["service"] == "tow"
        else "",
        "Name: " + (j["name"] or "not given"),
        "Number: " + (contact(j) or "not given"),
        ("Price, only if they ask: " + price(conv, j)) if priced and not stop else "",
    ]
    return confirm.call_state(lines, nxt)


def offer_next(conv, j: dict) -> str:
    """What to ask next, or the question once the job is complete."""
    save(conv, j)
    leads = _no_spare_lead(conv, j)
    save(conv, j)
    stop = blocked(conv, j)
    if stop:
        return f"{leads} NOT LOGGED. {stop}\n\n{job_state(conv, j)}".strip()
    gap = missing(j)
    if gap.startswith("roughly how many miles") and not j["miles_asked"]:
        j["miles_asked"] = True
        save(conv, j)
    if gap:
        return (
            f"{leads} Saved. Ask for {gap}, one question, then pass the answer to its tool. Don't "
            f"give the price or ask to log the job yet.\n\n{job_state(conv, j)}"
        ).strip()
    q = question(conv, j)
    fl = fields(conv, j)
    confirm.readback_changes(conv, READBACK_KEY, fl)
    ask = confirm.ask_yes_no(q, lead=leads)
    return f"NOT LOGGED YET. {ask} {ON_YES}\n\n{job_state(conv, j)}"
