from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, job_site, visits

PRICE_FACTS = (
    "Give a price or range only if the caller asks and the knowledge base has one, once, and add "
    "that the written estimate sets the price. Never use a range "
    "to judge whether the project fits, and never say a budget is too low: update_project "
    "decides that."
)


@func_description(
    "The caller is planning a new project at home (a kitchen, a bathroom, finishing a basement, a deck, or anything else they want built or remodeled) and would like an estimate or a site visit. Call it as soon as that's clear, even if they're also giving details; then pass the details to the booking tools."
)
@func_parameter(
    "project_type",
    "kitchen, bathroom, basement, deck, or other (anything else) if the caller has already said what the project is; empty if not said.",
)
def start_booking(conv: Conversation, project_type: str):
    bad = visits.bad_values(project_type=(project_type, visits.PROJECT_TYPES))
    if bad:
        return bad
    off = connector_flows.gate(conv, "book_site_visit")
    if off:
        return off
    conv.write_metric("PRIMARY_INTENT", "BOOK_SITE_VISIT")
    rep = job_site.report(conv)
    if rep and rep["active"] is not False:
        if conv.current_flow != "job_site_issue":
            conv.goto_flow("job_site_issue")
        return (
            "This is a call about a problem at a home: book nothing on it. If the report isn't "
            "flagged yet, carry on with report_job_site_issue. If they ask about a visit, say "
            "you can book a site visit for a new project on another call. Then say: "
            f'"{job_site.stay_safe(conv, rep["kinds"])}"\n\n{job_site.report_state(conv)}'
        )
    req = visits.request(conv)
    if conv.current_flow == "book_site_visit" and not req["booked"]:
        return "You're already booking this visit; carry on with the booking tools."
    conv.goto_flow("book_site_visit")
    if req["booked"]:
        req["offer"] = None
        visits.save(conv, req)
        when = visits.say_slot(conv, req["booked"])
        return (
            f"They already have a {visits.visit_noun(req)} booked for {when}. If they want a "
            "different day or time, call find_visit_slot with it now; the new booking replaces "
            f"the old one.\n\n{visits.request_state(conv)}"
        )
    if visits.fit_failure(conv, req):
        return (
            "They were told this project isn't a fit. If they corrected a detail, call "
            "update_project with it now; otherwise book nothing and ask if there's anything "
            f"else.\n\n{visits.request_state(conv)}"
        )
    req = visits.new_request()
    wanted = visits.project_code(project_type)
    if wanted:
        req["project_type"] = wanted
    visits.save(conv, req)
    return (
        "Help the caller book a site visit. If they've already said the project type, what "
        "they want changed, the ZIP code, whether they own the home, a budget or when they hope "
        "to start, call update_project with it now; if they've given their name, street address, "
        "number, call update_contact with it; a day or time for the visit, call find_visit_slot "
        "with it. Do all of that before you reply, and never read a day or date back yourself. Otherwise ask for "
        f"{visits.missing(req)}. "
        f"{PRICE_FACTS} {visits.OPEN_QUESTIONS}\n\n{visits.request_state(conv)}"
    )
