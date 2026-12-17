"""Clean rules, the price, the booking question and the CALL STATE block, shared by the
quote-and-book tools.

The Quote and Book step stays one prompt and five tools because the rules live here:
- what a price needs, asked one thing at a time: the kind of clean, bedrooms, bathrooms, one
  time or a plan, and for a move-out whether the home will be empty;
- the price (standard, deep, move-out, plans, add-ons) and the size above which there is no
  phone price, only a walk-through; every price is read from the price_* variant attributes;
- what a booking needs before a window is offered: the ZIP code (in the service area), the
  caller's name, street address and number, pets and access;
- which crew arrival window to offer: fixed windows, Monday to Saturday, from tomorrow up to
  three weeks ahead, never on a closed date, the caller's day and time of day, one at a time;
- the yes-or-no question, which names the clean and the window and reads back any number the
  caller gave.
"""

import math
import re
from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv

# --- Price list ----------------------------------------------------------------
# Every price comes from the variant (config/variant_attributes.yaml, defaults to confirm in
# context/CONTEXT.MD). A blank price is never spoken: with no price_standard_base there is no
# phone price at all and the clean still books; a blank deep or move-out multiplier means no
# phone price for that clean; an add-on missing from price_add_ons is booked without a price;
# blank plan discounts mean plans cost the same as one-time cleans; blank largest-home limits
# mean every home gets a phone price.
ADD_ON_KEYS = ("oven", "fridge", "windows")  # standard and deep cleans
ADD_ON_WORDS = {
    "oven": "inside the oven",
    "fridge": "inside the fridge",
    "windows": "interior windows",
}
PLANS = ("weekly", "every_two_weeks", "every_four_weeks")
PLAN_WORDS = {
    "weekly": "every week",
    "every_two_weeks": "every two weeks",
    "every_four_weeks": "every four weeks",
}
NO_PRICE = "I don't have our prices to hand, so I can't give you a price by phone."

# --- Booking rules (mock crew calendar: the booking system replaces these) ------
# The service area is the policy_service_area attribute (blank: any ZIP code).
WINDOWS = [(8, 9), (13, 14)]  # crew arrival windows, start and end hour
CREW_DAYS = (0, 1, 2, 3, 4, 5)  # Monday to Saturday
CLOSED_DATES = ("2026-11-26", "2026-12-25", "2027-01-01")
MAX_DAYS_AHEAD = 21  # earliest is tomorrow
MAX_UNCLEAR_PHONE = 3

READBACK_KEY = "booking"
CLEAN_TYPES = ("standard", "deep", "move_out", "walkthrough")
CLEAN_WORDS = {
    "standard": "a standard clean",
    "deep": "a deep clean",
    "move_out": "a move-out clean",
    "walkthrough": "a walk-through",
}
FREQUENCIES = ("once", "weekly", "every_two_weeks", "every_four_weeks")
ACCESS = ("home", "key", "lockbox", "door_code")
ACCESS_WORDS = {
    "home": "someone home",
    "key": "a key",
    "lockbox": "a lockbox",
    "door_code": "a door code",
}
TIME_OF_DAY = ("morning", "afternoon", "any")
ON_YES = "When the caller agrees (a yes or an 'okay'), call book_cleaning with caller_confirmed='true'."
CODE_LINE = (
    "The caller said a code. Never repeat, note or pass it on. Say: \"Got it. Please don't "
    'share the code by phone; it goes through the secure link we text you after booking."'
)


@func_description("[UTIL] Clean rules and booking helpers, not callable directly")
def cleans(conv: Conversation):
    return "Clean helpers module."


# --- The request -------------------------------------------------------------


def new_request() -> dict:
    return {
        "clean_type": "",
        "bedrooms": None,
        "full_baths": None,
        "half_baths": None,
        "frequency": "",
        "home_empty": None,
        "add_ons": [],
        "zip": "",
        "zip_ok": None,
        "name": "",
        "address": "",
        "phone": "",
        "phone_from_caller_id": False,
        "phone_unclear": 0,
        "pets": "",
        "access": "",
        "preferred_day": "",
        "time_of_day": "any",
        "offer": None,
        "booked": None,
        "price_told": "",
    }


