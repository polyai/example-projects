"""Lead rules, listings, appointment slots, the booking questions and the CALL STATE blocks,
shared by the buyer and seller tools.

The Buyer Appointment and Seller Valuation steps stay short because the rules live here:
- the areas the agents cover (the `areas_served` attribute; blank means any area), and the
  brokerage's own listings (public facts only; a home
  under contract gets no showing, a home that isn't ours gets a call with a buyer's agent);
- what a buyer must answer before a slot is offered: another agent (then their agent books,
  and we don't), pre-approval or cash, when they'd move, their name and number;
- what a seller must answer: when they'd sell, the home's street address and city (in our
  area), whether they're also buying, their name and number;
- which slot to offer: showing, buyer-call and valuation days, start hours and notice (a
  showing uses the listing's own notice), up to `policy_booking_horizon_days` ahead, the caller's day and time,
  one at a time;
- the yes-or-no question, which names the appointment, the home and the slot and reads back
  any number the caller gave;
- the lead rating the CRM gets, which is never said.
"""

import re
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, hours, idnv, policy

# --- Appointments (mock calendar windows; a connected calendar gives the real free times) ---
# weekday (Monday = 0) -> (first start hour, last start hour); appointments start on the hour.
# A showing's notice is the listing's own (api_client listings, notice_hours).
_WEEK = dict.fromkeys(range(6), (9, 17))
APPOINTMENTS = {
    "showing": {
        "days": {**_WEEK, 6: (11, 16)},
        "notice_hours": None,
        "words": "a showing",
    },
    "buyer_call": {
        "days": dict(_WEEK),
        "notice_hours": 2,
        "minutes": 30,
        "words": "a call with a buyer's agent",
    },
    "valuation": {
        "days": dict.fromkeys(range(6), (10, 16)),
        "notice_hours": 24,
        "minutes": 45,
        "words": "a valuation visit",
    },
}
MAX_UNCLEAR_PHONE = 3
MAX_LOOKUP_MISSES = 2
FINANCING = ("preapproved", "cash", "not_yet")
TIMELINES = ("within_3_months", "3_to_6_months", "over_6_months", "not_sure")
ON_YES = {
    "buyer": "When the caller agrees (a yes or an 'okay'), call book_buyer_appointment with caller_confirmed='true'.",
    "seller": "When the caller agrees (a yes or an 'okay'), call book_valuation with caller_confirmed='true'.",
}
BOOK_TOOL = {"buyer": "book_buyer_appointment", "seller": "book_valuation"}
SLOT_TOOL = {"buyer": "find_buyer_slot", "seller": "find_valuation_slot"}
UPDATE_TOOL = {"buyer": "update_buyer", "seller": "update_seller"}


@func_description("[UTIL] Lead and appointment helpers, not callable directly")
def leads(conv: Conversation):
    return "Lead and appointment helpers module."


# --- Requests ------------------------------------------------------------------


def _contact_fields() -> dict:
    return {
        "name": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "preferred_day": "",
        "preferred_time": "",
        "offer": None,
        "booked": None,
        "booked_id": "",
    }


def new_buyer(kind: str = "") -> dict:
    return {
        "side": "buyer",
        "kind": kind if kind in ("showing", "buyer_call") else "",
        "wants_visit": kind in ("showing", "buyer_call"),
        "listing": None,
        "options": [],
        "lookup_misses": 0,
        "call_offered": False,
        "has_agent": None,
        "financing": "",
        "timeline": "",
        **_contact_fields(),
    }


def new_seller() -> dict:
    return {
        "side": "seller",
        "kind": "valuation",
        "street": "",
        "city": "",
        "out_of_area": "",
        "timeline": "",
        "also_buying": None,
        **_contact_fields(),
    }


def request(conv, side: str) -> dict:
    req = conv.state.buyer_request if side == "buyer" else conv.state.seller_request
    if isinstance(req, dict):
        return dict(req)
    return new_buyer() if side == "buyer" else new_seller()


def save(conv, req: dict) -> None:
    if req["side"] == "buyer":
        conv.state.buyer_request = req
    else:
        conv.state.seller_request = req


# --- Normalising what the model passes ------------------------------------------


def norm(value) -> str:
    return " ".join(
        "".join(c if c.isalnum() else " " for c in str(value or "").lower()).split()
    )


def clean(value) -> str:
    text = " ".join(str(value or "").split())
    return "" if dates.blank(text) else text


