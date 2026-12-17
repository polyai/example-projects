from _gen import *  # <AUTO GENERATED>
from functions import cars, connector_flows, deposits, policy


@func_description(
    "The caller wants to hold a car or put a deposit on it. Call it as soon as that's clear. It explains the deposit and checks the car can be held."
)
@func_parameter(
    "stock_number",
    "The stock number of the car to hold, digits only. Empty if not said.",
)
def start_deposit(conv: Conversation, stock_number: str):
    conv.write_metric("PRIMARY_INTENT", "DEPOSIT")
    gate = connector_flows.gate(conv, "send_deposit_link")
    if gate:
        return gate
    if not policy.deposit_amount(conv):
        return (
            "No deposit is set up for this line, so a car can't be held on this call. Say so, "
            "without saying whether the dealership takes deposits, then offer a test drive "
            "(start_appointment) or a message for the sales team (start_message with "
            "topic='deposit')."
        )
    dep = deposits.request(conv)
    if dep["ref"]:
        return "The deposit link is already on its way; don't send another. Ask if there's anything else."
    stock = cars.digits(stock_number) or dep["stock"] or (conv.state.last_car or "")
    car = None
    if stock:
        car = cars.find(conv, stock)
        if car is None:
            return (
                f"No car has stock number {stock}. Ask the caller to check it, or call "
                "search_inventory with the kind of car and budget."
            )
        if car["status"] != "available":
            return f"{cars.not_available(conv, car)} Send no deposit link for {cars.say_stock(car)}."
        dep["stock"] = car["stock"]
    deposits.save(conv, dep)
    if not deposits.can_text(conv):
        # SMS is off by default: the website (or a message), never a text.
        return f"Tell the caller: '{policy.hold_sentence(conv)}' {deposits.no_text_line(conv, car)}"
    conv.goto_flow("send_deposit_link")
    gap = deposits.missing(conv, dep)
    return (
        f"Tell the caller: '{policy.hold_sentence(conv)}' Then ask for {gap}, unless they've "
        f"already said it; if they have, call send_deposit_link with it now.\n\n"
        f"{deposits.state(conv)}"
    )
