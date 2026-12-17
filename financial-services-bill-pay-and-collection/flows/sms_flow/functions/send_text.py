from _gen import *  # <AUTO GENERATED>
from functions import billing, idnv, sms_capability
from functions.handoff import required_transfer as transfer
from functions.start_send_sms import (
    ACCOUNT_NUMBER_QUESTION,
    ACCOUNT_TEMPLATES,
    ALREADY_SENT,
    account_number,
    ask,
    calling_number,
    first_question,
    fresh,
)

MAX_UNCLEAR = 3  # numbers that aren't a full phone number before the transfer
TOOL = "send_text"
CALL_AGAIN = (
    f"Then call {TOOL} again with whatever number they say, even if it's the same."
)
OTHER_NUMBER_QUESTION = "What number should I send it to?"
SENT = "I've sent that over to you now. It may take a minute to arrive. Is there anything else I can help with?"
SENT_CONFIRMATION = (
    "I've sent your confirmation over now. Is there anything else I can help with?"
)
CONFIRMATION_ONLY_OURS = (
    "I'm afraid I can only text a confirmation to the number you're calling from or the one on "
    "your account. I can read the confirmation number out again, if that helps."
)


def number_question(digits: str) -> str:
    """The readback of a number the caller gave, then the question."""
    return f"That's {idnv.spell_phone(digits)}. Shall I send it there?"


def _sms(conv) -> dict:
    sms = conv.state.sms
    return dict(sms) if isinstance(sms, dict) else fresh("")


def _send(conv, sms: dict, digits: str):
    if not sms_capability.ready(conv, sms["template"]):
        return sms_capability.decline(conv)
    if not sms_capability.send(conv, idnv.to_e164(digits), sms["template"]):
        conv.write_metric("SMS_FAILED")
        return sms_capability.decline(conv)
    conv.write_metric("SMS_SENT", sms["template"])
    sms.update(sent_to=digits, pending="", offered="")
    conv.state.sms = sms
    if sms["template"] not in ACCOUNT_TEMPLATES:
        conv.state.sms_phone_number = digits
    sent = conv.state.sms_sent if isinstance(conv.state.sms_sent, list) else []
    conv.state.sms_sent = sent + [sms["template"]]
    conv.exit_flow()
    line = SENT_CONFIRMATION if sms["template"] in ACCOUNT_TEMPLATES else SENT
    return f'SENT. Say: "{line}" Then wait for their answer.'


def _confirmation_elsewhere(conv) -> str:
    conv.exit_flow()
    spoken = conv.state.last_confirmation_spoken or billing.say_digits(
        conv.state.last_confirmation_number
    )
    return (
        f'Say: "{CONFIRMATION_ONLY_OURS}" If they\'d like that, say: "It\'s {spoken}." a little '
        "slower, then ask if there's anything else."
    )


@func_description(
    "Pass every answer exactly, including incomplete numbers; tool checks destination and supplies readback before sending."
)
@func_parameter(
    "use_calling_number",
    "'true' only if the caller's latest reply agreed to this tool's question about the number they're calling from. A yes, 'okay', 'sure' or 'go on' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
@func_parameter(
    "phone_number",
    "Number THIS turn as digits/E.164, + first if a country code is given; apply explicit partial corrections to the readback number and pass full result. Never add/guess digits.",
)
@func_parameter(
    "number_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned (\"Shall I send it there?\", or the same number as before, or the number on their account). A yes, 'okay', 'sure' or 'go on' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
def send_text(
    conv: Conversation,
    flow: Flow,
    use_calling_number: str,
    phone_number: str,
    number_confirmed: str,
):
    if not sms_capability.ready(
        conv,
        (
            (conv.state.sms if isinstance(conv.state.sms, dict) else {}).get("template")
            or ""
        ),
    ):
        return sms_capability.decline(conv)
    sms = _sms(conv)
    if sms["sent_to"]:
        conv.exit_flow()
        return f'ALREADY SENT: don\'t send it again. Say: "{ALREADY_SENT}" Then wait for their answer.'
    confirmation = sms["template"] in ACCOUNT_TEMPLATES
    calling = calling_number(conv)
    yes = (
        str(use_calling_number).strip().lower() == "true"
        or str(number_confirmed).strip().lower() == "true"
    )
    said = str(phone_number or "").strip()
    # The form only (digits or E.164); the platform's validator then says whether
    # it's a full number.
    form = idnv.normalize_phone(said) if said else ""
    digits = idnv.read_phone(conv, said) if form else ""

    if said and not form and not yes:
        # Not digits or E.164: the value is wrong, not the caller, so it isn't an attempt.
        return (
            "Pass the number as digits or E.164, never as words. If they haven't said it yet, "
            f'say "Go ahead" and wait for it. {CALL_AGAIN}'
        )
    if said and form and not (yes and digits and digits == sms["pending"]):
        if confirmation:
            if digits and digits in (calling, account_number(conv)):
                # The number on the account, or the one they're calling from, said out loud: it
                # answers the question. It's an ID&V number, so it isn't read back.
                return _send(conv, sms, digits)
            return _confirmation_elsewhere(conv)
        if not digits:
            sms["retries"] += 1
            conv.state.sms = sms
            if sms["retries"] >= MAX_UNCLEAR:
                return transfer(
                    conv,
                    "SMS_PHONE_NUMBER_COLLECTION_FAIL",
                    "I'm sorry, I'm still not getting that. I'll put you through to a colleague "
                    "who can help. One moment, please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {sms['retries']} of {MAX_UNCLEAR}): don't read it "
                "back. Say: \"Sorry, I didn't catch all of that. Could you give me the full "
                'number, including the area code?" ' + CALL_AGAIN
            )
        sms.update(pending=digits, offered="number")
        conv.state.sms = sms
        return (
            f'READ BACK: say, in these words: "{number_question(digits)}" Then wait for their '
            "answer."
        )

    if yes:
        if (
            str(use_calling_number).strip().lower() == "true"
            and calling
            and not sms["pending"]
        ):
            sms["pending"] = calling
        if sms["pending"]:
            return _send(conv, sms, sms["pending"])
        return first_question(conv, sms)

    # A no, or an answer that isn't a yes.
    if sms["offered"] == "caller_id" and confirmation:
        account = account_number(conv)
        if account and account != calling:
            return ask(conv, sms, "account", ACCOUNT_NUMBER_QUESTION, account)
        return _confirmation_elsewhere(conv)
    if sms["offered"] == "account":
        return _confirmation_elsewhere(conv)
    if sms["offered"] in ("caller_id", "previous", "number"):
        sms.update(offered="ask", pending="")
        conv.state.sms = sms
        return f'Ask: "{OTHER_NUMBER_QUESTION}" {CALL_AGAIN}'
    if not sms["offered"]:
        return first_question(conv, sms)
    return (
        "If they no longer want the text, say that's fine and ask if there's anything else. If "
        "they don't have a mobile, give the one or two steps out loud, or point them to our "
        f"website. Otherwise ask for the mobile number to send it to. {CALL_AGAIN}"
    )
