"""Company contact details from the variant, as the sentences the agent says.

Onboarding leaves `address`, `address_info`, `phone_number`, `fraud_phone_number` and
`website_url` blank when it can't check them. A blank detail is never rendered as an empty
string and never made up: the fact built here says the agent doesn't have it to hand, and
points to the website if `website_url` is set. Topics and rules read these
sentences from state variables that `start_function` sets; they never render the raw attribute.
"""

from _gen import *  # <AUTO GENERATED>
from functions import billing, policy

TEAM_OFFER = "but our team can help with that. Would you like me to put you through?"


@func_description("[UTIL] Company contact helpers, not callable directly")
def company(conv: Conversation):
    return "Company contact module."


def attr(conv, name: str) -> str:
    return (getattr(conv.variant, name, "") or "").strip() if conv.variant else ""


def website_phrase(conv) -> str:
    """'our website, www.example.com', or just 'our website' when the address is blank."""
    website = attr(conv, "website_url")
    return f"our website, {website}" if website else "our website"


def website_aside(conv) -> str:
    """' (www.example.com)' for SMS steps that mention the website, or '' when it's blank."""
    website = attr(conv, "website_url")
    return f" ({website})" if website else ""


def address_line(conv) -> str:
    """Where we are, from `address_info` and `address`, or the not-to-hand sentence."""
    info, address = attr(conv, "address_info"), attr(conv, "address")
    if info and address and address not in info:
        return f"{info} The full address is {address}."
    if info:
        return info
    if address:
        return f"We're at {address}."
    website = attr(conv, "website_url")
    tail = f" It's on our website, {website}." if website else ""
    return f"You don't have our address to hand; never make one up.{tail}"


def contact_line(conv) -> str:
    """The rules.txt line on our phone number and website. A blank one is said to be not to
    hand, so the model never fills the gap itself."""
    phone = billing.say_phone(attr(conv, "phone_number"))
    website = attr(conv, "website_url")
    parts = [
        f"Our phone number, digit by digit: {phone}."
        if phone
        else "You don't have our phone number to hand; never make one up.",
        f"Website: {website}."
        if website
        else "You don't have our website address to hand; never make one up.",
    ]
    return " ".join(parts)


def fraud_line(conv) -> str:
    """What to say to a caller who only wants the fraud line's number."""
    spoken = billing.say_phone(attr(conv, "fraud_phone_number"))
    if spoken:
        return policy.fraud_open_line(conv, spoken)
    return (
        "I'm sorry, I don't have the fraud line's number in front of me, but I can put you "
        "through to our fraud team now. Would you like that?"
    )
