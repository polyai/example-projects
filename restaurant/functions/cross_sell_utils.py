import datetime as dt

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import CheckAvailabilityRequest, get_booking_service
from functions.config_utils import (
    get_available_sister_sites,
    get_restaurant_id,
    get_sister_site_bookings_enabled,
    get_sister_sites,
    get_v2_availability_enabled,
)
from functions.guest_search import clear_guest_identity
from functions.language_utils import language_entry
from functions.make_booking_utils import (
    PAYMENT_AMOUNT_STATE_KEYS,
    every_slot_requires_payment,
    format_availability_for_llm,
)
from functions.provider_utils import set_formatted_experiences
from functions.util_functions import valid_table_types
from functions.utterances import get_utterance

SISTER_RESTAURANT_STEP = "Handle availability"


@func_description("Cross-sell utility helpers (not called directly)")
def cross_sell_utils(conv: Conversation):
    pass


def proactive_cross_sell_check(conv: Conversation):
    """Silently check all sister sites for availability and return the first match.

    On first call: checks all unchecked sister sites via the booking API, queues
    any that have availability, activates the first match.
    On subsequent calls: pops the next queued result (no API calls).
    When queue is empty: switches back to original variant and returns None.
    """
    if not get_sister_site_bookings_enabled(conv):
        return None

    if not conv.state.get("cross_sell_checked_sites"):
        conv.state.cross_sell_checked_sites = []
    if not conv.state.get("cross_sell_original_variant"):
        conv.state.cross_sell_original_variant = conv.variant_name

    # If we have pre-checked results queued from a previous call, pop the next one
    queued = conv.state.get("cross_sell_queued_results") or []
    if queued:
        return _activate_next_result(conv, queued)

    checked = conv.state.get("cross_sell_checked_sites") or []
    if conv.variant_name not in checked:
        checked.append(conv.variant_name)
        conv.state.cross_sell_checked_sites = checked

    available_sites = get_available_sister_sites(conv)
    if not available_sites:
        _switch_back_to_original(conv)
        return None

    requested_dt_str = conv.state.get("requested_datetime")
    party_size = conv.state.get("requested_party_size")
    table_type = conv.state.get("requested_table_type")
    if not requested_dt_str or not party_size:
        return None

    search_start_variant = conv.variant_name
    results = []

    for site in available_sites:
        variant_name = site["variant_name"]
        if variant_name not in conv.variants:
            continue

        conv.set_variant(variant_name)
        # Sister-site config does not always carry a display name; the variant does.
        site_name = conv.variant.site_name or variant_name
        site_names = conv.state.get("cross_sell_site_names") or {}
        site_names[variant_name] = site_name
        conv.state.cross_sell_site_names = site_names
        try:
            datetime_obj = dt.datetime.fromisoformat(requested_dt_str)
            booking_service = get_booking_service(conv)
            request = CheckAvailabilityRequest(
                restaurant_id=get_restaurant_id(conv),
                party_size=int(party_size),
                start_datetime=datetime_obj,
                table_type=table_type if table_type in valid_table_types else None,
                online_availabilities_enabled=get_v2_availability_enabled(conv),
            )
            response = booking_service.check_availability(request)
            if (
                response.success
                and response.data
                and conv.state.get("caller_refused_payment") is True
            ):
                if every_slot_requires_payment(response.data):
                    sites = list(conv.state.get("cross_sell_checked_sites") or [])
                    if variant_name not in sites:
                        sites.append(variant_name)
                        conv.state.cross_sell_checked_sites = sites
                    continue

            has_avail = (
                response.success
                and response.data
                and (
                    response.data.exact_availability
                    or response.data.closest_availabilities
                    or response.data.other_availabilities
                )
            )

            if has_avail:
                # It describes the site being left, not this one.
                conv.state.pop("experience_availability", None)
                summary = format_availability_for_llm(response.data, datetime_obj, conv)
                results.append(
                    {
                        "variant_name": variant_name,
                        "site_name": site_name,
                        "address": None,
                        "availability_summary": summary,
                        "availability_data": response.data,
                    }
                )
                conv.log.info(
                    "cross_sell_site_has_availability",
                    variant=variant_name,
                    has_exact=bool(response.data.exact_availability),
                )
        except Exception as e:
            conv.log.error(
                "cross_sell_check_failed", variant=variant_name, error=str(e)
            )

        if variant_name not in conv.state.cross_sell_checked_sites:
            sites = conv.state.get("cross_sell_checked_sites") or []
            sites.append(variant_name)
            conv.state.cross_sell_checked_sites = sites

    if not results:
        # The search may have started on a sister site; go back to the one the caller rang.
        _switch_back_to_original(conv)
        conv.log.info(
            "cross_sell_no_availability",
            checked_sites=conv.state.cross_sell_checked_sites,
        )
        return None

    conv.write_metric("CROSS_SELL_OFFERED", write_once=True)
    conv.log.info(
        "cross_sell_results_found",
        count=len(results),
        sites=[r["variant_name"] for r in results],
    )

    # Restore the site the search started on so the hop is recorded from it, not the last site checked.
    conv.set_variant(search_start_variant)
    return _activate_next_result(conv, results)


