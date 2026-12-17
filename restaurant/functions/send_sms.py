from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_sms_enabled as get_sms_enabled
from functions.config_utils import is_write_enabled
from functions.phone_confirmation_utils import prepare_contact
from functions.sms_capability import decline, ready, send
from functions.util_functions import is_na as is_na
from functions.validate_and_save_phone_number import validate_and_save_phone_number


def sms_not_sent(conv: Conversation, why: str):
    """The text can't go out. Say so and carry on: a transfer here would drop a booking in progress."""
    conv.write_metric("SMS_FAILED")
    return (
        f"{why} Tell the user you can't text it, give them the information out loud if you "
        "have it, then carry on where you left off."
    )


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal helper that start_sms uses to send the text."
)
def send_sms(conv: Conversation):
    pass


def _send_sms(
    conv: Conversation,
    phone_number: str,
    sms_id: str,
    caller_confirmed: bool = False,
    caller_declined: bool = False,
):
    if not ready(conv, sms_id):
        return decline(conv)

    template = conv.sms_templates[sms_id]
    purpose = {
        "template": sms_id,
        "content": getattr(template, "content", None),
        "sender": template.phone_number,
    }
    phone_number, prompt = prepare_contact(
        conv,
        phone_number,
        "text",
        purpose=purpose,
        number_confirmed=caller_confirmed,
        number_declined=caller_declined,
    )
    if prompt:
        return prompt
    # Kept in state: project-specific SMS steps read it.
    conv.state.sms_id = sms_id

    conv.write_metric("SMS_ACCEPTED")

    # Validating the SMS number saves it as phone_number / country_code, which finalize_booking
    # books under (country_code is its proof a contact was collected). Keep the booking contact;
    # the SMS number goes in sms_phone_number.
    booking_phone_number = conv.state.get("phone_number")
    booking_country_code = conv.state.get("country_code")
    validation_result = validate_and_save_phone_number(
        conv, str(phone_number), check_mobile=True, early_validation_transfer=False
    )
    _restore(conv, "phone_number", booking_phone_number)
    _restore(conv, "country_code", booking_country_code)

    if validation_result.get("reason") == "validator_unavailable":
        # The number was never checked, so asking for another one wouldn't help.
        return sms_not_sent(conv, "The text message couldn't be sent.")
    if "e164" not in validation_result:
        return number_cant_be_texted(
            conv, sms_id, "That number can't be texted. Tell the user."
        )

    # prepare_contact gives a "+" number the caller confirmed. The validator reads it as given,
    # so the result never asks for a readback.
    e164_phone_number = validation_result["e164"]

    if not is_write_enabled(conv):
        return (
            "This environment cannot send texts. No text was sent; continue helping over the "
            "phone, then carry on where you left off."
        )
    if not send(conv, e164_phone_number, sms_id):
        return sms_not_sent(conv, "The text message couldn't be sent.")

    is_repeat_sms = conv.state.get("sms_phone_number") == e164_phone_number
    conv.state.sms_phone_number = e164_phone_number
    if conv.state.get("sms_unsent_id") == sms_id:
        conv.state.pop("sms_unsent_id", None)
    conv.write_metric("SMS_SENT")

    if is_repeat_sms:
        return "Let the user know that another text message has been sent. Then carry on where you left off."
    return "Let the user know you've just sent the text message, and that it might take a minute to arrive. Then carry on where you left off."


def number_cant_be_texted(conv: Conversation, sms_id: str, why: str):
    """The text needs another number: ask for it now, or after the booking if one is in progress."""
    why += " Give them the information out loud if you have it."
    if conv.current_flow == "make_booking":
        # A number read out mid-booking gets taken as the booking contact, so the text
        # waits: finalize_booking brings it back up (unsent_sms_reminder).
        conv.state.sms_unsent_id = sms_id
        return (
            f"{why} Say you'll sort the text out once the booking is done, then carry on with "
            "the booking. Don't ask for a number to text now."
        )
    return (
        f"{why} Ask which mobile number to text it to instead, with its country code, then call"
        f' start_sms again with that number, sms_id="{sms_id}" and number_confirmed=false.'
    )


def unsent_sms_reminder(conv: Conversation) -> str:
    """Once the booking is made: the instruction to send a text that couldn't go out during it."""
    sms_id = conv.state.pop("sms_unsent_id", None)
    if not sms_id:
        return ""
    return (
        " The text they asked for earlier couldn't go to their number. After confirming the"
        " booking, ask which mobile number to send it to, with its country code, then call"
        f' start_sms with that number, sms_id="{sms_id}" and number_confirmed=false.'
    )


def _restore(conv, key, value):
    """Put a state value back as it was before (unset if it was unset)."""
    if value is None:
        conv.state.pop(key, None)
    else:
        setattr(conv.state, key, value)
