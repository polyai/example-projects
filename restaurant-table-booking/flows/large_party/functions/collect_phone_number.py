from _gen import *  # <AUTO GENERATED>
from functions.phone_collection_utils import resolve_or_prompt_for_phone_number
from functions.phone_confirmation_utils import (
    record_collected_contact,
    record_phone_validation_error,
)
from functions.validate_and_save_phone_number import validate_and_save_phone_number


@func_description(
    'Ask about and save the mobile number for this inquiry. Call once with phone_number omitted to find out what to ask the user; call again with their answer ("-" or the digits they gave), and number_confirmed once they confirm the readback.'
)
@func_parameter(
    "phone_number",
    'Default to "N/A" the first time you call this for an inquiry - the result tells you what to ask. On the follow-up call, pass "-" if the user agreed to use the number they\'re calling from, or the number they gave as digits or E.164.',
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
        conv, phone_number, "inquiry", number_confirmed, number_declined
    )
    if prompt:
        if isinstance(prompt, dict) and prompt.get("type") == "transfer":
            conv.exit_flow()
            return prompt["data"]
        return prompt

    result = validate_and_save_phone_number(
        conv, str(phone_number), check_mobile=False, early_validation_transfer=False
    )

    if result.get("type") == "error":
        recovery = record_phone_validation_error(conv, "inquiry", phone_number, result)
        if recovery is not None:
            conv.exit_flow()
            return recovery
        return result["message"]

    if not record_collected_contact(conv, result):
        return "The selected contact changed. Collect and confirm the contact again before proceeding."
    conv.write_metric("LARGE_PARTY_PHONE_NUMBER_COLLECTED", write_once=True)
    if conv.state.restaurant_collected_contact.get("source") == "caller_id":
        conv.write_metric("LARGE_PARTY_CALLER_NUMBER_USED", write_once=True)
    return "Phone number saved. Now collect the event date, time, party size, and a short description, then call handle_submit_large_party_inquiry."
