from dataclasses import asdict

from _gen import *  # <AUTO GENERATED>
from functions.provider_utils import (
    ProviderConfigurationError,
    ProviderMode,
    resolve_conversation_provider,
)


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Shared name-collection helper used by the slot-hold return."
)
def customer_name_utils(conv: Conversation):
    pass


def guest_name_on_file_message(conv) -> str | None:
    """Instruction to offer a confident guest-search name, or None if there isn't one.

    A profile without both names isn't offered: the caller is asked for the full name instead.
    """
    primary = conv.state.get("guest_search_primary") or {}
    first = (primary.get("firstName") or "").strip()
    last = (primary.get("lastName") or "").strip()
    if not first or not last:
        conv.write_metric("GUEST_SEARCH_NAME_FALLBACK_NO_PROFILE", write_once=True)
        return None
    evidence = conv.state.get("guest_search_evidence")
    if not isinstance(evidence, dict) or evidence.get("location") != conv.variant_name:
        return None

    try:
        provider = resolve_conversation_provider(conv)
    except ProviderConfigurationError:
        return None

    if (
        provider.mode == ProviderMode.SIMULATION
        or evidence.get("rid") != str(provider.restaurant_id)
        or evidence.get("provider") != asdict(provider)
    ):
        return None
    conv.state.guest_name_offer = {
        "first": first.casefold(),
        "last": last.casefold(),
        "location": conv.variant_name,
        "evidence": evidence,
    }
    conv.write_metric("GUEST_SEARCH_NAME_OFFERED", write_once=True)
    return (
        f"We have {first.capitalize()} {last.capitalize()} on file for this number. Ask the caller "
        "whether to use that name for the reservation. If they say yes, call customer_name_given with "
        f'first_name_spelling="{" ".join(first.upper())}" and last_name_spelling="{" ".join(last.upper())}" '
        "(no read-back needed). If they say no or give a different name, collect the name as usual."
    )
