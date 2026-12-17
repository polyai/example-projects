"""Consultation rules, readbacks and the call-state block, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- which slot to offer: the slot calendar per consultation type, the opening hours
  (a consultation must end by closing), from tomorrow only, a 30-day window, what's
  already booked, one offer at a time, nothing the caller has already turned down;
- the day and time the caller wants, as the model passes them (YYYY-MM-DD days, a part
  of the day or HH:MM), checked by the tools with functions/dates.py;
- the deposit: kept when a move or cancel is inside 24 hours;
- which upcoming consultation the caller means;
- what the caller confirms before a write: one short question naming the
  action and the item (ask_yes_no), and which details the caller has heard, so a
  later change is confirmed again (readback_changes);
- the CALL STATE block every tool response ends with.
"""

import functools
import importlib.resources
import logging
import pathlib
import re
import zoneinfo
from datetime import date, datetime, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, hours, idnv

CONSULTATION_TYPES = {
    "injectables": {"label": "injectables consultation", "minutes": 30},
    "laser": {"label": "laser consultation", "minutes": 30},
    "skin": {"label": "skin consultation", "minutes": 30},
}
# Mock slot calendar: the times each consultation type can start, on weekdays and on
# Saturdays. A slot is offered only if it ends by closing time that day (functions/hours.py).
SLOT_TIMES = {
    "injectables": {"weekday": ["11:00", "14:00", "17:30"], "saturday": ["10:00"]},
    "laser": {"weekday": ["12:00", "16:00"], "saturday": ["11:00"]},
    "skin": {"weekday": ["10:00", "15:00", "18:00"], "saturday": ["09:00", "13:00"]},
}
BOOKING_WINDOW_DAYS = 30  # nothing is offered further ahead than this
# The deposit and its notice are policy_* attributes (deposit_dollars, change_notice_hours),
# blank by default; these are used only when a set value can't be read.
DEFAULT_DEPOSIT_DOLLARS = 50
DEFAULT_CHANGE_NOTICE_HOURS = 24
MIN_AGE = 18  # clients this age or older only
MAX_REJECTED_OFFERS = (
    4  # offered times turned down before the caller is offered a message
)


@func_description(
    "[UTIL] Consultation rules and readback helpers, not callable directly"
)
def consultations(conv: Conversation):
    return "Consultation helpers module."


def attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


def _whole(conv, name: str, default: int) -> int:
    """A whole number from a policy attribute: 0 when blank; unreadable logs and uses default."""
    raw = attr(conv, name)
    if not raw:
        return 0
    found = re.search(r"\d[\d,]*", raw)
    if not found:
        conv.log.warning(
            "Unreadable policy attribute, using the default", attribute=name
        )
        return default
    return int(found.group(0).replace(",", ""))


def deposit_dollars(conv) -> int:
    """The deposit that secures a consultation (policy_deposit_amount); 0 when blank: no
    deposit, so no link is sent and no deposit rule is said."""
    return _whole(conv, "policy_deposit_amount", DEFAULT_DEPOSIT_DOLLARS)


def change_notice_hours(conv) -> int:
    """Less notice than this keeps the deposit (policy_change_notice_hours); 0 when blank or
    when there's no deposit: a move or cancel always gets it back."""
    if not deposit_dollars(conv):
        return 0
    return _whole(conv, "policy_change_notice_hours", DEFAULT_CHANGE_NOTICE_HOURS)


US_EMERGENCY_NUMBER = "911"
UK_EMERGENCY_NUMBER = "999"  # the UK and the Crown dependencies
EMERGENCY_NUMBER = "112"  # the EU and everywhere else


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
    return EMERGENCY_NUMBER


# --- What the model passes ---------------------------------------------------


def kind_of(value) -> str:
    """The consultation type the model chose: exactly one of CONSULTATION_TYPES, else ''."""
    text = str(value or "").strip().lower()
    return text if text in CONSULTATION_TYPES else ""


def asked_days(date_from: str, date_to: str) -> tuple[date, date] | None:
    """The days the caller asked for, from the checked YYYY-MM-DD values the tool stored;
    None for no preference (the soonest)."""
    first = dates.iso(date_from)
    if not first:
        return None
    return first, dates.iso(date_to) or first


def wanted_time(part: str, at: str) -> tuple[str, str]:
    """('exact', 'HH:MM') for a time, ('part', 'morning'|'afternoon'|'evening') for a part of
    the day, else ('any', '')."""
    if at:
        return "exact", at
    if part in ("morning", "afternoon", "evening"):
        return "part", part
    return "any", ""


