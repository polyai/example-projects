from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, contact, dates, enquiries
from functions.handoff import required_handoff as handoff


@func_description(
    "Save a course enquiry for the admissions team. Call it whenever the caller gives or corrects the course, their name, number or when they'd like to start; it gives you the question, and saves the enquiry when called again after a yes."
)
@func_parameter(
    "course",
    "The course or programme in the caller's words, e.g. 'nursing'. Empty if unchanged.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A phone number the caller gave THIS time, as digits, e.g. '2015550123'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "use_calling_number",
    "'true' if the caller said to use the number they're calling from. Otherwise 'false'.",
)
@func_parameter(
    "start_date",
    "When they'd like to start, in their words, e.g. 'September' or 'not sure yet'. Empty if not given.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply was a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'go on'), to the question this tool's readback asked. A hedge ('hmm', 'I think so?'), silence or a question back is not a yes: answer or wait, then ask the question again. Otherwise 'false'.",
)
def take_enquiry(
    conv: Conversation,
    flow: Flow,
    course: str,
    name: str,
    phone_number: str,
    use_calling_number: str,
    start_date: str,
    caller_confirmed: str,
):
    enquiry = enquiries.request(conv)
    if enquiry["ref"]:
        return "The enquiry is already saved; don't save it again. Ask if there's anything else."
    said = " ".join(str(course or "").split())
    if not dates.blank(said):
        enquiry["course"] = said
    start = " ".join(str(start_date or "").split())
    if not dates.blank(start):
        enquiry["start"] = start
    contact.take_name(enquiry, name)
    misses = contact.take_phone(conv, enquiry, phone_number, use_calling_number)
    enquiries.save(conv, enquiry)
    if misses >= contact.MAX_UNCLEAR_PHONE:
        return handoff(
            conv,
            "ENQUIRY_PHONE_NOT_CAPTURED",
            "Sorry, I'm having trouble getting your number. Let me put you through to the office. "
            "One moment, please.",
        )
    if misses:
        return (
            f"{contact.unclear_line(misses, 'take_enquiry')}\n\n{enquiries.state(conv)}"
        )
    gap = enquiries.missing(conv, enquiry)
    if gap:
        return (
            f"Saved so far. Ask for {gap}, then call take_enquiry with it.\n\n"
            f"{enquiries.state(conv)}"
        )

    question = enquiries.question(enquiry)
    fields = enquiries.fields(enquiry)
    if not confirm.readback_is_current(conv, enquiries.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, enquiries.READBACK_KEY, fields)
        extra = changed.get("start", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(question, f"the start: {extra}" if extra else "")
        return f"NOT SAVED YET. {ask} {enquiries.ON_YES}\n\n{enquiries.state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(question, enquiries.ON_YES)
    try:
        ref = api_client.save_enquiry(
            conv,
            {
                "course": enquiry["course"],
                "name": enquiry["name"],
                "phone": enquiry["phone"],
                "start": enquiry["start"],
            },
        )
    except Exception:
        conv.log.error("save_enquiry failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't save that just now. Let me put you through to the office. One "
            "moment, please.",
        )
    enquiry["ref"] = ref
    enquiries.save(conv, enquiry)
    confirm.forget_readback(conv, enquiries.READBACK_KEY)
    conv.write_metric("ENQUIRY_SAVED", write_once=True)
    conv.exit_flow()
    return (
        'SAVED: the enquiry is with the admissions team. Say: "Your enquiry is with the '
        'admissions team." Then ask "Would you like to book a campus tour or a place at an open '
        'day, or is there anything else I can help with?" Never promise a place, or when, or '
        "whether, anyone will call back."
    )
