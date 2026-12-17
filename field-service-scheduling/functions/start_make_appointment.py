from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv, policy, visits
from functions.handoff import required_handoff as handoff

URGENT_OFFER = (
    "That sounds urgent. I can put you through to our emergency team to get someone out today, "
    "or book a regular visit from tomorrow. Which would you prefer?"
)
# policy_emergency_service blank or "no": no emergency team, so only the earliest regular visit.
NO_EMERGENCY_OFFER = (
    "That sounds urgent. We don't have an emergency call-out service, I'm afraid, but I can book "
    "the earliest regular visit, from tomorrow. Shall I find that for you?"
)


def offer_line(conv) -> str:
    """The urgent offer, with the regular visits' first day from policy_min_booking_notice."""
    line = URGENT_OFFER if policy.emergency_service(conv) else NO_EMERGENCY_OFFER
    return line.replace("from tomorrow", visits.regular_from(conv))


MADE_SAFE = "Oh, I'm glad you're safe. "
TO_EMERGENCY = (
    "Of course. I'm putting you through to our emergency team now. One moment, please."
)
URGENT_VALUES = ("yes", "made_safe")


def urgent_offer(conv, urgent: str) -> str:
    """The urgent offer, said once per call; the caller's answer comes back as urgent_choice."""
    line = (MADE_SAFE if urgent == "made_safe" else "") + offer_line(conv)
    conv.state.urgent_from = visits.regular_from(conv)  # 'from tomorrow', 'from today'
    conv.state.urgent_offered = True
    conv.state.urgent_line = line
    conv.write_metric("URGENT_OFFERED")
    if not policy.emergency_service(conv):
        return (
            f'URGENT. Use these exact words. Say: "{line}" Then wait. On a yes, call start_make_appointment again with '
            "urgent_choice='regular'."
        )
    return (
        f'URGENT. Use these exact words. Say: "{line}" Then wait. Call start_make_appointment again with their answer '
        "as urgent_choice ('emergency' or 'regular'). If they ask what the emergency team costs, "
        f'say: "{policy.after_hours_line(conv)}" Then ask which they\'d prefer.'
    )


CHOICE_UNVERIFIED = (
    "NOT TRANSFERRED: an emergency-team choice is not verified. Continue helping here. "
    "Do not infer human-transfer consent from a day request or a yes to two options."
)


def emergency_accepted(conv):
    """An elective transfer needs the two-option offer to have been given. Which option the
    caller picked is the model's urgent_choice; code never reads the transcript or counts
    caller turns."""
    line = conv.state.urgent_line
    return bool(conv.state.urgent_offered) and isinstance(line, str) and bool(line)


@func_description("[UTIL] Not callable directly; use handle_service_request.")
@func_parameter(
    "when_given",
    "'true' if the caller has already said when they'd like the visit, else 'false'.",
)
@func_parameter("problem", "Caller’s words for the problem, if supplied.")
@func_parameter(
    "urgent",
    "yes=leak, no heat/AC even before discomfort, emergency/cannot wait; made_safe=hazard already resolved by emergency services/gas company; otherwise no. Drip/jam/running toilet or earliest/today alone are not urgent. Classify problem independently of requested day.",
)
@func_parameter(
    "urgent_choice",
    "Current answer to exact adjacent urgent offer: emergency only for explicit emergency-team/someone-today selection; regular for regular visit. Unanswered/ambiguous=blank. Bare yes to two options, standalone dates, quoted/negated/conditional replies are not emergency consent; clarify.",
)
@func_parameter(
    "user_query", "Full current caller message, including any refusal or condition."
)
def start_make_appointment(
    conv: Conversation,
    when_given: str,
    problem: str,
    urgent: str,
    urgent_choice: str,
    user_query: str,
):
    conv.write_metric("PRIMARY_INTENT", "MAKE_APPOINTMENT")
    choice = str(urgent_choice or "").strip().lower()
    if choice == "emergency" and not policy.emergency_service(conv):
        choice = (
            "regular"  # no emergency team: the offer was the earliest regular visit
        )
    if choice == "emergency":
        if not emergency_accepted(conv):
            return CHOICE_UNVERIFIED
        conv.write_metric("URGENT_EMERGENCY_TEAM")
        return handoff(conv, "URGENT_REPAIR", TO_EMERGENCY, "EMERGENCY")
    if choice == "regular":
        conv.state.urgent_offered = True  # answered: never offered again this call
        # In this reply the offer's own day ("from tomorrow") means the earliest: find_visit_time
        # reads it so, once.
        conv.state.urgent_reply_pending = True
        conv.write_metric("URGENT_REGULAR_VISIT")
    # Switched off, a caller who wants a visit goes straight to the team, before the problem is
    # asked or a regular visit is offered. An emergency-team choice already made above still
    # goes to the emergency team.
    off = connector_flows.switched_off(conv, "schedule_appointment")
    if off:
        return off
    conv.state.visit_request = None
    conv.state.when_given = str(when_given or "").strip().lower() == "true"
    conv.state.booked_appointment_id = ""
    if not idnv.is_verified(conv) and not str(problem or "").strip():
        # The problem comes before the account, so an unsafe call is never held up by ID&V.
        conv.state.problem_asked = True
        return f'Ask: "{visits.ASK_PROBLEM}" Then call start_make_appointment again with their answer.'
    level = str(urgent or "").strip().lower()
    if level in URGENT_VALUES and not conv.state.urgent_offered:
        return urgent_offer(conv, level)
    gate = connector_flows.gate(conv, "schedule_appointment")
    if gate:
        return gate
    conv.goto_flow("schedule_appointment")