def to_int(value) -> int:
    """A whole number the model passed as digits ('650000', '$650,000'); 0 for anything else."""
    text = str(value or "").replace(",", "").replace("$", "").strip()
    text = text.removesuffix(".0")
    return int(text) if text.isdigit() else 0


def yes_no(value) -> bool | None:
    """'true' or 'false' as the model passed it; None for anything else."""
    v = str(value or "").strip().lower()
    return True if v == "true" else False if v == "false" else None


def _exact(value, allowed: tuple[str, ...]) -> str:
    v = str(value or "").strip().lower()
    return v if v in allowed else ""


def norm_financing(value) -> str:
    """One of FINANCING; '' for anything else."""
    return _exact(value, FINANCING)


def norm_timeline(value) -> str:
    """One of TIMELINES; '' for anything else."""
    return _exact(value, TIMELINES)


def bad_values(**given: tuple[str, tuple[str, ...]]) -> str:
    """What to fix when a non-empty value isn't one of its allowed values; "" when all fit."""
    for name, (value, allowed) in given.items():
        if not dates.blank(value) and not _exact(value, allowed):
            return (
                f"{name} must be one of: {', '.join(allowed)}. Pick the one that fits what the "
                "caller said (ask if it isn't clear), then call again."
            )
    return ""


def words(conv, kind: str) -> str:
    """How an appointment is named to the caller: 'a showing', 'a call with a buyer's agent',
    'a free valuation visit' (free only when policy_valuation_visit_free says so)."""
    if kind == "valuation" and policy.valuation_is_free(conv):
        return "a free valuation visit"
    return APPOINTMENTS[kind]["words"]


def match_area(conv, *texts) -> str:
    """The covered area the caller named. With no areas_served set, the first non-empty text
    is taken as the area, as said."""
    covered = policy.areas(conv)
    if not covered:
        given = next((clean(x) for x in texts if clean(x)), "")
        return " ".join(w.capitalize() if w.islower() else w for w in given.split())
    t = " " + " ".join(norm(x) for x in texts if x) + " "
    for area in covered:
        if f" {norm(area)} " in t:
            return area
    return ""


def say_areas(conv) -> str:
    return ", ".join(policy.areas(conv))


# --- Listings ----------------------------------------------------------------------


def listing_by_id(conv, listing_id: str) -> dict | None:
    key = norm(listing_id).replace(" ", "")
    for listing in api_client.listings(conv):
        if norm(listing["id"]).replace(" ", "") == key:
            return listing
    return None


def match_listing(conv, text: str) -> dict | None:
    """The listing the caller named, by listing number or street address."""
    found = listing_by_id(conv, text)
    if found:
        return found
    said = norm(text)
    tokens = said.split()
    all_listings = api_client.listings(conv)
    digits = "".join(c for c in said if c.isdigit())
    for listing in all_listings:
        if digits and listing["id"].split("-")[-1] == digits and len(tokens) <= 3:
            return listing
    for listing in all_listings:
        number, street = listing["street"].split(" ", 1)
        if number in tokens and norm(street).split()[0] in tokens:
            return listing
    for listing in all_listings:
        number, street = listing["street"].split(" ", 1)
        first = norm(street).split()[0]
        if first in tokens and not (
            re.search(r"\b\d{2,5}\b", said) and number not in tokens
        ):
            return listing
    return None


def facts(listing: dict) -> str:
    """'2417 Tamsen Street, Denver: 3 bed, 2 bath, list price $649,000; showings need 2 hours'
    notice'."""
    return (
        f"{listing['street']}, {listing['city']}: {listing['home']}, list price "
        f"${listing['list_price']:,}; showings need {listing['notice_hours']} hours' notice"
    )


def search(conv, city: str, max_price: int, min_beds: int) -> list[dict]:
    matches = [
        x
        for x in api_client.listings(conv)
        if x["status"] == "active"
        and (not city or norm(x["city"]) == norm(city))
        and (not max_price or x["list_price"] <= max_price)
        and (not min_beds or x["beds"] >= min_beds)
    ]
    return sorted(matches, key=lambda x: x["list_price"])[:2]


BUYER_CALL_OFFER = (
    "Offer a call with one of our buyer's agents, who can help with homes listed by "
    "any brokerage. If they want it, call find_buyer_slot with appointment_type 'buyer_call'."
)


def choose_listing(req: dict, listing: dict) -> None:
    if not req["listing"] or req["listing"]["id"] != listing["id"]:
        req["offer"] = None
    req["listing"] = listing
    req["options"] = []
    req["lookup_misses"] = 0
    req["kind"] = "showing"