def request(conv) -> dict:
    req = conv.state.clean_request
    return dict(req) if isinstance(req, dict) else new_request()


def save(conv, req: dict) -> None:
    conv.state.clean_request = req


def to_count(value) -> int | None:
    """A whole number the model passed as digits ('3'); None for anything else."""
    text = str(value or "").strip()
    return int(text) if text.isdigit() else None


def enum_value(value, allowed) -> str:
    """The value when it is exactly one of `allowed` (any case); "" otherwise."""
    v = str(value or "").strip().lower()
    return v if v in allowed else ""


def add_ons_from(value) -> list[str] | None:
    """'oven, fridge' -> ['oven', 'fridge']; None when any item isn't one of ADD_ON_KEYS."""
    items = [x.strip().lower() for x in str(value or "").split(",") if x.strip()]
    if any(x not in ADD_ON_KEYS for x in items):
        return None
    return [k for k in ADD_ON_KEYS if k in items]


def _config_add_on(text) -> str:
    """The add-on a price_add_ons entry names ('interior windows 60' -> 'windows'), or ""."""
    text = str(text or "").lower()
    found = [
        k for k in ADD_ON_KEYS if k[:4] in text or (k == "windows" and "window" in text)
    ]
    return found[0] if len(found) == 1 else ""


def _config_plan(text) -> str:
    """The plan a price_plan_discounts entry names ('every two weeks 15%'), or ""."""
    v = str(text or "").strip().lower().replace("-", " ")
    if "four" in v or "month" in v or "4" in v:
        return "every_four_weeks"
    if "two" in v or "fortnight" in v or "2" in v or "other" in v:
        return "every_two_weeks"
    if "week" in v:
        return "weekly"
    return ""


def zip_prefixes(conv) -> tuple[str, ...]:
    """ZIP codes or prefixes from policy_service_area ("972, 97034"); empty means any ZIP."""
    return tuple(re.findall(r"\b\d{3,5}\b", dates.attr(conv, "policy_service_area")))


def zip_in_area(conv, zip_code) -> tuple[bool, str]:
    digits = "".join(ch for ch in str(zip_code or "") if ch.isdigit())
    if len(digits) != 5:
        return False, digits
    area = zip_prefixes(conv)
    return (not area or digits.startswith(area)), digits


# --- The price ---------------------------------------------------------------


def _number(text) -> float | None:
    m = re.search(r"\d+(?:\.\d+)?", str(text or "").replace(",", ""))
    return float(m.group(0)) if m else None


def _multiplier(text) -> float | None:
    """'1.5', '1.5x' or '150%' -> 1.5; None when blank."""
    n = _number(text)
    if n is None:
        return None
    return n / 100 if "%" in str(text) else n


def _add_on_prices(text) -> dict:
    """'oven 40, fridge 40, interior windows 60' -> {'oven': 40, ...}."""
    out = {}
    for part in re.split(r"[,;\n]", str(text or "")):
        key = _config_add_on(part)
        n = _number(part)
        if key and n is not None:
            out[key] = n
    return out


def _plan_discounts(text) -> dict:
    """'weekly 20%, every two weeks 15%, every four weeks 10%' -> {'weekly': 0.2, ...}."""
    out = {}
    for part in re.split(r"[,;\n]", str(text or "")):
        m = re.search(r"(\d+(?:\.\d+)?)\s*%", part)
        plan = _config_plan(part.replace(m.group(0), " ") if m else part)
        if m and plan in PLANS:
            out[plan] = float(m.group(1)) / 100
    return out


