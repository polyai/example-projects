from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.route_booking_phase import _advance_booking_phase
from functions.cross_sell_utils import (
    SISTER_RESTAURANT_STEP,
    _switch_back_to_original,
    all_sites_declined_utterance,
    handle_cross_sell_or_fully_booked,
    leave_booking,
    site_key,
)
from functions.utterances import get_utterance

ANOTHER_DAY = "another day"
ALREADY_HANDLED = (
    "Already handled: that refusal has been dealt with, so this call changed nothing. "
    "Do not call alternative_rejected again for it."
)


def declined_line(line: str, repeat: bool = False) -> str:
    """Nothing left to offer on this date: the other-day question, as data."""
    on_no = f'If they say no, call alternative_rejected with rejected "{ANOTHER_DAY}".'
    if repeat:
        return (
            f'{ALREADY_HANDLED} Say: "{line}" if you haven\'t yet, then wait for their answer. '
            f"{on_no}"
        )
    return (
        f'NOTHING ELSE ON THIS DATE: no booking made. Say: "{line}" Then wait for their answer. '
        f"{on_no}"
    )


# Starts after a second so a bare "no" with nothing left to check doesn't hear "let me check".
@func_description("Caller rejects all offered times, experiences or sister sites.")
@func_parameter(
    "rejected",
    'What the caller turned down: the restaurant whose times or experiences you offered, by the name you used; "another day" if they said no to checking another day.',
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=5,
    delay_responses=[
        ("$delay_control_availability_1", 4),
        ("$delay_control_availability_2", 3),
        ("$delay_control_availability_3", 3),
    ],
)
def alternative_rejected(conv: Conversation, flow: Flow, rejected: str):
    # Advance once per distinct refusal: the same refusal passed again (a repeated call)
    # would otherwise drain every sister site.
    key = site_key(rejected)
    declined_utterance = conv.state.get("alternatives_declined_utterance")
    if key == ANOTHER_DAY and not declined_utterance:
        # A no to another day before that question is asked must not make the real answer
        # to it look like a repeat.
        key = f"{ANOTHER_DAY} (not asked)"
    done = conv.state.get("alternatives_rejected")
    done = list(done) if isinstance(done, list) else []
    if key in done:
        conv.log.info("alternative_rejected_repeat")
        if declined_utterance:
            return declined_line(declined_utterance, repeat=True)
        return (
            f"{ALREADY_HANDLED} If you haven't presented it yet, do it now; if the caller has "
            "turned that down too, call alternative_rejected with rejected naming it. "
            + (
                conv.state.get("alternatives_advanced_prompt")
                or "Present the option you moved on to."
            )
        )
    conv.state.alternatives_rejected = [*done, key]
    conv.state.held_slot_dropped = True
    if declined_utterance:
        # They were asked about another day and said no: nothing is left to offer.
        conv.state.alternatives_declined_utterance = None
        leave_booking(conv)
        conv.exit_flow()
        return "Ask if there's anything else you can help them with."

    cross_sell = handle_cross_sell_or_fully_booked(
        conv, reason="has nothing else that works for you"
    )
    if cross_sell["step"] == SISTER_RESTAURANT_STEP:
        conv.state.alternatives_declined_utterance = None
        conv.state.alternatives_advanced_prompt = cross_sell["prompt"]
        _advance_booking_phase(conv, flow)
        return cross_sell["prompt"]

    # Nothing left on this date: offer another day as a set line (an instruction read "no" as goodbye).
    # Another day is offered at the sister they asked for; one only offered to them is dropped.
    if not conv.state.get("cross_sell_asked_site"):
        _switch_back_to_original(conv)
    if cross_sell["step"]:
        utterance = all_sites_declined_utterance(conv)
    else:
        utterance = get_utterance(conv, "NO_OTHER_OPTIONS")
    conv.state.alternatives_declined_utterance = utterance
    return declined_line(utterance)
