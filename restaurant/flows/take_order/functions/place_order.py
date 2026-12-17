import functions.task_confirmation as confirm
from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, menu, orders, sms_capability, takeout_client
from functions.transfer_call import _transfer_required as transfer_call

ON_YES = "When the caller agrees, call place_order again with caller_confirmed='true'."


@func_description(
    "Place the order, once the caller has agreed to the order question. Places exactly what the caller heard; if anything changed since, it asks again first."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last asked: a yes, or an acknowledgement ('Okay', 'sure', 'go ahead'), is agreement. 'Hmm', a question back, a change or silence: 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, putting that through now.", 3), ("Just a moment.", 3)],
)
def place_order(conv: Conversation, flow: Flow, caller_confirmed: str):
    off = connector_flows.switched_off(conv, "take_order")
    if off:
        return off
    o = orders.order(conv)
    if o["placed"]:
        return f"Order {o['placed']} is already placed; don't place it again. Ask if there's anything else."
    if orders.missing(o):
        return f"NOT PLACED. {orders.next_step(o)}\n\n{orders.order_state(conv)}"
    q, _ = orders.question(o)
    if not confirm.readback_is_current(conv, orders.READBACK_KEY, orders.fields(o)):
        return f"NOT PLACED YET. {orders.confirm_order(conv, o)} {ON_YES}\n\n{orders.order_state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, ON_YES)

    try:
        number = takeout_client.create_order(
            conv,
            {
                "items": [{k: x[k] for k in ("desc", "quantity")} for x in o["lines"]],
                "pickup": orders.say_pickup(o),
                "name": o["name"],
                "phone": o["phone"],
                "payment": o["payment"] or "at_pickup",
                "allergy": o["allergy"],
            },
        )
    except Exception as error:
        conv.log.error("create_order failed", error_type=type(error).__name__)
        return transfer_call(conv, "order_api_fail")
    o["placed"] = number
    orders.save(conv, o)
    link_sent = o["payment"] == "text_link" and _send_payment_link(conv, o, number)
    confirm.forget_readback(conv, orders.READBACK_KEY)
    conv.write_metric("ORDER_PLACED", menu.item_count(o["lines"]))
    conv.exit_flow()
    if link_sent:
        pay = " I've texted you a secure payment link, or you can pay when you pick it up."
    elif o["payment"] == "text_link":
        pay = " I couldn't send the payment link just now, so you can pay when you pick it up."
    else:
        pay = " You can pay when you pick it up."
    done = (
        f"Your order is in: it's number {' '.join(number)}, and the total is confirmed at "
        f"pickup.{pay}"
    )
    return (
        f"PLACED: order {number}. Say: \"{done}\" Then ask if there's anything else. Don't "
        "repeat the order. If they need nothing else, call end_call."
    )


def _send_payment_link(conv, o: dict, number: str) -> bool:
    """Text the point of sale's secure payment link. False if it couldn't be sent: the caller
    then pays at pickup. Card details are never taken by phone."""
    try:
        url = takeout_client.send_payment_link(conv, o["phone"], number)
    except Exception:
        conv.log.warning("Payment link not created", order=number)
        return False
    if not url:
        return False
    conv.state.order_number = number
    conv.state.payment_link_url = url
    sent = sms_capability.send(conv, o["phone"], orders.PAYMENT_LINK_TEMPLATE)
    conv.write_metric(
        "SMS_SENT" if sent else "SMS_FAILED", orders.PAYMENT_LINK_TEMPLATE
    )
    return sent
