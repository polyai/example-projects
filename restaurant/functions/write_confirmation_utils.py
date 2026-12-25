import datetime as dt
import hashlib
import json
from dataclasses import asdict

from _gen import *  # <AUTO GENERATED>
from functions.config_utils import get_current_time
from functions.guest_search import clear_guest_identity
from functions.provider_utils import (
    ProviderConfigurationError,
    has_connector,
    resolve_conversation_provider,
    restaurant_rid,
)
from functions.start_function import ordinal_suffix
from functions.util_functions import PAYMENT_POLICIES, is_na, spoken_table_type


@func_description("[UTIL] Read-back and one-use reservation confirmation.")
def write_confirmation_utils(conv: Conversation):
    pass


_STATE_FIELDS = (
    "date",
    "time",
    "datetime_str",
    "requested_datetime",
    "party_size",
    "requested_party_size",
    "table_type",
    "dining_area_name",
    "selected_experience",
    "selected_experience_name",
    "party_size_per_price_type",
    "res_token",
    "first_name_spelling",
    "last_name_spelling",
    "last_name_missing",
    "name_read_back",
    "phone_number",
    "country_code",
    "restaurant_selected_availability",
    "cancellation_type",
    "deposit_amount",
    "deposit_denominator",
    "deposit_currency",
    "no_show_fee_amount",
    "no_show_fee_denominator",
    "no_show_fee_currency",
    "prepayment_amount",
    "total_price",
    "experience_price_options",
    "guest_name_offer",
    "guest_search_evidence",
    "caller_refused_payment",
    "payment_refusal_source",
)


def _digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _invalidate(conv):
    conv.state.restaurant_write_proposal = None


def _safe_text(value, limit=120):
    if not isinstance(value, (str, int, float)):
        return ""
    text = " ".join(str(value).split())
    return text if len(text) <= limit else ""


def _stamp(value):
    try:
        return dt.datetime.fromisoformat(str(value))
    except (ValueError, TypeError):
        return None


def _spoken_time(stamp):
    hour = stamp.hour % 12 or 12
    minutes = f":{stamp.minute:02d}" if stamp.minute else ""
    return f"{hour}{minutes}{'am' if stamp.hour < 12 else 'pm'}"


def _spoken_day(conv, stamp):
    year = f" {stamp.year}" if stamp.year != get_current_time(conv).year else ""
    return f"{stamp.strftime('%A')} the {ordinal_suffix(stamp.day)} of {stamp.strftime('%B')}{year}"


def _relative_day(conv, stamp):
    """Callers name the day as "tonight" or "tomorrow"; say it so they recognise it."""
    days = (stamp.date() - get_current_time(conv).date()).days
    if days == 0:
        return ", which is tonight" if stamp.hour >= 17 else ", which is today"
    return ", which is tomorrow" if days == 1 else ""


def _when(conv, value):
    stamp = _stamp(value)
    if stamp is None:
        return None
    return f"{_spoken_day(conv, stamp)} at {_spoken_time(stamp)}{_relative_day(conv, stamp)}"


def _changes(conv, booking, details):
    """The new party size, day and time as a caller hears them: only the ones that change.

    "" when none of them does (a notes change), None when they can't be read.
    """
    day, time, size = (
        details.get(key) for key in ("new_date", "new_time", "new_partysize")
    )
    old = _stamp(booking["date_time"])
    new = _stamp(
        f"{old.date().isoformat() if day == 'KEEP' else day}"
        f"T{old.strftime('%H:%M') if time == 'KEEP' else time}"
    )
    if new is None or (size != "KEEP" and not str(size).isdigit()):
        return None
    people = (
        "" if size == "KEEP" else "1 person" if int(size) == 1 else f"{size} people"
    )
    clock = "" if time == "KEEP" else _spoken_time(new)
    if day == "KEEP":
        return " at ".join(filter(None, [people, clock]))
    when = " at ".join(filter(None, [_spoken_day(conv, new), clock])) + _relative_day(
        conv, new
    )
    return " on ".join(filter(None, [people, when]))


def _spoken_seating(value):
    """Seating as a caller hears it; None when no seating was chosen."""
    seating = _safe_text(value)
    if not seating or seating.lower() in {"-", "default"}:
        return None
    return spoken_table_type(seating).lower()


def _spoken_name(state):
    first = _safe_text(state.get("first_name_spelling"))
    last = _safe_text(state.get("last_name_spelling"))
    # With no surname the provider gets the first name twice; the caller hears it once.
    if (
        state.get("last_name_missing")
        and (last or "").casefold() == (first or "").casefold()
    ):
        last = None
    return " ".join(filter(None, [first, last]))


