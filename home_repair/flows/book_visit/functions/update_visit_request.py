from _gen import *  # <AUTO GENERATED>
from functions import dates, trades, urgent, visits
from functions.handoff import transfer


def _emergency(conv, req: dict) -> str:
    """No heat or no cooling with someone at risk: the safety step, then the urgent report."""
    kind = req["need"]
    rep = urgent.new_report(kind)
    rep["name"], rep["address"] = req["name"], req["address"]
    rep["phone"], rep["phone_from_caller_id"] = (
        req["phone"],
        req["phone_from_caller_id"],
    )
    rep["details"] = req["problem"]
    urgent.save(conv, rep)
    conv.write_metric("URGENCY", "emergency")
    conv.goto_flow("urgent_report")
    return (
        f"EMERGENCY. {urgent.first_reply(conv, kind)} The booking carries on after the report.\n\n"
        f"{urgent.report_state(conv)}"
    )


@func_description(
    "Save what the visit is for and the details that decide when it can be: the need, the trade, the indoor temperature and who is home (for no heat or no cooling), the ZIP code, and the kind of visit when a tool asks them to choose one. The day and time that suits go to find_visit_window. Call it whenever the caller gives or changes any of these. It checks we do that work, decides the urgency, says what to ask next, and offers a window once it can."
)
@func_parameter(
    "need",
    "What the visit is for: no_heat (the heating isn't keeping the house warm), no_cooling (the AC isn't keeping it cool), no_hot_water, repair (anything else that's broken, leaking, blocked, tripping or not working), or estimate (a quote for new work or a replacement). Empty if not said.",
)
@func_parameter(
    "trade",
    "hvac (heating, cooling, furnace, AC, heat pump), plumbing (pipes, drains, toilets, taps, water heaters), electrical (power, breakers, outlets, switches, lights, panels), or other (any other kind of work, e.g. roofing). Empty if not clear yet.",
)
@func_parameter(
    "indoor_temp_f",
    "Roughly how warm or cold it is inside the house, in whole degrees Fahrenheit as digits, e.g. '62'. 'unknown' when the caller says they don't know or aren't sure. Empty if not said.",
)
@func_parameter(
    "at_risk_person",
    "'yes' if a baby, someone 65 or older, or someone unwell is at home; 'no' if not. Empty if not said.",
)
@func_parameter("zip_code", "The home's five-digit ZIP code. Empty if not given.")
@func_parameter(
    "visit_type",
    "Only once a tool has listed the kinds of visit to choose from: the one the caller chose, as its title from that list or its length as they said it ('30 min meeting', '30 minutes'). Empty otherwise.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("Let me see what we have.", 3),
        ("One more moment.", 3),
        ("Still checking.", 3),
    ],
)
def update_visit_request(
    conv: Conversation,
    flow: Flow,
    need: str,
    trade: str,
    indoor_temp_f: str,
    at_risk_person: str,
    zip_code: str,
    visit_type: str,
):
    req = visits.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "This visit is already booked; don't change it here. If they want a different day "
            "or time, call find_visit_window with it."
        )
    before = (
        req["need"],
        req["trade"],
        req["zip"],
        visits.urgency(req),
        req["preferred_day"],
        req["time_of_day"],
        visits.visit_type_id(req),
    )
    # Acted on below, once the other fields are saved and an emergency has been checked.
    retry = visits.take_visit_type(req, visit_type)
    wanted, said_trade, risk = (
        "" if dates.blank(v) else str(v).strip().lower()
        for v in (need, trade, at_risk_person)
    )
    error = ""
    if wanted and wanted not in visits.NEEDS:
        error = f"need must be one of {', '.join(visits.NEEDS)}."
    elif said_trade and said_trade not in (*trades.TRADES, "other"):
        error = f"trade must be one of {', '.join(trades.TRADES)} or other."
    elif risk and risk not in ("yes", "no"):
        error = "at_risk_person must be 'yes' or 'no'."
    if error:
        return (
            f"{error} Pick the value that fits what the caller said, or ask them if it isn't "
            f"clear, then call again.\n\n{visits.request_state(conv)}"
        )
    error = visits.take_temp(req, indoor_temp_f)
    if error:
        return f"{error}\n\n{visits.request_state(conv)}"
    if wanted:
        req["need"] = wanted
    if said_trade:
        # 'other' (a trade we don't book) is kept as itself, so it books nothing.
        req["trade"] = said_trade
    if not req["trade"] and req["need"] in visits.NEED_TRADE:
        req["trade"] = visits.NEED_TRADE[req["need"]]
    if risk:
        req["at_risk"] = risk == "yes"
    if str(zip_code or "").strip() and not dates.blank(zip_code):
        ok, digits = visits.zip_in_area(conv, zip_code)
        if len(digits) != 5:
            visits.save(conv, req)
            also = f" {retry}" if retry else ""
            return (
                "That isn't a five-digit ZIP code. Ask for the ZIP code again, then call "
                f"update_visit_request with it.{also}\n\n{visits.request_state(conv)}"
            )
        req["zip"], req["zip_ok"] = digits, ok

    level = visits.urgency(req)
    if level == "emergency" and not req["urgent_reported"]:
        visits.save(conv, req)
        return _emergency(conv, req)
    if visits.visit_type_not_captured(req):
        visits.save(conv, req)
        conv.write_metric("BOOKING_VISIT_TYPE_NOT_CAPTURED")
        return transfer(
            conv,
            "BOOKING_VISIT_TYPE_NOT_CAPTURED",
            "Sorry, I'm not sure which kind of visit to book. Let me put you through to the "
            "office. One moment please.",
        )
    if retry:
        visits.save(conv, req)
        return f"{retry}\n\n{visits.request_state(conv)}"
    changed = before != (
        req["need"],
        req["trade"],
        req["zip"],
        level,
        req["preferred_day"],
        req["time_of_day"],
        visits.visit_type_id(req),
    )
    lead = ""
    if level == "priority" and before[3] != "priority":
        lead = "Urgency is priority: the earliest window can be today. "
    result = visits.offer_next(conv, req, new_window=changed and bool(req["offer"]))
    return lead + result if isinstance(result, str) else result
