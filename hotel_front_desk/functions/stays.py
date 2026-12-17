"""Stay rules, readbacks and the call-state block, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- the dates and times the model passes (YYYY-MM-DD, HH:MM), checked with functions/dates.py;
- the stay limits: 1 to 14 nights, up to 365 days ahead, room capacity;
- the free cancellation deadline (policy_cancellation_notice_hours before check-in time);
- the late checkout options (policy_late_checkout_*: noon free, 2pm for a fee by default;
  policy_weekend_late_checkout_latest, when set, caps Saturday and Sunday checkouts);
- which upcoming reservation the caller means;
- what the caller confirms before a write: one short question naming the action and
  the item (ask_yes_no), which details the caller has heard, so a later change is confirmed
  again (readback_changes); whether the caller said yes is the model's call;
- the CALL STATE block every tool response ends with.
"""

from datetime import date, datetime, time, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, hours, idnv, policy

# TEMPLATE: the hotel's booking limits, as the PMS enforces them. The times, fees and the
# cancellation notice are policy_* attributes (functions/policy.py).
MIN_NIGHTS = 1
MAX_NIGHTS = 14
MAX_DAYS_AHEAD = 365
WEEKEND_CHECKOUT_DAYS = (
    5,
    6,
)  # Saturday and Sunday: policy_weekend_late_checkout_latest


@func_description("[UTIL] Stay rules and readback helpers, not callable directly")
def stays(conv: Conversation):
    return "Stay helpers module."