def price_list(conv) -> dict:
    """The company's prices, read from the variant each time."""

    def attr(name):
        return dates.attr(conv, name)

    def limit(name):
        n = _number(attr(name))
        return int(n) if n is not None else None

    return {
        "base": _number(attr("price_standard_base")),
        "bedroom": _number(attr("price_per_bedroom")) or 0,
        "full_bath": _number(attr("price_per_full_bath")) or 0,
        "half_bath": _number(attr("price_per_half_bath")) or 0,
        "deep": _multiplier(attr("price_deep_multiplier")),
        "move_out": _multiplier(attr("price_move_out_multiplier")),
        "add_ons": _add_on_prices(attr("price_add_ons")),
        "plans": _plan_discounts(attr("price_plan_discounts")),
        "largest_bedrooms": limit("policy_largest_home_bedrooms"),
        "largest_full_baths": limit("policy_largest_home_full_baths"),
    }


def too_large(conv, req: dict) -> bool:
    pl = price_list(conv)
    beds, baths = pl["largest_bedrooms"], pl["largest_full_baths"]
    return (beds is not None and (req["bedrooms"] or 0) > beds) or (
        baths is not None and (req["full_baths"] or 0) > baths
    )


def is_plan(req: dict) -> bool:
    return req["frequency"] in PLANS


def standard_price(pl: dict, req: dict) -> int | None:
    if pl["base"] is None:
        return None
    beds = max(1, req["bedrooms"] or 0)  # a studio counts as one bedroom
    return int(
        round(
            pl["base"]
            + pl["bedroom"] * beds
            + pl["full_bath"] * (req["full_baths"] or 0)
            + pl["half_bath"] * (req["half_baths"] or 0)
        )
    )


def deep_price(pl: dict, req: dict) -> int | None:
    std = standard_price(pl, req)
    if std is None or pl["deep"] is None:
        return None
    return _round_up_10(std * pl["deep"])


def _round_up_10(x: float) -> int:
    return int(math.ceil(x / 10.0 - 1e-9) * 10)


def _round_5(x: float) -> int:
    return int(math.floor(x / 5.0 + 0.5) * 5)


def _dollars(x: float) -> str:
    return f"${int(round(x))}"


def quote(conv, req: dict) -> dict | None:
    """{'price': first visit or None, 'plan_price': each later visit or None, 'said': the price
    in a sentence}, or None while something is still needed. With no price set for this clean,
    'price' is None and 'said' says so: a blank price is never guessed."""
    if req["clean_type"] == "walkthrough":
        return {"price": None, "plan_price": None, "said": walkthrough_line()}
    if missing_for_price(conv, req) or too_large(conv, req):
        return None
    pl = price_list(conv)
    no_price = {"price": None, "plan_price": None, "said": NO_PRICE}
    std = standard_price(pl, req)
    if std is None:
        return no_price
    wanted = req["add_ons"] if req["clean_type"] != "move_out" else []
    priced = [a for a in wanted if a in pl["add_ons"]]
    unpriced = [a for a in wanted if a not in pl["add_ons"]]
    extras = sum(pl["add_ons"][a] for a in priced)
    with_extras = (
        " including " + " and ".join(ADD_ON_WORDS[a] for a in priced) if priced else ""
    )
    tail = (
        f" I don't have the price for {' or '.join(ADD_ON_WORDS[a] for a in unpriced)} to hand."
        if unpriced
        else ""
    )
    deep = deep_price(pl, req)
    if is_plan(req):
        if deep is None:
            return no_price
        first = deep + extras
        later = _round_5(std * (1 - pl["plans"].get(req["frequency"], 0))) + extras
        said = (
            f"The first visit is a deep clean at {_dollars(first)}, then a standard clean at "
            f"{_dollars(later)} {PLAN_WORDS[req['frequency']]}{with_extras}.{tail}"
        )
        return {"price": int(first), "plan_price": int(later), "said": said}
    if req["clean_type"] == "move_out":
        if pl["move_out"] is None:
            return no_price
        price = int(std * pl["move_out"])
        said = f"A move-out clean of {size_words(req)} is {_dollars(price)}."
        return {"price": price, "plan_price": None, "said": said}
    base = std if req["clean_type"] == "standard" else deep
    if base is None:
        return no_price
    price = int(base + extras)
    said = (
        f"{CLEAN_WORDS[req['clean_type']].capitalize()} of {size_words(req)}{with_extras} is "
        f"{_dollars(price)} for one visit.{tail}"
    )
    return {"price": price, "plan_price": None, "said": said}


