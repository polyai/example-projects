from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, emergency, repairs, sms_capability
from functions.handoff import required_handoff as handoff


@func_description(
    "Open the work order. Call it after the caller answers the yes-or-no question the repair tools gave you; it opens the order once the caller agrees and says the priority and timing."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'sounds good', 'go on'), is agreement. 'Hmm', 'I think so?', a question back, a change or silence: 'false'.",
)
def create_work_order(conv: Conversation, flow: Flow, caller_confirmed: str):
    req = repairs.request(conv)
    if req["ticket"]:
        return (
            f"Work order {req['ticket']} is already open; don't create it again. Ask if there's "
            "anything else."
        )
    if repairs.missing(req):
        return repairs.next_step(conv, req)
    q = repairs.question(req)
    flds = repairs.fields(req)
    if not confirm.readback_is_current(conv, repairs.READBACK_KEY, flds):
        return repairs.next_step(conv, req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, repairs.ON_YES)

    final = repairs.priority(conv, req)
    try:
        ticket = api_client.create_work_order(
            conv,
            {
                "category": req["category"],
                "summary": req["summary"],
                "hazard": req["hazard"],
                "temperature_f": req["temp"],
                "priority": final,
                "building": req["building"],
                "unit": req["unit"],
                "name": req["name"],
                "phone": req["phone"],
                "entry": req["entry"],
                "pets": req["pets"],
            },
        )
    except Exception:
        conv.log.error("create_work_order failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't put that work order in just now. Let me put you through to "
            "the office. One moment please.",
        )
    line, text_target = repairs.done_line(conv, req, ticket, final)
    req.update(ticket=ticket, priority=final, target=text_target)
    repairs.save(conv, req)
    confirm.forget_readback(conv, repairs.READBACK_KEY)
    conv.write_metric("WORK_ORDER_PRIORITY", final)
    conv.write_metric("WORK_ORDER_CATEGORY", req["category"])
    if final == "emergency":
        # No heat in the cold: an emergency, so straight through to the on-call team.
        conv.write_metric("EMERGENCY_FLAGGED", req["hazard"])
        safety = emergency.say(conv, emergency.SAFETY_STEP, "no_heat_freezing")
        return handoff(conv, "EMERGENCY", f"{line} {safety} {emergency.ON_CALL_LINE}")
    if not sms_capability.ready(conv, repairs.SMS_TEMPLATE):
        return (
            f'CREATED: work order {ticket} is open ({final}). Say: "{line}" Then ask if '
            "there's anything else. Never create it again, and never offer a text."
        )
    tq = repairs.text_question(req)
    conv.state.text_asked_phone = req["phone"]
    return (
        f'CREATED: work order {ticket} is open ({final}). Say: "{line}" Then ask: "{tq}?" and '
        "wait for the answer. When the caller agrees (a yes or an 'okay'), call "
        "send_text_confirmation with caller_confirmed='true'; on a no, ask if there's anything "
        "else. Never create it again."
    )