def _activate_next_result(conv: Conversation, results: list):
    """Pop the first queued result, switch variant, and return the result dict."""
    result = results[0]
    remaining = results[1:]
    conv.state.cross_sell_queued_results = remaining

    from_site = conv.variant_name
    conv.set_variant(result["variant_name"])

    if not conv.state.get("cross_sell_history"):
        conv.state.cross_sell_history = []
    cross_sell_history = conv.state.get("cross_sell_history") or []
    cross_sell_history.append({"from": from_site, "to": result["variant_name"]})
    conv.state.cross_sell_history = cross_sell_history

    _clear_booking_state(conv)

    conv.state.availability_data = result["availability_data"]
    # The sister sites are searched for the party size of the caller's own check.
    conv.state.availability_party_size = int(conv.state.requested_party_size)

    conv.log.info(
        "cross_sell_presenting_site",
        site=result["variant_name"],
        remaining=len(remaining),
    )

    return result


def handle_cross_sell_or_fully_booked(
    conv: Conversation, reason: str = "is fully booked"
):
    """Check cross-sell availability and return a structured result.

    Returns a dict with:
      - "step": target step name (or None)
      - "prompt": prompt string for the LLM (or None)
    """
    original_variant = (
        conv.state.get("cross_sell_original_variant") or conv.variant_name
    )
    original_site = site_display_name(conv, original_variant)
    result = proactive_cross_sell_check(conv)
    if result:
        return {
            "step": SISTER_RESTAURANT_STEP,
            "prompt": format_cross_sell_prompt(
                original_site,
                result,
                reason=reason,
                declined_site=_previously_offered_site(conv),
            ),
        }

    checked = conv.state.get("cross_sell_checked_sites") or []
    if len(checked) > 1:
        party_size = conv.state.get("requested_party_size")
        party_size_str = (
            f"a party of {party_size}" if party_size else "the requested party size"
        )
        return {
            "step": "Fully booked - no alternatives",
            "prompt": (
                f"You checked {original_site} and its sister location(s) but none have availability on the requested date "
                f"for {party_size_str}. "
                f"Tell the user you've checked multiple locations and none have availability on that particular date for {party_size_str}. "
                f"IMPORTANT: This only applies to the date and party size already checked. If the user suggests a DIFFERENT day, "
                f"you MUST call handle_check_availability with the new date to check — do NOT assume other days are also fully booked. "
                f"Likewise, if the user gives a different party size, you MUST call handle_check_availability with the new party "
                f"size — do NOT assume other party sizes are also fully booked, since you've only checked availability for {party_size_str} so far."
            ),
        }

    return {"step": None, "prompt": None}


def site_display_name(conv: Conversation, variant_name: str) -> str:
    """The name callers know a site by, or its variant name when it has none."""
    if variant_name in conv.variants:
        return conv.variants[variant_name].site_name or variant_name
    return variant_name


def _display_names(conv: Conversation, variant_names: list) -> list:
    """Resolve variant names to the customer-facing site names where configured."""
    lookup = dict(conv.state.get("cross_sell_site_names") or {})
    for site in get_sister_sites(conv) or []:
        variant = site.get("variant_name")
        if variant and site.get("site_name"):
            lookup[variant] = site["site_name"]
    return [lookup.get(name, name) for name in variant_names]