def walkthrough_line() -> str:
    return (
        "We don't price a home this size by phone, but a supervisor can come for a walk-through "
        "and give you an exact price."
    )


def size_words(req: dict) -> str:
    beds = req["bedrooms"] or 0
    text = "a studio" if beds <= 0 else f"{beds} bedroom{'s' if beds != 1 else ''}"
    full = req["full_baths"] or 0
    text += f" and {full} bathroom{'s' if full != 1 else ''}"
    half = req["half_baths"] or 0
    if half:
        text += f" and {half} half bathroom{'s' if half != 1 else ''}"
    return text


# --- What's still needed -------------------------------------------------------


def missing_for_price(conv, req: dict) -> str:
    """The next thing a price needs, or ""."""
    if req["clean_type"] == "walkthrough":
        return ""
    if req["bedrooms"] is None:
        return "how many bedrooms the home has"
    if req["full_baths"] is None:
        return "how many bathrooms, full and half"
    if too_large(conv, req):
        return ""
    if not req["clean_type"]:
        return "whether they'd like a standard, deep or move-out clean"
    if not req["frequency"] and req["clean_type"] != "move_out":
        return "whether it's one time or a plan every week, every two weeks or every four weeks"
    if req["clean_type"] == "move_out" and req["home_empty"] is None:
        return "whether the home will be empty for the move-out clean"
    return ""


def missing(conv, req: dict) -> str:
    """The next thing to ask for, or "" when a window can be offered."""
    gap = missing_for_price(conv, req)
    if gap:
        return gap
    if too_large(conv, req) and req["clean_type"] != "walkthrough":
        return "whether they'd like the walk-through"
    if not req["zip"]:
        return "the ZIP code of the home, if they'd like to book"
    if not req["name"]:
        return "their name"
    if not req["address"]:
        return "the street address of the home"
    if not req["phone"]:
        return "the best number to reach them"
    if not req["pets"]:
        return "whether there are any pets the crew should know about"
    if not req["access"]:
        return "whether someone will be home, or they'll leave a key, a lockbox or a door code (never the code itself)"
    if req["clean_type"] == "walkthrough" and req["access"] != "home":
        return "whether someone can be home for the walk-through (the supervisor needs to be let in)"
    return ""


def rule_stop(conv, req: dict) -> str:
    """A rule that stops this clean as asked, or ""."""
    if req["clean_type"] == "move_out" and req["home_empty"] is False:
        deep = deep_price(price_list(conv), req)
        price = f", {_dollars(deep)} for one visit" if deep is not None else ""
        return (
            "Move-out cleans are for empty homes only. Tell the caller, and offer a deep clean "
            f"instead{price}; if they want it, call update_home with clean_type 'deep' and "
            "frequency 'once'."
        )
    return ""


# --- Windows -----------------------------------------------------------------


def window_open(conv, day: date) -> bool:
    delta = (day - dates.today(conv)).days
    return (
        1 <= delta <= MAX_DAYS_AHEAD
        and day.weekday() in CREW_DAYS
        and day.isoformat() not in CLOSED_DATES
    )


def open_windows(conv) -> list[tuple[str, int]]:
    """Every window that can be offered, soonest first, as (YYYY-MM-DD, start hour)."""
    today = dates.today(conv)
    out = []
    for i in range(1, MAX_DAYS_AHEAD + 1):
        day = today + timedelta(days=i)
        if window_open(conv, day):
            out += [(day.isoformat(), start) for start, _end in WINDOWS]
    return out


