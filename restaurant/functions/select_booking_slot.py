from copy import deepcopy

from _gen import *  # <AUTO GENERATED>
from functions.make_booking_utils import (
    HELD_SLOT_STATE_KEYS,
    _payment_requirement_accepted,
    availability_data_for_slot,
    check_table_type_availability,
    handle_experience_price_selection,
    parse_date_time,
    requested_area_key,
    select_dining_area,
    slot_at_site,
    validate_and_normalize_table_type,
    validate_party_size,
)
from functions.result_helpers import create_normal_result
from functions.util_functions import PAYMENT_POLICIES, valid_table_types


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the make_booking flow — use {{ft:handle_select_booking_slot}} inside that flow instead."
)
def select_booking_slot(conv: Conversation):
    pass


def _select_booking_slot(
    conv,
    date,
    time,
    party_size,
    experience_id,
    selected_table_type,
    payment_accepted,
    selected_dining_area="-",
):
    if error_result := validate_party_size(conv, party_size):
        return error_result

    selected_table_type, error_result = validate_and_normalize_table_type(
        conv, selected_table_type
    )
    if error_result:
        return error_result

    if experience_id:
        active_experiences = conv.state.active_experiences or {}
        if experience_id not in active_experiences:
            conv.log.warning(
                "Experience ID not found in active experiences, treating as standard booking",
                provided_experience_id=experience_id,
                active_experience_ids=list(active_experiences.keys())
                if active_experiences
                else [],
            )
            experience_id = 0

    datetime_obj, error_result = parse_date_time(date, time)
    if error_result:
        return error_result

    datetime_str = datetime_obj.strftime("%Y-%m-%dT%H:%M")
    area_key = requested_area_key(conv, selected_dining_area)
    slot = slot_at_site(
        conv, datetime_str, party_size, experience_id, selected_table_type, area_key
    )

    if _take_up_held_slot(conv, slot):
        conv.log.info(
            "Slot held earlier in the call picked again; its hold is kept", **slot
        )
        return create_normal_result(
            "The slot is held again, as it was earlier in the call, but the booking is not "
            "complete. Next call collect_name to collect the customer's name. Do not tell them "
            "the booking is confirmed yet.",
            outcome="slot_locked",
        )

    # Agreement can only cover a requirement this experience has disclosed: one not yet selected
    # and priced is evaluated again below, which selects and prices it before any hold.
    experience_ready = not experience_id or _experience_ready(conv, experience_id)

    if payment_accepted:
        if experience_ready and _is_last_quoted_slot(
            conv, datetime_str, party_size, experience_id, selected_table_type, area_key
        ):
            return _payment_requirement_accepted(
                conv,
                date,
                time,
                party_size,
                availability_data=conv.state.get("availability_data"),
                table_type=(
                    conv.state.get("table_type") if area_key else selected_table_type
                ),
            )
        # Evaluated again as a new pick, and held only if the caller was told this slot's
        # requirement earlier in the call; otherwise it is quoted first.
        conv.log.info(
            "Payment accepted for a slot other than the one last quoted; evaluating it again",
            datetime_str=datetime_str,
            experience_id=experience_id,
            table_type=selected_table_type,
            quoted_datetime_str=conv.state.get("datetime_str"),
        )

    # Finalize books only the slot picked last. A hold on an earlier pick stays in held_slot, to
    # be taken up again if that slot is picked again.
    conv.state.pop("res_token", None)

    experience_ids_list = [experience_id] if experience_id else []

    if not experience_id:
        experiences_were_available = conv.state.get("experience_availability")
        # Set with every experience pick and, unlike selected_experience, kept when the
        # caller moves to a standard table.
        experiences_requested = (
            conv.state.get("selected_experience_formatted") is not None
        )
        if experiences_were_available and not experiences_requested:
            conv.write_metric("EXPERIENCES_UPSELL_REJECTED", write_once=True)
        # A standard pick must not be held or booked as an experience chosen earlier.
        for key in (
            "selected_experience",
            "selected_experience_name",
            "party_size_per_price_type",
            "total_price",
            "prepayment_amount",
        ):
            conv.state.pop(key, None)

    # The model sends "standard" when no preference was given, so a request for standard
    # is only known from what the caller's own availability check recorded ("-" if none).
    table_type_requested = (
        selected_table_type != "default"
        or conv.state.get("requested_table_type") in valid_table_types
    )

    # A slot on another day or at another time than the last check is checked again, and one for
    # another party size is checked by the agent first.
    availability_data, availability_result = availability_data_for_slot(
        conv,
        conv.state.get("availability_data"),
        date,
        time,
        party_size,
        datetime_str,
        selected_table_type if table_type_requested else "-",
        str(experience_ids_list),
    )
    if not availability_data:
        return availability_result

    # The caller's own table type, for a dining area asked for after the slot is held.
    conv.state.caller_table_type = selected_table_type

    # The dining area the caller asked for decides where the table is held, and the table type
    # to hold in it. This sets (or clears) conv.state.dining_area_id, which the lock and the
    # reservation send to OpenTable.
    selected_table_type, area_message = select_dining_area(
        conv,
        availability_data,
        datetime_str,
        selected_dining_area,
        selected_table_type,
        experience_id,
        conv.state.get("requested_datetime"),
    )
    if area_message:
        return create_normal_result(area_message, outcome="dining_area_unavailable")
    if conv.state.get("dining_area_name"):
        # The area decides the seating, so it is not "the fallback" any more.
        table_type_requested = True

    if price_result := handle_experience_price_selection(
        conv, experience_id, date, time, party_size, datetime_str
    ):
        if price_result.get("outcome") == "price_selection_required":
            # The prices step holds the slot with conv.state.table_type. "standard" is also what
            # the model sends without a preference, so it holds the seating the caller asked for
            # when checking availability, never one kept from an earlier pick.
            asked_for = conv.state.get("requested_table_type")
            conv.state.table_type = (
                asked_for
                if selected_table_type == "default" and asked_for in valid_table_types
                else selected_table_type
            )
            options = conv.state.get("experience_price_options") or []
            option_lines = []
            for option in options:
                title = option.get("price_title") or f"option {option.get('price_id')}"
                option_lines.append(f"- {title} (price_id {option.get('price_id')})")
            listed = (
                "\n".join(option_lines)
                if option_lines
                else "See the experience price options."
            )
            return create_normal_result(
                "This experience has multiple price options. Ask how many guests want each option:\n"
                f"{listed}\nThen call handle_select_experience_prices with a JSON list like "
                '[{"price_id": 123, "count": 2}, {"price_id": 456, "count": 1}]. '
                "Counts must add up to the party size."
            )
        return price_result

    requested_datetime_str = conv.state.get("requested_datetime")

    table_result = check_table_type_availability(
        conv,
        availability_data,
        datetime_str,
        selected_table_type,
        experience_id or None,
        requested_datetime_str,
        date,
        time,
        party_size,
        table_type_requested=table_type_requested,
    )
    outcome = table_result.get("outcome") if isinstance(table_result, dict) else None
    message = (
        table_result.get("message") if isinstance(table_result, dict) else table_result
    )

    if outcome in ["deposit_required", "card_hold_required", "prepayment_required"]:
        if payment_accepted and {"slot": slot, "requirement": message} in (
            conv.state.get("quoted_slots") or []
        ):
            # The caller heard this requirement for this slot earlier in the call and agreed.
            conv.log.info(
                "Payment accepted for a slot quoted earlier in the call", **slot
            )
            return _payment_requirement_accepted(
                conv,
                date,
                time,
                party_size,
                availability_data=availability_data,
                table_type=selected_table_type,
            )
        _remember_quote(conv, slot, message)
        if payment_accepted:
            # The yes was to another slot's requirement, or to one this slot no longer has. Not
            # told so, the agent took it as a yes to this slot: it said the slot was booked, went
            # on to the name with nothing held, and quoted the other slot's amount.
            return quoted_requirement_result(
                message,
                status=(
                    "Not held: the user agreed to the payment requirement of another slot, or to "
                    "an older one, not to this slot's. This slot is NOT held or booked. Explain "
                    "this slot's own requirement as stated above in the current conversation "
                    f"language{_no_amount_note(conv, outcome)}."
                ),
                agree=(
                    "Only after they say yes to it, call handle_select_booking_slot again with "
                    "the same slot details and payment_accepted=true. Do not ask for their name "
                    "before that."
                ),
            )
        return quoted_requirement_result(message)
    if outcome == "slot_locked":
        return slot_held_result(message)
    return table_result