def _name_to_confirm(state):
    """The spoken name when the caller hasn't confirmed it yet, else "".

    A name read back and confirmed, or the name on file the caller accepted, has been confirmed.
    One the caller spelled themselves was saved without a read-back, so the write question names
    it once.
    """
    if state.get("name_read_back") is True:
        return ""
    offer = state.get("guest_name_offer")
    if (
        isinstance(offer, dict)
        and str(state.get("first_name_spelling") or "").casefold() == offer.get("first")
        and str(state.get("last_name_spelling") or "").casefold() == offer.get("last")
    ):
        return ""
    return _spoken_name(state)


def _held_slot(conv, state):
    """(datetime_str, party_size) of the slot the booking's token holds, as the lock saved it."""
    held = conv.state.get("held_slot")
    if isinstance(held, dict) and state.get("res_token"):
        if (held.get("state") or {}).get("res_token") == state.get("res_token"):
            slot = held.get("slot") or {}
            return slot.get("datetime_str"), slot.get("party_size")
    return state.get("datetime_str"), state.get("party_size")


def _unheard_contact(conv):
    """Words for a caller-ID or looked-up number, which is saved without its own read-back.

    "" for a number the caller gave and confirmed.
    """
    # Imported here: phone_confirmation_utils imports this module (circular import).
    from functions.phone_confirmation_utils import trusted_contact

    source = (trusted_contact(conv) or {}).get("source")
    if source == "caller_id":
        return "the number you are calling from"
    if source == "lookup":
        return "the contact number on the selected reservation"
    return ""


def _proposal_line(conv, action, details, state):
    notice = ""
    site = _safe_text(conv.variant.site_name) or _safe_text(conv.variant_name)
    if not site:
        return None
    if action == "inquiry":
        when = _when(conv, details.get("event_datetime"))
        party = details.get("party_size")
        description = _safe_text(details.get("description"), 240)
        name = _spoken_name(state)
        if (
            not when
            or type(party) is not int
            or party < 1
            or not description
            or not name
        ):
            return None
        what = f"submit an event inquiry to the events team at {site} for {party} people on {when}, for {description}"
        unconfirmed_name = _name_to_confirm(state)
        if unconfirmed_name:
            what += f", under {unconfirmed_name}"
        contact = _unheard_contact(conv)
        if contact:
            what += f", using {contact}"
        for key, label in [("email", "email"), ("notes", "additional notes")]:
            value = details.get(key)
            if value:
                safe = _safe_text(value, 240)
                if not safe:
                    return None
                what += f", with {label}: {safe}"
        what += "; this requests follow-up and does not reserve a table"
    elif action == "create":
        # The held slot's own day, time and party size, so a wrong hold is heard before it's booked.
        held_when, party = _held_slot(conv, state)
        when = _when(conv, held_when)
        name = _spoken_name(state)
        if (
            not when
            or not isinstance(party, int)
            or party < 1
            or not name
            or not state.get("res_token")
        ):
            return None
        phone = str(state.get("phone_number") or "")
        if not phone.isdigit() or not str(state.get("country_code") or "").isdigit():
            return None
        if not _safe_text(state.get("first_name_spelling")) or not _safe_text(
            state.get("last_name_spelling")
        ):
            return None
        experience = _safe_text(state.get("selected_experience_name"))
        if state.get("selected_experience") and not experience:
            return None
        # Seating, experience and payment were agreed with the slot, and a number the caller
        # gave was read back when it was saved: the question doesn't repeat them.
        what = f"book a table for {party}"
        # A dining area is named: it's the one thing a late request changes after the slot.
        area = _safe_text(state.get("dining_area_name"))
        if area:
            what += f" in the {area}"
        original_site = conv.state.get("cross_sell_original_variant")
        if original_site and original_site != conv.variant_name:
            what += f" at {site}"
        what += f" on {when}"
        unconfirmed_name = _name_to_confirm(state)
        if unconfirmed_name:
            what += f", under {unconfirmed_name}"
        contact = _unheard_contact(conv)
        if contact:
            what += f", using {contact}"
        notes = _safe_text(details.get("notes"), 240)
        if details.get("notes") and not notes:
            return None
        if notes and not is_na(conv, notes):
            what += f", with the special request: {notes}"
        return f"Shall I {what}?"
    else:
        booking = details.get("booking")
        if not isinstance(booking, dict):
            return None
        when = _when(conv, booking.get("date_time"))
        party = booking.get("party_size")
        if (
            not when
            or not isinstance(party, int)
            or party < 1
            or not booking.get("reservation_id")
        ):
            return None
        original = f"the reservation for {party} at {site} on {when}"
        if action == "cancel":
            what = "cancel " + original
        elif action == "modify":
            changes = _changes(conv, booking, details)
            notes = _safe_text(details.get("notes"), 240)
            if changes is None or (details.get("notes") and not notes):
                return None
            what = (
                f"change {original}, to {changes}" if changes else f"update {original}"
            )
            availability = details.get("availability") or {}
            selection = availability.get("selection")
            if (selection and selection.get("experience_id")) or availability.get(
                "experience"
            ):
                # An experience booking keeps its experience; its seating isn't chosen here.
                # A smaller party at the same time has no selection but still names the experience.
                experience = _safe_text(availability.get("experience_name"))
                if not experience:
                    return None
                what += f", keeping the {experience} experience"
            elif selection:
                if not _safe_text(selection.get("table_type")):
                    return None
                seating = _spoken_seating(selection.get("table_type"))
                if seating:
                    what += f", keeping the {seating} table"
            policy = selection.get("policy") if selection else None
            if policy is not None and policy.get("type") == "Hold":
                notice = "That time has the same card hold as your reservation. "
            elif policy is not None:
                notice = "No payment is needed for that time. "
            if notes and notes != "KEEP":
                what += f", with the special request: {notes}"
        else:
            return None
    payment = []
    for key, label in [
        ("deposit_amount", "deposit"),
        ("no_show_fee_amount", "no-show charge"),
        ("prepayment_amount", "prepayment"),
        ("total_price", "total price"),
    ]:
        amount = state.get(key)
        if isinstance(amount, (int, float)) and amount > 0:
            price_info = (state.get("selected_experience") or {}).get(
                "price_info"
            ) or {}
            denomination = (
                state.get("deposit_denominator")
                if key == "deposit_amount"
                else state.get("no_show_fee_denominator")
                if key == "no_show_fee_amount"
                else price_info.get("multiplier")
            )
            currency = (
                state.get("deposit_currency")
                if key == "deposit_amount"
                else state.get("no_show_fee_currency")
                if key == "no_show_fee_amount"
                else price_info.get("currency_code")
            )
            if not denomination or not currency:
                return None
            payment.append(
                f"{label} of {amount / denomination:g} {_safe_text(currency)}"
            )
    if payment:
        what += ", including the " + " and ".join(payment)
    if (
        action in {"cancel", "modify"}
        and details["booking"].get("cancellation_type") in PAYMENT_POLICIES
    ):
        what += ", for a reservation with a payment policy; refund or further payment consequences are not confirmed by this tool"

    return notice + f"Shall I {what}{' now' if action == 'inquiry' else ''}?"