_LIST_CONJUNCTIONS = {
    "en-GB": "and",
    "es-US": "y",
    "fr-CA": "et",
    "pt-BR": "e",
    "de-DE": "und",
    "it-IT": "e",
}


def all_sites_declined_utterance(conv: Conversation) -> str:
    """Spoken once the caller has turned down every site that had tables; call after switching back."""
    original_site = conv.state.get("cross_sell_original_variant") or conv.variant_name
    checked = conv.state.get("cross_sell_checked_sites") or []
    other_sites = _display_names(
        conv, [name for name in checked if name != original_site]
    )
    own_name = conv.variant.site_name or original_site
    names = [str(own_name)] + [
        str(name) for name in other_sites if name and name != own_name
    ]

    conjunction = language_entry(
        _LIST_CONJUNCTIONS, conv.state.language, "list conjunction"
    )
    if len(names) > 1:
        sites = f"{', '.join(names[:-1])} {conjunction} {names[-1]}"
    else:
        sites = names[0]
    return get_utterance(conv, "ALL_SITES_DECLINED_OFFER_DAY", sites=sites)


def _previously_offered_site(conv: Conversation):
    """Customer-facing name of the sister site the caller just turned down, if any."""
    history = conv.state.get("cross_sell_history") or []
    if len(history) < 2:
        return None
    return _display_names(conv, [history[-1]["from"]])[0]


def format_cross_sell_prompt(
    original_site: str,
    result: dict,
    reason: str = "is fully booked",
    declined_site: str | None = None,
) -> str:
    """Build the LLM prompt for presenting sister site availability.

    Args:
        original_site: Name of the site that had no availability.
        result: Dict from proactive_cross_sell_check with site_name, address, availability_summary.
        reason: Why the original site cannot take the booking (e.g. "is fully booked", "has nothing else that works for you").
    """
    site_name = result["site_name"]
    addr = f" at {result['address']}" if result.get("address") else ""
    if declined_site:
        # Repeating "original is full" at every hop got pinned on the current sister site.
        return (
            f"The caller has turned down {declined_site}. You have already told them that {original_site} "
            f"{reason} — do not say that again.\n"
            f"Say that another sister restaurant, {site_name}{addr}, does have availability, then present "
            f"the times below. Offer only those times: the caller has already turned down what came before, "
            f"so do not also ask whether to check another day.\n\n"
            f"Availability at {site_name}:\n{result['availability_summary']}\n\n"
            f"Always refer to {site_name} by name when presenting these times."
        )
    return (
        f'STEP 1: You MUST first say that the original site "{original_site}" {reason} — '
        f"e.g. 'Unfortunately {original_site} {reason} on that date.'\n"
        f"STEP 2: Then say you have a sister restaurant with availability — "
        f"e.g. 'However, our sister restaurant {site_name}{addr} does have availability.'\n"
        f"STEP 3: Then present the times below.\n"
        f"You MUST complete all 3 steps in order. Do NOT skip step 1.\n\n"
        f"Availability at {site_name}:\n{result['availability_summary']}\n\n"
        f"Always refer to {site_name} by name when presenting these times."
    )


def _switch_back_to_original(conv: Conversation):
    """Switch back to the original variant if we've moved away from it."""
    original = conv.state.get("cross_sell_original_variant")
    if original and conv.variant_name != original:
        conv.set_variant(original)
        _clear_booking_state(conv)
        conv.log.info("cross_sell_switched_back_to_original", variant=original)


def _clear_booking_state(conv: Conversation):
    """Clear site-specific booking state to prevent stale data after variant switch."""
    for key in (
        "res_token",
        "availability_data",
        "datetime_str",
        "quoted_slots",
        "cancellation_type",
        "selected_experience",
        "selected_experience_name",
        "party_size_per_price_type",
        "total_price",
        "prepayment_amount",
        *PAYMENT_AMOUNT_STATE_KEYS,
    ):
        conv.state.pop(key, None)

    clear_guest_identity(conv)
    if conv.state.get("include_experiences"):
        for key in ("active_experiences", "experience_availability"):
            conv.state.pop(key, None)
        set_formatted_experiences(conv)
