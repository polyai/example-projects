from _gen import *  # <AUTO GENERATED>
from functions import orders
from functions.transfer_call import _transfer_required as transfer_call


@func_description(
    "Save who the order is for, how to reach them, how they'll pay and any allergy. Call it whenever the caller gives or changes any of these. Once the order is reviewed and complete, it gives you the yes-or-no question."
)
@func_parameter(
    "name",
    "The name for the order as they said it, e.g. 'Jane Smith'. Empty if not said.",
)
@func_parameter(
    "phone_number",
    "A number the caller gave THIS time, as digits, e.g. '2015550123'. Never add, guess or repeat digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "use_calling_number",
    "'true' if the caller said to use the number they're calling from. Otherwise 'false'.",
)
@func_parameter(
    "payment",
    "Exactly 'at_pickup' or 'text_link' once they've chosen. Empty if not chosen. Never card details.",
)
@func_parameter(
    "allergy_note",
    "Any food allergy the caller mentioned, briefly, e.g. 'tree nuts'. Empty if none.",
)
def update_order_details(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    use_calling_number: str,
    payment: str,
    allergy_note: str,
):
    o = orders.order(conv)
    if o["placed"]:
        return f"Order {o['placed']} is already placed. Ask if there's anything else."
    lead = []
    name = orders.caller_name(name)
    if name:
        o["name"] = name
    pay = str(payment or "").strip().lower()
    if pay == "text_link" and not o.get("link_ok"):
        o["payment"] = "at_pickup"
        lead.append(
            "We can't text a payment link on this call: tell the caller they can pay when they "
            "pick it up."
        )
    elif pay in orders.PAYMENTS:
        o["payment"] = pay
    allergy = " ".join(str(allergy_note or "").split())
    if (
        not orders.blank(allergy)
        and allergy.lower() not in ("no", "false")
        and allergy != o["allergy"]
    ):
        o["allergy"] = allergy
        if not orders.orders_allergy_owed(o):
            o["to_say"] = [*(o.get("to_say") or []), orders.ALLERGY_LINE]

    use_calling = str(use_calling_number).strip().lower() == "true"
    calling = orders.caller_id(conv)
    if use_calling and calling:
        orders.set_phone(conv, o, calling, True)
    elif str(phone_number or "").strip():
        number = orders.read_phone(conv, phone_number)
        if number:
            orders.set_phone(conv, o, number, False)
        elif not orders.blank(phone_number) or use_calling:
            o["phone_unclear"] += 1
            orders.save(conv, o)
            if o["phone_unclear"] >= orders.MAX_UNCLEAR_PHONE:
                return transfer_call(conv, "phone_number_collection_failed")
            return (
                f"NOT A FULL NUMBER (attempt {o['phone_unclear']} of {orders.MAX_UNCLEAR_PHONE}): "
                "ask for the whole number, starting with the area code. Then call "
                "update_order_details again with whatever they say, even if it's the same.\n\n"
                f"{orders.order_state(conv)}"
            )
    elif use_calling:
        lead.append("There's no number to use from this call.")
    orders.save(conv, o)
    if pay not in orders.PAYMENTS and not orders.blank(pay):
        lead.append(
            "payment must be exactly 'at_pickup' or 'text_link'. Call again with one of those."
        )
        return f"{' '.join(lead)}\n\n{orders.order_state(conv)}"
    return orders.details_or_question(conv, o, " ".join(lead))
