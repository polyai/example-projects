from _gen import *  # <AUTO GENERATED>
from functions import moves


@func_description(
    "The caller wants a survey: save the kind and when suits, and get the slot to offer, or the next one after the slot they turned down. Call it whenever they ask for a survey, or say or change the kind, day or time, or say no to the slot offered."
)
@func_parameter(
    "survey_type", "'in_home' or 'video' if the caller said which. Empty if not said."
)
@func_parameter(
    "date",
    "The day they asked for the survey as YYYY-MM-DD (use the date guide); never the move date. Empty if not said.",
)
@func_parameter(
    "time",
    "The survey time: morning, afternoon, evening or any; or a specific time as HH:MM 24-hour (2pm is 14:00). Empty if not said.",
)
@func_parameter(
    "earliest",
    "'true' when the caller wants the soonest slot or any day suits; otherwise 'false'.",
)
@func_parameter(
    "wants_different_time",
    "'true' only when the caller turned down the slot you offered without saying what they want instead. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me see what we have.", 3), ("One more moment.", 3)],
)
def find_survey_slot(
    conv: Conversation,
    flow: Flow,
    survey_type: str,
    date: str,
    time: str,
    earliest: str,
    wants_different_time: str,
):
    req = moves.request(conv)
    before = (req["preferred_day"], req["preferred_time"], moves.survey_type(req))
    req["wants_survey"] = True
    lead = ""
    kind = moves.norm_survey_type(survey_type)
    if kind is None:
        return "survey_type must be 'in_home', 'video' or empty. Call find_survey_slot again."
    if kind == "in_home" and req["from_city"] and not moves.origin_local(req):
        kind = "video"
        lead = "In-home surveys are only for homes in our local area; say so briefly."
    if kind:
        req["survey_type"] = kind
    problem = moves.take_when(conv, req, date, time, moves.confirm.is_true(earliest))
    if problem:
        return f"{problem}\n\n{moves.request_state(conv)}"
    rejected = str(wants_different_time or "").strip().lower() == "true"
    changed = before != (
        req["preferred_day"],
        req["preferred_time"],
        moves.survey_type(req),
    )
    after = req["offer"] if rejected and req["offer"] and not changed else None
    if req["booked"] and not req["offer"] and not changed and not rejected:
        moves.save(conv, req)
        return (
            "Nothing changed: the survey is already booked for that. Ask if there's anything "
            f"else.\n\n{moves.request_state(conv)}"
        )
    return moves.offer_next(
        conv, req, new_slot=changed or rejected, after=after, lead=lead
    )
