from dataclasses import asdict

from _gen import *  # <AUTO GENERATED>
from functions.config_utils import _string_to_bool, get_restaurant_id
from functions.provider_utils import (
    ProviderMode,
    provider_transport,
    resolve_conversation_provider,
)

GUEST_SEARCH_BASE_URL = "https://platform.opentable.com/api/v1/guestsearch"
GUEST_SEARCH_TIMEOUT = 7


@func_description(
    "[UTIL] Search OpenTable guest database by phone number. Do not call directly."
)
def guest_search(conv: Conversation):
    pass


def _format_candidate_hints(candidates: list) -> str:
    if not candidates:
        return ""
    names = []
    for c in candidates[:5]:
        first = (c.get("firstName") or "").strip()
        last = (c.get("lastName") or "").strip()
        if first or last:
            names.append(f"{first} {last}".strip())
    if not names:
        return ""
    return "Possible guest names from database: " + ", ".join(names)


def is_guest_search_enabled(conv) -> bool:
    if conv.variant.guest_search_enabled is not None:
        return _string_to_bool(conv.variant.guest_search_enabled)
    return True


def is_guest_recognition_greeting_enabled(conv) -> bool:
    if not is_guest_search_enabled(conv):
        return False
    if conv.variant.guest_recognition_greeting_enabled is not None:
        return _string_to_bool(conv.variant.guest_recognition_greeting_enabled)
    return False


def get_recognised_guest_greeting(conv) -> str | None:
    """Instruction to greet a recognised guest by name, or None for any other caller."""
    guest_name = conv.state.get("guest_search_primary_name")
    if not (
        is_guest_recognition_greeting_enabled(conv)
        and conv.state.get("is_recognised_guest")
        and guest_name
    ):
        return None
    site_name = conv.variant.site_name or conv.variant_name or "the restaurant"
    return (
        f"Greet the caller with 'Thanks for calling {site_name}, am I speaking with {guest_name}?' "
        f"If they confirm, say 'Welcome back' and ask how you can help."
    )


def run_guest_search(conv, phone_number=None, provider_decision=None):
    if not phone_number:
        conv.log.info("Guest search skipped - no phone number available")
        return

    try:
        if provider_decision is None:
            provider_decision = resolve_conversation_provider(conv)
    except Exception as error:
        conv.log.error(
            "Guest search connection unavailable", error_class=type(error).__name__
        )
        return
    if provider_decision.mode == ProviderMode.SIMULATION:
        return
    rid = get_restaurant_id(conv)
    if not rid or not str(rid).strip().isdigit():
        conv.log.info("Guest search skipped - no valid RID")
        return

    if (
        conv.state.get("guest_search_input_number") != phone_number
        or conv.state.get("guest_search_location") != conv.variant_name
    ):
        conv.state.guest_search_candidates = None
        conv.state.guest_search_primary = None
        conv.state.guest_search_name_hints = None
        conv.state.guest_name_offer = None
    body = {"phone": phone_number}

    try:
        res = provider_transport(conv, provider_decision).operation(
            "guests_search", rid=rid, json=body
        )
        conv.log.info(
            "Guest search API response",
            status_code=res.status_code,
            is_pii=True,
        )

        if not res.ok:
            conv.write_metric("API_ERROR", "UpstreamHTTPError")
            conv.log.error(
                "Guest search API error",
                status_code=res.status_code,
                response_text=res.text,
                is_pii=True,
            )
            return

        data = res.json()
        count = data.get("count", 0)
        candidates = data.get("candidates", [])
        primary = data.get("primaryGuest")

        conv.state.guest_search_input_number = phone_number
        conv.state.guest_search_location = conv.variant_name

        conv.state.guest_search_evidence = {
            "location": conv.variant_name,
            "rid": str(rid),
            "provider": asdict(provider_decision),
        }
        conv.state.guest_search_candidates = candidates
        conv.state.guest_search_primary = primary
        conv.state.guest_search_name_hints = _format_candidate_hints(candidates)

        if conv.state.guest_search_name_hints:
            conv.write_metric("GUEST_SEARCH_RESULTS_FOUND", write_once=True)

        conv.log.info(
            "Guest search completed",
            count=count,
            has_primary=primary is not None,
            is_pii=True,
        )

    except Exception as e:
        conv.write_metric("API_ERROR", type(e).__name__)
        conv.log.error("Guest search API exception", error_class=type(e).__name__)
        # The text can quote the request, the caller's number included: Studio only.
        conv.log.error("Guest search API exception details", error=str(e), is_pii=True)


def clear_guest_identity(conv):
    """Invalidate contact/location-derived identity before any new source lookup."""
    conv.state.guest_search_candidates = None
    conv.state.guest_search_primary = None
    conv.state.guest_search_name_hints = None
    conv.state.guest_search_primary_name = ""
    conv.state.is_recognised_guest = False
    conv.state.guest_name_offer = None
    conv.state.guest_search_evidence = None
    conv.state.guest_search_input_number = None
    conv.state.guest_search_location = None
