from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_supported_languages
from functions.language_utils import language_entry, language_rules
from functions.utterances import (
    check_utterances,
    get_utterance,
    sync_delay_control_vars,
)

# Each language's name in English, as the language menu says it.
IVR_LANGUAGE_NAMES = {
    "en-GB": "English",
    "en-US": "English",
    "es-US": "Spanish",
    "fr-CA": "French",
    "pt-BR": "Portuguese",
    "de-DE": "German",
    "it-IT": "Italian",
}

LANGUAGE_MAPPINGS = {
    "en-GB": IVR_LANGUAGE_NAMES,
    "es-US": {
        "en-GB": "inglés",
        "en-US": "inglés",
        "es-US": "español",
        "fr-CA": "francés",
        "pt-BR": "portugués",
        "de-DE": "alemán",
        "it-IT": "italiano",
    },
    "fr-CA": {
        "en-GB": "anglais",
        "en-US": "anglais",
        "es-US": "espagnol",
        "fr-CA": "français",
        "pt-BR": "portugais",
        "de-DE": "allemand",
        "it-IT": "italien",
    },
    "pt-BR": {
        "en-GB": "inglês",
        "en-US": "inglês",
        "es-US": "espanhol",
        "fr-CA": "francês",
        "pt-BR": "português",
        "de-DE": "alemão",
        "it-IT": "italiano",
    },
    "de-DE": {
        "en-GB": "Englisch",
        "en-US": "Englisch",
        "es-US": "Spanisch",
        "fr-CA": "Französisch",
        "pt-BR": "Portugiesisch",
        "de-DE": "Deutsch",
        "it-IT": "Italienisch",
    },
    "it-IT": {
        "en-GB": "inglese",
        "en-US": "inglese",
        "es-US": "spagnolo",
        "fr-CA": "francese",
        "pt-BR": "portoghese",
        "de-DE": "tedesco",
        "it-IT": "italiano",
    },
}

LANGUAGE_METRIC_LABELS = {
    "en-GB": "ENGLISH",
    "en-US": "ENGLISH",
    "es-US": "SPANISH",
    "fr-CA": "FRENCH",
    "pt-BR": "PORTUGUESE",
    "de-DE": "GERMAN",
    "it-IT": "ITALIAN",
}

LANGUAGE_DISPLAY_NAMES = {
    "en-GB": "British English",
    "en-US": "American English",
    "es-US": "US Spanish",
    "fr-CA": "Canadian French",
    "pt-BR": "Brazilian Portuguese",
    "de-DE": "German",
    "it-IT": "Italian",
}


def _language_name(code, in_language):
    """The name of language `code`, written in `in_language`."""
    names = language_entry(LANGUAGE_MAPPINGS, in_language, "language names")
    return language_entry(names, code, f"{in_language} language name")


def _switch_values(code, current_language):
    """What a switch to `code` reads from the per-language tables, looked up before anything
    changes. Raises KeyError when a table has no entry for the language."""
    check_utterances(code)
    language_entry(LANGUAGE_MAPPINGS, code, "language names")
    return {
        "name": _language_name(code, current_language),
        "rules": language_rules(code),
        "metric_label": language_entry(
            LANGUAGE_METRIC_LABELS, code, "language metric label"
        ),
        "language_to_speak": language_entry(
            LANGUAGE_DISPLAY_NAMES, code, "language display name"
        ),
    }


def _switchable_languages(conv, current_language):
    """The site's languages the agent can speak: those with an entry in every per-language
    table. A listed language without one is left out, with an error logged."""
    switchable = []
    for code in get_supported_languages(conv):
        try:
            _switch_values(code, current_language)
        except KeyError as e:
            conv.log.error(
                "Site language missing from the language tables; the agent can't switch to it",
                language=code,
                error=str(e),
            )
            continue
        switchable.append(code)
    return switchable


def _language_names(codes, current_language):
    return ", ".join(_language_name(code, current_language) for code in codes)


def allowed_language_names(conv) -> str:
    """The site's languages for the system prompt, as English display names ("American English,
    US Spanish"). English whatever the call's language, so a switch never changes it."""
    names = ", ".join(
        language_entry(LANGUAGE_DISPLAY_NAMES, code, "language display name")
        for code in _switchable_languages(conv, conv.state.language)
    )
    return names or conv.state.language_to_speak


def _site_language_code(supported, requested):
    """The site's own code for a requested language, or None when the site does not offer it.

    The prompts name one code per language (English is en-GB), so a site that lists another
    variant of that language (en-US) gets its own code: the exact code wins, then the same base
    language.
    """
    try:
        return language_entry(
            {code: code for code in supported}, requested, "supported language"
        )
    except KeyError:
        return None


