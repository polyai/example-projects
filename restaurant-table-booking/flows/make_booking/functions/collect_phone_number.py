from _gen import *  # <AUTO GENERATED>
from flows.make_booking.functions.route_booking_phase import _advance_booking_phase
from functions.phone_collection_utils import resolve_or_prompt_for_phone_number
from functions.phone_confirmation_utils import (
    needs_mobile,
    record_collected_contact,
    record_phone_validation_error,
)
from functions.validate_and_save_phone_number import validate_and_save_phone_number


@func_description(
    "Collect/save booking contact. Initially omit phone_number; follow returned questions until saved."
)
@func_parameter(
    "phone_number",
    'Initially N/A. "-" only for consent to use caller number; otherwise the number as digits or E.164.',
)
@func_parameter(
    "number_confirmed",
    "true only when the caller said yes to your readback of this number; otherwise false.",
)
@func_parameter(
    "number_declined",
    "true only if the caller said no to your readback without giving another number; otherwise false.",
)
def collect_phone_number(
    conv: Conversation,
    flow: Flow,
    phone_number: str,
    number_confirmed: bool,
    number_declined: bool,
):
    phone_number, prompt = resolve_or_prompt_for_phone_number(
        conv, phone_number, "booking", number_confirmed, number_declined
    )
    if prompt:
        if isinstance(prompt, dict) and prompt.get("type") == "transfer":
            conv.exit_flow()
            return prompt["data"]
        return prompt

    result = validate_and_save_phone_number(
        conv,
        str(phone_number),
        check_mobile=needs_mobile(conv, "booking"),
        early_validation_transfer=False,
    )

    if result.get("type") == "error":
        recovery = record_phone_validation_error(conv, "booking", phone_number, result)
        if recovery is not None:
            conv.exit_flow()
            return recovery
        return result["message"]

    if not record_collected_contact(conv, result):
        return "The selected contact changed. Collect and confirm the contact again before proceeding."
    conv.write_metric("CREATE_BOOKING_PHONE_NUMBER_COLLECTED")

    if not conv.state.get("res_token"):
        # Called before a table is held (e.g. a number read out early): finalizing now would fail.
        return (
            "Phone number saved. No table is held yet, so the booking is NOT made: go back to "
            "the booking step you were on and carry on from there."
        )
    _advance_booking_phase(conv, flow)
    return "Phone number saved. Now collect any booking notes and dietary requirements, then call handle_finalize_booking."
