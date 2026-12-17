from _gen import *  # <AUTO GENERATED>
from flows.book_appointment.functions.find_appointment_time import resume_booking
from functions import api_client, idnv
from functions.handoff import handoff

CALLER_ID_QUESTION = "Is the number you're calling from the one on your record with us?"
FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to find your record with those details. Let me put you through to "
    "the front desk, who can help. One moment please."
)
NOT_CAUGHT_UTTERANCE = (
    "I'm sorry, I'm still not catching the number. Let me put you through to the front desk, "
    "who can help. One moment please."
)
# Reasons that mean "no record found" rather than "wrong details": offer a new booking.
NO_RECORD_REASONS = (idnv.FAILED_REASON_NOT_FOUND, idnv.FAILED_REASON_DECLINED)


def _lookup(conv):
    """Clients on the number. On the mock, a number with no client on file finds the demo
    client under the name the caller gave, so a test call verifies with any details; the
    no-client number still finds nothing. With the real system, only real records."""

    def find(phone):
        found = api_client.find_clients_by_phone(conv, phone)
        if found or not api_client.use_mock_api(conv):
            return found
        demo = api_client.demo_client(conv, phone, idnv.state(conv).get("name", ""))
        return [demo] if demo else []

    return find


@func_description(
    "Find who the caller is from the phone number on the client's record and the owner's name. Call it whenever the caller gives or corrects either, or answers the question it asked."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as digits, e.g. '5035550119'. Never add, guess or repeat digits. Empty string if they gave no number. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "full_name",
    "The owner's name as they said it, e.g. 'Heather Quinn'. Empty string if not given.",
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try. Otherwise 'false'.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked about their number: whether the number they're calling from is the one on the record, or (after a miss) that it's the same one. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question is agreement; pass no phone number with it. Otherwise 'false'.",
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
    caller_cannot_verify: str,
    phone_confirmed: str,
):
    # A caller still reading out part of a number hasn't given up, whatever the flag says.
    cannot_verify = str(caller_cannot_verify).strip().lower() == "true"
    said = str(phone_number or "").strip()
    if cannot_verify and said and not idnv.read_phone(conv, said):
        cannot_verify = False
    try:
        result = idnv.verify_lax(
            conv,
            phone_number,
            full_name,
            lookup=_lookup(conv),
            caller_cannot_verify=cannot_verify,
            phone_confirmed=str(phone_confirmed).strip().lower() == "true",
            caller_id_question=CALLER_ID_QUESTION,
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I'm having trouble looking up records right now. Let me put you through "
            "to the front desk. One moment please.",
        )

    if result.failed:
        if result.handoff_reason in NO_RECORD_REASONS and idnv.state(conv).get(
            "resume"
        ) == ("book_appointment"):
            # A vaccine-only request with no record: the vaccine is given at a checkup instead.
            idnv.take_resume(conv)
            conv.goto_flow("book_appointment")
            conv.write_metric("NO_RECORD_FOUND", result.handoff_reason)
            carry_on = resume_booking(conv)
            if isinstance(carry_on, str):
                return (
                    "Say briefly that you couldn't find a record with those details. "
                    + carry_on
                )
            return carry_on
        if result.handoff_reason in NO_RECORD_REASONS:
            idnv.take_resume(conv)
            conv.exit_flow()
            conv.write_metric("NO_RECORD_FOUND", result.handoff_reason)
            told = (
                "I couldn't find a record under that number."
                if result.handoff_reason == idnv.FAILED_REASON_NOT_FOUND
                else "I can't look up an appointment without those details."
            )
            # One clear choice, said word for word; the model only has to route the next reply,
            # and never asks it again.
            return (
                f'NOT FOUND. Say: "{told} Would you like to book a new visit, or shall I put you '
                'through to the front desk?" Then wait for the answer. On the reply: wants a new '
                "visit or booking → call start_booking. Anything else, including 'yes', 'yes "
                "please', 'okay' or the front desk → hand the call off "
                "straight away. Never ask this question again."
            )
        if result.handoff_reason == idnv.FAILED_REASON_UNCLEAR:
            return handoff(conv, result.handoff_reason, NOT_CAUGHT_UTTERANCE)
        return handoff(conv, result.handoff_reason, FAIL_UTTERANCE)

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        thanks = f"Thanks, {first}." if first else "Thanks."
        if target == "book_appointment":
            conv.goto_flow(target)
            carry_on = resume_booking(conv)
            if isinstance(carry_on, str):
                return f'VERIFIED. Start your reply with "{thanks}" ' + carry_on
            return carry_on
        if target:
            conv.goto_flow(target)
            return (
                f'VERIFIED. Start your reply with "{thanks}" Don\'t ask for anything they have '
                "already told you; carry on with their request in this same reply."
            )
        conv.exit_flow()
        return f'VERIFIED. Say "{thanks}" and ask how you can help.'

    # idnv's say ends with the instruction to call verify_caller again: pass it through whole.
    return f"{idnv.state_line(conv)}.\n{result.say}"