def _experience_ready(conv, experience_id):
    chosen = conv.state.get("selected_experience") or {}
    if chosen.get("experience_id") != experience_id:
        return False
    return not chosen.get("price_info") or bool(
        conv.state.get("party_size_per_price_type")
    )


def _is_last_quoted_slot(
    conv, datetime_str, party_size, experience_id, table_type, area_key=None
) -> bool:
    """Whether an accept is for the slot whose payment requirement was quoted last.

    A quoted slot is left in datetime_str, party_size, table_type and selected_experience
    (which a standard pick clears).
    """
    if conv.state.get("datetime_str") != datetime_str:
        return False
    try:
        if int(conv.state.get("party_size")) != int(party_size):
            return False
    except TypeError, ValueError:
        return False
    quoted_experience_id = (conv.state.get("selected_experience") or {}).get(
        "experience_id"
    )
    if str(quoted_experience_id or 0) != str(experience_id or 0):
        return False
    if conv.state.get("dining_area_key") != area_key:
        return False
    # "standard" is also what the model sends when the caller named no seating.
    return table_type == "default" or table_type == conv.state.get("table_type")


def _take_up_held_slot(conv, slot) -> bool:
    """Make a slot held earlier in the call, with nothing to pay, the current one again.

    Its token, seating and experience come back as they were held, so nothing evaluated since
    sticks to it and it is not checked or locked again. Not for a party size other than the one
    checked last: the agent checks that first. A slot with a payment requirement is evaluated
    and quoted as usual, and keeps its hold once agreed (_temporarily_lock_slot).
    """
    held = conv.state.get("held_slot")
    if not held or held["slot"] != slot:
        return False
    if conv.state.get("availability_party_size") not in (None, slot["party_size"]):
        return False
    if held["state"].get("cancellation_type") in PAYMENT_POLICIES:
        return False
    for key in HELD_SLOT_STATE_KEYS:
        if key in held["state"]:
            conv.state[key] = deepcopy(held["state"][key])
        else:
            conv.state.pop(key, None)
    return True


