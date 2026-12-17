from _gen import *  # <AUTO GENERATED>
from functions import api_client, booking, idnv
from functions.handoff import required_handoff as handoff

CALLER_ID_QUESTION = "Is the number you're calling from the one on your membership?"
FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to find your membership with those details. Let me put you "
    "through to the front desk, who can help. One moment, please."
)
# The number was never caught in full: nothing was looked up, so don't say no membership was
# found.
UNCLEAR_UTTERANCE = (
    "I'm sorry, I'm still not catching the number. Let me put you through to the front desk, "
    "who can help. One moment, please."
)
LOOKUP_ERROR_UTTERANCE = (
    "I'm sorry, I'm having trouble looking up memberships right now. Let me put you through to "
    "the front desk. One moment, please."
)
# Reasons that mean "no membership found" rather than "wrong details".
NO_RECORD_REASONS = (idnv.FAILED_REASON_NOT_FOUND, idnv.FAILED_REASON_DECLINED)


def _lookup(conv):
    """Members on the number. On the mock, a number with no member on file finds the demo
    membership under the name the caller gave, so a test call verifies with any details; the
    listed test numbers stay strict. With the real system, only real records."""

    def find(phone):
        found = api_client.find_members_by_phone(conv, phone)
        if found or not api_client.use_mock_api(conv):
            return found
        demo = api_client.demo_member(conv, phone, idnv.state(conv).get("name", ""))
        return [demo] if demo else []

    return find


def _no_record(conv, reason: str, target: str) -> str:
    """No membership under the number: one clear choice, given word for word, so the model
    only has to route the next reply."""
    conv.exit_flow()
    conv.write_metric("NO_RECORD_FOUND", reason)
    told = (
        "I couldn't find a membership under that number."
        if reason == idnv.FAILED_REASON_NOT_FOUND
        else "I can't look up a membership without those details."
    )
    if target == "book_class":
        return (
            f'NO RECORD: not verified. Ask: "{told} Would you like to book a trial class as '
            'a new visitor instead, or shall I put you through to the front desk?" and wait for '
            "the answer. On their reply: wants the trial class → call start_booking with "
            "is_member='no'. Anything else, including 'yes', 'yes please', 'okay' or the front "
            "desk → hand the call off straight away. Never ask this "
            "question again."
        )
    return (
        f'NO RECORD: not verified. Ask: "{told} Would you like me to take a message for the club '
        'team, or shall I put you through to the front desk?" and wait for the answer. On their '
        "reply: wants a message → call start_message with topic 'other'. Anything else, "
        "including 'yes', 'yes please', 'okay' or the front desk → hand the call off "
        "straight away. Never ask this question again."
    )


@func_description(
    "Find who the caller is from the phone number on their membership and their name. Call it whenever the caller gives or corrects either, or answers the question it asked."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as they said it (words or digits). Never add, guess or repeat digits. Empty string if they gave no number. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "full_name",
    "The member's name as they said it, e.g. 'Daniel Brooks'. Empty string if not given.",
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try. Otherwise 'false'.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked about their number: whether the number they're calling from is the one on their membership, or (after a miss) that it's the same one. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question is agreement; pass no phone number with it. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("One moment while I find your membership.", 3),
        ("Nearly there.", 3),
    ],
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
        return handoff(conv, "IDNV_API_ERROR", LOOKUP_ERROR_UTTERANCE)

    if result.failed:
        target = idnv.take_resume(conv)
        if result.handoff_reason in NO_RECORD_REASONS:
            return _no_record(conv, result.handoff_reason, target)
        if result.handoff_reason == idnv.FAILED_REASON_UNCLEAR:
            return handoff(conv, result.handoff_reason, UNCLEAR_UTTERANCE)
        return handoff(conv, result.handoff_reason, FAIL_UTTERANCE)

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        thanks = f"Thanks, {first}." if first else "Thanks."
        if target == "book_class":
            conv.goto_flow(target)
            resumed = booking.resume_booking(conv)
            if isinstance(resumed, dict):
                return resumed
            return f'Start your reply with "{thanks}" {resumed}'
        if target:
            conv.goto_flow(target)
            return (
                f'The caller is verified. Start your reply with "{thanks}" Don\'t ask for anything '
                "they have already told you; carry on with their request in this same reply."
            )
        conv.exit_flow()
        return f'The caller is verified. Say "{thanks}" and ask how you can help.'

    # idnv's say ends with the instruction to call verify_caller again: pass it through whole.
    return f"{result.say}\n\n{idnv.state_line(conv)}"
