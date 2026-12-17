from _gen import *  # <AUTO GENERATED>
from functions import appointments, idnv, sms_capability

# Texts a topic may offer. appointment_confirmation carries no day, time or doctor, so it
# isn't offered until it does.
SMS_TEMPLATES = ("clinic_address",)
CALLING_NUMBER_QUESTION = "Shall I send it to the number you're calling from?"


@func_description(
    "Text the caller the practice address. Only call this when a topic's actions tell you to, with that sms_id."
)
@func_parameter("sms_id", "The SMS id the topic gives, e.g. 'clinic_address'.")
def start_sms_flow(conv: Conversation, sms_id: str):
    if not sms_capability.ready(conv, str(sms_id or "").strip()):
        return sms_capability.decline(conv)
    sms_id = (sms_id or "").strip()
    if sms_id not in SMS_TEMPLATES:
        conv.log.warning("Unknown sms_id", sms_id=sms_id)
        return (
            "There's no text for that. Say you're afraid you can't text that, offer to read it "
            "out instead, and carry on."
        )
    if sms_id == "clinic_address" and not appointments._attr(conv, "address"):
        # A blank address attribute: there's nothing to text.
        conv.write_metric("SMS_NO_ADDRESS")
        spoken = appointments._attr(conv, "address_info")
        if spoken:
            return (
                "CAN'T TEXT IT: say you're afraid you can't text the address, then give it: "
                f'"{spoken}" Ask if there\'s anything else.'
            )
        return (
            f'NO ADDRESS TO TEXT: say "{appointments.say_address(conv)}" Don\'t offer a text '
            "or give any address, and ask if there's anything else."
        )
    # Only called once the caller has agreed to a text: the offer was made (no transcript read).
    conv.write_metric("SMS_OFFERED", write_once=True)
    conv.write_metric("SMS_ACCEPTED", sms_id)
    calling = idnv.normalize_phone(conv.state.caller_phone)
    sms = {"template": sms_id, "pending": "", "unclear": 0}
    conv.goto_flow("sms_flow")
    if idnv.is_valid_phone(calling):
        sms["pending"] = "calling"
        conv.state.sms = sms
        return (
            f'Ask: "{CALLING_NUMBER_QUESTION}" A yes or an "okay": call send_text with '
            "use_calling_number 'true'."
        )
    conv.state.sms = sms
    return (
        "If they've already given a number, call send_text with it now; otherwise ask \"What "
        'mobile number should I send it to?"'
    )
