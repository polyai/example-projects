"""Holding a car: the deposit, paid only through a secure link.

A car is held only once the deposit is paid, never before, and card details are never taken
by phone. With a sender number for the deposit_link template (functions/sms_capability.py)
the link is texted on a clear yes to one question naming
the car and the number. SMS is off by default: the caller is then pointed to the car's listing
on the dealership's website (website_url), or offered a message for the sales team when the
website isn't known. The deposit amount and hold come from policy_* (functions/policy.py).
"""

from _gen import *  # <AUTO GENERATED>
from functions import cars, confirm, contact, policy, sms_capability

READBACK_KEY = "deposit"
SMS_TEMPLATE = "deposit_link"
ON_YES = "When they agree, call send_deposit_link again with caller_confirmed='true'."


@func_description("[UTIL] Deposit helpers, not callable directly")
def deposits(conv: Conversation):
    return "Deposit helpers module."


def fresh() -> dict:
    return {"stock": "", "ref": "", **contact.fresh()}


def request(conv) -> dict:
    dep = conv.state.deposit
    return {**fresh(), **dep} if isinstance(dep, dict) else fresh()


def save(conv, dep: dict) -> None:
    conv.state.deposit = dep


def can_text(conv) -> bool:
    return sms_capability.ready(conv, SMS_TEMPLATE)


def spoken_website(conv) -> str:
    """'example-motors.com', from website_url; '' when blank."""
    url = policy.text(conv, "website_url")
    for prefix in ("https://", "http://", "www."):
        if url.lower().startswith(prefix):
            url = url[len(prefix) :]
    return url.rstrip("/")


def no_text_line(conv, car: dict | None) -> str:
    """With texting off: the website, or a message for the sales team. Never a text."""
    listing = f"the listing for {cars.say_stock(car)}" if car else "the car's listing"
    website = spoken_website(conv)
    if website:
        conv.write_metric("DEPOSIT_WEBSITE", write_once=True)
        return (
            f"Then say the deposit can be paid securely on our website, {website}, from "
            f"{listing}. Don't offer a text or collect a number for one. Never say the car is "
            "held: it isn't until the deposit is paid."
        )
    return (
        "Then say the sales team can arrange the deposit, and offer to take a message for them "
        "(call start_message with topic='deposit' if they want one). Don't offer a text or "
        "collect a number for one. Never say the car is held."
    )


def ask_number(conv) -> str:
    if contact.calling_number(conv):
        return (
            "the mobile number for the text (offer the number they're calling from, without "
            "reading it out)"
        )
    return "the mobile number for the text"


def missing(conv, dep: dict) -> str:
    if not dep["stock"]:
        return "which car they'd like to hold (its stock number)"
    if not dep["name"]:
        return "their name"
    if not dep["phone"]:
        return ask_number(conv)
    return ""


def question(conv, dep: dict) -> str:
    """'Shall I text the deposit link for stock two four two two to six one four, ...'."""
    car = {"stock": dep["stock"]}
    to = (
        f" to {contact.say_contact(dep)}"
        if not dep["phone_from_caller_id"]
        else " to the number you're calling from"
    )
    return f"Shall I text the deposit link for {cars.say_stock(car)}{to}"


def fields(dep: dict) -> list[tuple[str, str]]:
    return [
        ("stock", dep["stock"]),
        ("name", dep["name"]),
        ("contact", contact.say_contact(dep)),
    ]


def state(conv) -> str:
    dep = request(conv)
    gap = missing(conv, dep)
    if dep["ref"]:
        nxt = "The link is on its way. Ask if there's anything else."
    elif gap:
        nxt = f"Ask for {gap}, then call send_deposit_link with it."
    else:
        nxt = (
            "Wait for the caller's answer to texting the link, then call send_deposit_link with "
            "caller_confirmed set from it."
        )
    car = {"stock": dep["stock"]}
    lines = [
        f"Task: a deposit link for {cars.say_stock(car) if dep['stock'] else 'a car'}",
        "Name: " + (dep["name"] or "not given"),
        "Mobile: " + (contact.say_contact(dep) or "not given"),
        f"Link: sent ({dep['ref']})" if dep["ref"] else "",
    ]
    return confirm.call_state(lines, nxt)
