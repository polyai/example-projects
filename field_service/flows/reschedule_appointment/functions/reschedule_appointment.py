from _gen import *  # <AUTO GENERATED>
from flows.reschedule_appointment.functions.find_new_time import (
    LOOKUP_KEY,
    READBACK_KEY,
    move_fields,
    move_question,
    move_state,
)
from functions import api_client, connector_flows, idnv, visits
from functions.handoff import required_handoff as handoff


def done_line(conv, window: dict) -> str:
    """Where the visit moved to, then an offer of more help. No reminder sentence."""
    day = visits.short_day(window["date"], visits.words_now(conv))
    return (
        f"I've moved your visit to {day}, with the technician arriving {visits.between(window)}. "
        "Is there anything else I can help with?"
    )


@func_description(
    "Move to chosen window: first false gets readback without changes; true only after agreement to that question."
)
@func_parameter("visit_date", "Chosen YYYY-MM-DD from find_new_time.")
@func_parameter(
    "window_start", "Chosen window start, 24-hour HH:MM, as find_new_time listed it."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure', 'sounds good' or 'go on' to that question is agreement; an answer to something else, a question back or real hesitation is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Moving that for you now.", 3), ("Nearly there.", 3)],
)
def reschedule_appointment(
    conv: Conversation,
    flow: Flow,
    visit_date: str,
    window_start: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv):
        return connector_flows.gate(conv, "reschedule_appointment")
    visit = visits.selected_visit(conv)
    if not visit:
        return f"First find out which visit they want to move.\n\n{move_state(conv)}"
    problem = visits.window_problem(visit_date, window_start, "find_new_time")
    if problem:
        return f"NOT MOVED. {problem}\n\n{move_state(conv)}"
    window = visits.chosen_window(conv, LOOKUP_KEY, visit_date, window_start)
    if not window:
        return (
            f"NOT MOVED: {visit_date} {window_start} isn't one of the windows you looked up. Call "
            f"find_new_time with the day they want, then offer only what it returns.\n\n{move_state(conv)}"
        )
    if visits.window_key(window) == visits.window_key(visit):
        return (
            "NOT MOVED: that's when the visit already is. Say so, and ask what day would work "
            f"better for them.\n\n{move_state(conv)}"
        )

    fields = move_fields(conv, window)
    question = move_question(conv, window)
    if not visits.readback_is_current(conv, READBACK_KEY, fields):
        visits.readback_text(conv, READBACK_KEY, fields)
        say = question
        visits.mark_question(conv, READBACK_KEY, say)
        return (
            f'NOT MOVED YET. Say this, word for word, then wait for the answer: "{say}"\n\n'
            + move_state(conv)
        )
    if str(caller_confirmed).strip().lower() != "true":
        return visits.ask_again(conv, READBACK_KEY, question)
    if not api_client.window_is_open(conv, window):
        visits.forget_readback(conv, READBACK_KEY)
        found = visits.lookup(conv, LOOKUP_KEY, window["date"])
        return visits.taken_text(conv, found, window, "NOT MOVED")

    try:
        api_client.move_appointment(conv, visit["id"], window)
    except Exception:
        conv.log.error("move_appointment failed", exc_info=True)
        return handoff(
            conv,
            "RESCHEDULE_APPOINTMENT_FAIL",
            "I'm sorry, I couldn't move that visit just now. Let me put you through to the team, "
            "who can. One moment, please.",
            "CUSTOMER_CARE",
        )

    conv.write_metric("MODIFY_APPOINTMENT_FLOW_SUCCESSFUL")
    conv.state.see_you_date = window["date"]
    conv.state.selected_appointment_id = ""
    conv.state.task = ""
    visits.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    return visits.say_then_wait("MOVED", done_line(conv, window))
