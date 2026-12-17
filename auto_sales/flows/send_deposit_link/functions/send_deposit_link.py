from _gen import *  # <AUTO GENERATED>
from functions import (
    api_client,
    cars,
    confirm,
    contact,
    deposits,
    idnv,
    policy,
    sms_capability,
)
from functions.handoff import required_handoff


@func_description(
    "Text the caller the secure link for the deposit. Call it whenever the caller gives or corrects the car, their name or their mobile number; it gives you the yes-or-no question, and texts the link when called again after a clear yes."
)
@func_parameter(
    "stock_number",
    "The stock number of the car to hold, digits only. Empty if unchanged.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A mobile number the caller gave THIS time, as digits, e.g. '6145550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "use_calling_number",
    "'true' if the caller said to use the number they're calling from. Otherwise 'false'.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the question this tool last gave: a yes, or 'Okay', 'sure' or 'go ahead' in answer to it, is agreement. A no, a change, a question or anything unclear: 'false'.",
)
def send_deposit_link(
    conv: Conversation,
    flow: Flow,
    stock_number: str,
    name: str,
    phone_number: str,
    use_calling_number: str,
    caller_confirmed: str,
):
    dep = deposits.request(conv)
    if dep["ref"]:
        return "The link is already on its way; don't send another. Ask if there's anything else."
    if not deposits.can_text(conv):
        # Texting isn't commissioned: never collect a number for a text.
        conv.exit_flow()
        car = cars.find(conv, dep["stock"]) if dep["stock"] else None
        return f"NOT SENT: texting is off. {deposits.no_text_line(conv, car)}"
    if cars.digits(stock_number) and cars.digits(stock_number) != dep["stock"]:
        car = cars.find(conv, stock_number)
        if car is None:
            return (
                f"No car has stock number {cars.digits(stock_number)}. Ask the caller to check it."
                f"\n\n{deposits.state(conv)}"
            )
        if car["status"] != "available":
            return f"{cars.not_available(conv, car)} Send no link for it.\n\n{deposits.state(conv)}"
        dep["stock"] = car["stock"]
    contact.take_name(dep, name)
    misses = contact.take_phone(conv, dep, phone_number, use_calling_number)
    deposits.save(conv, dep)
    if misses >= contact.MAX_UNCLEAR_PHONE:
        return required_handoff(
            conv,
            "DEPOSIT_PHONE_NOT_CAPTURED",
            "Sorry, I'm having trouble getting your number. Let me put you through to the sales "
            "team. One moment please.",
        )
    if misses:
        return f"{contact.unclear_line(misses, 'send_deposit_link')}\n\n{deposits.state(conv)}"
    gap = deposits.missing(conv, dep)
    if gap:
        return (
            f"Saved so far. Ask for {gap}, then call send_deposit_link with it.\n\n"
            f"{deposits.state(conv)}"
        )
    question = deposits.question(conv, dep)
    fields = deposits.fields(dep)
    if not confirm.readback_is_current(conv, deposits.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, deposits.READBACK_KEY, fields)
        extra = changed.get("name", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(question, extra)
        return f"NOT SENT YET. {ask} {deposits.ON_YES}\n\n{deposits.state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.not_agreed(question, deposits.ON_YES)
    car = cars.find(conv, dep["stock"])
    if car is None:
        return "That car is no longer listed. Say so, send no link, and offer to search again."
    if car["status"] != "available":
        return f"{cars.not_available(conv, car)} Send no link for it."
    try:
        link = api_client.create_deposit_link(
            conv,
            {
                "stock": dep["stock"],
                "amount": policy.deposit_amount(conv),
                "name": dep["name"],
                "phone": dep["phone"],
            },
        )
    except Exception:
        conv.log.error("create_deposit_link failed")
        return required_handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I couldn't send that link just now. Let me put you through to the sales "
            "team. One moment please.",
        )
    conv.state.deposit_link_url = link["url"]
    if not sms_capability.send(conv, idnv.to_e164(dep["phone"]), deposits.SMS_TEMPLATE):
        conv.exit_flow()
        return (
            "NOT SENT: the text didn't go through. Say so; never say it was sent. "
            f"{deposits.no_text_line(conv, car)}"
        )
    dep["ref"] = link["ref"]
    deposits.save(conv, dep)
    confirm.forget_readback(conv, deposits.READBACK_KEY)
    conv.write_metric("DEPOSIT_LINK_SENT", dep["stock"])
    conv.exit_flow()
    hold = f" for {policy.hold_hours(conv)} hours" if policy.hold_hours(conv) else ""
    done = (
        f"Done, the link for the {policy.say_deposit(conv)} deposit is on its way "
        f"by text. Once it's paid, {cars.say_stock(car)} is held for you{hold}."
    )
    return (
        f'SENT: the deposit link is texted. Say: "{done}" Then ask if there\'s anything else. '
        "The car isn't held until the deposit is paid; never say it is."
    )
