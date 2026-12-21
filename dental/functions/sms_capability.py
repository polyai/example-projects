"""Texts go out whenever the project has an SMS number set up for the template.

The sender is the template's number in config/sms_templates.yaml (the platform sends from its
live number in every environment). With none, no text is offered, no texting number is taken
and no text is claimed as sent.
"""

import re

from _gen import *  # <AUTO GENERATED>

UNAVAILABLE = "I'm afraid I can't send texts, but I can walk you through the steps over the phone now."
OFF_INSTRUCTIONS = (
    "SMS is unavailable. Never proactively offer a text or collect a mobile number for texting. "
    'If explicitly asked for a text, say: "' + UNAVAILABLE + '" '
    "Then help over the phone using only steps or facts you know. If you don't have the detail, "
    "say so; never invent instructions or a link. Never claim a text was sent. This overrides text offers in other instructions."
)


# The fictional senders templates used to ship. Agent Studio ignores an empty sender on a
# template update, so a project synced or created before they were blanked still has one.
PLACEHOLDER_SENDERS = frozenset({"+12015550100", "+15550100100"})


@func_description("[UTIL] Texting helpers, not callable directly")
def sms_capability(conv: Conversation):
    return "SMS capability helpers module."


def ready(conv, template: str = "") -> bool:
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    selected = [templates.get(template)] if template else templates.values()
    return any(
        isinstance(getattr(value, "phone_number", None), str)
        and bool(re.fullmatch(r"\+[1-9]\d{7,14}", value.phone_number))
        and value.phone_number not in PLACEHOLDER_SENDERS
        for value in selected
    )


def available_templates(conv) -> list[str]:
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    return [name for name in templates if ready(conv, name)]


def initialize(conv) -> None:
    options = available_templates(conv)
    conv.state.address_sms_instructions = (
        'When an actual address is available, offer "Would you like me to text you the address?" '
        'If explicitly requested or accepted, call start_sms_flow with sms_id="clinic_address"; '
        "never collect a texting number yourself."
        if ready(conv, "clinic_address")
        else OFF_INSTRUCTIONS
    )
    conv.state.sms_options = ", ".join(options) or "none"
    conv.state.sms_capability_instructions = (
        "You can only send these texts: " + ", ".join(options) + ". "
        "Never offer a text or collect a texting number for anything else: say you can't send "
        "texts and help over the phone instead. Never say a text was sent unless the send tool "
        "says it was."
        if options
        else OFF_INSTRUCTIONS
    )


def decline(conv) -> str:
    conv.state.sms = {}
    if conv.current_flow == "sms_flow":
        conv.exit_flow()
    return f'SMS_UNAVAILABLE. Say: "{UNAVAILABLE}" ' + (
        "Continue over the phone using only steps or facts you know. "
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