def lookup(conv, req: dict, home, area, max_price, min_bedrooms) -> str:
    """Look up the home the caller named, or search. Returns the line to say first ("" if
    nothing was asked)."""
    home = clean(home)
    if home:
        found = match_listing(conv, home)
        if found and found["status"] != "active":
            req["listing"], req["offer"] = None, None
            if req["kind"] == "showing":
                req["kind"] = ""
            return (
                f"{found['street']}, {found['city']} is under contract, so there are no "
                "showings. Say so, and offer to look for similar homes; if they want that, ask "
                "the area, price range and bedrooms, then call find_home with them."
            )
        if found:
            choose_listing(req, found)
            return f"Tell the caller the listing facts, only these, with no opinion on value: {facts(found)}."
        req["lookup_misses"] += 1
        n = req["lookup_misses"]
        req["call_offered"] = True
        if req["kind"] == "showing":
            req["kind"] = ""
        if n < MAX_LOOKUP_MISSES:
            return (
                f"NOT ONE OF OUR LISTINGS (attempt {n} of {MAX_LOOKUP_MISSES}): we have no listing "
                f"at '{home}'. Say so. {BUYER_CALL_OFFER} If they correct the address, call "
                "find_home again with whatever they say."
            )
        return (
            f"NOT ONE OF OUR LISTINGS (attempt {n} of {MAX_LOOKUP_MISSES}, the last): we have no "
            f"listing at '{home}'. Say so, and don't look it up again. {BUYER_CALL_OFFER}"
        )
    area, price, beds = clean(area), to_int(max_price), to_int(min_bedrooms)
    for name, value, n in (
        ("max_price", max_price, price),
        ("min_bedrooms", min_bedrooms, beds),
    ):
        if clean(value) and not n:
            return (
                f"{name} must be a whole number as digits (e.g. '650000' or '3'). Call again "
                "with it as digits, or empty."
            )
    if not (area or price or beds):
        return ""
    city = match_area(conv, area)
    if area and not city:
        return (
            f"We don't cover {area}. Say so politely; our areas are {say_areas(conv)}. Ask if "
            "they'd like to search one of those."
        )
    found = search(conv, city, price, beds)
    if not found:
        req["call_offered"] = True
        return f"None of our active listings fit that. Say so. {BUYER_CALL_OFFER}"
    if len(found) == 1:
        choose_listing(req, found[0])
        return f"One of our homes fits. Tell the caller the facts, only these: {facts(found[0])}."
    req["options"] = [x["id"] for x in found]
    return (
        "Two of our homes fit. Tell the caller about both, facts only: "
        + " | ".join(facts(x) for x in found)
        + ". Ask which they'd like to see, then call find_home with its address."
    )


# --- What each side still needs ----------------------------------------------------


def missing(req: dict) -> str:
    """The next thing to ask for, or "" when a slot can be offered."""
    if req["side"] == "buyer":
        if req["kind"] != "buyer_call" and not req["listing"]:
            if req["options"]:
                return "which of the two homes they'd like to see"
            return (
                "which home they'd like to see (its address or listing number), or the area, "
                "price range and bedrooms for a search"
            )
        if not req["wants_visit"]:
            return "whether they'd like to see it"
        if req["has_agent"] is None:
            return "whether they're working with another agent"
        if req["has_agent"]:
            return ""
        if not req["financing"]:
            return "whether they're pre-approved or paying cash"
        if not req["timeline"]:
            return "when they'd like to move"
    else:
        if not req["timeline"]:
            return "when they'd like to sell"
        if not req["street"]:
            return "the street address of the home"
        if not req["city"] and not req["out_of_area"]:
            return "which city the home is in"
        if req["out_of_area"]:
            return ""
        if req["also_buying"] is None:
            return "whether they're also buying a home"
    if not req["name"] and not req["phone"]:
        return "their name and the best number to reach them"
    if not req["name"]:
        return "their name"
    if not req["phone"]:
        return "the best number to reach them"
    return ""


def tool_for(req: dict, gap: str) -> str:
    """The tool that takes the answer to `gap`."""
    if "which day" in gap:
        return SLOT_TOOL[req["side"]]
    if "home" in gap and req["side"] == "buyer":
        return "find_home"
    return UPDATE_TOOL[req["side"]]


