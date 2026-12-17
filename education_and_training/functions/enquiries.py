"""Course and admissions enquiries: the lead, the readback and the call-state block.

A caller interested in a course or in applying leaves their name, the best number, the course
they're interested in and when they'd like to start. It is saved for the admissions team on a
yes to one question naming the course. Facts about courses, fees, entry requirements and
term dates come from the knowledge base, never from here, and nobody is promised a place, a
callback or a reply time.
"""

from _gen import *  # <AUTO GENERATED>
from functions import confirm, contact

READBACK_KEY = "enquiry"
ON_YES = "On a yes or an 'okay', call take_enquiry again with caller_confirmed='true'."


@func_description("[UTIL] Enquiry helpers, not callable directly")
def enquiries(conv: Conversation):
    return "Enquiry helpers module."


def fresh() -> dict:
    return {"course": "", "start": "", "ref": "", **contact.fresh()}


def request(conv) -> dict:
    enquiry = conv.state.enquiry
    return {**fresh(), **enquiry} if isinstance(enquiry, dict) else fresh()


def save(conv, enquiry: dict) -> None:
    conv.state.enquiry = enquiry


def missing(conv, enquiry: dict) -> str:
    if not enquiry["course"]:
        return "which course or programme they're interested in"
    if not enquiry["name"]:
        return "their name"
    if not enquiry["phone"]:
        return contact.ask_number(conv)
    if not enquiry["start"]:
        return "when they'd like to start (a term or month is fine; 'not sure' is fine too)"
    return ""


def question(enquiry: dict) -> str:
    """'Shall I pass your enquiry about Nursing to the admissions team, on ...'."""
    return (
        f"Shall I pass your enquiry about {enquiry['course']} to the admissions team"
        f"{contact.on_number(enquiry)}"
    )


def fields(enquiry: dict) -> list[tuple[str, str]]:
    return [
        ("course", enquiry["course"]),
        ("name", enquiry["name"]),
        ("contact", contact.say_contact(enquiry)),
        ("start", enquiry["start"]),
    ]


def state(conv) -> str:
    enquiry = request(conv)
    gap = missing(conv, enquiry)
    if enquiry["ref"]:
        nxt = "The enquiry is saved. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call take_enquiry with it."
    else:
        nxt = (
            "Wait for the answer to passing the enquiry on. A yes or an 'okay' is a yes. A hedge "
            "or a question back: answer it, then call take_enquiry with caller_confirmed='false' "
            "and ask the question it gives."
        )
    lines = [
        "Task: a course enquiry for the admissions team",
        "Course: " + (enquiry["course"] or "not given"),
        "Name: " + (enquiry["name"] or "not given"),
        "Number: " + (contact.say_contact(enquiry) or "not given"),
        "Start: " + (enquiry["start"] or "not given"),
    ]
    return confirm.call_state(lines, nxt)
