from _gen import *  # <AUTO GENERATED>
from functions.util_functions import (
    spelling_to_name,
    unspelled_name_message,
    unspelled_name_parts,
)
from functions.utterances import shuffle_delay_group
from functions.write_confirmation_utils import confirmed


@func_description(
    "Save the caller's name: straight away if they spelled both names themselves; if you had to work out any of the spelling, only after you have read it back and they have confirmed it."
)
@func_parameter(
    "first_name_spelling",
    'The first name spelled letter by letter, separated by spaces (e.g. "A J E E T"). Never the whole word. Keep accents and apostrophes (e.g. "J O S É"). Include a middle name or second first name here.',
)
@func_parameter(
    "last_name_spelling",
    'The last name spelled letter by letter, separated by spaces (e.g. "P R A B U"). Never the whole word. Keep accents, and write an apostrophe as \' (e.g. "O \' S U L L I V A N") and a double letter twice. Pass "-" only if the caller has no surname or refuses to give it.',
)
@func_parameter(
    "spelling_read_back",
    "false unless you read the spelling back and the caller said yes to it; false when they spelled it and you saved it as given, or when unsure.",
)
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=4,
    delay_responses=[
        ("$delay_control_name_collection_1", 1),
        ("$delay_control_name_collection_2", 2),
        ("$delay_control_name_collection_3", 3),
        ("$delay_control_name_collection_4", 4),
    ],
)
def customer_name_given(
    conv: Conversation,
    flow: Flow,
    first_name_spelling: str,
    last_name_spelling: str,
    spelling_read_back: bool,
):
    shuffle_delay_group(conv, "DELAY_CONTROL_NAME_COLLECTION", 4)
    # A whole word means the LLM skipped the spelling step - send it back.
    unspelled = unspelled_name_parts(first_name_spelling, last_name_spelling)
    if unspelled:
        for part in unspelled:
            conv.write_metric(
                "LARGE_PARTY_FIRST_NAME_SPELLING_ASKED"
                if part == "first"
                else "LARGE_PARTY_LAST_NAME_SPELLING_ASKED"
            )
        conv.log.info("customer_name_given called without a spelling", parts=unspelled)
        return unspelled_name_message(unspelled)

    last_name_refused = str(last_name_spelling).strip() == "-"
    conv.state.last_name_missing = last_name_refused
    # Anything but true leaves the name to be said in the booking question.
    conv.state.name_read_back = confirmed(spelling_read_back)
    conv.state.first_name_spelling = spelling_to_name(first_name_spelling)
    conv.state.last_name_spelling = (
        conv.state.first_name_spelling
        if last_name_refused
        else spelling_to_name(last_name_spelling)
    )

    conv.write_metric("LARGE_PARTY_FIRST_NAME_COLLECTED")
    if last_name_refused:
        conv.write_metric("LARGE_PARTY_LAST_NAME_MISSING")
    else:
        conv.write_metric("LARGE_PARTY_LAST_NAME_COLLECTED")

    prefix = (
        "Let the user know that not providing a surname is not a problem. "
        if last_name_refused
        else ""
    )
    return f"{prefix}The name is saved. Next: call collect_phone_number."