def blocked(req: dict, conv=None) -> str:
    """Why nothing can be booked, or ""."""
    if req["side"] == "buyer" and req["has_agent"]:
        return (
            "NOT BOOKED. They work with another agent, who books their showings. Say so kindly, "
            "book nothing, and ask if there's anything else."
        )
    if req["side"] == "seller" and req["out_of_area"]:
        return (
            f"NOT BOOKED. {req['out_of_area']} is outside the areas we serve"
            + (f" ({say_areas(conv)})" if conv is not None else "")
            + ". Say so politely, book nothing, and ask if there's anything "
            "else."
        )
    return ""


def tier(req: dict) -> str:
    """The lead rating the CRM gets. Never said to the caller."""
    soon = req["timeline"] == "within_3_months"
    if req["side"] == "seller":
        return "A" if soon else "B"
    return "A" if soon and req["financing"] in ("preapproved", "cash") else "B"


# --- Slots -----------------------------------------------------------------------


def notice_hours(req: dict) -> int:
    if req["kind"] == "showing" and req["listing"]:
        return int(req["listing"]["notice_hours"] or 24)
    return int(APPOINTMENTS[req["kind"]]["notice_hours"] or 24)


def open_slots(conv, req: dict) -> list[tuple[str, int]]:
    """Every start that can be offered, soonest first, as (YYYY-MM-DD, hour)."""
    rules = APPOINTMENTS[req["kind"]]
    now = dates.now(conv)
    earliest = now + timedelta(hours=notice_hours(req))
    taken = api_client.booked_slots(conv)
    mine = f"{req['booked']['date']} {req['booked']['start']}" if req["booked"] else ""
    out = []
    for i in range(policy.booking_horizon_days(conv) + 1):
        day = now.date() + timedelta(days=i)
        span = rules["days"].get(day.weekday())
        if not span:
            continue
        for h in range(span[0], span[1] + 1):
            key = f"{day.isoformat()} {h:02d}:00"
            if datetime(day.year, day.month, day.day, h) >= earliest and (
                key not in taken or key == mine
            ):
                out.append((day.isoformat(), h))
    return out


def _fits(slot, day: str, pref: str) -> bool:
    if day and slot[0] != day:
        return False
    if pref == "morning":
        return slot[1] < 12
    if pref == "afternoon":
        return slot[1] >= 13  # noon is midday, not the afternoon
    if pref == "evening":
        return slot[1] >= 16
    if ":" in pref:
        return f"{slot[1]:02d}:00" == pref
    return True


def find_slot(conv, req: dict, after: dict | None = None) -> tuple[dict | None, str]:
    """The slot to offer and a note on any rule that changed the request. `after` is the slot
    the caller turned down: offer the next one after it."""
    slots = open_slots(conv, req)
    if after:
        slots = [s for s in slots if s > (after["date"], int(after["start"][:2]))]
    if not slots:
        return None, ""
    day, pref = req["preferred_day"], req["preferred_time"]
    exact = [s for s in slots if _fits(s, day, pref)]
    note = ""
    named = words(conv, req["kind"])
    named = named[0].upper() + named[1:]
    if exact:
        chosen = exact[0]
    else:
        same_day = [s for s in slots if day and s[0] == day]
        later = [s for s in slots if (not day or s[0] >= day) and _fits(s, "", pref)]
        chosen = (
            same_day or later or [s for s in slots if not day or s[0] >= day] or slots
        )[0]
        wanted = date.fromisoformat(day) if day else None
        rules = APPOINTMENTS[req["kind"]]
        if same_day:
            note = "That time isn't free that day; say briefly this is the closest that day."
        elif wanted and wanted.weekday() not in rules["days"]:
            note = f"{named} isn't possible on a {wanted.strftime('%A')}; say so briefly and offer this instead."
        elif wanted and (wanted - dates.today(conv)).days > policy.booking_horizon_days(
            conv
        ):
            note = (
                f"We book up to {policy.say_horizon(conv)} ahead; say so briefly and offer this "
                "instead."
            )
        elif wanted and wanted <= dates.today(conv) + timedelta(days=1):
            note = (
                f"{named} needs {notice_hours(req)} hours' notice; say so briefly and offer this "
                "instead."
            )
        elif day or pref:
            note = "Nothing is free then; say briefly that this is the nearest."
    return {
        "date": chosen[0],
        "start": f"{chosen[1]:02d}:00",
        "kind": req["kind"],
    }, note


