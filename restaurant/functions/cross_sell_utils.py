import datetime as dt
import re

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import CheckAvailabilityRequest, get_booking_service
from functions.config_utils import (
    get_restaurant_id,
    get_sister_site_bookings_enabled,
    get_sister_sites,
    get_v2_availability_enabled,
    is_faq_only,
    is_using_mocks,
)
from functions.guest_search import clear_guest_identity
from functions.language_utils import language_entry
from functions.make_booking_utils import (
    PAYMENT_AMOUNT_STATE_KEYS,
    every_slot_requires_payment,
    format_availability_for_llm,
)
from functions.provider_utils import (
    ProviderConfigurationError,
    booking_phase_scope,
    restaurant_rid,
    set_formatted_experiences,
)
from functions.util_functions import is_na, valid_table_types
from functions.utterances import get_utterance

SISTER_RESTAURANT_STEP = "Handle availability"


@func_description("Cross-sell utility helpers (not called directly)")
def cross_sell_utils(conv: Conversation):
    pass


def proactive_cross_sell_check(conv: Conversation):
    """Silently find the next sister site with availability, for its times to be offered.

    Sister sites are searched one at a time, in the order the original site lists them, up to
    the first with availability: a later one is searched only if the caller turns that one down.
    The call stays at the original site until the caller picks one of the times
    (take_sister_offer). Returns None when no sister site is left.
    """
    _switch_back_to_original(conv)
    sister_sites = offered_sister_sites(conv)
    if not sister_sites:
        return None

    if not conv.state.get("cross_sell_checked_sites"):
        conv.state.cross_sell_checked_sites = []
    if not conv.state.get("cross_sell_original_variant"):
        conv.state.cross_sell_original_variant = conv.variant_name

    checked = conv.state.get("cross_sell_checked_sites") or []
    if conv.variant_name not in checked:
        checked.append(conv.variant_name)
        conv.state.cross_sell_checked_sites = checked

    available_sites = [
        site for site in sister_sites if site["variant_name"] not in checked
    ]

    requested_dt_str = conv.state.get("requested_datetime")
    party_size = conv.state.get("requested_party_size")
    table_type = conv.state.get("requested_table_type")
    if not requested_dt_str or not party_size:
        return None

    result = None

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
                result = {
                    "variant_name": variant_name,
                    "site_name": site_name,
                    "address": conv.variant.address,
                    "availability_summary": summary,
                    "availability_data": response.data,
                }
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
        if result:
            break

    if conv.variant_name != conv.state.cross_sell_original_variant:
        conv.set_variant(conv.state.cross_sell_original_variant)
        _clear_booking_state(conv)
    if not result:
        conv.log.info(
            "cross_sell_no_availability",
            checked_sites=conv.state.cross_sell_checked_sites,
        )
        return None

    conv.write_metric("CROSS_SELL_OFFERED", write_once=True)
    return _activate_result(conv, result)


def _activate_result(conv: Conversation, result: dict):
    """Record the result's site as the one on offer, with its times to choose from."""
    history = conv.state.get("cross_sell_history") or []
    conv.state.cross_sell_history = [*history, result["variant_name"]]
    conv.state.cross_sell_offered_site = result["variant_name"]
    conv.state.availability_data = result["availability_data"]
    # The sister sites are searched for the party size of the caller's own check.
    conv.state.availability_party_size = int(conv.state.requested_party_size)

    conv.log.info("cross_sell_presenting_site", site=result["variant_name"])

    return result


def site_key(value) -> str:
    """A site's name for matching: case, punctuation and "the" don't count."""
    # \W keeps letters and digits of any script, so a non-Latin site name stays distinct.
    text = re.sub(r"['\u2019]", "", str(value or "").casefold())
    text = re.sub(r"[\W_]+", " ", text)
    return " ".join(word for word in text.split() if word != "the")


