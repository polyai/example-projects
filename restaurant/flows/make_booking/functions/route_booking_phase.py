from _gen import *  # <AUTO GENERATED>
from functions.guest_search import clear_guest_identity
from functions.phone_confirmation_utils import trusted_contact
from functions.provider_utils import (
    ProviderConfigurationError,
    resolve_conversation_provider,
    set_formatted_experiences,
)


@func_description(
    "Navigate booking steps after a successful tool or before a correction. Never authorizes or completes a booking."
)
@func_parameter(
    "phase",
    "next after success; schedule for date/time/party/seating/experience/site corrections; name or contact for those corrections.",
)
def route_booking_phase(conv: Conversation, flow: Flow, phase: str):
    if phase not in {"next", "schedule", "name", "contact"}:
        return "Use next, schedule, name or contact. No booking details were changed."
    context = _prepare_booking_context(conv)
    if context == "invalid":
        flow.goto_step("Make Booking")
        return "The booking system is unavailable. No booking was made. Follow what the availability tool returns; never say a booking succeeded."
    if context == "reset":
        phase = "schedule"
    if phase == "schedule":
        # A correction cannot carry a hold/proposal forward. Confirmed same-scope
        # name and contact remain intact; their own tools retain all provenance.
        conv.state.res_token = None
        conv.state.availability_data = None
        conv.state.restaurant_selected_availability = None
        conv.state.restaurant_write_proposal = None
        conv.state.selected_experience = None
        conv.state.party_size_per_price_type = None
        flow.goto_step("Make Booking")
        return "Call handle_check_availability now with the corrected date, time and party size, at the original restaurant; it can check any date. Don't call alternative_rejected or say you can't check it. No booking was made. Retain confirmed same-site name/contact; a new hold and exact fresh proposal are required."
    if phase in {"name", "contact"}:
        conv.state.restaurant_write_proposal = None
        if phase == "name":
            conv.state.first_name_spelling = None
            conv.state.last_name_spelling = None
            conv.state.name_read_back = None
        else:
            # Remove the prior collection receipt; the existing contact tool owns
            # the new readback and will validate the replacement.
            conv.state.restaurant_collected_contact = None
            conv.state.restaurant_phone_proposal = None
            conv.state.restaurant_phone_authorization = None
            conv.state.country_code = None
    return _advance_booking_phase(conv, flow)


def _prepare_booking_context(conv):
    reset = False
    previous = conv.state.get("restaurant_booking_phase_scope")
    try:
        decision = resolve_conversation_provider(conv)
    except ProviderConfigurationError:
        _clear_booking_context(conv)
        conv.state.restaurant_booking_phase_scope = None
        return "invalid"
    # This is an equality witness for navigation, never permission to read or write.
    # Include environment and selected name even for blank-RID demonstration mode.
    scope = {
        "account": conv.account_id,
        "project": conv.project_id,
        "call": conv.id,
        "variant": conv.variant_name,
        "environment": conv.env,
        "provider": repr(decision),
    }
    carried = any(
        conv.state.get(key)
        for key in (
            "res_token",
            "availability_data",
            "first_name_spelling",
            "last_name_spelling",
            "restaurant_collected_contact",
            "restaurant_phone_proposal",
            "restaurant_write_proposal",
        )
    )
    if (previous is not None and previous != scope) or (previous is None and carried):
        # With no previous scope the site is the one the call is on: a site switch reloads or
        # clears its own data.
        same_site = previous is None or previous["variant"] == scope["variant"]
        _clear_booking_context(conv, same_site=same_site)
        reset = True
    conv.state.restaurant_booking_phase_scope = scope
    return "reset" if reset else "ready"


def _advance_booking_phase(conv, flow):
    if not conv.state.get("res_token"):
        if conv.state.get("availability_data"):
            step = "Choose Booking Slot"
            flow.goto_step("Choose Booking Slot")
        else:
            step = "Make Booking"
            flow.goto_step("Make Booking")
    elif not (
        conv.state.get("first_name_spelling") and conv.state.get("last_name_spelling")
    ):
        step = "Collect Booking Name"
        flow.goto_step("Collect Booking Name")
    elif (
        not conv.state.get("country_code")
        or not trusted_contact(conv)
        or conv.state.get("restaurant_phone_proposal")
    ):
        step = "Collect Booking Contact"
        flow.goto_step("Collect Booking Contact")
    else:
        step = "Review Booking"
        flow.goto_step("Review Booking")
    if step == "Choose Booking Slot":
        return (
            "Continue in Choose Booking Slot: no slot is held yet. Call handle_select_booking_slot "
            "for the caller's chosen slot before asking for a name or number. No booking made."
        )
    return f"Continue in {step}; use known details. No booking made."


def _clear_booking_context(conv, same_site=False):
    # Clear only cached booking work. Current valid QA/operator configuration is
    # independent of a previous navigation witness and must not be destroyed.
    # The experiences and the guest search belong to the site, not the booking: only the start
    # function loads the experiences, so clearing them at the same site loses them for the call.
    for key in (
        "res_token",
        "held_slot",
        "availability_data",
        "datetime_str",
        "quoted_slots",
        "restaurant_selected_availability",
        "restaurant_write_proposal",
        "restaurant_modify_availability",
        "restaurant_modify_write_authorization",
        "restaurant_phone_proposal",
        "restaurant_phone_authorization",
        "restaurant_collected_contact",
        "restaurant_lookup_contact",
        "first_name_spelling",
        "last_name_spelling",
        "last_name_missing",
        "name_read_back",
        "country_code",
        "bookings",
        "booking",
        "guest_name_offer",
        "experience_availability",
        "selected_experience",
        "selected_experience_name",
        "party_size_per_price_type",
    ):
        conv.state[key] = None
    if same_site:
        return
    conv.state.active_experiences = None
    set_formatted_experiences(conv)
    clear_guest_identity(conv)
