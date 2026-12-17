from _gen import *  # <AUTO GENERATED>
from functions.util_functions import is_na, usable_caller_id
from functions.validate_and_save_phone_number import (
    saved_number_message,
    validate_and_save_phone_number,
)


@func_description(
    'Save the phone number the booking was made under, so it can be looked up. Pass the number as the user gave it, keeping any + and country code, or "-" to use the number they\'re calling from.'
)
@func_parameter(
    "phone_number",
    'The mobile number the booking was made under, or "-" to use the number they are calling from.',
)
def collect_phone_number(conv: Conversation, flow: Flow, phone_number: str):
    used_caller_number = False
    if is_na(conv, phone_number):
        caller = usable_caller_id(conv)
        if not caller:
            return (
                "You do not have a phone number to look up. Ask the user for the mobile "
                "number they used when making the booking, then call collect_phone_number again."
            )
        phone_number = caller
        used_caller_number = True

    result = validate_and_save_phone_number(
        conv, str(phone_number), check_mobile=False, early_validation_transfer=False
    )

    if result.get("type") == "error":
        return result["message"]

    conv.state.used_caller_number_for_lookup = used_caller_number
    return saved_number_message(
        result,
        "Phone number saved. Now call handle_get_bookings with the intent (confirm, cancel, or modify).",
    )
