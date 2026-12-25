"""Order rules, the order in progress and its yes-or-no question, shared by the Take Order tools.

The rules live here, not in prompts:
- orders are for pickup today, while the restaurant is open (the `opening_hours` attribute,
  read as get_opening_hours reads it); unknown hours are never "closed", and pickup times are
  then checked against an unspoken 11am-11pm default;
- the earliest pickup is policy_order_lead_minutes from now (policy_large_order_lead_minutes
  for a large order, policy_large_order_items items or more), never before 15 minutes after
  opening, on the five-minute mark, and no later than closing (config_utils, defaults 20 and 45
  minutes, 10 items);
- more than policy_catering_items items (default 30) is catering: a message for the manager;
- items are counted by quantity, whatever they are (two drinks are two items);
- payment is never taken by phone: at pickup, or a secure link texted by the point of sale
  once SMS and a real point of sale are both set up (link_available);
- the pickup time comes from the model as HH:MM, a number of minutes from now, or empty for
  the soonest; a pickup date (YYYY-MM-DD) other than today is refused;
- items are taken as the caller names them, with no price: the total is confirmed at pickup
  (functions/menu.py);
- the yes-or-no question names the action, the items, the pickup time and any number the
  caller gave (25 words or fewer; a long order is said once before it).
"""

import datetime as dt
import math
import re

import functions.task_confirmation as confirm
from _gen import *  # <AUTO GENERATED>
from functions import menu, sms_capability, takeout_client
from functions.booking_service import BookingService, HoursType
from functions.config_utils import (
    get_catering_items,
    get_current_time,
    get_large_order_items,
    get_large_order_lead_minutes,
    get_order_lead_minutes,
    parse_opening_hours,
)
from functions.get_opening_hours import _intervals_on, _last_night_closes, _say_time
from functions.phone_confirmation_utils import _number, _spoken
from functions.util_functions import site_country, validate_phone_number

FIRST_PICKUP_AFTER_OPEN = 15  # the oven needs a quarter of an hour after opening
STEP_MINUTES = 5
MAX_UNCLEAR_PHONE = 3
MAX_QUESTION_WORDS = 25
READBACK_KEY = "order"
PAYMENTS = {"at_pickup": "paying at pickup", "text_link": "paying by a texted link"}
ALLERGY_LINE = (
    "I've added the allergy to your order so the kitchen sees it. The kitchen can't guarantee "
    "any item is free of an allergen, so please check with the staff at pickup."
)
PAYMENT_LINK_TEMPLATE = "payment_link"
# Pickup checks only, when the hours are unknown; never said to the caller.
DEFAULT_ORDER_SHIFTS = [(11 * 60, 23 * 60)]
DAY_MINUTES = 24 * 60
_BLANKS = ("", "na", "n/a", "none", "-", "null", "unknown")
_HOME_CODES = {"US": "1", "CA": "1", "GB": "44", "IE": "353", "AU": "61"}
NOT_A_DATE = (
    "The date must be YYYY-MM-DD. Work it out from the upcoming dates you were given; if what "
    "the caller said could be more than one day, ask them which, then call again."
)
NOT_A_TIME = (
    "The time must be HH:MM in 24-hour form (2:30pm is 14:30). If the caller didn't say am or "
    "pm and it isn't clear, ask them, then call again."
)


@func_description("[UTIL] Order rules and the order in progress, not callable directly")
def orders(conv: Conversation):
    return "Order rules module."


def blank(text) -> bool:
    return str(text or "").strip().lower() in _BLANKS


def caller_name(text) -> str:
    """The name as the caller said it, each all-lowercase word capitalised; "" when blank."""
    name = " ".join(str(text or "").split())
    if blank(name):
        return ""
    return " ".join(w.capitalize() if w.islower() else w for w in name.split())


def link_available(conv) -> bool:
    """A payment link can be texted: SMS is commissioned for the payment_link template and a
    real point of sale makes the link (the mock never texts a placeholder link)."""
    return sms_capability.ready(
        conv, PAYMENT_LINK_TEMPLATE
    ) and not takeout_client.use_mock(conv)


