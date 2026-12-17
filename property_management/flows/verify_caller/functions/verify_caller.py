from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv
from functions.connector_flows import CALLER_ID_QUESTION
from functions.handoff import required_handoff as handoff

FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to find your tenant record with those details. Let me put you "
    "through to the office, who can help. One moment please."
)
# The number was never caught: nothing was looked up, so don't say no record was found.
UNCONFIRMED_UTTERANCE = (
    "I'm sorry, I wasn't able to catch your number. Let me put you through to the office, who "
    "can help. One moment please."
)
APARTMENT_FIRST = (
    "Ask for their apartment number (and building, if they haven't said it). Keep what they've "
    "already given; never ask for it again. Then call verify_caller with it."
)
PENDING_KEY = "verify_pending"


def _pending(conv) -> dict:
    return dict(
        conv.state.verify_pending if isinstance(conv.state.verify_pending, dict) else {}
    )


def _unit(conv) -> str:
    return api_client.unit_key(_pending(conv).get("unit", ""))


def _lookup(conv):
    """Tenants on the number in the apartment the caller gave. On the mock, a number with no
    tenant on file finds the demo resident under the name and apartment the caller gave, so a
    test call verifies with any details; the no-tenant number still finds nothing. With the
    real system, only real records."""

    def find(phone):
        unit = _unit(conv)
        found = [
            t
            for t in api_client.find_tenants_by_phone(conv, phone)
            if api_client.unit_key(t.get("unit")) == unit
        ]
        if found or not api_client.use_mock_api(conv):
            return found
        demo = api_client.demo_tenant(
            conv,
            phone,
            idnv.state(conv).get("name", ""),
            _pending(conv).get("building", ""),
            unit,
        )
        return [demo] if demo else []

    return find


def _hold(conv, **given) -> dict:
    """Keep what the caller has given while the apartment is missing: the lookup checks the
    number, the name and the apartment together."""
    pending = _pending(conv)
    for key, value in given.items():
        if value is True or (isinstance(value, str) and value.strip()):
            pending[key] = value.strip() if isinstance(value, str) else value
    conv.state.verify_pending = pending
    return pending


@func_description(
    "Find who the caller is from the phone number on their tenant record, their name and their apartment number. Call it whenever the caller gives any of them, or answers a question about their number."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as digits, e.g. '3125550142' (even a part of one). Never add, guess or repeat digits. Empty string if they gave no number. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "full_name",
    "The caller's full name as they said it, e.g. 'Maria Chen'. Empty string if not given.",
)
@func_parameter(
    "building",
    "The building or community name if the caller gave it, as they said it. Empty if not given.",
)
@func_parameter(
    "apartment",
    "The apartment or unit number as the caller said it, e.g. '204' or '3C'. Empty if not given.",
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try. Otherwise 'false'.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool told you to ask about their number: a yes, an acknowledgement ('okay', 'sure', 'yeah') or the same number again. 'Hmm', a question back or silence: 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("One moment while I find your record.", 3), ("Nearly there.", 3)],
)
def verify_caller(
    conv: Conversation,
    flow: Flow,
    phone_number: str,
    full_name: str,
    building: str,
    apartment: str,
    caller_cannot_verify: str,
    phone_confirmed: str,
):
    # A caller still reading out part of a number hasn't given up, whatever the flag says.
    cannot_verify = str(caller_cannot_verify).strip().lower() == "true"
    said_digits = idnv.digits_of(phone_number)
    if cannot_verify and said_digits and not idnv.read_phone(conv, phone_number):
        cannot_verify = False
    confirmed = str(phone_confirmed).strip().lower() == "true"

    if (
        not cannot_verify
        and not idnv.is_verified(conv)
        and not api_client.unit_key(apartment)
    ):
        if not _unit(conv):
            _hold(
                conv,
                phone=phone_number,
                name=full_name,
                building=building,
                confirmed=confirmed,
            )
            return APARTMENT_FIRST
    pending = _hold(conv, building=building, unit=apartment)
    # Pass on what was held while the apartment was missing, once.
    held_phone, held_name = pending.pop("phone", ""), pending.pop("name", "")
    phone_number = str(phone_number or "").strip() or held_phone
    full_name = str(full_name or "").strip() or held_name
    confirmed = confirmed or bool(pending.pop("confirmed", False))
    conv.state.verify_pending = pending

    try:
        result = idnv.verify_lax(
            conv,
            phone_number,
            full_name,
            lookup=_lookup(conv),
            caller_cannot_verify=cannot_verify,
            phone_confirmed=confirmed,
            caller_id_question=CALLER_ID_QUESTION,
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I'm having trouble looking up records right now. Let me put you through "
            "to the office. One moment please.",
        )

    if result.failed:
        idnv.take_resume(conv)
        if result.handoff_reason == idnv.FAILED_REASON_UNCLEAR:
            return handoff(conv, result.handoff_reason, UNCONFIRMED_UTTERANCE)
        return handoff(conv, result.handoff_reason, FAIL_UTTERANCE)

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        if target:
            conv.goto_flow(target)
            return (
                f"The caller is verified as {first}. Don't ask for anything they have already "
                "told you; carry on with their request in this same reply."
            )
        conv.exit_flow()
        return f"The caller is verified as {first}. Ask how you can help."

    # idnv's say ends with the instruction to call verify_caller again: pass it through whole.
    return f"{result.say}\n\n{idnv.state_line(conv)}"
