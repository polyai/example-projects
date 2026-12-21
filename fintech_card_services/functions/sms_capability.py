"""SMS requires operator commissioning and an environment-specific sender."""

from _gen import *  # <AUTO GENERATED>

UNAVAILABLE = "I'm afraid I can't send texts, but I can walk you through the steps over the phone now."
OFF_INSTRUCTIONS = (
    "SMS is unavailable. Never proactively offer a text or collect a mobile number for texting. "
    'If explicitly asked for a text, say: "' + UNAVAILABLE + '" '
    "Then help over the phone with the steps and facts you have. If you don't have a detail, "
    "say so; never make up steps or a link. Never say a text was sent."
)


@func_description("[UTIL] Operator-configured SMS capability, not callable directly")
def sms_capability(conv: Conversation):
    return "SMS capability helpers module."


def ready(conv, template: str = "") -> bool:
    # This template has no SMS sending flow.
    return False


def available_templates(conv) -> list[str]:
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    return [name for name in templates if ready(conv, name)]


def initialize(conv) -> None:
    options = available_templates(conv)
    conv.state.sms_options = ", ".join(options) or "none"
    conv.state.sms_capability_instructions = (
        "You can only send these texts: " + ", ".join(options) + ". "
        "Never offer a text or collect a texting number for anything else; say you can't send "
        "that text and help over the phone instead. Never say a text was sent until a tool "
        "says so."
        if options
        else OFF_INSTRUCTIONS
    )


def decline(conv) -> str:
    return f'SMS_UNAVAILABLE. Say: "{UNAVAILABLE}" ' + (
        "Help over the phone with the steps and facts you have; if you don't have a detail, "
        "say so. Don't collect a texting number, offer a text, make up steps or say a text was "
        "sent. Stay with the caller's task; transfer only if they ask."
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
