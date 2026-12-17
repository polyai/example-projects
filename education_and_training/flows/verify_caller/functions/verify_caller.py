from _gen import *  # <AUTO GENERATED>
from functions import absences, api_client, connector_flows, idnv
from functions.handoff import required_handoff as handoff

CALLER_ID_QUESTION = connector_flows.CALLER_ID_QUESTION
FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to find the student's record with those details. Let me put you "
    "through to the office, who can help. One moment, please."
)
# The number was never caught in full: nothing was looked up, so don't say no record was found.
UNCLEAR_UTTERANCE = (
    "I'm sorry, I'm still not catching the number. Let me put you through to the office, who "
    "can help. One moment, please."
)
LOOKUP_ERROR_UTTERANCE = (
    "I'm sorry, I'm having trouble looking up records right now. Let me put you through to the "
    "office. One moment, please."
)
# Reasons that mean "no record found" rather than "wrong details".
NO_RECORD_REASONS = (idnv.FAILED_REASON_NOT_FOUND, idnv.FAILED_REASON_DECLINED)


def _lookup(conv):
    """Students on the number. On the mock, a number with no student on file finds the demo
    record under the student name the caller gave, so a test call verifies with any details;
    the listed test numbers stay strict. With the real system, only real records."""

    def find(phone):
        found = api_client.find_students_by_phone(conv, phone)
        if found or not api_client.use_mock_api(conv):
            return found
        demo = api_client.demo_student(conv, phone, idnv.state(conv).get("name", ""))
        return [demo] if demo else []

    return find


def _no_record(conv, reason: str) -> str:
    """No student under the number: one clear choice, given word for word, so the model only
    has to route the next reply."""
    conv.exit_flow()
    conv.write_metric("NO_RECORD_FOUND", reason)
    told = (
        "I couldn't find a student record under that number."
        if reason == idnv.FAILED_REASON_NOT_FOUND
        else "I can't look up a student's record without those details."
    )
    return (
        f'NO RECORD: not verified. Say: "{told} Would you like me to take a message for the '
        'office team, or shall I put you through to the office?" Then wait for their answer. On '
        "their reply: wants a message → call start_message with topic 'absence'. Anything else, "
        "including 'yes', 'yes please', 'okay' or the office → hand the call off "
        "straight away. Never ask this question again."
    )


@func_description(
    "Find the student's record from the contact phone number on it and the student's name. Call it whenever the caller gives or corrects either, or answers the question it asked."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as they said it (words or digits). Never add, guess or repeat digits. Empty string if they gave no number. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "full_name",
    "The STUDENT's name as the caller said it, e.g. 'Maya Patel'. Empty string if not given.",
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try. Otherwise 'false'.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked about their number: whether the number they're calling from is the one on the student's record, or (after a miss) that it's the same one. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question is agreement; pass no phone number with it. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("One moment while I find the record.", 3), ("Nearly there.", 3)],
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
    if (
        cannot_verify
        and idnv.digits_of(phone_number)
        and not idnv.read_phone(conv, phone_number)
    ):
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
        idnv.take_resume(conv)
        if result.handoff_reason in NO_RECORD_REASONS:
            return _no_record(conv, result.handoff_reason)
        if result.handoff_reason == idnv.FAILED_REASON_UNCLEAR:
            return handoff(conv, result.handoff_reason, UNCLEAR_UTTERANCE)
        return handoff(conv, result.handoff_reason, FAIL_UTTERANCE)

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        found = (
            f"Thanks, I've found {first}'s record."
            if first
            else "Thanks, I've found the record."
        )
        if target == "report_absence":
            conv.goto_flow(target)
            return f'The caller is verified. Start your reply with "{found}" {absences.next_line(conv)}'

        if target:
            conv.goto_flow(target)
            return (
                'The caller is verified. Start your reply with "Thanks." Don\'t ask for anything '
                "they have already told you; carry on with their request in this same reply."
            )
        conv.exit_flow()
        return 'The caller is verified. Say "Thanks." and ask how you can help.'

    # idnv's say ends with the instruction to call verify_caller again: pass it through whole.
    return f"{result.say}\n\n{idnv.state_line(conv)}"
