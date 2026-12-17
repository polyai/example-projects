from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, moves


@func_description(
    "The caller is planning a move and wants a price, a survey (in-home or video), or both. Call it as soon as that's clear, even if they're also giving details; then pass the details to the move and survey tools."
)
@func_parameter(
    "survey_type",
    "'none' unless the caller has asked in so many words for a survey or an estimator visit; a question about price is 'none'. If they asked for one: 'in_home' or 'video' if they said which, otherwise 'either'.",
)
@func_parameter(
    "survey_date",
    "The day they asked for the survey as YYYY-MM-DD (use the date guide); never the move date. Empty if not said.",
)
@func_parameter(
    "survey_time",
    "The survey time: morning, afternoon, evening or any; or a specific time as HH:MM 24-hour (1pm is 13:00). Empty if not said.",
)
def start_quote(
    conv: Conversation, survey_type: str, survey_date: str, survey_time: str
):
    conv.write_metric("PRIMARY_INTENT", "QUOTE_AND_SURVEY")
    off = connector_flows.gate(conv, "quote_and_survey")
    if off is not None:
        return off
    req = moves.request(conv)
    asked = str(survey_type or "").strip().lower()
    if asked not in ("none", "either", *moves.SURVEY_TYPES):
        return (
            "survey_type must be one of: none, in_home, video, either. Call start_quote again "
            "with one."
        )
    problem = moves.take_when(conv, moves.new_request(), survey_date, survey_time)
    if problem:
        return problem
    kind = asked if asked in moves.SURVEY_TYPES else ""
    wants = asked != "none"
    if conv.current_flow == "quote_and_survey" and not req["booked"]:
        if wants and not req["wants_survey"]:
            req["wants_survey"] = True
            req["survey_type"] = kind or req["survey_type"]
            moves.take_when(conv, req, survey_date, survey_time)
            return moves.offer_next(conv, req)
        return "You're already on this move; carry on with the move and survey tools."
    conv.goto_flow("quote_and_survey")
    if req["booked"]:
        req["offer"] = None
        moves.save(conv, req)
        return (
            f"They already have a survey booked for {moves.say_slot(conv, req['booked'])}. If they "
            "want a different day or time, call find_survey_slot with it now; the new booking "
            f"replaces the old one.\n\n{moves.request_state(conv)}"
        )
    req = moves.new_request(wants_survey=wants)
    req["survey_type"] = kind
    moves.take_when(conv, req, survey_date, survey_time)
    moves.save(conv, req)
    return (
        "Help the caller with a price for their move and, if they want, a survey. If they've "
        "already said where from or to, the move date, the home size or stairs, call update_move "
        "with it now; anything heavy or unusual (a piano, a safe, a pool table, a hot tub), call "
        "update_items; their name, street address or number, call update_contact; a survey kind "
        "or day, call find_survey_slot. Do all of that before you reply. Otherwise ask where "
        "they're moving from and to. Prices come only from the tools.\n\n"
        f"{moves.request_state(conv)}"
    )