def _ask_supported_language(conv, supported, current_language):
    supported_names = _language_names(supported, current_language)
    conv.state.pending_language_choice_from_unsupported = True
    line = get_utterance(conv, "CHOOSE_SUPPORTED_LANGUAGE", languages=supported_names)
    return (
        f"LANGUAGE UNKNOWN: the caller's language couldn't be determined; supported choices: "
        f'{supported_names}. Don\'t guess or switch. Ask: "{line}" and wait for their choice, '
        "then call confirm_conversation_language with that code and user_confirmed=true; don't "
        "ask for the same choice twice."
    )


@func_description(
    "Silently request/confirm a language switch; never use update_conversation_language."
)
@func_parameter(
    "new_language_code", "Requested BCP-47 locale; unknown if unspecified/unsupported."
)
@func_parameter(
    "user_confirmed",
    "true only after agreement to the language question, or a supported choice after the unsupported-language message (do not confirm twice); otherwise false.",
)
def confirm_conversation_language(
    conv: Conversation, new_language_code: str, user_confirmed: bool
):
    current_language = conv.state.language
    supported = _switchable_languages(conv, current_language)

    if new_language_code not in ["unknown"]:
        site_code = _site_language_code(supported, new_language_code)
        if site_code is None:
            supported_names = _language_names(supported, current_language)
            return f"That language is not available. Only {supported_names} are supported. Inform the user and ask which of these languages they would prefer."
        new_language_code = site_code

    already_asked = conv.state.get("language_confirmation_asked")
    choosing_after_unsupported = conv.state.get(
        "pending_language_choice_from_unsupported"
    )
    if (
        not already_asked
        and not choosing_after_unsupported
        and user_confirmed
        and conv.current_flow == "first_turn"
    ):
        user_confirmed = False

    if new_language_code == "unknown":
        llm_prompt = f"""
        # CONTEXT
        You are an expert translator, fluent in speaking many world languages.
        You have been given a conversation transcript between a voice agent for the restaurant {conv.variant.site_name} and a caller.
        The agent has so far been speaking in {conv.state.language_to_speak}, but the user is speaking in a different language.
        You need to determine the language the user is speaking.

        # TASK
        Determine the language the user is speaking.

        # OUTPUT
        Return ONLY the BCP-47 locale tag code of the language the user is speaking.
        If you are unable to determine the language, return "unknown".
        """

        try:
            detected_language = conv.utils.prompt_llm(
                prompt=llm_prompt,
                show_history=True,
                return_json=False,
                model="gpt-4o",
            )
        except Exception as error:
            # Optional detection is not authority to guess a language or switch.
            conv.log.warning(
                "Optional language detection unavailable",
                error_type=type(error).__name__,
            )
            # The text can quote the conversation: Studio only.
            conv.log.warning(
                "Optional language detection unavailable: details",
                error=str(error),
                is_pii=True,
            )
            return _ask_supported_language(conv, supported, current_language)
        if (
            not isinstance(detected_language, str)
            or not detected_language.strip()
            or len(detected_language) > 64
        ):
            return _ask_supported_language(conv, supported, current_language)
        # A detected variant of a listed language (es-ES on an es-US site) gets the site's code.
        new_language_code = _site_language_code(supported, detected_language.strip())
        if new_language_code is None:
            return _ask_supported_language(conv, supported, current_language)

    # Every lookup comes before the switch: a failed one leaves voice, rules and fillers as
    # they were.
    switch = _switch_values(new_language_code, current_language)

    if not user_confirmed:
        conv.state.language_confirmation_asked = True
        confirm_language_utterance = get_utterance(
            conv, "CONFIRM_LANGUAGE", language=switch["name"]
        )

        # Hold phrases stay in the current language until the caller says yes.
        return (
            f'NOT SWITCHED YET: confirm the switch first. Ask: "{confirm_language_utterance}" and '
            "wait for the answer. If they confirm (e.g. yes, sí, sim, oui, ja), call "
            f'confirm_conversation_language again with new_language_code="{new_language_code}" '
            "and user_confirmed=true. If they don't want to switch, ask how you can help in the "
            "current language; call it again only if they ask for that language again."
        )

    if conv.state.get("pending_language_choice_from_unsupported"):
        conv.state.pending_language_choice_from_unsupported = False
    conv.state.language_confirmation_asked = False

    conv.set_language(new_language_code)
    conv.state.language = new_language_code

    for state_key, rules in switch["rules"].items():
        conv.state[state_key] = rules

    if conv.current_flow == "first_turn":
        conv.write_metric(
            "CHOSEN_LANGUAGE", value=switch["metric_label"], write_once=True
        )
    else:
        conv.write_metric(
            "CHANGED_LANGUAGE", value=switch["metric_label"], write_once=True
        )

    conv.state.language_to_speak = switch["language_to_speak"]

    sync_delay_control_vars(conv)

    if conv.current_flow == "first_turn":
        conv.exit_flow()

    return f"Language successfully changed to {new_language_code}. Please proceed with the conversation by asking the user how you can help or by answering their original question. Do not greet the user again. Do not thank the user."