QUOTED_STATUS = (
    "This booking is NOT complete. Explain the returned payment requirement in the current "
    "conversation language."
)
QUOTED_AGREE = (
    "If they agree, call handle_select_booking_slot again with the same slot details and "
    "payment_accepted=true."
)


def quoted_requirement_result(message, status=QUOTED_STATUS, agree=QUOTED_AGREE):
    """The payment requirement of a slot that is not held, for the agent to explain."""
    return create_normal_result(
        f"{message}\n\n{status} No payment link or text has been sent; never promise delivery "
        f"or collect card details over the phone. {agree} If they decline, do not lock the slot; "
        "ask if they want a different time."
    )


def slot_held_result(message):
    """A slot held with no payment to agree: the agent collects the name next."""
    return create_normal_result(
        f"{message}\n\n"
        "The slot is held but the booking is not complete. Next call collect_name to "
        "collect the customer's name. Do not tell them the booking is confirmed yet.",
        outcome="slot_locked",
    )


def _no_amount_note(conv, outcome) -> str:
    """For a deposit or card hold quoted with no amount, a note not to give one.

    The amount state holds this slot's amount or nothing: each evaluation clears the one kept
    for a slot evaluated before it. A prepayment always comes with its amount.
    """
    amount_key = {
        "deposit_required": "deposit_amount",
        "card_hold_required": "no_show_fee_amount",
    }
    if outcome in amount_key and conv.state.get(amount_key[outcome]) is None:
        return " (no amount is known for it, so do not give one)"
    return ""


def _remember_quote(conv, slot, requirement):
    """Keep the requirement (its type and amount, as quoted) the caller is told for a slot.

    One entry per slot: a requirement quoted again replaces the one told before.
    """
    quotes = [
        quote for quote in conv.state.get("quoted_slots") or [] if quote["slot"] != slot
    ]
    conv.state.quoted_slots = [*quotes, {"slot": slot, "requirement": requirement}]
