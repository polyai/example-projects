from _gen import *  # <AUTO GENERATED>
from functions.confirm_conversation_language import LANGUAGE_METRIC_LABELS
from functions.guest_search import get_recognised_guest_greeting
from functions.language_utils import language_entry, set_language_rules
from functions.start_function import IVR_LANGUAGE_NAMES
from functions.utterances import sync_delay_control_vars


@func_description("Exit the first turn flow")
def exit_first_turn_flow(conv: Conversation, flow: Flow):
    default_lang = conv.language
    conv.state.language = default_lang
    conv.state.language_to_speak = language_entry(
        IVR_LANGUAGE_NAMES, default_lang, "IVR language name"
    )
    conv.set_language(default_lang)
    conv.write_metric(
        "CHOSEN_LANGUAGE",
        value=language_entry(
            LANGUAGE_METRIC_LABELS, default_lang, "language metric label"
        ),
        write_once=True,
    )

    set_language_rules(conv)
    sync_delay_control_vars(conv)

    conv.exit_flow()

    if recognised_greeting := get_recognised_guest_greeting(conv):
        return recognised_greeting

    default_utterance = conv.variant.greet_message or "How can I help you today?"
    return default_utterance
