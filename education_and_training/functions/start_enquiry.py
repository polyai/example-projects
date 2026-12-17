from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, enquiries


@func_description(
    "The caller is interested in a course or programme, or in applying or enrolling. Call it as soon as that's clear, even if they're also asking a question about the course."
)
@func_parameter(
    "course",
    "The course or programme they named, in their words, e.g. 'nursing'. Empty if not named.",
)
def start_enquiry(conv: Conversation, course: str):
    conv.write_metric("PRIMARY_INTENT", "COURSE_ENQUIRY")
    off = connector_flows.gate(conv, "course_enquiry")
    if off:
        return off
    enquiry = enquiries.request(conv)
    if enquiry["ref"]:
        enquiry = enquiries.fresh()
    said = " ".join(str(course or "").split())
    if said:
        enquiry["course"] = said
    enquiries.save(conv, enquiry)
    conv.goto_flow("course_enquiry")
    return (
        "If they asked a question about the course, answer it only from your knowledge base, or "
        "say you don't have that detail. Then, if the caller has already said their name, number "
        "or when they'd like to start, call take_enquiry with it now. Otherwise ask for "
        f"{enquiries.missing(conv, enquiry)}.\n\n{enquiries.state(conv)}"
    )