def _fits(window, day: str, part: str) -> bool:
    if day and window[0] != day:
        return False
    if part == "morning" and window[1] >= 12:
        return False
    if part == "afternoon" and window[1] < 12:
        return False
    return True


def find_window(conv, req: dict, after: dict | None = None) -> tuple[dict | None, str]:
    """The window to offer and a note on any rule that changed the request. `after` is the
    window the caller turned down: offer the next one after it."""
    windows = open_windows(conv)
    if after:
        windows = [w for w in windows if w > (after["date"], int(after["start"][:2]))]
    if not windows:
        return None, ""
    day, part = req["preferred_day"], req["time_of_day"]
    exact = [w for w in windows if _fits(w, day, part)]
    note = ""
    if exact:
        chosen = exact[0]
    else:
        later = [w for w in windows if (not day or w[0] >= day) and _fits(w, "", part)]
        chosen = (later or [w for w in windows if not day or w[0] >= day] or windows)[0]
        wanted = date.fromisoformat(day) if day else None
        if wanted and wanted <= dates.today(conv):
            note = "The earliest a crew can come is tomorrow; say so briefly and offer this."
        elif wanted and (
            wanted.weekday() not in CREW_DAYS or wanted.isoformat() in CLOSED_DATES
        ):
            note = "There's no crew window open that day; say so briefly and offer this instead."
        elif wanted and (wanted - dates.today(conv)).days > MAX_DAYS_AHEAD:
            note = (
                "You can book up to three weeks ahead on this call; say so briefly and offer this "
                "instead."
            )
        elif day or part != "any":
            note = "Nothing is open then; say briefly that this is the nearest."
    return {"date": chosen[0], "start": f"{chosen[1]:02d}:00"}, note


def say_window(conv, offer: dict) -> str:
    """'tomorrow, Thursday, October 15th, between 8 and 9am'."""
    start = int(offer["start"][:2])
    end = dict(WINDOWS).get(start, start + 1)
    s, e = start % 12 or 12, end % 12 or 12
    if (start < 12) == (end < 12):
        span = f"between {s} and {e}{'am' if end < 12 else 'pm'}"
    else:
        span = f"between {s}am and {e}pm"
    day = date.fromisoformat(offer["date"])
    ahead = (day - dates.today(conv)).days
    lead = {0: "today, ", 1: "tomorrow, "}.get(ahead, "")
    return f"{lead}{dates.say_date(conv, day)}, {span}"


# --- What the caller hears ---------------------------------------------------


def clean_words(req: dict) -> str:
    if is_plan(req):
        return "a deep clean to start your plan"
    return CLEAN_WORDS.get(req["clean_type"], "a clean")


def _contact(req: dict) -> str:
    if not req["phone"] or req["phone_from_caller_id"]:
        return ""
    return idnv.spell_phone(req["phone"])


def fields(conv, req: dict) -> list[tuple[str, str]]:
    """What the caller says yes to. The question names the clean, the window and any number
    the caller gave; the price, name, address and access are said again only when they change."""
    q = quote(conv, req)
    return [
        ("clean", clean_words(req)),
        ("when", say_window(conv, req["offer"]) if req["offer"] else ""),
        ("number", _contact(req)),
        ("price", q["said"] if q and req["clean_type"] != "walkthrough" else ""),
        ("name", req["name"]),
        ("address", req["address"]),
        ("access", ACCESS_WORDS.get(req["access"], "")),
    ]


def question(conv, req: dict, with_number: bool = True) -> str:
    """'Shall I book a standard clean for tomorrow, Thursday, October 15th, between 8 and 9am,
    on five zero three, five five five, zero one four two'."""
    when = say_window(conv, req["offer"])
    if req["booked"]:
        q = f"Shall I move your clean to {when}"
    else:
        q = f"Shall I book {clean_words(req)} for {when}"
    contact = _contact(req) if with_number else ""
    return f"{q}, on {contact}" if contact else q


