from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, dates, homes, policy

ASK_PLAN = "a studio, a one-bedroom, a two-bedroom or a three-bedroom"


@func_description(
    "Check the floor plan's size, rent range and how many homes are free. A caller looking for a home: ask the size of home, then when they hope to move. Call it as soon as you know the size of home the caller wants, and again when they give or change the size or the move-in date."
)
@func_parameter(
    "floor_plan", "Exactly one of: studio, one_bedroom, two_bedroom, three_bedroom."
)
@func_parameter(
    "move_in_date",
    "The move-in date as YYYY-MM-DD, worked out from the date guide ('December first' is the next December 1st). If what they said could be more than one day, ask first. Empty if not said.",
)
def check_availability(conv: Conversation, floor_plan: str, move_in_date: str):
    conv.write_metric("PRIMARY_INTENT", "CHECK_AVAILABILITY")
    gate = connector_flows.gate(conv, "check_availability")
    if gate:
        return gate
    prospect = conv.state.prospect if isinstance(conv.state.prospect, dict) else {}
    if not dates.blank(floor_plan) and not homes.plan_key(floor_plan):
        return (
            "floor_plan must be studio, one_bedroom, two_bedroom or three_bedroom. Ask whether "
            f"they'd like {ASK_PLAN}, then call check_availability with it."
        )
    key = homes.plan_key(floor_plan) or prospect.get("floor_plan", "")
    if not key:
        return (
            f"Ask whether they'd like {ASK_PLAN}, then call check_availability with it."
        )
    day = None
    if not dates.blank(move_in_date):
        day, error = dates.check_day(conv, move_in_date)
        if error:
            return f"{error} (It's the move-in date for check_availability.)"
    today = dates.today(conv)
    if day is None and prospect.get("move_in"):
        day = dates.iso(prospect["move_in"])
    conv.state.prospect = {"floor_plan": key, "move_in": day.isoformat() if day else ""}
    conv.write_metric("FLOOR_PLAN", key)
    try:
        rents = api_client.rent_range(conv, key)
    except Exception:
        conv.log.error("rent_range failed", exc_info=True)
        rents = None
    plan = homes.label(key)
    rent_note = (
        f" The rent is {homes.money(rents[0])} to {homes.money(rents[1])} a month: give the "
        "range only, never one exact rent."
        if rents
        else " For rent or size, answer only from what you know about the community; if you "
        "don't have it, say so. Never guess a rent."
    )
    when = f" for a move-in on {dates.say_date(conv, day)}" if day else ""
    hold = policy.move_in_hold_days(conv)
    if day and (day - today).days > hold:
        latest = dates.say_date(conv, today + timedelta(days=hold))
        return (
            f"Tell the caller: we have {plan} homes, but they can only be held for move-ins up "
            f"to {policy.say_days(hold)} ahead (up to {latest}), so nothing can be held{when} "
            f"yet.{rent_note} "
            "NEXT: offer the interest list (call start_message with topic='interest_list' if they "
            "want it) and a tour (call start_tour if they want one)."
        )
    count = api_client.available_homes(conv, key, day)
    if count <= 0:
        return (
            f"Tell the caller: no {plan} homes are available{when}.{rent_note} Never say one "
            "might come "
            "free. NEXT: offer the interest list (call start_message with topic='interest_list' "
            "if they want it), then a tour anyway (call start_tour if they want one)."
        )
    ask_date = (
        ""
        if day
        else " If they haven't said when they hope to move, ask; it's optional."
    )
    return f"Tell the caller: {count} {plan} homes are available{when}.{rent_note}{ask_date} NEXT: offer a tour; if they want one, call start_tour."
