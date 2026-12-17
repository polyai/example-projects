from _gen import *  # <AUTO GENERATED>
from functions import jobs
from functions.handoff import to_dispatcher


@func_description(
    "Save who the job is for: the caller's name and the best number to reach them. Call it whenever the caller gives or corrects either. It says what to ask next, and gives the price and the question once the job is complete."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '9165550131'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
def update_contact(conv: Conversation, flow: Flow, name: str, phone_number: str):
    j = jobs.job(conv)
    if j["logged"]:
        return (
            f"Job {jobs.say_reference(j['logged']['ref'])} is already logged. To change the name "
            "or number on it, take a message for the dispatch team with start_message."
        )
    said = jobs.clean(name)
    if said:
        j["name"] = " ".join(w.capitalize() if w.islower() else w for w in said.split())
    retry = jobs.take_phone(conv, j, phone_number)
    jobs.use_caller_id(conv, j)
    jobs.save(conv, j)
    if retry:
        if j["phone_unclear"] >= jobs.MAX_UNCLEAR_PHONE:
            return to_dispatcher(
                conv,
                "DISPATCH_PHONE_NOT_CAPTURED",
                "Sorry, I'm having trouble getting your number. Let me put you through to our "
                "dispatcher. One moment please.",
            )
        return f"{retry}\n\n{jobs.job_state(conv, j)}"
    return jobs.offer_next(conv, j)