def _issue_proposal(conv, frame, line):
    # The read-back is recorded here, when the tool gives the line. A yes uses it up once.
    conv.state.restaurant_write_proposal = {
        "kind": "write_proposal",
        "frame": frame,
        "line": line,
    }
    # The booking lookup asks a cancellation's read-back too, so the tool is named.
    tool = (
        "handle_cancel_booking"
        if frame.get("action") == "cancel"
        else "this same tool again"
    )
    return (
        "NOT DONE: nothing is submitted, booked or changed yet. Ask just this, without repeating "
        f'details the caller has already confirmed. Say: "{line}" Then wait for their answer. '
        f"Only a clear yes confirms it: then call {tool} "
        "with the same details and caller_confirmed true. If they turn it down, call it with "
        "caller_declined true. Never call it with caller_confirmed true before the caller has "
        "confirmed this read-back, and never tell the caller it is done before that call returns."
    )


def withdraw_pending(conv):
    """Forget any read-back still waiting for an answer (reservation or contact number), so
    a later yes gets the question again. For a task the caller leaves."""
    _invalidate(conv)
    conv.state.restaurant_phone_proposal = None


def confirmed(value) -> bool:
    """The model's caller_confirmed boolean. Code never reads the caller's words."""
    return value is True or str(value).strip().lower() == "true"