def attr(conv, name: str) -> str:
    return str(getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


# --- Parsing what the model passes ------------------------------------------


def blank(text) -> bool:
    return str(text or "").strip().lower() in (
        "",
        "na",
        "n/a",
        "none",
        "-",
        "null",
        "unknown",
    )


def is_true(value) -> bool:
    return str(value or "").strip().lower() == "true"


def parse_count(value) -> int | None:
    """A whole number the model passed as digits ('2'); None if blank or anything else."""
    text = str(value or "").strip()
    return int(text) if text.isdigit() else None


ROOM_CHOICES = "king, double_queen, suite, or any"


def parse_room(value) -> str | None:
    """A room key, '' for no preference ('any' or blank), None for anything else."""
    text = str(value or "").strip().lower()
    if blank(text) or text == "any":
        return ""
    return text if text in api_client.ROOMS else None


def minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


# --- Saying things ----------------------------------------------------------


def say_date(conv, day: date) -> str:
    """'tomorrow, Thursday, October 22nd'; 'Friday, October 23rd' further ahead."""
    text = dates.say_date(conv, day)
    if day == dates.today(conv):
        return f"today, {text}"
    if day == dates.today(conv) + timedelta(days=1):
        return f"tomorrow, {text}"
    return text


def short_date(conv, day: date) -> str:
    """As briefly as a confirmation question needs: 'today', 'tomorrow', 'Friday the 23rd'
    within two weeks, else 'Friday, November 13th'."""
    return dates.short_date(conv, day)


def nights_word(n: int) -> str:
    return f"{n} night" if n == 1 else f"{n} nights"


def room_label(room: str) -> str:
    return api_client.ROOMS.get(room, {}).get("label", "room")


def dollars(amount: int) -> str:
    return f"${amount}"


# --- Reservations -----------------------------------------------------------


def cancel_deadline(conv, reservation: dict) -> datetime:
    """policy_cancellation_notice_hours before check-in time on the arrival day."""
    arrival = date.fromisoformat(reservation["arrival"])
    h, m = (int(x) for x in policy.check_in_time(conv).split(":"))
    check_in = datetime.combine(arrival, time(h, m))
    return check_in - timedelta(hours=policy.cancellation_notice_hours(conv))


def say_deadline(conv, reservation: dict) -> str:
    deadline = cancel_deadline(conv, reservation)
    return f"{say_date(conv, deadline.date())} at {hours.say_time(deadline.strftime('%H:%M'))}"


def free_to_cancel(conv, reservation: dict) -> bool:
    return dates.now(conv) < cancel_deadline(conv, reservation)


def late_cancel_cost(conv, first_night_rate: int) -> str:
    """What cancelling past the free deadline costs, from policy_late_cancellation_fee."""
    fee = policy.late_cancellation_fee(conv)
    if fee == "one night":
        return f"cancelling now would cost one night, ${first_night_rate} before taxes"
    if fee:
        return f"cancelling now would cost {fee}"
    return "cancelling now isn't free; you don't have the amount to hand, so never name one"


def reservation_total(conv, reservation: dict) -> tuple[list[int], int]:
    rates = api_client.nightly_rates(
        conv,
        reservation["room"],
        date.fromisoformat(reservation["arrival"]),
        reservation["nights"],
    )
    return rates, sum(rates)


def describe(conv, reservation: dict) -> str:
    """'the King arriving tomorrow, Saturday, October 31st, for 2 nights'."""
    arrival = date.fromisoformat(reservation["arrival"])
    return (
        f"the {room_label(reservation['room'])} arriving {say_date(conv, arrival)}, for "
        f"{nights_word(reservation['nights'])}"
    )


def short_describe(conv, reservation: dict) -> str:
    """'the King arriving tomorrow for 2 nights', for a confirmation question."""
    arrival = date.fromisoformat(reservation["arrival"])
    return (
        f"the {room_label(reservation['room'])} arriving {short_date(conv, arrival)} for "
        f"{nights_word(reservation['nights'])}"
    )


def upcoming(conv) -> list[dict]:
    guest = idnv.customer(conv)
    if not guest:
        return []
    return api_client.list_reservations(conv, guest["id"])


def selected(conv) -> dict | None:
    wanted = conv.state.selected_reservation_id
    return next((r for r in upcoming(conv) if r["id"] == wanted), None)


def select_for_task(conv, task: str) -> str:
    """Pick the reservation a check or cancel is about. One: selected. Several: the soonest is
    selected and the others are named. None: no dead end."""
    conv.state.selected_reservation_id = ""
    listed = upcoming(conv)
    if not listed:
        conv.write_metric("NO_UPCOMING_RESERVATION", task)
        conv.exit_flow()
        return (
            "There's no upcoming reservation under this name and number. Tell the caller that, "
            "and ask if they'd like a price for a new stay (if yes, call start_booking). If "
            "they're sure they have one, offer to take a message for the front desk (call "
            "start_message)."
        )
    conv.state.selected_reservation_id = listed[0]["id"]
    if len(listed) == 1:
        return ""
    others = "; ".join(describe(conv, r) for r in listed[1:])
    return (
        f"The caller has {len(listed)} upcoming reservations. What follows is about the soonest; "
        f"mention they also have {others}. If they mean another one, call choose_reservation "
        "with its arrival date."
    )


def found_from(conv) -> str:
    """How the caller was found, said once so they know why they weren't asked."""
    if idnv.state(conv).get("method") == "caller_id":
        return (
            "Say you've found their reservation from the number they're calling from. "
        )
    return ""


def choose(conv, arrival_date: str) -> dict | None:
    day = dates.iso(arrival_date)
    matches = [r for r in upcoming(conv) if day and r["arrival"] == day.isoformat()]
    if len(matches) == 1:
        conv.state.selected_reservation_id = matches[0]["id"]
        return matches[0]
    return None


# --- Stays in house -----------------------------------------------------------


def stay_in_house(conv) -> dict | None:
    guest = idnv.customer(conv)
    if not guest:
        return None
    return api_client.current_stay(conv, guest["id"])


def room_matches(stay: dict, room_number) -> bool:
    """The room number said is the stay's. The mock's demo stay has no room number on file
    (lenient until go-live): any room number the caller gives is theirs."""
    said = idnv.digits_of(room_number)
    if not stay["room_number"]:
        return bool(said)
    return said == stay["room_number"]


# --- Readbacks --------------------------------------------------------------


def readback_changes(conv, key: str, fields: list[tuple[str, str]]) -> tuple[dict, str]:
    """{label: value} for what the caller hasn't heard yet, and the mode: "full" the first
    time, "changes" when some fields changed, "none" when nothing did."""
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


# --- Confirmations -------------------------------------------------------------


def ask_again(question: str, on_yes: str, tool: str) -> str:
    """The caller hedged ("hmm", "I think so?") or asked something back, so there's no yes
    yet: give the same question back, word for word, and write nothing. An acknowledgement
    ("okay", "sure") to the question is a yes and never comes here."""
    return (
        f'NOT DONE YET: no clear yes yet. Ask "{question}?" if you haven\'t yet this turn, then '
        f"wait for their answer. Don't call {tool} again until they've answered. {on_yes}"
    )


def ask_yes_no(question: str, changed: str = "", lead: str = "") -> str:
    """A write tool's confirmation: one short question naming the action and the
    item. The question is the readback; only what changed since the caller last heard it
    (changed) or a required notice (lead) comes before it."""
    before = " ".join(
        x for x in (lead, f"Say only what changed ({changed})." if changed else "") if x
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


# ID&V wording: idnv's generic lines, as a hotel says them.
CALLER_ID_QUESTION = "Is the number you're calling from the one on your reservation?"


def idnv_wording(say: str) -> str:
    """idnv's 'account' wording, as a hotel says it."""
    return (
        say.replace("on their account", "the reservation is under")
        .replace("on your account", "on your reservation")
        .replace("the account", "the reservation")
    )


# --- Call state -------------------------------------------------------------


def call_state(conv, task_lines: list[str], next_line: str) -> str:
    lines = [
        "CALL STATE (this replaces any earlier copy; never read it aloud)",
        f"- {idnv.state_line(conv)}",
    ]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
