"""Lax ID&V for anything that reads or changes an existing reservation or stay: the booking
reference or the phone number on the reservation, plus the name on it (functions/idnv.py).

A booking reference finds the reservation's guest, and their phone number is passed to
idnv.verify_lax in place of one the caller says, so the name check, limits and fail path are
idnv's. On the mock, a number or reference with no guest on file finds the demo guest under the
name the caller gives (lenient until go-live); the no-guest fixture number still finds nothing.
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv, stays
from functions.handoff import required_handoff as handoff

FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to find your reservation with those details. I'll put you through "
    "to the front desk, who can help. One moment, please."
)
NOT_CAUGHT_UTTERANCE = (
    "I'm sorry, I'm still not catching the number. I'll put you through to the front desk, who "
    "can help. One moment, please."
)
LOOKUP_ERROR_UTTERANCE = (
    "I'm sorry, I'm having trouble looking up reservations right now. I'll put you through to "
    "the front desk. One moment, please."
)
REF_NOT_FOUND = (
    "REFERENCE NOT FOUND: there's no reservation with that booking reference. Say you can't find "
    "one with that reference, and ask for the phone number the reservation is under instead. "
    "Never read the reference back. Then call verify_caller again with whatever they say."
)
# Reasons that mean "no guest found" rather than "wrong details": offer a new booking.
NO_GUEST_REASONS = (idnv.FAILED_REASON_NOT_FOUND, idnv.FAILED_REASON_DECLINED)


def _lookup(conv):
    """Guests on the number. On the mock, a number with no guest on file finds the demo guest
    under the name the caller gave; with the real system, only real guests."""

    def find(phone):
        found = api_client.find_guests_by_phone(conv, phone)
        if found or not api_client.use_mock_api(conv):
            return found
        demo = api_client.demo_guest(conv, phone, idnv.state(conv).get("name", ""))
        return [demo] if demo else []

    return find


@func_description(
    "Find who the caller is from their booking reference or the phone number the reservation is under, and the name on it. Call it whenever the caller gives or corrects any of these, or answers the question it asked."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as digits, e.g. '9125550147'. Never add, guess or repeat digits. Empty string if they gave no number. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "full_name",
    "The name the reservation is under as they said it, e.g. 'Ana Morales'. Empty string if not given.",
)
@func_parameter(
    "booking_reference",
    "The booking or confirmation reference the caller gave THIS time, as letters and digits, e.g. 'CW40217' for 'C W four zero two one seven'. Empty string if they gave none.",
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try. Otherwise 'false'.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked about their number: whether the number they're calling from is the one on the reservation, or (after a miss) that it's the same one. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question is agreement; pass no phone number with it. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("One moment while I find your reservation.", 3),
        ("Nearly there.", 3),
    ],
)
def verify_caller(
    conv: Conversation,
    flow: Flow,
    phone_number: str,
    full_name: str,
    booking_reference: str,
    caller_cannot_verify: str,
    phone_confirmed: str,
):
    phone = phone_number
    try:
        if str(booking_reference or "").strip() and not idnv.is_verified(conv):
            found = api_client.guest_phone_for_reference(conv, booking_reference)
            if not found:
                conv.write_metric("IDNV_REFERENCE_NOT_FOUND")
                if str(full_name or "").strip():
                    s = idnv.state(conv)
                    s["name"] = str(full_name).strip()
                    conv.state.idnv = s
                return f"{REF_NOT_FOUND}\n\n{idnv.state_line(conv)}"
            conv.write_metric("IDNV_BY_REFERENCE")
            phone = found
        cannot_verify = str(caller_cannot_verify).strip().lower() == "true"
        # A caller still reading out part of a number hasn't given up, whatever the flag says.
        if cannot_verify and idnv.digits_of(phone) and not idnv.read_phone(conv, phone):
            cannot_verify = False
        result = idnv.verify_lax(
            conv,
            phone,
            full_name,
            lookup=_lookup(conv),
            caller_cannot_verify=cannot_verify,
            phone_confirmed=str(phone_confirmed).strip().lower() == "true",
            caller_id_question=stays.CALLER_ID_QUESTION,
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return handoff(conv, "API_ERROR", LOOKUP_ERROR_UTTERANCE)

    if result.failed:
        if result.handoff_reason in NO_GUEST_REASONS:
            idnv.take_resume(conv)
            conv.exit_flow()
            conv.write_metric("NO_RESERVATION_FOUND", result.handoff_reason)
            told = (
                "you couldn't find a reservation under that number"
                if result.handoff_reason == idnv.FAILED_REASON_NOT_FOUND
                else "you can't look up a reservation without those details"
            )
            return (
                f'Tell the caller {told}, and ask: "Would you like a price for a new stay, or '
                'shall I put you through to the front desk?" A new stay: call start_booking. The '
                "front desk, or an answer that doesn't pick one: hand the call off. "
                "Don't ask the question again."
            )
        line = (
            NOT_CAUGHT_UTTERANCE
            if result.handoff_reason == idnv.FAILED_REASON_UNCLEAR
            else FAIL_UTTERANCE
        )
        return handoff(conv, result.handoff_reason, line)

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        thanks = f"Thanks, {first}." if first else "Thanks."
        said = f"VERIFIED as {first}." if first else "VERIFIED."
        if target:
            conv.goto_flow(target)
            return (
                f'{said} Say "{thanks}" and carry on with their request in this same reply, '
                "without asking again for anything they've already told you."
            )
        conv.exit_flow()
        return f'{said} Say "{thanks}" and ask how you can help.'

    return f"{idnv.state_line(conv)}.\n{stays.idnv_wording(result.say)}"
