import re

from _gen import *  # <AUTO GENERATED>
from functions import idnv, sms_capability, visits
from functions.handoff import required_handoff as handoff
from functions.utils import variant_attr

CALLING_NUMBER_KEY = "sms_calling_number"
SMS_TEMPLATES = ("balance-due", "update-billing-info", "pay-online", "auto-payment")
CALLING_NUMBER_QUESTION = "Shall I send it to the number you're calling from?"
ASK_NUMBER = "What's the best mobile number to send it to?"
# No portal address in the variant: nothing to text, so the caller goes to the team (the
# portal topics have already offered that instead of a text).
NO_LINK_HANDOFF = (
    "I'm sorry, I don't have a link I can send you for that. Let me put you through to the "
    "team, who can help. One moment, please."
)


def spoken_url(url: str) -> str:
    """'https://www.example-services.com/portal' -> 'example-services dot com slash portal'."""
    text = re.sub(r"^https?://(www\.)?", "", (url or "").strip()).rstrip("/")
    return text.replace(".", " dot ").replace("/", " slash ")


def no_mobile_line(conv) -> str:
    url = variant_attr(conv, "customer_portal_url")
    if not url:
        return ""
    return (
        " If they don't have a mobile, say instead: \"No problem at all. You can find it at "
        f'{spoken_url(url)}."'
    )


@func_description("After the caller agrees to a text, send the topic's sms_id.")
@func_parameter("sms_id", "The topic's sms_id.")
def start_send_sms(conv: Conversation, sms_id: str):
    sms_id = str(sms_id or "").strip().lower()
    if sms_id not in SMS_TEMPLATES:
        conv.log.warning("Unknown sms_id", sms_id=sms_id)
        return (
            f"NOT STARTED: sms_id must be the topic's sms_id, one of {', '.join(SMS_TEMPLATES)}. "
            "Call again with it."
        )
    if not sms_capability.ready(conv, sms_id):
        return sms_capability.decline(conv)
    if not variant_attr(conv, "customer_portal_url"):
        conv.log.info("No customer_portal_url; not texting a link", sms_id=sms_id)
        return handoff(conv, "NO_PORTAL_LINK", NO_LINK_HANDOFF, "CUSTOMER_CARE")
    conv.write_metric("SMS_ACCEPTED")
    conv.state.sms = {"template": sms_id, "pending": "", "retries": 0, "sent_to": ""}
    conv.goto_flow("sms_flow")
    if idnv.is_valid_phone(idnv.normalize_phone(conv.state.caller_phone)):
        visits.mark_question(conv, CALLING_NUMBER_KEY, CALLING_NUMBER_QUESTION)
        return (
            f'Ask: "{CALLING_NUMBER_QUESTION}" Then call send_link with their answer, or with the '
            f"number they give instead.{no_mobile_line(conv)}"
        )
    return f'Ask: "{ASK_NUMBER}" Then call send_link with it.{no_mobile_line(conv)}'