def say_slot(conv, offer: dict) -> str:
    """'tomorrow, Thursday, October 15th at 2pm'."""
    when = date.fromisoformat(offer["date"])
    day = dates.say_date(conv, when)
    ahead = (when - dates.today(conv)).days
    day = {0: f"today, {day}", 1: f"tomorrow, {day}"}.get(ahead, day)
    return f"{day} at {hours.say_time(int(offer['start'][:2]) * 60)}"


def take_when(conv, req: dict, preferred_day, earliest, time_of_day, exact_time) -> str:
    """Save the day and time the model passed. Returns what to do when a value isn't in the
    form asked for, or the day has passed; "" otherwise. Empty values keep what's saved."""
    if confirm.is_true(earliest):
        req["preferred_day"] = ""
    elif not dates.blank(preferred_day):
        day, error = dates.check_day(conv, preferred_day)
        if error:
            return error
        req["preferred_day"] = day.isoformat()
    if not dates.blank(exact_time):
        at = dates.hhmm(exact_time)
        if at is None:
            return dates.NOT_A_TIME
        req["preferred_time"] = at.strftime("%H:%M")
    elif not dates.blank(time_of_day):
        part = dates.time_of_day(time_of_day)
        if part is None:
            return (
                "time_of_day must be one of: morning, afternoon, evening, any. Call again with "
                "one of those (or empty)."
            )
        req["preferred_time"] = "" if part == "any" else part
    return ""


# --- Contact ---------------------------------------------------------------------------