def set_other_sites_line(conv: Conversation):
    """What the system prompt says about other locations: only a group with sister-site bookings
    on helps a caller who names one of its sisters."""
    own = conv.variant.site_name or conv.variant_name
    sisters = get_sister_sites(conv) if get_sister_site_bookings_enabled(conv) else []
    names = [
        site_display_name(conv, site["variant_name"])
        for site in sisters
        if site["variant_name"] in conv.variants
    ]
    conv.state.other_sites_line = (
        f"You can also book tables and find bookings at its sister restaurants: {', '.join(names)}. "
        "When the caller names one, use the usual tools and pass its name to "
        "handle_check_availability as restaurant; otherwise mention one only when a tool offers "
        f"it. Keep clear which site is which. Your other information is about {own} only, and you "
        "can't help with any other location: say so before checking anything."
        if names
        else "Mention a sister site only when a tool offers one, and keep clear which site is "
        "which. If the caller asks about another location and no tool has offered one, tell them "
        f"you can only help with {own} on this call; do not book or check another location."
    )


def ask_for_site(conv: Conversation, restaurant: str):
    """Record the restaurant the caller asked to book, for this check and the ones after it.

    Returns what to tell the model when it isn't one this call can book, else None.
    """
    if is_na(conv, restaurant):
        return None
    original = conv.state.get("cross_sell_original_variant") or conv.variant_name
    sites = [original, *(site["variant_name"] for site in offered_sister_sites(conv))]
    names = {
        site: site_display_name(conv, site) for site in sites if site in conv.variants
    }
    asked = site_key(restaurant)
    # Callers shorten names, so part of a name counts when only one site has it.
    found = [
        site
        for site, name in names.items()
        if asked in (site_key(name), site_key(site))
    ] or [
        site
        for site, name in names.items()
        if set(asked.split()) <= set(site_key(name).split())
    ]
    if len(found) == 1:
        conv.state.cross_sell_asked_site = found[0] if found[0] != original else None
        return None
    return (
        f'"{restaurant}" can\'t be checked on this call, and nothing was. You can only check: '
        f"{', '.join(names.values())}. Pass one of those names exactly, or tell the caller you "
        "can't book the one they asked for."
    )


def go_to_asked_site(conv: Conversation):
    """Move the call to the sister site the caller asked to book, if it isn't there yet."""
    site = conv.state.get("cross_sell_asked_site")
    if site and site != conv.variant_name:
        conv.state.cross_sell_original_variant = conv.variant_name
        _change_site(conv, site)


def handle_cross_sell_or_fully_booked(
    conv: Conversation, reason: str = "is fully booked"
):
    """Check cross-sell availability and return a structured result.

    Returns a dict with:
      - "step": target step name (or None)
      - "prompt": prompt string for the LLM (or None)
    """
    # A caller who asked for one restaurant isn't offered the others in turn.
    if conv.state.get("cross_sell_asked_site"):
        return {"step": None, "prompt": None}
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
    return _display_names(conv, [history[-2]])[0]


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
    if_declined = (
        f"Your knowledge base covers only {original_site}: for anything else about {site_name}, say "
        "you don't have that detail. "
        f"If they don't want {site_name}, call alternative_rejected: it looks for another sister "
        "restaurant. Don't say you can't check one."
    )
    if declined_site:
        # Repeating "original is full" at every hop got pinned on the current sister site.
        return (
            f"The caller has turned down {declined_site}. You have already told them that {original_site} "
            f"{reason} — do not say that again.\n"
            f"Say that another sister restaurant, {site_name}{addr}, does have availability, then present "
            f"the times below. Offer only those times: the caller has already turned down what came before, "
            f"so do not also ask whether to check another day.\n\n"
            f"Availability at {site_name}:\n{result['availability_summary']}\n\n"
            f"Always refer to {site_name} by name when presenting these times. {if_declined}"
        )
    return (
        f'STEP 1: You MUST first say that the original site "{original_site}" {reason} — '
        f"e.g. 'Unfortunately {original_site} {reason} on that date.'\n"
        f"STEP 2: Then say you have a sister restaurant with availability — "
        f"e.g. 'However, our sister restaurant {site_name}{addr} does have availability.'\n"
        f"STEP 3: Then present the times below.\n"
        f"You MUST complete all 3 steps in order. Do NOT skip step 1.\n\n"
        f"Availability at {site_name}:\n{result['availability_summary']}\n\n"
        f"Always refer to {site_name} by name when presenting these times. {if_declined}"
    )