def booked_price(conv, req: dict) -> str:
    """The price line said when the clean is booked; "" when there is no phone price."""
    q = quote(conv, req) or {}
    if req["clean_type"] == "walkthrough" or q.get("price") is None:
        return ""
    if q.get("plan_price") is not None:
        return (
            f"It's a deep clean at ${q['price']}, then ${q['plan_price']} "
            f"{PLAN_WORDS[req['frequency']]}."
        )
    return f"It's ${q['price']}."


def say_reference(ref: str) -> str:
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    letters, _, digits = ref.partition("-")
    return f"{' '.join(letters)}, {' '.join(words[int(d)] for d in digits)}"


def request_state(conv) -> str:
    req = request(conv)
    gap = missing(conv, req)
    q = quote(conv, req)
    if req["booked"] and not req["offer"]:
        nxt = "Booked. Ask if there's anything else."
    elif req["zip_ok"] is False:
        nxt = "The ZIP code is outside the service area: book nothing."
    elif gap:
        nxt = f"Ask for {gap}."
    elif req["offer"]:
        nxt = (
            "Wait for the answer to the booking question. A yes or an 'okay' is agreement. 'Hmm' "
            "or a question back: call book_cleaning with caller_confirmed='false' and ask the question it gives."
        )
    else:
        nxt = "Call find_clean_window to get a window to offer."
    beds = req["bedrooms"]
    lines = [
        "Task: price and book a clean" + (" (rebooking)" if req["booked"] else ""),
        "Clean: " + (CLEAN_WORDS.get(req["clean_type"], "") or "not given"),
        "Home: "
        + (
            size_words(req)
            if beds is not None and req["full_baths"] is not None
            else "not given"
        ),
        "How often: "
        + ({"once": "one time", **PLAN_WORDS}.get(req["frequency"], "") or "not given"),
        "Add-ons: " + (", ".join(ADD_ON_WORDS[a] for a in req["add_ons"]) or "none"),
        "Price: "
        + (
            q["said"]
            if q
            else ("walk-through only" if too_large(conv, req) else "not yet")
        ),
        "ZIP: " + (req["zip"] or "not given"),
        "Name: " + (req["name"] or "not given"),
        "Address: " + (req["address"] or "not given"),
        "Number: "
        + (
            "the number they're calling from"
            if req["phone_from_caller_id"]
            else (_contact(req) or "not given")
        ),
        "Pets: " + (req["pets"] or "not given"),
        "Access: " + (ACCESS_WORDS.get(req["access"], "") or "not given"),
        "When suits: "
        + (req["preferred_day"] or "soonest")
        + f", {req['time_of_day']}",
        "Offered: "
        + (say_window(conv, req["offer"]) if req["offer"] else "nothing yet"),
        "Booked: " + (f"{req['booked']['ref']}" if req["booked"] else "no"),
    ]
    return confirm.call_state(lines, nxt)


# --- The shared next step ----------------------------------------------------