def new_order(link_ok: bool = False) -> dict:
    return {
        "link_ok": link_ok,
        "lines": [],
        "next_line": 1,
        "pickup": None,  # minutes after midnight today, set by review_order
        "pickup_note": "",
        "name": "",
        "phone": "",  # E.164
        "phone_said": "",  # how a number the caller gave is read back
        "phone_from_caller_id": False,
        "payment": "",
        "allergy": "",
        "phone_unclear": 0,
        "placed": "",
    }


def order(conv) -> dict:
    o = conv.state.get("takeout_order")
    return dict(o) if isinstance(o, dict) else new_order()


def save(conv, o: dict) -> None:
    conv.state.takeout_order = o


# --- Phone numbers ---------------------------------------------------------------


def say_phone(conv, e164: str) -> str:
    """A number digit by digit, without the country code when it's the business's own."""
    spoken = _spoken(e164)
    home = _HOME_CODES.get(site_country(conv), "")
    if home and e164.startswith("+" + home) and spoken.startswith("country code"):
        spoken = spoken.split(", ", 1)[1]
    return spoken


def read_phone(conv, value) -> str:
    """A number the caller gave, as E.164, once the platform's phone validator accepts it;
    '' if it isn't a full number or the validator can't be reached."""
    try:
        response = validate_phone_number(conv, re.sub(r"[,.]", "", str(value or "")))
    except Exception as error:
        conv.log.warning("Phone validator unavailable", error_type=type(error).__name__)
        return ""
    number = getattr(response, "message", "") if response else ""
    return (
        number
        if isinstance(number, str) and re.fullmatch(r"\+[1-9]\d{7,14}", number)
        else ""
    )


def caller_id(conv) -> str:
    """The number the caller is calling from, as E.164, or '' (no caller ID, a chat)."""
    return _number(conv, conv.caller_number) or ""


def set_phone(conv, o: dict, e164: str, from_caller_id: bool) -> None:
    o["phone"], o["phone_from_caller_id"] = e164, from_caller_id
    o["phone_said"] = "" if from_caller_id else say_phone(conv, e164)


# --- Hours and the clock -------------------------------------------------------------


def now(conv) -> dt.datetime:
    return get_current_time(conv).replace(tzinfo=None)


def today(conv) -> dt.date:
    return now(conv).date()


def _hours(conv) -> dict:
    return parse_opening_hours(conv, HoursType.OPENING_HOURS) or {}


def known(conv) -> bool:
    return bool(_hours(conv))


def shifts_on(conv, day: dt.date) -> list[tuple[int, int]] | None:
    """The day's opening hours as minutes after midnight, [] when closed, None when the
    hours (or that day) aren't listed."""
    intervals = _intervals_on(_hours(conv), day)
    if intervals is None:
        return None
    return [
        (start, min(end, DAY_MINUTES))
        for start, end in BookingService._minute_ranges(intervals)
    ]


def order_shifts(conv, day: dt.date) -> list[tuple[int, int]]:
    """The shifts an order can be ready in: the set hours, or the unspoken default."""
    shifts = shifts_on(conv, day)
    return DEFAULT_ORDER_SHIFTS if shifts is None else shifts


def say_open_now(conv) -> str:
    """Open or closed right now, from the set hours only. "" when unknown."""
    moment = now(conv)
    minute = moment.hour * 60 + moment.minute
    shifts = shifts_on(conv, moment.date())
    if shifts is None:
        return ""
    closes = [c for o, c in shifts if o <= minute < c]
    if closes:
        return f"We're open now until {say_minutes(max(closes))}."
    last_night = _last_night_closes(_hours(conv), moment)
    if last_night:
        return f"We're open now until {_say_time(max(last_night))}."
    for offset in range(8):
        day = moment.date() + dt.timedelta(days=offset)
        starts = [o for o, _c in shifts_on(conv, day) or [] if offset or o > minute]
        if starts:
            when = (
                ["today", "tomorrow"][offset]
                if offset < 2
                else f"on {day.strftime('%A')}"
            )
            return f"We're closed right now; we open again at {say_minutes(min(starts))} {when}."
    return "We're closed right now."


def hhmm(value) -> dt.time | None:
    """The model's HH:MM (24-hour) as a time; None if it isn't exactly that."""
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{2}:\d{2}", text):
        return None
    try:
        return dt.time.fromisoformat(text)
    except ValueError:
        return None