def offered_sister_sites(conv: Conversation) -> list:
    """The sister sites of the restaurant the caller rang; [] when it doesn't offer them.

    First read there and kept for the call: only its own settings count, and a test scenario's
    are dropped when the call changes site.
    """
    if conv.state.get("cross_sell_sister_sites") is None:
        conv.state.cross_sell_sister_sites = (
            get_sister_sites(conv) if get_sister_site_bookings_enabled(conv) else []
        )
    return conv.state.cross_sell_sister_sites


def take_sister_offer(conv: Conversation):
    """The caller picked one of the times on offer: the call moves to the sister site they're at."""
    site = conv.state.pop("cross_sell_offered_site", None)
    if site:
        times = conv.state.availability_data
        _change_site(conv, site)
        conv.state.availability_data = times


def find_bookings_at_other_sites(conv: Conversation, look_up):
    """Search the group's other sites for the caller's bookings and move the call to the first
    that has any, so that every change to them is made with that site's restaurant ID.

    look_up() returns the bookings at the current variant, or None when it can't be searched.
    Returns the bookings found, {} for none, or None when none was found but a site couldn't be
    searched; for those two the call stays where it is.
    """
    # A test scenario's bookings belong to the site it was picked at.
    if is_using_mocks(conv):
        return {}
    site = conv.variant_name
    original = conv.state.get("cross_sell_original_variant") or site
    sisters = offered_sister_sites(conv)
    if not sisters:
        return {}
    unsearched = False
    for name in dict.fromkeys(
        [original, *(sister["variant_name"] for sister in sisters)]
    ):
        if name == site or name not in conv.variants:
            continue
        conv.set_variant(name)
        try:
            # A site with no restaurant ID has no diary to search; one with a wrong ID raises.
            no_diary = is_faq_only(conv) and restaurant_rid(conv) is None
            bookings = {} if no_diary else look_up()
        except Exception as e:
            conv.log.error(
                "Booking lookup at another site failed", variant=name, error=str(e)
            )
            bookings = None
        conv.set_variant(site)
        if bookings:
            conv.state.cross_sell_original_variant = original
            _change_site(conv, name)
            conv.log.info("bookings_found_at_another_site", variant=name)
            return bookings
        unsearched = unsearched or bookings is None
    return None if unsearched else {}


def leave_booking(conv: Conversation):
    """The caller moved on from booking a table: go back to the restaurant they rang, and book there
    next time unless they name a sister again."""
    conv.state.cross_sell_asked_site = None
    _switch_back_to_original(conv)


def _switch_back_to_original(conv: Conversation):
    """Go back to the restaurant the caller rang, dropping a sister site's offer they didn't take."""
    if conv.state.get("cross_sell_offered_site"):
        conv.state.cross_sell_offered_site = None
        _clear_booking_state(conv)
    original = conv.state.get("cross_sell_original_variant")
    if original and conv.variant_name != original:
        _change_site(conv, original)
        conv.log.info("cross_sell_switched_back_to_original", variant=original)


def _change_site(conv: Conversation, variant_name: str):
    """Move the call to another site. Nothing held, quoted or looked up at the site being left
    carries over: its reservations and tokens are only valid with its own restaurant ID."""
    conv.set_variant(variant_name)
    _clear_booking_state(conv)
    for key in (
        "held_slot",
        "restaurant_selected_availability",
        "restaurant_write_proposal",
        "restaurant_modify_availability",
        "restaurant_modify_write_authorization",
        "restaurant_phone_proposal",
        "restaurant_phone_authorization",
        "restaurant_collected_contact",
        "restaurant_lookup_contact",
        "bookings",
        "booking",
    ):
        conv.state.pop(key, None)
    # The booking steps start again when the call isn't at the site on record, which would drop
    # the times just offered; the booking in progress moves with the call.
    if conv.state.get("restaurant_booking_phase_scope") is None:
        return
    try:
        conv.state.restaurant_booking_phase_scope = booking_phase_scope(conv)
    except ProviderConfigurationError:
        # The next booking step says the booking system is unavailable.
        return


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
