from _gen import *  # <AUTO GENERATED>
from functions import dates, visits


@func_description(
    "Save what the project is and the details that decide whether it fits: the project type, what the caller wants changed, the ZIP code, whether they own the home, a rough budget and when they hope to start. Call it whenever the caller gives or changes any of these, before you say anything about fit. It checks the fit in code, says what to ask next, and offers a slot once it can."
)
@func_parameter(
    "project_type",
    "One of: kitchen, bathroom, basement, deck, other (anything else, e.g. roofing, an addition, windows, a repair). Empty if not said.",
)
@func_parameter(
    "scope",
    "What they want changed, in the caller's words; 'not sure yet' if they haven't decided. Empty if not said.",
)
@func_parameter("zip_code", "The home's five-digit ZIP code. Empty if not given.")
@func_parameter(
    "is_owner",
    "'yes' if the caller owns the home, 'no' if they don't. Empty if not said.",
)
@func_parameter(
    "budget_max",
    "The top of their rough budget in dollars as digits, e.g. '30000' for 'twenty-five to thirty thousand'; 'not_sure' if they don't know. Use the latest figure if they corrected it. Empty if not said.",
)
@func_parameter(
    "start_timeline",
    "When they hope to start the work, as they said it ('early next year', 'no rush', 'not sure'). Empty if not said.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check that.", 3), ("One more moment.", 3)],
)
def update_project(
    conv: Conversation,
    flow: Flow,
    project_type: str,
    scope: str,
    zip_code: str,
    is_owner: str,
    budget_max: str,
    start_timeline: str,
):
    req = visits.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "This visit is already booked; don't change it here. If they want a different day "
            "or time, call find_visit_slot with it."
        )
    bad = visits.bad_values(project_type=(project_type, visits.PROJECT_TYPES))
    bad = bad or visits.bad_values(is_owner=(is_owner, ("yes", "no")))
    if bad:
        return bad
    try:
        budget = visits.parse_budget(budget_max)
    except ValueError:
        return (
            "budget_max must be the top of their budget in dollars as digits (e.g. '30000'), or "
            "'not_sure'. Call again with that."
        )
    leads = []
    wanted = visits.project_code(project_type)
    if wanted:
        req["project_type"] = wanted
    text = " ".join(str(scope or "").split())
    if not dates.blank(text):
        req["scope"] = text
    if str(zip_code or "").strip() and not dates.blank(zip_code):
        ok, digits = visits.zip_in_area(conv, zip_code)
        if len(digits) != 5:
            visits.save(conv, req)
            return (
                "That isn't a five-digit ZIP code. Ask for the ZIP code again, then call "
                f"update_project with it.\n\n{visits.request_state(conv)}"
            )
        if req["zip"] and req["zip"] != digits:
            leads.append(f"Got it, {digits}.")
        req["zip"], req["zip_ok"] = digits, ok
    owner = visits.parse_yes_no(is_owner)
    if owner is not None:
        req["owner"] = owner
    if budget is not None:
        if budget and budget != req["budget"]:
            # Confirmed once, so a caller who corrected it mid-sentence hears which was kept.
            leads.append(f"Got it, up to {visits.money(budget)}.")
        req["budget"] = budget
    start = " ".join(str(start_timeline or "").split())
    if not dates.blank(start):
        req["start"] = start
    lead = ""
    if leads:
        # A corrected detail is confirmed once, so the caller hears which value was kept.
        lead = f"Open your reply by confirming this once: '{' '.join(leads)}'"
    return visits.offer_next(conv, req, lead=lead)