def read_when(conv, date_from, date_to, preferred_time) -> tuple[dict, str]:
    """The day and time the caller just gave, checked: ({field: value}, "") with any of
    date_from, date_to, part and time, or ({}, what to tell the model). Blank values change
    nothing. preferred_time is a part of the day (dates.TIMES_OF_DAY) or HH:MM."""
    got: dict = {}
    if not dates.blank(date_from):
        first, last, error = dates.check_range(conv, date_from, date_to)
        if error:
            return {}, error
        got["date_from"], got["date_to"] = first.isoformat(), last.isoformat()
    elif not dates.blank(date_to):
        return {}, "date_to needs date_from (both YYYY-MM-DD). Call again with both."
    if not dates.blank(preferred_time):
        part, at = dates.time_of_day(preferred_time), dates.hhmm(preferred_time)
        if part:
            got["part"], got["time"] = part, ""
        elif at:
            got["time"], got["part"] = at.strftime("%H:%M"), ""
        else:
            return {}, (
                f"preferred_time must be one of: {', '.join(dates.TIMES_OF_DAY)}, or a time as "
                "HH:MM in 24-hour form (2:30pm is 14:30). If the caller didn't say am or pm and "
                "it isn't clear, ask them, then call again."
            )
    return got, ""


def say_asked(conv, wish: dict) -> str:
    """What the caller asked for, for the call state: 'Friday the 23rd afternoon'."""
    days = asked_days(wish.get("date_from", ""), wish.get("date_to", ""))
    said = []
    if days:
        said.append(short_date(conv, days[0].isoformat()))
        if days[1] != days[0]:
            said[-1] += f" to {short_date(conv, days[1].isoformat())}"
    if wish.get("time"):
        said.append(f"at {hours.say_time(wish['time'])}")
    elif wish.get("part"):
        said.append("any time" if wish["part"] == "any" else wish["part"])
    return " ".join(said) or "soonest"


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def _time_ok(hhmm: str, wanted: tuple[str, str]) -> bool:
    kind, value = wanted
    minute = _minutes(hhmm)
    if kind == "part":
        return {
            "morning": minute < 12 * 60,
            "afternoon": 12 * 60 <= minute < 17 * 60,
            "evening": minute >= 17 * 60,
        }[value]
    if kind == "exact":
        return hhmm == value
    return True


# --- Saying things ----------------------------------------------------------


def say_date(conv, day_iso: str) -> str:
    """'tomorrow, Thursday, October 22nd'; 'Friday, October 23rd' further ahead."""
    day = date.fromisoformat(day_iso)
    text = dates.say_date(conv, day)
    if day == dates.today(conv):
        return f"today, {text}"
    if day == dates.today(conv) + timedelta(days=1):
        return f"tomorrow, {text}"
    return text


def short_date(conv, day_iso: str) -> str:
    """As briefly as a question needs: 'today', 'tomorrow', 'Friday the 23rd' within two
    weeks, else 'Friday, November 13th'."""
    return dates.short_date(conv, date.fromisoformat(day_iso))


def say_when(conv, day_iso: str, hhmm: str) -> str:
    return f"{say_date(conv, day_iso)} at {hours.say_time(hhmm)}"


def short_when(conv, day_iso: str, hhmm: str) -> str:
    return f"{short_date(conv, day_iso)} at {hours.say_time(hhmm)}"


def on_when(when: str) -> str:
    """'tomorrow at 2pm' stays as it is; any other day gets 'on'."""
    return when if when.startswith(("today", "tomorrow")) else f"on {when}"


def label(kind: str) -> str:
    return CONSULTATION_TYPES.get(kind, {}).get("label", "consultation")


def article(kind: str) -> str:
    return "an" if label(kind)[0] in "aeiou" else "a"


def describe(conv, booking: dict) -> str:
    """'a skin consultation on Friday, October 16th at 3pm'."""
    k = booking["consultation_type"]
    when = say_when(conv, booking["date"], booking["time"])
    return f"{article(k)} {label(k)} {on_when(when)}"


# --- Choosing a slot --------------------------------------------------------


def earliest_day(conv) -> date:
    """Consultations are booked from tomorrow onwards, never for today."""
    return dates.today(conv) + timedelta(days=1)


