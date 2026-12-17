"""Moving and cancelling a consultation: the pending change, the questions, the call state.

Shared by the entry steps, choose_consultation and the Reschedule and Cancel tools, so
tools never import from a flow's function step.
"""

from _gen import *  # <AUTO GENERATED>
from functions import consultations

CANCEL_PREFIX = "cancel:"


@func_description("[UTIL] Move and cancel helpers, not callable directly")
def changes(conv: Conversation):
    return "Move and cancel helpers module."


# --- Move -------------------------------------------------------------------


def move_key(booking_id: str) -> str:
    return f"move:{booking_id}"


def pending(conv) -> dict | None:
    change = conv.state.reschedule
    booking = consultations.selected(conv)
    if (
        not isinstance(change, dict)
        or not booking
        or change.get("booking_id") != booking["id"]
    ):
        return None
    return dict(change)


def new_change(booking: dict) -> dict:
    return {
        "booking_id": booking["id"],
        "date_from": "",
        "date_to": "",
        "part": "",
        "time": "",
        "offer": None,
        "declined": [],
    }


def move_fields(conv, offer: dict | None) -> list[tuple[str, str]]:
    return [
        (
            "when",
            consultations.say_when(conv, offer["date"], offer["time"]) if offer else "",
        )
    ]


def move_question(conv, booking: dict, offer: dict) -> str:
    """'Shall I move your skin consultation to Tuesday the 3rd at 3pm'."""
    when = consultations.short_when(conv, offer["date"], offer["time"])
    return f"Shall I move your {consultations.label(booking['consultation_type'])} to {when}"


def reschedule_state(conv) -> str:
    booking = consultations.selected(conv)
    change = pending(conv) or {}
    lines = ["Task: move a consultation"]
    if booking:
        lines.append(f"Consultation now: {consultations.describe(conv, booking)}")
    offer = change.get("offer")
    nxt = "Ask when they'd like to move it to."
    if offer:
        lines.append(
            f"Offered: {consultations.say_when(conv, offer['date'], offer['time'])}"
        )
        nxt = (
            "Wait for the answer to the move, or another day or time. A yes or an 'okay' is a yes. "
            "A hedge or a question back: answer it, then call reschedule_consultation with "
            "caller_confirmed='false' and ask the question it gives."
        )
    return consultations.call_state(conv, lines, nxt)


def reschedule_intro(conv, booking: dict) -> str:
    """Start the move from the consultation as the caller will hear it."""
    conv.state.reschedule = new_change(booking)
    return (
        f"{consultations.found_from(conv)}Tell the caller you've found "
        f"{consultations.describe(conv, booking)}, in one short sentence. If they've already said "
        "when they'd like to move it to, call find_new_time with that now; otherwise ask when "
        "would suit them.\n\n" + reschedule_state(conv)
    )


# --- Cancel -----------------------------------------------------------------


def cancel_fields(conv, booking: dict) -> list[tuple[str, str]]:
    return [("booking", consultations.describe(conv, booking))]


def cancel_question_text(conv, booking: dict) -> str:
    """'Shall I cancel your skin consultation on Friday the 16th at 3pm'."""
    when = consultations.on_when(
        consultations.short_when(conv, booking["date"], booking["time"])
    )
    return f"Shall I cancel your {consultations.label(booking['consultation_type'])} {when}"


def cancel_state(conv, booking: dict) -> str:
    return consultations.call_state(
        conv,
        [
            "Task: cancel a consultation",
            f"Consultation: {consultations.describe(conv, booking)}",
        ],
        "Wait for the answer to cancelling it. A yes or an 'okay' is a yes. A hedge or a question "
        "back: answer it, then call cancel_consultation with caller_confirmed='false' and ask the "
        "question it gives.",
    )


def cancel_question(conv, booking: dict) -> str:
    """Record the readback and give the question, led by the deposit rule when
    the consultation is less than 24 hours away."""
    key = CANCEL_PREFIX + booking["id"]
    consultations.readback_changes(conv, key, cancel_fields(conv, booking))
    lead = consultations.late_notice_line(conv, booking, moving=False)
    ask = consultations.ask_yes_no(cancel_question_text(conv, booking), lead=lead)
    return (
        f"{ask} On a yes or an 'okay', call cancel_consultation with caller_confirmed='true'.\n\n"
        + cancel_state(conv, booking)
    )
