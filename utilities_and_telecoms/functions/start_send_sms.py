from _gen import *  # <AUTO GENERATED>
from functions import billing, company, idnv, sms_capability

# Questions held in code (design 2.4). None of them says a number.
CALLING_NUMBER_QUESTION = "Shall I send it to the number you're calling from?"
ACCOUNT_NUMBER_QUESTION = "Shall I send it to the number on your account?"
SAME_NUMBER_QUESTION = "Shall I send it to the same number as before?"
WHICH_NUMBER_QUESTION = "What's the best mobile number to send it to?"
ALREADY_SENT = (
    "I've already sent that one, so it should be with you shortly. Is there anything else I can "
    "help with?"
)
NO_PAYMENT_TO_CONFIRM = (
    "I can only text a confirmation for a payment made on this call."
)

# Templates that carry account details: strict ID&V first, and only to the number the caller is
# calling from or the number on the account, so a payment is never shown to someone else.
ACCOUNT_TEMPLATES = ("payment_confirmation",)
# Templates whose point is the website link. Onboarding leaves `website_url` blank when it
# can't check it; then these aren't sent, rather than texting a link with no address in it.
LINK_TEMPLATES = ("pay_online",)
NO_LINK = (
    "That text is a link to our website, and there's no website address to send. Say you're "
    "sorry, you can't text that one, then offer to put them through to the team. Yes → hand the call off. "
    "Never make up a web address."
)


def fresh(sms_id: str) -> dict:
    return {
        "template": sms_id,
        "pending": "",  # the number a yes would send to
        "offered": "",  # what the last question asked about: caller_id | account | previous | number | ask
        "retries": 0,
        "sent_to": "",
    }


def calling_number(conv) -> str:
    digits = conv.state.caller_phone or ""  # the caller ID, read by idnv.read_phone
    return digits if idnv.is_valid_phone(digits) else ""


def account_number(conv) -> str:
    """The verified account's phone number, never said aloud."""
    digits = idnv.state(conv).get("phone") or ""
    return (
        digits
        if idnv.is_verified(conv, idnv.STRICT) and idnv.is_valid_phone(digits)
        else ""
    )


def ask(conv, sms: dict, offered: str, question: str, pending: str = "") -> str:
    sms.update(offered=offered, pending=pending)
    conv.state.sms = sms
    return f'Ask, in these words: "{question}" Then call send_text with their answer.'


def first_question(conv, sms: dict) -> str:
    """The first number question for this text."""
    calling = calling_number(conv)
    if sms["template"] in ACCOUNT_TEMPLATES:
        if calling:
            return ask(conv, sms, "caller_id", CALLING_NUMBER_QUESTION, calling)
        return ask(conv, sms, "account", ACCOUNT_NUMBER_QUESTION, account_number(conv))
    previous = conv.state.sms_phone_number or ""  # a number send_text took
    if idnv.is_valid_phone(previous):
        return ask(conv, sms, "previous", SAME_NUMBER_QUESTION, previous)
    if calling:
        return ask(conv, sms, "caller_id", CALLING_NUMBER_QUESTION, calling)
    sms.update(offered="ask", pending="")
    conv.state.sms = sms
    return (
        "If they've already said a number to text, call send_text with it now, before you reply. "
        f'Otherwise ask: "{WHICH_NUMBER_QUESTION}" Then call send_text with what they say.'
    )


@func_description(
    "Send topic sms_id or this-call payment_confirmation. Caller-requested text: call immediately; otherwise require acceptance of topic offer."
)
@func_parameter("sms_id", "The SMS id the topic or tool gives, e.g. 'pay_online'.")
def start_send_sms(conv: Conversation, sms_id: str):
    if not sms_capability.ready(conv, str(sms_id or "").strip()):
        return sms_capability.decline(conv)
    sms_id = (sms_id or "").strip()
    templates = conv.sms_templates if isinstance(conv.sms_templates, dict) else {}
    if templates and sms_id not in templates and sms_id.lower() in templates:
        sms_id = sms_id.lower()
    if templates and sms_id not in templates:
        conv.log.warning("Unknown sms_id", sms_id=sms_id)
        return (
            "That text message isn't available. Say you can't send that one, give the one or two "
            "steps out loud instead, and ask if there's anything else."
        )

    if sms_id in LINK_TEMPLATES and not company.attr(conv, "website_url"):
        conv.write_metric("SMS_NO_LINK", sms_id)
        return NO_LINK

    if sms_id in ACCOUNT_TEMPLATES:
        gate = billing.gate(conv, "sms_flow")
        if gate:
            conv.state.sms = fresh(sms_id)
            return gate
        if not conv.state.last_confirmation_number:
            return f'Say: "{NO_PAYMENT_TO_CONFIRM}" Then ask if there\'s anything else.'

    sent = conv.state.sms_sent if isinstance(conv.state.sms_sent, list) else []
    if sms_id in sent:
        return f'ALREADY SENT: don\'t send it again. Say: "{ALREADY_SENT}" Then wait for their answer.'

    conv.write_metric("SMS_ACCEPTED")
    sms = fresh(sms_id)
    conv.goto_flow("sms_flow")
    return first_question(conv, sms)
