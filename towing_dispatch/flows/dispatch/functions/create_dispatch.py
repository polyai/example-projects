import functions.safety as safety_lines
from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, jobs
from functions.handoff import to_dispatcher


@func_description(
    "Log the roadside job for the dispatch team, once the caller has said yes to the question. Logs exactly what the caller heard; if anything changed since, it asks again first."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, logging that now.", 3), ("Just a moment.", 3)],
)
def create_dispatch(conv: Conversation, flow: Flow, caller_confirmed: str):
    j = jobs.job(conv)
    if j["logged"]:
        return (
            f"Job {jobs.say_reference(j['logged']['ref'])} is already logged; don't log it again. "
            "Ask if there's anything else."
        )
    if jobs.blocked(conv, j) or jobs.missing(j):
        return f"NOT LOGGED. {jobs.offer_next(conv, j)}"
    q = jobs.question(conv, j)
    if not confirm.readback_is_current(conv, jobs.READBACK_KEY, jobs.fields(conv, j)):
        return jobs.offer_next(conv, j)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, jobs.ON_YES)

    is_urgent = jobs.urgent(j)
    try:
        ref = api_client.log_job(
            conv,
            {
                "service": j["service"],
                "urgent": is_urgent,
                "safety": j["safety"] or "none",
                "location": j["location"],
                "location_type": j["location_type"],
                "city": j["city"],
                "vehicle": j["vehicle"],
                "vehicle_type": j["vehicle_type"],
                "destination": j["destination"],
                "miles": j["miles"],
                "price": jobs.price(conv, j),
                "name": j["name"],
                "phone": j["phone"],
            },
        )
    except Exception:
        conv.log.error("log_job failed", exc_info=True)
        return to_dispatcher(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't log that just now. Let me put you through to our dispatcher. "
            "One moment please.",
        )
    j["logged"] = {"ref": ref}
    jobs.save(conv, j)
    confirm.forget_readback(conv, jobs.READBACK_KEY)
    conv.write_metric("JOB_LOGGED", j["service"])
    if is_urgent:
        conv.write_metric("URGENT_JOB_LOGGED", j["service"])
    conv.exit_flow()
    flagged = "flagged as urgent" if is_urgent else "flagged"
    said = f"Your job number is {jobs.say_reference(ref)}. It's logged and {flagged} for our dispatch team."
    if jobs.CONNECTED:
        said += " The driver calls when they're close."
        content = "Don't repeat the location."
    else:
        content = (
            f"It's a demo record. Don't repeat the location. {jobs.NOT_ANSWERED} If they ask "
            "when someone will come, say you can't give an arrival time, and that the job is with "
            "our dispatch team."
        )
    reminder = safety_lines.reminder(conv)
    if reminder:
        said += f" {reminder}"
    return f'LOGGED: job {ref}. Say: "{said}" Then ask if there\'s anything else. {content}'
