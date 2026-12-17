"""How a caller books a quoted stay: a texted link, the website, or the front desk.

No card details are ever taken by phone. Texting is off until the template has a sender number
(functions/sms_capability.py), so a quote ends with the website
(`booking_url`, else `website_url`). With neither, it offers a transfer to the front desk when
a number is set (config/handoffs.yaml), else a message for the front desk, else nothing.
"""

import re

from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, handoff, sms_capability, stays

TEMPLATE = "booking_link"  # config/sms_templates.yaml

TEXT = "text"
WEBSITE = "website"
FRONT_DESK = "front_desk"
MESSAGE = "message"
NO_ROUTE = "no_route"


@func_description("[UTIL] Booking link helpers, not callable directly")
def booking_link(conv: Conversation):
    return "Booking link helpers module."


def url(conv) -> str:
    return stays.attr(conv, "booking_url") or stays.attr(conv, "website_url")


def spoken_url(conv) -> str:
    """'www.example.com/book' from 'https://www.example.com/book/'."""
    return re.sub(r"^https?://", "", url(conv)).rstrip("/")


def mode(conv) -> str:
    if not url(conv):
        if handoff.transfer_configured(conv):
            return FRONT_DESK
        if connector_flows.flow_enabled(conv, "take_message"):
            return MESSAGE
        return NO_ROUTE
    if sms_capability.ready(conv, TEMPLATE):
        return TEXT
    return WEBSITE


def card_stop(conv) -> str:
    """Said when the caller starts reading a card number."""
    how = {
        TEXT: "I'll text you a secure link instead.",
        WEBSITE: "You can book securely on our website instead.",
        FRONT_DESK: "The front desk can help you book instead.",
        MESSAGE: "I can take a message for the front desk about the booking instead.",
        NO_ROUTE: "I can't take a booking on this call.",
    }[mode(conv)]
    return f"Please don't read your card number. {how}"


def without_text(conv) -> str:
    """What to do after a quote when the link can't be texted: the website, a transfer, a
    message for the front desk, or none of these."""
    route = mode(conv)
    never = " Never take card details by phone."
    if route == WEBSITE:
        return (
            f'Then say: "You can book it on our website, {spoken_url(conv)}." Don\'t offer a '
            f"text or ask for a number.{never}"
        )
    if route == FRONT_DESK:
        return (
            "Then offer to put them through to the front desk to book it; if they'd like that, "
            f"hand the call off. Don't offer a text or a website.{never}"
        )
    if route == MESSAGE:
        return (
            "Then offer to take a message for the front desk with the stay they'd like; if they "
            "want one, call start_message with reason 'other'. Never say it's booked or held, or "
            "promise a callback. Don't offer a text, a website or a transfer." + never
        )
    return (
        "Then say you can't book it on this call. Don't offer a text, a website, a transfer or "
        f"a message.{never}"
    )