def offer_next(
    conv, req: dict, new_window: bool = False, after: dict | None = None, lead: str = ""
):
    """Save the request, then say the price once it's known, ask for what's missing, or offer a
    window as the booking question. `new_window` finds a fresh window (the caller changed or
    turned down the day). `lead` is a line to say first (a code the caller said)."""
    lead = f"{lead} " if lead else ""
    stop = rule_stop(conv, req)
    if stop:
        req["offer"] = None
        save(conv, req)
        return f"{lead}NOT BOOKED. {stop}\n\n{request_state(conv)}"
    if req["zip_ok"] is False:
        save(conv, req)
        return (
            f"{lead}ZIP {req['zip']} is outside our service area. Tell the caller plainly that we "
            "don't clean in that ZIP code, book nothing, and ask if there's anything else you can "
            "help with. Don't ask for another ZIP code; if they give one, call update_visit with "
            f"it.\n\n{request_state(conv)}"
        )
    q = quote(conv, req)
    price_news = ""
    if too_large(conv, req) and req["clean_type"] != "walkthrough":
        req["price_told"] = walkthrough_line()
        price_news = (
            f'No phone price for this home. Say: "{walkthrough_line()}" Ask if they\'d like one; '
            "if yes, call update_home with clean_type 'walkthrough'. Never give a price or range. "
        )
    elif (
        q and q["said"] != req.get("price_told") and req["clean_type"] != "walkthrough"
    ):
        req["price_told"] = q["said"]
        price_news = (
            f'Tell the caller, in these words: "{q["said"]}" Never give any other price, '
            "range, discount or price match. "
        )
    gap = missing(conv, req)
    if gap:
        save(conv, req)
        if price_news and gap.startswith("the ZIP code"):
            return (
                f"{lead}{price_news}If the caller has already said they want to book, ask for the "
                "ZIP code in the same reply; otherwise ask only whether they'd like to book it (not "
                "the ZIP code in the same reply), and once they say yes, ask for the ZIP code and call update_visit with it. If they only wanted a "
                f"price, ask if there's anything else.\n\n{request_state(conv)}"
            )
        return (
            f"{lead}{price_news}Saved. Still needed: {gap}. If the caller has already said it, "
            f"call the matching tool with it now; otherwise ask for it.\n\n{request_state(conv)}"
        )
    note = ""
    if new_window or not req["offer"]:
        offer, note = find_window(conv, req, after)
        if offer is None:
            req["offer"] = None
            save(conv, req)
            return (
                f"{lead}There are no open windows in the next three weeks. Say so, and offer to "
                "take a message for the office (call start_message if they want one). Book "
                f"nothing.\n\n{request_state(conv)}"
            )
        req["offer"] = offer
    save(conv, req)
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(conv, req))
    also = "; ".join(
        f"the {k}: {v}"
        for k, v in changed.items()
        if k in ("name", "address", "access")
    )
    # After a change, the number is read back again only if it is what changed.
    with_number = mode == "full" or "number" in changed
    first = " ".join(x for x in (lead.strip(), price_news.strip(), note) if x)
    ask = confirm.ask_yes_no(
        question(conv, req, with_number), also if mode == "changes" else "", first
    )
    return f"NOT BOOKED YET. {ask} {ON_YES}\n\n{request_state(conv)}"


def take_when(conv, req: dict, day, time_of_day, earliest) -> str:
    """Save when the caller would like the clean: the model's YYYY-MM-DD date (or `earliest`
    'true' for the soonest window) and a time of day from TIME_OF_DAY. Blank keeps what was
    saved. Returns what to ask or pass instead when a value isn't usable, "" otherwise."""
    wanted = None
    if str(earliest or "").strip().lower() != "true" and not dates.blank(day):
        wanted, error = dates.check_day(conv, day)
        if error:
            return error
    part = ""
    if not dates.blank(time_of_day):
        part = enum_value(time_of_day, TIME_OF_DAY)
        if not part:
            return (
                "time_of_day must be 'morning', 'afternoon' or 'any': crews arrive between 8 "
                "and 9am or between 1 and 2pm. Ask which suits, then call again."
            )
    if str(earliest or "").strip().lower() == "true":
        req["preferred_day"] = ""
    elif wanted:
        req["preferred_day"] = wanted.isoformat()
    if part:
        req["time_of_day"] = part
    return ""


def take_phone(conv, req: dict, phone_number) -> str:
    """Store a number the caller gave. Returns a retry line ('attempt N of M') for an
    unusable number, "" otherwise; the caller's own number is used when they give none."""
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_from_caller_id"] = digits, False
            return ""
        req["phone_unclear"] += 1
        return (
            f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {MAX_UNCLEAR_PHONE}): ask for "
            "the full number, including the area code. Then call the same tool again "
            "with whatever they say, even if it's the same."
        )
    calling = conv.state.caller_phone or ""
    if not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_from_caller_id"] = calling, True
    return ""
