from _gen import *  # <AUTO GENERATED>
from functions.result_helpers import create_error_result, create_transfer_result
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import (
    is_valid_potential_mobile_number,
    looks_like_phone_number,
    read_phone_number,
)


# Project-specific code calls this with early_validation_transfer=True.
@func_description(
    "[DO NOT CALL] Validates and saves a phone number to conversation state. Other tools call this internally."
)
@func_parameter("phone_number", "The phone number string to validate")
@func_parameter(
    "check_mobile",
    "If True, check if the number is a mobile number (for SMS or bookings with cancellation policy)",
)
@func_parameter(
    "early_validation_transfer",
    "If True, transfer on early validation failures. If False, return error dict for caller to handle",
)
def validate_and_save_phone_number(
    conv: Conversation,
    phone_number: str,
    check_mobile: bool,
    early_validation_transfer: bool,
):
    """
    Validates and saves a phone number to conversation state.

    Args:
      conv: Conversation object
      phone_number: Phone number string to validate
      check_mobile: If True, check if the number is a mobile number (for SMS or bookings with cancellation policy)
      early_validation_transfer: If True, transfer on early validation failures (format/entity validation).
                                  If False, return error result for caller to handle.

    Returns:
      On success: dict with 'e164': E.164 formatted phone number (e.g., '+447455701126'), and
        'read_back' when read_phone_number says to read it back: the instruction to
        read it back to the caller before using it.
      On failure: structured result dict (type="error" with reason, or type="transfer")
    """

    def failed(message, reason):
        if early_validation_transfer:
            return create_transfer_result(
                transfer_call(conv, "phone_number_collection_failed")
            )
        return create_error_result(message, reason=reason)

    if not looks_like_phone_number(phone_number):
        return failed(
            "It seems like the phone number might be invalid. Ask the user for their number again.",
            "early_validation",
        )

    # Validate via entity validation API — the source of truth for country_code and national_number
    try:
        response, needs_read_back = read_phone_number(conv, phone_number)
    except Exception as e:
        conv.log.error("Entity validation API unavailable", error_type=type(e).__name__)
        # The text can quote the caller's number: Studio only.
        conv.log.error(
            "Entity validation API unavailable: details", error=str(e), is_pii=True
        )
        return failed(
            "We're having trouble validating your phone number right now. Please try again.",
            "validator_unavailable",
        )

    # Also when neither the site's country nor the retry could read a national number.
    if not response:
        return failed(
            "It seems like the phone number might be invalid. Ask the user for their number again. Make sure to ask for the number with the country code included.",
            "early_validation",
        )

    details = response.details or {}
    if "country_code" not in details or "national_number" not in details:
        conv.log.error(
            "Validator response missing country_code or national_number",
            has_country_code="country_code" in details,
            has_national_number="national_number" in details,
        )
        return failed(
            "We're having trouble validating your phone number right now. Please try again.",
            "validator_unavailable",
        )

    phone_number_in_e164 = response.message
    country_code = int(details["country_code"])
    national_number = str(details["national_number"])

    if check_mobile:
        if not is_valid_potential_mobile_number(country_code, national_number):
            return create_error_result(
                "The phone number provided is not a mobile number. Ask the user for a mobile number.",
                reason="not_mobile",
            )

    # Saved only once every check has passed: country_code is what
    # finalize_booking treats as proof a number was collected, so a rejected
    # landline must not leave it set.
    conv.state.country_code = country_code
    conv.state.phone_number = national_number

    if needs_read_back:
        return {
            "e164": phone_number_in_e164,
            "read_back": f"Read the number back to the user as {phone_number_in_e164}, country code included, and check it's right before using it.",
        }
    return {"e164": phone_number_in_e164}


def saved_number_message(result: dict, message: str) -> str:
    """A tool's message for a saved number, after the read-back the number needs, if any."""
    read_back = result.get("read_back")
    return f"{read_back} {message}" if read_back else message