def confirmation_gate(conv, action, details, caller_confirmed, caller_declined=False):
    """None when a write may go ahead: caller_confirmed true, and this tool has read back
    exactly these details (the pending proposal) since the last write. Whether the caller
    said yes is the model's call, from the step prompt; the transcript is never read. A
    write uses the proposal up, so one yes can't make two writes, and changed details get a
    new read-back. Only caller_declined withdraws a read-back, whatever details come with
    it, and it wins over a yes passed with it; any other call without a yes (a repeat, or
    one before the caller answered) gets the same question again."""
    scope = _conversation_scope(conv)
    if scope is None:
        _invalidate(conv)
        return (
            "NOT DONE: the booking details couldn't be checked. No reservation or inquiry "
            'changed. Say: "I cannot complete that request with these details right now." Then '
            "ask if there's anything else."
        )
    # Imported here: phone_confirmation_utils imports this module (circular import).
    from functions.phone_confirmation_utils import trusted_contact

    if declined := declined_line(conv, action, caller_declined):
        return declined

    contact = trusted_contact(conv) if action in {"create", "inquiry"} else None
    if action in {"create", "inquiry"} and contact is None:
        _invalidate(conv)
        noun = "inquiry" if action == "inquiry" else "booking"
        return (
            'NOT DONE: collect and confirm the contact first. Ask: "What contact number would '
            f'you like to use for this {noun}?" and wait for the answer. Do not read a caller-ID '
            "or lookup number."
        )

    try:
        provider = (
            details["lead_provider"]
            if action == "inquiry"
            else asdict(resolve_conversation_provider(conv))
        )
        state = {key: conv.state.get(key) for key in _STATE_FIELDS}
        frame = json.loads(
            json.dumps(
                {
                    "scope": scope,
                    "action": action,
                    "details": details,
                    "state": state,
                    "contact": contact,
                    "location": conv.variant_name,
                    "variant_record": dict(conv.variants[conv.variant_name]),
                    "rid": conv.variant.rid,
                    "provider": provider,
                }
            )
        )
    except (ProviderConfigurationError, TypeError, ValueError):
        _invalidate(conv)
        line = (
            "I cannot submit an inquiry with these details right now."
            if action == "inquiry"
            else "I cannot complete a reservation change with these details right now."
        )
        return (
            "NOT DONE: the booking system is unavailable. No reservation changed. "
            f'Say: "{line}" Then ask if there\'s anything else.'
        )
    line = _proposal_line(conv, action, details, state)
    if not line:
        _invalidate(conv)
        line = (
            "I need to confirm the event details before submitting an inquiry."
            if action == "inquiry"
            else "I need to confirm the reservation details before making any change."
        )
        return (
            "NOT DONE: reservation details or payment conditions are incomplete. "
            f'Say: "{line}" Then complete the required booking tools before asking for a write.'
        )
    frame["proposal_line"] = line
    pending = conv.state.get("restaurant_write_proposal")
    if not isinstance(pending, dict) or pending.get("frame") != frame:
        return _issue_proposal(conv, frame, line)
    if not confirmed(caller_confirmed):
        return _issue_proposal(conv, frame, line)
    _invalidate(conv)
    offer = conv.state.get("guest_name_offer")
    if (
        action == "create"
        and isinstance(offer, dict)
        and offer.get("location") == conv.variant_name
    ):
        same = str(conv.state.get("first_name_spelling") or "").casefold() == offer.get(
            "first"
        ) and str(conv.state.get("last_name_spelling") or "").casefold() == offer.get(
            "last"
        )
        conv.write_metric(
            "GUEST_SEARCH_NAME_CONFIRMED" if same else "GUEST_SEARCH_NAME_REJECTED",
            write_once=True,
        )
        conv.state.is_recognised_guest = same
        if same:
            conv.state.guest_search_primary_name = f"{conv.state.first_name_spelling} {conv.state.last_name_spelling}".strip()
        else:
            clear_guest_identity(conv)
    return None


def declined_line(conv, action, caller_declined):
    """What to say when the caller turned this action's read-back down, else None.

    Either way the open question is forgotten. A no to another action's question ("Shall I
    cancel it?" "No, just add a high chair") turns that one down, and this action goes on to
    its own question.
    """
    if not confirmed(caller_declined):
        return None
    pending = conv.state.get("restaurant_write_proposal")
    _invalidate(conv)
    if (
        isinstance(pending, dict)
        and (pending.get("frame") or {}).get("action") != action
    ):
        return None
    if action == "inquiry":
        unchanged, line = (
            "no inquiry was submitted",
            "I haven't submitted an inquiry. We can leave it there, or discuss what still needs checking.",
        )
    else:
        unchanged, line = (
            "no reservation changed",
            "I haven't changed any reservation. We can leave it there, or discuss what still needs checking.",
        )
    return (
        f"NOT DONE: the caller turned the read-back down; {unchanged}. "
        f'Say: "{line}" Then keep any conditions or withdrawal in force.'
    )


def _conversation_scope(conv):
    """Actual tenant/call/selected integration identity, never provider authority."""
    identity = {
        "account": conv.account_id,
        "project": conv.project_id,
        "call": conv.id,
        "environment": conv.env,
        "location": conv.variant_name,
    }
    if not all(
        isinstance(value, str) and value.strip() and value == value.strip()
        for value in identity.values()
    ):
        return None
    try:
        # SMS and event inquiry can work independently of the booking connector.
        # Capture its configured identity here; each operation still resolves its
        # own provider and permissions.
        identity.update(rid=restaurant_rid(conv), connector=has_connector(conv))
        return json.loads(json.dumps(identity, sort_keys=True))
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError):
        return None
