from _gen import *  # <AUTO GENERATED>
from functions import bookings, idnv


def readback_key(booking_id: str) -> str:
    return f"move:{booking_id}"


def pending(conv) -> dict | None:
    change = conv.state.move
    booking = bookings.selected(conv)
    if (
        not isinstance(change, dict)
        or not booking
        or change.get("booking_id") != booking["id"]
    ):
        return None
    return dict(change)


def _fresh(booking: dict) -> dict:
    return {
        "booking_id": booking["id"],
        "day": "",
        "time": [],
        "offer": None,
        "declined": [],
    }


def move_fields(conv, offer: dict | None) -> list[tuple[str, str]]:
    return [
        ("when", bookings.say_when(conv, offer["date"], offer["time"]) if offer else "")
    ]


def move_question(conv, booking: dict, offer: dict) -> str:
    """'Shall I move your men's cut with Theo to Tuesday the 10th at 9am'."""
    when = bookings.short_when(conv, offer["date"], offer["time"]).removeprefix("on ")
    return (
        f"Shall I move your {bookings.label(booking['service'])} with "
        f"{bookings.stylist_name(booking['stylist'])} to {when}"
    )


def move_state(conv) -> str:
    booking = bookings.selected(conv)
    change = pending(conv) or {}
    lines = ["Task: move a booking"]
    if booking:
        lines.append(f"Booking now: {bookings.describe(conv, booking)}")
    offer = change.get("offer")
    nxt = "Ask when they'd like to move it to."
    if offer:
        lines.append(
            f"Offered: {bookings.say_when(conv, offer['date'], offer['time'])}"
        )
        nxt = (
            "Wait for the answer to the move, or another day or time. A yes or an 'okay' is a yes. "
            "A hedge or a question back: answer it, then call move_booking with "
            "caller_confirmed='false' and ask the question it gives."
        )
    return bookings.call_state(conv, lines, nxt)


def move_intro(conv, booking: dict) -> str:
    """Start the move from the booking as the caller will hear it."""
    conv.state.move = _fresh(booking)
    return (
        f"{bookings.found_from(conv)}Tell the caller you've found {bookings.describe(conv, booking)}, "
        "in one short sentence. If they've already said when they'd like to move it to, call "
        "find_new_time with that now; otherwise ask when would suit them.\n\n"
        + move_state(conv)
    )


@func_description(
    "Find a new time for the booking being moved, with the same service and stylist: opening hours, free times and notice are checked here, and it gives you the question to ask. Call it whenever the caller says when they'd like it, or turns down the time you offered."
)
@func_parameter(
    "preferred_day",
    "The day they want as YYYY-MM-DD, worked out from the date guide ('next week': its Monday). If what they said could be more than one day, ask first. 'any' for no particular day or the soonest. Empty if not said.",
)
@func_parameter(
    "preferred_time",
    "The time they want: 'morning', 'afternoon', 'evening', a start time as 24-hour HH:MM (2pm is 14:00), 'after HH:MM' for that time or later ('from noon onward' = 'after 12:00'), or 'any'. Empty if not said.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the time you offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check what we have.", 3), ("One more moment.", 3)],
)
def find_new_time(
    conv: Conversation,
    flow: Flow,
    preferred_day: str,
    preferred_time: str,
    wants_different_time: str,
):
    if not idnv.is_verified(conv):
        return idnv.require(conv, "move_booking")
    booking = bookings.selected(conv)
    if not booking:
        return (
            "First find out which booking they want to move, then call choose_booking."
        )
    change = pending(conv) or _fresh(booking)

    day, wanted, error = bookings.when_wanted(conv, preferred_day, preferred_time)
    if error:
        return f"{error}\n\n{move_state(conv)}"
    if day is not None:
        change["day"] = day
    if wanted is not None:
        change["time"] = wanted
    if bookings.is_true(wants_different_time) and change["offer"]:
        offer = change["offer"]
        change["declined"] = change["declined"] + [
            f"{offer['date']} {offer['time']} {booking['stylist']}"
        ]
        if len(change["declined"]) >= bookings.MAX_REJECTED_OFFERS:
            conv.state.move = {**change, "offer": None}
            conv.exit_flow()
            return (
                "Say you're sorry none of the times suited; the booking stays as it is. Offer to "
                "take a message for the manager (call start_message if they want one)."
            )

    # The booking's own slot is never offered back as the new time.
    current = f"{booking['date']} {booking['time']} {booking['stylist']}"
    slot, note = bookings.find_slot(
        conv,
        booking["service"],
        booking["stylist"],
        change["day"],
        change["time"],
        first_color=bool(booking.get("first_color")),
        declined=change["declined"] + [current],
        ignore_id=booking["id"],
    )
    change["offer"] = slot
    conv.state.move = change
    if not slot:
        return f"{note} The booking is unchanged.\n\n{move_state(conv)}"

    key = readback_key(booking["id"])
    bookings.readback_changes(conv, key, move_fields(conv, slot))
    lead = " ".join(x for x in (note, bookings.late_notice_line(conv, booking)) if x)
    ask = bookings.ask_yes_no(move_question(conv, booking, slot), lead=lead)
    return (
        f"{ask} On a yes or an 'okay', call move_booking with caller_confirmed='true'."
        f"\n\n{move_state(conv)}"
    )