def take_name(req: dict, name) -> None:
    name = clean(name)
    if name:
        req["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )


def take_phone(conv, req: dict, phone_number) -> str:
    """Store a number the caller gave. Returns a retry line ('attempt N of M') for an
    unusable number, "" otherwise; the caller's own number is used when they give none."""
    if clean(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_from_caller_id"] = digits, False
            return ""
        req["phone_unclear"] += 1
        return (
            f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask for "
            "the full number, starting with the area code. Then call the same tool again "
            "with whatever they say, even if it's the same."
        )
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not req["phone"] and calling:
        req["phone"], req["phone_from_caller_id"] = calling, True
    return ""


def _contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


# --- What the caller hears ---------------------------------------------------------------


def where(req: dict) -> str:
    if req["side"] == "seller":
        return req["street"]
    if req["kind"] == "showing" and req["listing"]:
        return req["listing"]["street"]
    return ""


def fields(conv, req: dict) -> list[tuple[str, str]]:
    """What the caller says yes to. The question names the appointment, the home, the slot and
    any number the caller gave; the name is said again only when it changes."""
    return [
        ("appointment", words(conv, req["kind"]) if req["kind"] else ""),
        ("home", where(req)),
        ("when", say_slot(conv, req["offer"]) if req["offer"] else ""),
        ("number", _contact(req)),
        ("name", req["name"]),
    ]


def question(conv, req: dict, with_number: bool = True) -> str:
    """'Shall I book a showing at 2417 Tamsen Street for tomorrow, Thursday, October 15th at
    2pm, on seven two zero, five five five, zero one four two'."""
    when = say_slot(conv, req["offer"])
    named = words(conv, req["offer"]["kind"])
    home = where(req)
    at = f" at {home}" if home else ""
    if req["booked"] and req["booked"]["kind"] == req["offer"]["kind"]:
        q = f"Shall I move your {named.split(' ', 1)[1]}{at} to {when}"
    else:
        q = f"Shall I book {named}{at} for {when}"
    contact = _contact(req) if with_number else ""
    return f"{q}, on {contact}" if contact else q


def _next_line(conv, req: dict) -> str:
    gap = missing(req)
    stop = blocked(req, conv)
    if req["booked"] and not req["offer"]:
        return "Booked. Ask if there's anything else."
    if stop:
        return "Nothing can be booked. Ask if there's anything else."
    if gap == "whether they'd like to see it":
        return (
            "Ask if they'd like to see it. If yes, call find_buyer_slot (with any day or time "
            "they said). If they only wanted the facts, ask if there's anything else."
        )
    if gap:
        return f"Ask for {gap}."
    if req["offer"]:
        return (
            "Wait for the answer to the booking question. A yes or an 'okay' is agreement. 'Hmm' or a question back: "
            f"call {BOOK_TOOL[req['side']]} with caller_confirmed='false' and ask the question it "
            "gives."
        )
    return f"Call {SLOT_TOOL[req['side']]} to get a slot to offer."


def _agent_words(req: dict) -> str:
    if req["has_agent"] is None:
        return "not asked"
    return "yes (their agent books)" if req["has_agent"] else "no"


def request_state(conv, side: str) -> str:
    req = request(conv, side)
    number = (
        "the number they're calling from"
        if req["phone_from_caller_id"]
        else (_contact(req) or "not given")
    )
    common = [
        "Name: " + (req["name"] or "not given"),
        "Number: " + number,
        "When suits: "
        + (req["preferred_day"] or "soonest")
        + f", {req['preferred_time'] or 'any time'}",
        "Offered: " + (say_slot(conv, req["offer"]) if req["offer"] else "nothing yet"),
        "Booked: " + (say_slot(conv, req["booked"]) if req["booked"] else "no"),
    ]
    if side == "buyer":
        home = req["listing"]
        lines = [
            "Task: a buyer appointment"
            + (f" ({words(conv, req['kind'])})" if req["kind"] else ""),
            "Home: "
            + (
                f"{home['street']}, {home['city']} ({home['id']})"
                if home
                else "none chosen"
            ),
            "Another agent: " + _agent_words(req),
            "Financing: " + (req["financing"].replace("_", " ") or "not asked"),
            "Moving: " + (req["timeline"].replace("_", " ") or "not asked"),
        ]
    else:
        also = req["also_buying"]
        lines = [
            f"Task: {words(conv, 'valuation')} for a seller",
            "Selling: " + (req["timeline"].replace("_", " ") or "not asked"),
            "Home: "
            + (", ".join(x for x in (req["street"], req["city"]) if x) or "not given"),
            "Also buying: "
            + ("not asked" if also is None else ("yes" if also else "no")),
        ]
    return confirm.call_state(lines + common, _next_line(conv, req))


# --- The shared next step ----------------------------------------------------------------


def offer_next(
    conv, req: dict, new_slot: bool = False, after: dict | None = None, lead: str = ""
):
    """Save the request, then say what's blocking, ask for what's missing, or offer a slot as
    the booking question. `new_slot` finds a fresh slot (the caller changed or turned down the
    day). `lead` is a line to say first."""
    side = req["side"]
    lead = f"{lead} " if lead else ""
    stop = blocked(req, conv)
    if stop:
        req["offer"] = None
        save(conv, req)
        return f"{lead}{stop}\n\n{request_state(conv, side)}"
    gap = missing(req)
    if gap:
        if not req["booked"]:
            req["offer"] = None
        save(conv, req)
        if gap == "whether they'd like to see it":
            return (
                f"{lead}Then ask if they'd like to see it. If they say they want to see it, in any "
                "words and even alongside a question, call find_buyer_slot now, with any day or "
                "time they said. If they only wanted the facts, ask if there's anything else."
                f"\n\n{request_state(conv, side)}"
            )
        return (
            f"{lead}Saved. Still needed: {gap}. If the caller has already said it, call "
            f"{tool_for(req, gap)} with it now; otherwise ask for it, one question.\n\n"
            f"{request_state(conv, side)}"
        )
    note = ""
    if new_slot or not req["offer"]:
        offer, note = find_slot(conv, req, after)
        if offer is None:
            req["offer"] = None
            save(conv, req)
            return (
                f"{lead}There are no slots in the next {policy.say_horizon(conv)}. Say so, and offer to take a "
                "message for the office (call start_message if they want one). Book nothing."
                f"\n\n{request_state(conv, side)}"
            )
        req["offer"] = offer
    save(conv, req)
    changed, mode = confirm.readback_changes(conv, side, fields(conv, req))
    also = "; ".join(f"the {k}: {v}" for k, v in changed.items() if k == "name")
    # After a change, the number is read back again only if it is what changed.
    with_number = mode == "full" or "number" in changed
    first = " ".join(x for x in (lead.strip(), note) if x)
    ask = confirm.ask_yes_no(
        question(conv, req, with_number), also if mode == "changes" else "", first
    )
    return f"NOT BOOKED YET. {ask} {ON_YES[side]}\n\n{request_state(conv, side)}"


def already_booked(req: dict) -> bool:
    return bool(req["booked"]) and not req["offer"]


def note_after_booking(conv, req: dict, note: str) -> str:
    """A qualifying detail given after booking goes on the lead; the slot is unchanged."""
    try:
        api_client.add_lead_note(conv, req["booked_id"], note)
    except Exception:
        conv.log.error("add_lead_note failed", exc_info=True)
    save(conv, req)
    return (
        "Noted on their booking; the day and time are unchanged. Say so in a few words, then "
        f"ask if there's anything else.\n\n{request_state(conv, req['side'])}"
    )
