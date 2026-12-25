from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_csat_enabled
from functions.utterances import get_utterance


@func_description(
    "Silently play goodbye on goodbye or no to the latest further-help question. No to a later task offer answers that offer, never ends the call."
)
def end_call(conv: Conversation):
    # The table they picked is neither booked nor dropped. Asked once, and again only if the
    # booking moves on, so a caller who still wants to go is never kept on the line.
    if conv.state.get("res_token") and not conv.state.get("held_slot_dropped"):
        conv.state.held_slot_dropped = True
        enter = (
            "" if conv.current_flow == "make_booking" else "start_make_booking, then "
        )
        return (
            "NOT ENDED: the table they picked isn't booked. "
            'Ask: "Just so you know, that table isn\'t booked yet. Would you like me to book it?" '
            f'and wait for their answer. If yes, call {enter}route_booking_phase with phase "next". '
            "If no, call end_call."
        )
    # Ask the satisfaction question once per call: a second goodbye (after a follow-up,
    # or a goodbye said during the question itself) just ends the call.
    if not get_csat_enabled(conv) or conv.state.csat_offered:
        return {"utterance": get_utterance(conv, "CSAT_GOODBYE"), "hangup": True}
    conv.state.csat_offered = True
    conv.write_metric("CSAT_OFFERED", write_once=False)
    conv.goto_flow("csat")