def check_day(conv, value) -> tuple[dt.date | None, str]:
    """(day, "") for a real YYYY-MM-DD that isn't past, else (None, what to do)."""
    text = str(value or "").strip()
    try:
        day = (
            dt.date.fromisoformat(text)
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text)
            else None
        )
    except ValueError:
        day = None
    if day is None:
        return None, NOT_A_DATE
    if day < today(conv):
        return None, (
            f"{day.strftime('%A %B')} {day.day} has already passed. Ask the caller which date "
            "they mean, then call again."
        )
    return day, ""


# --- Pickup time ---------------------------------------------------------------


def now_minutes(conv) -> int:
    moment = now(conv)
    return moment.hour * 60 + moment.minute + (1 if moment.second else 0)


def say_minutes(minute: int) -> str:
    minute %= DAY_MINUTES
    return _say_time(dt.time(minute // 60, minute % 60))


def is_large(conv, items: int) -> bool:
    return items >= get_large_order_items(conv)


def lead_minutes(conv, items: int) -> int:
    if is_large(conv, items):
        return get_large_order_lead_minutes(conv)
    return get_order_lead_minutes(conv)


def large_order_note(conv, items: int, earliest: int) -> str:
    return (
        f"Orders of {get_large_order_items(conv)} or more items need "
        f"{lead_minutes(conv, items)} minutes, so the earliest is {say_minutes(earliest)}."
    )


def _round_up(minute: int) -> int:
    return int(math.ceil(minute / STEP_MINUTES) * STEP_MINUTES)


def pickup_windows(conv, items: int, shifts=None) -> list[tuple[int, int]]:
    """The pickup times still to come today, as (first, last) for each shift an order can be
    ready in; [] when none can be ready before closing."""
    soonest = now_minutes(conv) + lead_minutes(conv, items)
    if shifts is None:
        shifts = order_shifts(conv, today(conv))
    # The last time is on the five-minute mark and before midnight, like any time set_pickup
    # accepts, so every time offered can be chosen.
    windows = [
        (
            _round_up(max(soonest, o + FIRST_PICKUP_AFTER_OPEN)),
            min(c, DAY_MINUTES - STEP_MINUTES) // STEP_MINUTES * STEP_MINUTES,
        )
        for o, c in sorted(shifts)
    ]
    return [(first, last) for first, last in windows if first <= last]


def closed_line(conv) -> str:
    said = say_open_now(conv)
    if said and "closed" in said:
        return f"{said} We take orders for pickup the same day while we're open."
    if known(conv):
        return "We can't take any more orders for pickup today. Orders are for the same day while we're open."
    return "We can't take an order for pickup at this time of day."


def set_pickup(conv, o: dict, pickup_time, minutes_from_now, pickup_date) -> str:
    """Set the pickup time on the order from what the model passed: an HH:MM time, a whole
    number of minutes from now, or neither for the soonest; a YYYY-MM-DD pickup_date other than
    today is refused. Returns what to tell the caller when the time can't be set ("" when it
    was set; o['pickup_note'] then holds any reason to give)."""
    lines = o["lines"]
    items = menu.item_count(lines)
    catering = get_catering_items(conv)
    if items > catering:
        return menu.catering_note(catering)
    if not blank(pickup_date):
        day, error = check_day(conv, pickup_date)
        if error:
            return error
        if day != today(conv):
            return (
                f"We only take orders for pickup today, so we can't take one for "
                f"{day.strftime('%A')}. Tell the caller that, and that they can call that day to "
                "order. Then ask if they'd like it today instead."
            )
    wanted = None
    if not blank(minutes_from_now):
        ahead = str(minutes_from_now).strip()
        if not ahead.isdigit():
            return (
                "minutes_from_now must be a whole number of minutes ('in half an hour' is 30). "
                "Call again with it."
            )
        wanted = now_minutes(conv) + int(ahead)
    elif not blank(pickup_time):
        at = hhmm(pickup_time)
        if at is None:
            return NOT_A_TIME
        wanted = at.hour * 60 + at.minute
    listed = shifts_on(conv, today(conv))
    windows = pickup_windows(
        conv, items, DEFAULT_ORDER_SHIFTS if listed is None else listed
    )
    if not windows:
        return f"Tell the caller: {closed_line(conv)}"
    earliest = windows[0][0]

    note = ""
    if wanted is None:
        ready = earliest
        if is_large(conv, items):
            note = large_order_note(conv, items, earliest)
    else:
        wanted = _round_up(wanted)
        if wanted < earliest:
            ready = earliest
            if is_large(conv, items):
                note = large_order_note(conv, items, earliest)
            else:
                note = (
                    f"{say_minutes(wanted)} is too early: orders need at least "
                    f"{lead_minutes(conv, items)} minutes, so the earliest is "
                    f"{say_minutes(earliest)}."
                )
        elif not any(first <= wanted <= last for first, last in windows):
            # The unspoken default hours are never said; listed ones go to the model, which
            # words the reason itself.
            if listed is None:
                return (
                    f"{say_minutes(wanted)} is after we close. Tell the caller, and ask for an "
                    "earlier time today or as soon as possible."
                )
            left = " and ".join(
                say_minutes(first)
                if first == last
                else f"{say_minutes(first)} to {say_minutes(last)}"
                for first, last in windows
            )
            return (
                f"No order can be ready at {say_minutes(wanted)}. Pickup times left today: "
                f"{left}. Tell the caller why in a few words (we're closed then, or will only "
                "just have opened), and ask which of those times they'd like."
            )
        else:
            ready = wanted
    o["pickup"] = ready
    o["pickup_note"] = note
    o["note_said"] = False
    return ""


def pickup_line(conv, o: dict) -> str:
    """What review_order tells the caller about the time when details are still missing."""
    o["note_said"] = bool(o["pickup_note"])
    save(conv, o)
    if o["pickup_note"]:
        return f"Give the reason in these words: {o['pickup_note']}"
    return f"Tell the caller in one short sentence it'll be ready at {say_pickup(o)}."


# --- Details, the question and the call state --------------------------------------


def contact_text(o: dict) -> str:
    if not o["phone"]:
        return ""
    if o["phone_from_caller_id"]:
        return "the number they're calling from"
    return o.get("phone_said") or ""


def say_pickup(o: dict) -> str:
    return say_minutes(o["pickup"]) if o["pickup"] is not None else ""


def missing(o: dict) -> str:
    """The next thing to ask for, or ""."""
    if not o["lines"]:
        return "what they'd like to order"
    if o["pickup"] is None:
        return "pickup"
    if not o["name"]:
        return "their name for the order"
    if not o["phone"]:
        return "the best phone number for the order"
    if not o["payment"] and o.get("link_ok"):
        return "payment"
    return ""


def next_step(o: dict) -> str:
    need = missing(o)
    if need == "what they'd like to order":
        return "Ask what they'd like to order, then call add_item for each item."
    if need == "pickup":
        return (
            "Once the caller has finished ordering, call review_order straight away, with the "
            "pickup time if they named one, else empty (as soon as possible). Don't ask for a "
            "time first."
        )
    if need == "payment":
        return (
            'Ask "Would you like to pay when you pick it up, or shall I text you a secure payment '
            'link?", then call update_order_details with the answer.'
        )
    if need:
        return f"Ask for {need}, then call update_order_details with it."
    return (
        "Wait for the caller's answer to placing the order, then call place_order with "
        "caller_confirmed set from it, or the matching tool for a change."
    )


def fields(o: dict) -> list[tuple[str, str]]:
    return [
        ("items", menu.say_items(o["lines"])),
        ("pickup", say_pickup(o)),
        ("contact", contact_text(o)),
        ("payment", PAYMENTS.get(o["payment"], "")),
        ("allergy", f"allergy noted: {o['allergy']}" if o["allergy"] else ""),
    ]


QUESTION_FIELDS = ("items", "pickup", "contact")


def count_words(text: str, phone_said: str = "") -> int:
    """Words in a question, counting a spelled-out phone number as one item."""
    if phone_said:
        text = text.replace(phone_said, "NUMBER")
    return len(text.replace(",", " ").split())


def _question(o: dict, items: str) -> str:
    q = f"Shall I place your order for {items}, ready at {say_pickup(o)}"
    if o["phone"] and not o["phone_from_caller_id"]:
        q += f", on {o['phone_said']}"
    return q


def question(o: dict) -> tuple[str, bool]:
    """(the question, and whether the items were too long for it and are said once before
    it)."""
    digits = "" if o["phone_from_caller_id"] else o.get("phone_said") or ""
    full = _question(o, menu.say_items(o["lines"]))
    if count_words(full + "?", digits) <= MAX_QUESTION_WORDS:
        return full, False
    return _question(
        o, f"these {menu.num_word(menu.item_count(o['lines']))} items"
    ), True


def confirm_order(conv, o: dict) -> str:
    """Record what the caller is about to hear and return the yes-or-no question, led by any
    changed detail the question doesn't name (payment, allergy) and by the order itself when
    it's too long for the question."""
    changed, mode = confirm.readback_changes(conv, READBACK_KEY, fields(o))
    q, long_order = question(o)
    extra = (
        [v for k, v in changed.items() if k not in QUESTION_FIELDS]
        if mode == "changes"
        else []
    )
    lead = []
    if o["pickup_note"] and not o.get("note_said"):
        o["note_said"] = True
        save(conv, o)
        lead.append(f"Give the reason in these words: {o['pickup_note']}")
    owed = [x for x in o.get("to_say") or [] if x]
    if owed:
        # Lines the caller must hear, said word for word with the question so they aren't
        # shortened (the allergy line).
        lead.append("Say these words first: " + " ".join(f'"{x}"' for x in owed))
        o["to_say"] = []
        save(conv, o)
    if long_order and (mode == "full" or "items" in changed):
        lead.append(
            f"Say the order once, in one sentence: {menu.say_items(o['lines'])}."
        )
    return confirm.ask_yes_no(q, "; ".join(extra), " ".join(lead))


def order_state(conv) -> str:
    o = order(conv)
    lines = [
        "Task: a pickup order for today",
        "Items: "
        + (
            "; ".join(f"line {x['line']}: {x['desc']}" for x in o["lines"])
            or "none yet"
        ),
        "Total: confirmed at pickup (never give or guess a price)",
        "Pickup: " + (say_pickup(o) or "not set yet"),
        "Name: " + (o["name"] or "not given"),
        "Number: " + (contact_text(o) or "not given"),
        "Payment: "
        + (
            PAYMENTS.get(o["payment"], "")
            or ("not chosen" if o.get("link_ok") else "at pickup")
        ),
    ]
    if o["allergy"]:
        lines.append(f"Allergy: {o['allergy']}")
    if o["placed"]:
        lines.append(f"Placed: order {o['placed']}")
    return confirm.call_state(
        lines, next_step(o) if not o["placed"] else "Ask if there's anything else."
    )


def after_change(conv, o: dict, said: str) -> str:
    """Once the order has a pickup time, any change to it goes back through review_order."""
    if o["pickup"] is not None:
        o["pickup"] = None
        save(conv, o)
        return (
            f"{said} The order changed, so when the caller has finished, call review_order again "
            "before anything else."
        )
    return (
        f"{said} If the caller named other items you haven't added yet, call add_item for each "
        "now, before you reply. Then say 'Got it' and ask if there's anything else. Don't read the order back. When "
        "they say that's everything, call review_order straight away (empty pickup_time unless "
        "they named a time); don't ask for a time first."
    )


def orders_allergy_owed(o: dict) -> bool:
    return ALLERGY_LINE in (o.get("to_say") or [])


def details_or_question(conv, o: dict, lead: str = "") -> str:
    """Ask for the next missing detail, or give the yes-or-no question."""
    calling = caller_id(conv)
    if not o["phone"] and o["name"] and calling:
        set_phone(conv, o, calling, True)
        save(conv, o)
    if missing(o):
        if orders_allergy_owed(o):
            # The allergy line is said as soon as the allergy is on the order.
            lead = f'{lead} Say these words first: "{ALLERGY_LINE}"'.strip()
            o["to_say"] = [x for x in o["to_say"] if x != ALLERGY_LINE]
            save(conv, o)
        return (
            " ".join(x for x in (lead, next_step(o)) if x) + f"\n\n{order_state(conv)}"
        )
    ask = confirm_order(conv, o)
    on_yes = "When the caller agrees, call place_order with caller_confirmed='true'."
    return " ".join(x for x in (lead, ask, on_yes) if x) + f"\n\n{order_state(conv)}"
