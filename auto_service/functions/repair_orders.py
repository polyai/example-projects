"""Repair status: which of the verified customer's orders the caller means, and what to
tell them about it. Shared by the Repair Status entry step and check_repair_status."""

import functions.service as shop
from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, hours, idnv

MAX_UNCLEAR = 2  # order numbers that aren't on the account before a message is offered


@func_description("[UTIL] Repair order helpers, not callable directly")
def repair_orders(conv: Conversation):
    return "Repair order helpers module."


def order_digits(value) -> str:
    return idnv.digits_of(value)


def orders(conv) -> list[dict]:
    customer = idnv.customer(conv)
    if not customer:
        return []
    return api_client.list_repair_orders(conv, customer["id"])


def spell_order(number: str) -> str:
    words = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
    return " ".join(words[int(d)] for d in number if d.isdigit())


def status_text(conv, order: dict) -> str:
    """The facts to tell the caller, and what to do next."""
    lines = [
        f"Order {spell_order(order['number'])}, the {order['vehicle']}: {order['status']}."
    ]
    if order["state"] == "ready":
        open_now = hours.say_open_now(conv, dates.now(conv))
        payment = shop.attr(conv, "payment_info")
        lines.append(" ".join(x for x in (open_now, payment) if x))
    if order["state"] == "estimate":
        lines.append(
            "If they want to approve it or ask about it, offer to take a message for the service "
            "advisor (call start_message with topic estimate)."
        )
    told = " ".join(x for x in lines if x)
    return (
        f"The caller is verified. Tell them, briefly and only this: {told} Never ask for card "
        "details, and never guess a finish time or price that isn't here. Then ask if there's "
        "anything else."
    )


def pick(conv, number: str) -> tuple[dict | None, str]:
    """The order to talk about, and a note when the number they gave isn't on the account."""
    listed = orders(conv)
    if not listed:
        return None, ""
    wanted = order_digits(number)
    for order in listed:
        if wanted and order["number"] == wanted:
            return order, ""
    note = ""
    if wanted:
        note = (
            f"Order {spell_order(wanted)} isn't one on this account, so don't say anything about "
            "it. Say the order on their account is the one below. "
        )
    return listed[0], note


def no_orders_text() -> str:
    return (
        "There's no open repair order under this name and number. Tell the caller that, and "
        "offer to take a message for the service team (call start_message if they want one)."
    )
