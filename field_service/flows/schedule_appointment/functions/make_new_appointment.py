from _gen import *  # <AUTO GENERATED>
from flows.schedule_appointment.functions.update_visit_request import (
    LOOKUP_KEY,
    READBACK_KEY,
    booking_fields,
    booking_readback,
    check_open,
    first_readback,
    missing_detail,
    request_state,
    visit_request,
)
from functions import api_client, connector_flows, idnv, policy, visits
from functions.handoff import required_handoff as handoff


def done_line(conv, appt: dict, indoor: bool) -> str:
    """The booked line: what was booked, the someone-home sentence for an indoor visit, then an
    offer of more help."""
    now = visits.words_now(conv)
    line = (
        f"Lovely, you're all booked for {visits.short_day(appt['date'], now)}, with the "
        f"technician arriving {visits.between(appt)}."
    )
    home = visits.home_line(conv)
    if indoor and home:
        line += f" {home}"
    return f"{line} Is there anything else I can help with?"


def cost_line(conv) -> str:
    """What to say if they ask the cost at the readback: the call-out fee from
    policy_callout_fee ("There's no call-out fee." when it's blank). Never a sample or a guess."""
    return (
        f" If they ask what it costs, say only this, then ask again whether to book it: "
        f'"{policy.callout_line(conv)}"'
    )


@func_description(
    "Book chosen window: first false gets readback without booking; true only after agreement to that question."
)
@func_parameter("visit_date", "Chosen YYYY-MM-DD from find_visit_time.")
@func_parameter(
    "window_start", "Chosen window start, 24-hour HH:MM, as find_visit_time listed it."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure', 'sounds good' or 'go on' to that question is agreement; an answer to something else, a question back or real hesitation is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Booking that in for you now.", 3), ("Nearly there.", 3)],
)
def make_new_appointment(
    conv: Conversation,
    flow: Flow,
    visit_date: str,
    window_start: str,
    caller_confirmed: str,
):
    refusal = check_open(conv)
    if refusal:
        return refusal
    req = visit_request(conv)
    missing = missing_detail(req)
    if missing:
        return f'NOT BOOKED: first ask: "{missing}"\n\n{request_state(conv)}'
    problem = visits.window_problem(visit_date, window_start, "find_visit_time")
    if problem:
        return f"NOT BOOKED. {problem}\n\n{request_state(conv)}"
    window = visits.chosen_window(conv, LOOKUP_KEY, visit_date, window_start)
    if not window:
        return (
            f"NOT BOOKED: {visit_date} {window_start} isn't one of the windows you looked up. "
            "Call find_visit_time with the day they want, then offer only what it returns."
            f"\n\n{request_state(conv)}"
        )

    fields = booking_fields(conv, req, window)
    question = booking_readback(conv, req, window)
    if not visits.readback_is_current(conv, READBACK_KEY, fields):
        heard_before = bool(visits.heard(conv, READBACK_KEY))
        changed, _ = visits.readback_text(conv, READBACK_KEY, fields)
        if heard_before:
            say = booking_readback(conv, req, window, only=changed)
            lead = "Say only what changed"
        else:
            say = first_readback(conv, req, window)
            lead = "Say this"
        visits.mark_question(conv, READBACK_KEY, say)
        cost = cost_line(conv)
        return (
            f'NOT BOOKED YET. {lead}, word for word, then wait for the answer: "{say}"{cost}'
            f"\n\n{request_state(conv)}"
        )
    if str(caller_confirmed).strip().lower() != "true":
        return visits.ask_again(conv, READBACK_KEY, question)

    customer = idnv.customer(conv)
    if not customer:
        return connector_flows.gate(conv, "schedule_appointment")
    if not api_client.window_is_open(conv, window):
        visits.forget_readback(conv, READBACK_KEY)
        found = visits.lookup(conv, LOOKUP_KEY, window["date"])
        return visits.taken_text(conv, found, window, "NOT BOOKED")
    try:
        appt = api_client.create_appointment(
            conv,
            customer["id"],
            window,
            {
                "service_type": req["service_type"],
                "issue": visits.heard(conv, READBACK_KEY).get("problem", req["issue"]),
                "location": req["location"],
                "indoor": req["indoor"],
                "notes": req["notes"],
            },
        )
    except Exception:
        conv.log.error("create_appointment failed", exc_info=True)
        return handoff(
            conv,
            "SCHEDULE_APPOINTMENT_FAIL",
            "I'm sorry, I couldn't book that just now. Let me put you through to the team, who "
            "can. One moment, please.",
            "CUSTOMER_CARE",
        )

    conv.state.booked_appointment_id = appt["id"]
    conv.state.see_you_date = appt["date"]
    conv.state.task = ""
    conv.write_metric("MAKE_APPOINTMENT_FLOW_SUCCESSFUL")
    visits.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    return visits.say_then_wait("BOOKED", done_line(conv, appt, bool(req["indoor"])))
