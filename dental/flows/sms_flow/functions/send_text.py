from _gen import *  # <AUTO GENERATED>
from functions import appointments, idnv, sms_capability
from functions.handoff import required_handoff as handoff

MAX_UNCLEAR = 3  # unusable numbers before the team
CALL_AGAIN = (
    "Then call send_text again with whatever they say, even if it's the same as before."
)
CALLING_NUMBER_QUESTION = "Shall I send it to the number you're calling from?"
FAILED_UTTERANCE = (
    "I'm sorry, that text didn't go through. I'll put you through to the team, who can help. "
    "One moment, please."
)
UNCLEAR_UTTERANCE = (
    "I'm sorry, I'm still not catching the number. I'll put you through to the team, who can "
    "help. One moment, please."
)


def readback(digits: str) -> str:
    """'That's nine one seven, five five five, zero one four two. Shall I send it there?'"""
    return f"That's {idnv.spell_phone(digits)}. Shall I send it there?"


def sms_state(conv) -> dict:
    sms = conv.state.sms
    if isinstance(sms, dict):
        return dict(sms)
    return {"template": "clinic_address", "pending": "", "unclear": 0}


def ask_calling_number(conv, sms: dict) -> str:
    """The question about texting the number they're calling from (never read out)."""
    sms.update(pending="calling")
    conv.state.sms = sms
    return (
        f'Ask: "{CALLING_NUMBER_QUESTION}" A yes or an "okay": call send_text with '
        "use_calling_number 'true'."
    )


def _send(conv, sms: dict, digits: str, own_number: bool):
    if not sms_capability.ready(conv, sms["template"]):
        return sms_capability.decline(conv)
    if not sms_capability.send(conv, idnv.to_e164(digits), sms["template"]):
        conv.write_metric("SMS_FAILED")
        return sms_capability.decline(conv)
    conv.write_metric("SMS_SENT", sms["template"])
    sms.update(pending="", sent=True)
    conv.state.sms = sms
    conv.exit_flow()
    where = "over to you" if own_number else "to that number"
    return appointments.done(
        f"I've sent the address {where} now. {appointments.ANYTHING_ELSE}", "SENT"
    )


@func_description(
    "Settle the number to text the practice address to, read it back, and send it once the caller agrees."
)
@func_parameter(
    "use_calling_number",
    "'true' only if the caller's latest reply agreed to the question about sending it to the number they're calling from. 'Okay' or 'sure' to that question is agreement.",
)
@func_parameter(
    "phone_number",
    "The number the caller gave to send it to, as digits. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "number_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned for this number. 'Okay', 'sure' or 'sounds good' to that question is agreement; a different number, or real hesitation, is not.",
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
            or "clinic_address"
        ),
    ):
        return sms_capability.decline(conv)
    sms = sms_state(conv)
    if sms.get("sent"):
        return (
            "ALREADY SENT: the address has been texted. Ask if there's anything else."
        )
    calling = idnv.normalize_phone(conv.state.caller_phone)
    given = str(phone_number or "").strip()

    if not given and str(use_calling_number).strip().lower() == "true":
        if not idnv.is_valid_phone(calling):
            return 'There\'s no number to use from this call. Ask: "What mobile number should I send it to?"'
        if sms.get("pending") != "calling":
            # Nothing is sent until the calling-number question has been asked; the send
            # uses that offer up.
            return ask_calling_number(conv, sms)
        return _send(conv, sms, calling, own_number=True)

    if given:
        digits = idnv.read_phone(conv, given)
        if not idnv.is_valid_phone(digits):
            sms["unclear"] = int(sms.get("unclear") or 0) + 1
            conv.state.sms = sms
            if sms["unclear"] >= MAX_UNCLEAR:
                return handoff(conv, "SMS_NUMBER_NOT_CAPTURED", UNCLEAR_UTTERANCE)
            return (
                f'NOT A FULL NUMBER (attempt {sms["unclear"]} of {MAX_UNCLEAR}): say "Sorry, I '
                "didn't catch all of that. Could you say the number again for me?\" Never repeat "
                f"the digits they said. {CALL_AGAIN}"
            )
        confirmed = str(number_confirmed).strip().lower() == "true"
        if confirmed and digits == sms.get("pending"):
            return _send(conv, sms, digits, own_number=digits == calling)
        sms.update(pending=digits)
        conv.state.sms = sms
        line = appointments.say_line(conv, readback(digits))
        return (
            f'NOT SENT YET: say "{line}" Then wait for their answer. A yes or an "okay": call '
            "send_text with the same number and number_confirmed 'true'. Never pass 'true' "
            "before the caller has confirmed this read-back."
        )

    if str(number_confirmed).strip().lower() == "true" and idnv.is_valid_phone(
        sms.get("pending") or ""
    ):
        return _send(conv, sms, sms["pending"], own_number=sms["pending"] == calling)

    if idnv.is_valid_phone(calling):
        return ask_calling_number(conv, sms)
    return 'Ask: "What mobile number should I send it to?"'
