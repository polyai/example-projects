"""Texts go out whenever the project has an SMS number set up for the template.

The sender is the template's number in config/sms_templates.yaml (the platform sends from its
live number in every environment). With none, no text is offered, no texting number is taken
and no text is claimed as sent.
"""

import re

from _gen import *  # <AUTO GENERATED>

UNAVAILABLE = "I'm afraid I can't send texts, but I can walk you through the steps over the phone now."
OFF_INSTRUCTIONS = (
    "SMS is unavailable for every destination, including the calling number and another person's phone. Never imply it is available to the calling number or unavailable only to another number. Never proactively offer a text or collect a mobile number for texting. "
    'If explicitly asked for a text, say: "' + UNAVAILABLE + '" '
    "Then help over the phone using only steps or facts you have. If you don't know the "
    "detail, say so; never invent instructions "
    "or a link. For a tracking link, give the carrier and latest tracking details from the order "
    "tool instead; the returns portal is only for returns and exchanges. Never claim a text was "
    "sent. This overrides text offers in other instructions."
)


# The fictional senders templates used to ship. Agent Studio ignores an empty sender on a
# template update, so a project synced or created before they were blanked still has one.
PLACEHOLDER_SENDERS = frozenset({"+12015550100", "+15550100100"})


@func_description("[UTIL] Text message availability helpers, not callable directly")
def sms_capability(conv: Conversation):
    return "SMS capability helpers module."


def ready(conv, template: str = "") -> bool:
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    physical = (
        "store_link"
        if template
        in {"tracking_link", "website", "returns_portal", "store_locator", "promotions"}
        else template
    )
    selected = [templates.get(physical)] if physical else templates.values()
    return any(
        isinstance(getattr(value, "phone_number", None), str)
        and bool(re.fullmatch(r"\+[1-9]\d{7,14}", value.phone_number))
        and value.phone_number not in PLACEHOLDER_SENDERS
        for value in selected
    )


def available_templates(conv) -> list[str]:
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    names = [name for name in templates if ready(conv, name)]
    if ready(conv, "store_link"):
        names += [
            "tracking_link",
            "website",
            "returns_portal",
            "store_locator",
            "promotions",
        ]
    return names


def initialize(conv) -> None:
    options = available_templates(conv)
    conv.state.sms_options = ", ".join(options) or "none"
    store_links_ready = ready(conv, "store_link")
    conv.state.sms_store_link_instructions = (
        "When a topic gives a store link, call start_send_sms with its sms_id and "
        "caller_agreed='false' to get its offer. IDs: website, returns_portal, store_locator, "
        "promotions. Only use a link that the tool confirms is available."
        if store_links_ready
        else OFF_INSTRUCTIONS
    )
    conv.state.sms_tracking_instructions = (
        "A yes to the tool's text offer calls start_send_sms as the tool says. For a tracking "
        "number request, call get_order_status with caller_said='tracking_number'; only repeat "
        "the SMS offer if that tool returns one."
        if store_links_ready
        else OFF_INSTRUCTIONS
        + " A tracking-number request does not permit offering a text. "
        "Give only known shipment details; never invent or read a link."
    )
    conv.state.sms_send_instructions = (
        "Pass every answer about the destination to send_link, even a repeat; it owns retries "
        "and readback. Pass numbers exactly as given, never guessed or padded. A yes to the "
        "tool's calling-number question sets use_calling_number='true'; a yes to its alternate "
        "number readback sets number_confirmed='true'. A corrected number goes in phone_number. "
        "If no mobile, use the tool's no-mobile line. If they no longer want a text, say "
        "No problem. Is there anything else I can help with?"
        if store_links_ready
        else OFF_INSTRUCTIONS
        + " Call send_link with their latest answer to obtain the "
        "unavailable response; do not ask for or read back a texting number."
    )
    conv.state.sms_capability_instructions = (
        "You can text only these links: " + ", ".join(options) + ". "
        "Never offer or collect a texting number for anything else; say you can't send texts and "
        "help over the phone instead. Never say a text was sent unless the tool says it was."
        if options
        else OFF_INSTRUCTIONS
    )


def decline(conv) -> str:
    conv.state.sms = {}
    if conv.current_flow == "sms_flow":
        conv.exit_flow()
    return f'SMS_UNAVAILABLE. Say: "{UNAVAILABLE}" ' + (
        "Carry on over the phone using only steps or facts you have. "
        "If the information is unknown, say so. Do not collect a texting number, offer a text, "
        "invent guidance or claim a send. Stay with the caller's task; transfer only if requested."
    )


def send(conv, to_number: str, template: str) -> bool:
    if not ready(conv, template):
        return False
    try:
        response = conv.send_sms_template(to_number, template)
    except Exception as e:
        conv.log.warning(
            "SMS send failed",
            template=template,
            error_class=type(e).__name__,
            error=str(e),
        )
        return False
    return (
        isinstance(response, dict)
        and isinstance(response.get("sid"), str)
        and bool(response["sid"].strip())
        and not response.get("error_code")
        and response.get("status") not in ("failed", "undelivered", "canceled")
    )
