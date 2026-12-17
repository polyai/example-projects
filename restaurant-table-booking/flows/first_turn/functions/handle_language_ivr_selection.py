from _gen import *  # <AUTO GENERATED>
from functions.guest_search import get_recognised_guest_greeting
from functions.language_utils import language_entry, set_language_rules
from functions.start_function import IVR_LANGUAGE_NAMES
from functions.utterances import sync_delay_control_vars


@func_description(
    "Handle the user's DTMF language selection from the IVR menu. Call this when the user presses a digit to select their preferred language."
)
@func_parameter("digit", "The DTMF digit pressed by the user.")
def handle_language_ivr_selection(conv: Conversation, flow: Flow, digit: str):
    ivr_map = conv.state.get("ivr_language_map")
    if not ivr_map or not isinstance(ivr_map, dict):
        conv.log.warning("No IVR language map found in state")
        conv.exit_flow()
        greeting = conv.variant.greet_message or "How can I help you today?"
        return f'NO LANGUAGE MENU: carrying on in the current language. Say: "{greeting}" Then wait for their answer.'

    selected_code = ivr_map.get(str(digit))
    if not selected_code:
        valid_range = f"1-{len(ivr_map)}"
        return (
            f"That wasn't a valid option. Please press a number between {valid_range}."
        )

    conv.set_language(selected_code)
    conv.state.language = selected_code
    conv.state.language_to_speak = language_entry(
        IVR_LANGUAGE_NAMES, selected_code, "IVR language name"
    )

    set_language_rules(conv)
    sync_delay_control_vars(conv)

    conv.write_metric("LANGUAGE_SELECTED", selected_code, write_once=True)

    conv.exit_flow()

    if recognised_greeting := get_recognised_guest_greeting(conv):
        return f"Translate and speak EVERYTHING in {conv.state.language_to_speak}. {recognised_greeting}"

    greeting = conv.variant.greet_message or "How can I help you today?"
    return f'Translate the following greeting into {conv.state.language_to_speak} and say it EXACTLY as translated with no preamble, filler, or acknowledgement: "{greeting}"'
