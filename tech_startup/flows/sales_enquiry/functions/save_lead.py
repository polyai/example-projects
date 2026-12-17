from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, leads
from functions.handoff import SALES, cant_finish


@func_description(
    "Save the sales enquiry: book the demo offered, or pass the details to the sales team. Call it again after the caller answers the question it gave; it saves exactly what the caller heard, and asks again if anything changed."
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, one moment.", 3), ("Just a moment.", 3)],
)
def save_lead(conv: Conversation, flow: Flow, caller_confirmed: str):
    current = leads.lead(conv)
    if current["saved"]:
        return "This enquiry is already saved; don't save it again. Ask if there's anything else."
    if leads.missing(current) or (current["wants_demo"] and not current["offer"]):
        return f"NOT SAVED. {leads.ask(conv, current)}"
    q = leads.question(conv, current)
    if not confirm.readback_is_current(
        conv, leads.READBACK_KEY, leads.fields(conv, current)
    ):
        return leads.ask(conv, current)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, leads.ON_YES, "save_lead")

    record = {
        "name": current["name"],
        "company": current["company"],
        "email": current["email"],
        "phone": current["phone"],
        "need": current["need"],
    }
    offer = current["offer"]
    try:
        ref = (
            api_client.book_demo(conv, record, offer)
            if offer
            else api_client.save_lead(conv, record)
        )
    except Exception:
        conv.log.error("save_lead failed", exc_info=True)
        return cant_finish(conv, "API_ERROR", "I couldn't save that just now", SALES)
    current["saved"] = {"ref": ref, "demo": offer}
    current["offer"] = None
    leads.save(conv, current)
    confirm.forget_readback(conv, leads.READBACK_KEY)
    conv.write_metric("DEMO_BOOKED" if offer else "LEAD_SAVED")
    conv.exit_flow()
    if offer:
        said = (
            f"You're booked in for a demo {leads.say_slot(conv, offer)}, and the invite will go "
            f"to {current['email']}."
        )
    else:
        said = "Thanks, your details are with the sales team."
    return (
        f'SAVED: Say: "{said}" Then ask if there\'s anything else. Never promise when, or '
        "whether, anyone will call or reply, and give no price or discount that isn't in your "
        "knowledge base."
    )