def open_slots(conv, kind: str, day: date, ignore_id: str = "") -> list[str]:
    """Start times free on `day` for this consultation type, earliest first."""
    if day < earliest_day(conv) or day > dates.today(conv) + timedelta(
        days=BOOKING_WINDOW_DAYS
    ):
        return []
    taken = api_client.taken_times(conv, kind, day, ignore_id)
    length = CONSULTATION_TYPES[kind]["minutes"]
    times = SLOT_TIMES[kind]["saturday" if day.weekday() == 5 else "weekday"]
    return [t for t in times if t not in taken and hours.fits(conv, day, t, length)]


def _slots(conv, kind, start: date, end: date, declined, ignore_id):
    day = start
    while day <= end:
        for t in open_slots(conv, kind, day, ignore_id):
            if f"{day.isoformat()} {t}" not in declined:
                yield day, t
        day += timedelta(days=1)


def _pick(found: list, wanted: tuple[str, str]):
    """The first slot that fits the time wanted; for an exact time with none free, the
    nearest time on the first day that has any."""
    exact = [s for s in found if _time_ok(s[1], wanted)]
    if exact:
        return exact[0]
    if wanted[0] == "exact" and found:
        first_day = [s for s in found if s[0] == found[0][0]]
        target = _minutes(wanted[1])
        return min(first_day, key=lambda s: abs(_minutes(s[1]) - target))
    return None


def find_slot(
    conv,
    kind: str,
    asked: tuple[date, date] | None,
    wanted: tuple[str, str],
    declined=(),
    ignore_id: str = "",
) -> tuple[dict | None, str]:
    """The one slot to offer, and anything to tell the caller about it.

    `asked` is the first and last day the caller wants (None for the soonest) and `wanted`
    the time (see wanted_time). Returns ({'date', 'time'}, note), or (None, note) when
    nothing can be offered; the note then says why and what to do. The note is empty when
    the slot matches what the caller asked for.
    """
    declined = set(declined)
    first = earliest_day(conv)
    last = dates.today(conv) + timedelta(days=BOOKING_WINDOW_DAYS)
    nothing = (
        f"Nothing is available for {article(kind)} {label(kind)} in the next "
        f"{BOOKING_WINDOW_DAYS} days. Say so and offer to take a message for the team "
        "(call start_message)."
    )

    start = max(asked[0], first) if asked else first
    end = min(asked[1], last) if asked else last
    in_range = (
        list(_slots(conv, kind, start, end, declined, ignore_id))
        if start <= end
        else []
    )
    picked = _pick(in_range, wanted)
    if picked:
        note = ""
        if wanted[0] == "exact" and picked[1] != wanted[1]:
            note = (
                f"{hours.say_time(wanted[1])} isn't available; {hours.say_time(picked[1])} is the "
                "nearest. Say so briefly."
            )
        return {"date": picked[0].isoformat(), "time": picked[1]}, note

    later = list(_slots(conv, kind, start, last, declined, ignore_id))
    picked = _pick(later, wanted) or (later[0] if later else None)
    if not picked:
        anything = list(_slots(conv, kind, first, last, declined, ignore_id))
        if not anything:
            return None, nothing
        picked = anything[0]
    slot = {"date": picked[0].isoformat(), "time": picked[1]}

    part = f" in the {wanted[1]}" if wanted[0] == "part" else ""
    if wanted[0] == "exact":
        part = f" at {hours.say_time(wanted[1])}"
    if asked and asked[0] == asked[1]:
        day = asked[0]
        if hours.shifts_on(conv, day) == []:
            why = f"We're closed on {day.strftime('%A')}s"
        elif day < first:
            why = "Consultations are booked from tomorrow onwards"
        else:
            why = f"Nothing is available {short_date(conv, day.isoformat())}{part}"
    elif asked:
        why = f"Nothing is available on those days{part}"
    elif declined:
        why = "That was the last time that matched"
    else:
        why = f"Nothing is available{part} soon"
    nearest = short_when(conv, slot["date"], slot["time"])
    return slot, f"{why}; {nearest} is the nearest. Say so briefly."


def is_late_notice(conv, booking: dict) -> bool:
    start = datetime.fromisoformat(f"{booking['date']}T{booking['time']}")
    notice = change_notice_hours(conv)
    return bool(notice) and start - dates.now(conv) < timedelta(hours=notice)


def late_notice_line(conv, booking: dict, moving: bool) -> str:
    """The deposit rule, when the consultation is inside the notice period."""
    if not is_late_notice(conv, booking):
        return ""
    then = ", and the new time needs a new deposit" if moving else ""
    hours_ = change_notice_hours(conv)
    return (
        f"This is inside {hours_} hours of the consultation. Before the question, "
        f"tell the caller in one sentence that the {deposit_dollars(conv)}-dollar deposit is kept "
        f"because the change is within {hours_} hours of the appointment{then}. "
        "Never waive it."
    )


# --- Readbacks --------------------------------------------------------------


def readback_changes(conv, key: str, fields: list[tuple[str, str]]) -> tuple[dict, str]:
    """{label: value} for what the caller hasn't heard yet, and the mode: "full" the
    first time, "changes" when some fields changed, "none" when nothing did."""
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    last = store.get(key)
    current = {name: value for name, value in fields if value}
    conv.state.readbacks = {**store, key: current}
    if last is None:
        return current, "full"
    changed = {
        name: value for name, value in current.items() if last.get(name) != value
    }
    return changed, ("changes" if changed else "none")


def readback_is_current(conv, key: str, fields: list[tuple[str, str]]) -> bool:
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    return store.get(key) == {name: value for name, value in fields if value}


def forget_readback(conv, key: str) -> None:
    store = dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}
    store.pop(key, None)
    conv.state.readbacks = store


# --- Confirmations ---------------------------------------------------------------


def ask_again(question: str, on_yes: str) -> str:
    """The caller hedged ("hmm", "I think so?") or asked something back, not a yes or an
    acknowledgement: the same question goes back word for word, so it isn't reworded into
    something that isn't a question, and nothing is written."""
    return (
        f'NOT DONE YET: no yes yet. Answer anything they asked, then ask "{question}?" word '
        f"for word and wait for their answer. {on_yes}"
    )


def ask_yes_no(question: str, also_changed: str = "", lead: str = "") -> str:
    """A write tool's confirmation: one short question naming the action and
    the item. The question is the readback; only a changed detail the question doesn't
    name (also_changed) or a required notice (lead) comes before it."""
    before = " ".join(
        x
        for x in (
            lead,
            f"Say only what else changed ({also_changed})." if also_changed else "",
        )
        if x
    )
    if before:
        return (
            f"{before} Then ask: '{question}?' End your reply with that question and "
            "wait for the answer."
        )
    return (
        f"Ask just this, with no readback before it: '{question}?' End your reply "
        "with that question and wait for the answer."
    )


def is_true(value) -> bool:
    return str(value or "").strip().lower() == "true"


# --- Existing consultations -------------------------------------------------


def upcoming(conv) -> list[dict]:
    client = idnv.customer(conv)
    if not client:
        return []
    return api_client.list_bookings(conv, client["id"])


def selected(conv) -> dict | None:
    wanted = conv.state.selected_booking_id
    return next((b for b in upcoming(conv) if b["id"] == wanted), None)


def select_for_task(conv, task: str) -> str:
    """Pick the consultation a move or cancel is about. One: selected. Several: the
    soonest is selected and the others are named. None: no dead end."""
    conv.state.selected_booking_id = ""
    listed = upcoming(conv)
    if not listed:
        conv.write_metric("NO_UPCOMING_CONSULTATION", task)
        conv.exit_flow()
        return (
            "There's no upcoming consultation under this name and number. Tell the caller that, "
            "and ask if they'd like to book one (if yes, call start_booking). If they're sure "
            "they have one, offer to take a message for the team (call start_message)."
        )
    conv.state.selected_booking_id = listed[0]["id"]
    if len(listed) == 1:
        return ""
    others = "; ".join(describe(conv, b) for b in listed[1:])
    return (
        f"The caller has {len(listed)} upcoming consultations. The question below is about the "
        f"soonest; mention they also have {others}. If they mean another one, call "
        "choose_consultation with its date."
    )


def found_from(conv) -> str:
    """How the caller was found, said once so they know why they weren't asked."""
    if idnv.state(conv).get("method") == "caller_id":
        return "Say you've found their booking from the number they're calling from. "
    return ""


def choose(conv, booking_date: str) -> dict | None:
    day = dates.iso(booking_date)
    matches = [b for b in upcoming(conv) if day and b["date"] == day.isoformat()]
    if len(matches) == 1:
        conv.state.selected_booking_id = matches[0]["id"]
        return matches[0]
    return None


# --- Call state -------------------------------------------------------------


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {idnv.state_line(conv)}",
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
