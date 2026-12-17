from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, idnv
from functions.handoff import required_handoff as handoff

FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to find your record with those details. I'll put you through to "
    "our scheduling team, who can help. One moment, please."
)
DECLINED_UTTERANCE = (
    "No problem. Our scheduling team can help confirm your details another way. I'll put you "
    "through now. One moment, please."
)
NOT_CAUGHT_UTTERANCE = (
    "I'm sorry, I'm still not catching the number. I'll put you through to our scheduling "
    "team, who can help. One moment, please."
)
LOOKUP_ERROR_UTTERANCE = (
    "I'm sorry, I'm having trouble looking up patient records right now. I'll put you through "
    "to our scheduling team, who can help. One moment, please."
)
NEW_PATIENT_UTTERANCE = (
    "Welcome! Our scheduling team gets new patients set up. I'll put you through now. One "
    "moment, please."
)
NEW_TO_US = "I'm sorry, I still can't find a record. Are you new to the practice?"
NOT_FOUND_LINE = (
    "I'm sorry, I can't find a patient record under that number. Could you say it again for me, "
    "or is it under a different one?"
)
PARTIAL_LINE = "Sorry, I didn't catch all of that. Could you give me the full number, including the area code?"
MISMATCH_LINE = (
    "Sorry, that name doesn't match the record on that number. Could it be under someone else's "
    "name, like a parent's or partner's?"
)
NAME_LINE = "Thanks. And what's the patient's full name?"
NEW_KEY = "idnv_new_to_us"


def _lookup(conv):
    """Patients on the number. On the mock, a number with no patient on file finds the demo
    patient under the name the caller gave, so a test call verifies with any details; the
    no-patient number still finds nothing. With the real system, only real records."""

    def find(phone):
        found = api_client.find_patients_by_phone(conv, phone)
        if found or not api_client.use_mock_api(conv):
            return found
        demo = api_client.demo_patient(conv, phone, idnv.state(conv).get("name", ""))
        return [demo] if demo else []

    return find


def _in_our_words(result) -> str:
    """idnv's instruction, with the practice's wording for each ask."""
    say = appointments.idnv_wording(result.say)
    if result.outcome == "retry" and "NO ACCOUNT" in say:
        say += f' Say exactly: "{NOT_FOUND_LINE}"'
    elif result.outcome == "retry" and "NOT A FULL NUMBER" in say:
        say = say.replace(
            "Sorry, I didn't catch all of that. Could you say the full number again for me?",
            PARTIAL_LINE,
        )
    elif result.outcome == "retry" and result.missing == ["name"]:
        say += f' Say exactly: "{MISMATCH_LINE}"'
    elif result.outcome == "need" and result.missing == ["name"]:
        say += f' Say: "{NAME_LINE}"'
    return say


def _question(say: str, missing: list) -> str:
    """The question this return has the agent ask, for repeat_last."""
    for line in (
        appointments.CALLER_ID_QUESTION,
        NOT_FOUND_LINE,
        PARTIAL_LINE,
        MISMATCH_LINE,
        NAME_LINE,
    ):
        if line in say:
            return line
    if (missing or ["phone"])[0] == "name":
        return NAME_LINE
    return "What's the phone number on your patient record?"


@func_description(
    "Find the patient's record from the phone number on it and the patient's full name. Call it whenever the caller gives or corrects either, or answers the question it asked."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave this time, as digits (2015550123; +447700900123 with a country code). Never add, guess or repeat digits. Empty if they didn't give one this time.",
)
@func_parameter(
    "full_name", "The patient's full name as the caller gave it; empty if not given."
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked about their number: whether the number they're calling from is the one on the record, or (after a miss) that it's the same one. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question is agreement; pass no phone number with it.",
)
@func_parameter(
    "new_patient",
    "'true' if the caller says the patient has never been to the practice; otherwise 'false'.",
)
@func_parameter(
    "patient",
    "Who the record is for: 'her', 'his' or 'their' when the caller is calling for someone else (their daughter, son, partner); otherwise 'self'.",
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
    new_patient: str,
    patient: str,
):
    who = str(patient or "").strip().lower()
    if who in appointments.PRONOUNS:
        conv.state.patient_pronoun = who

    if str(new_patient or "").strip().lower() == "true" and not idnv.is_verified(conv):
        conv.write_metric("IDNV_NEW_PATIENT")
        return handoff(conv, "NEW_PATIENT", NEW_PATIENT_UTTERANCE)
    if conv.state.idnv_new_asked:
        # Answered "Are you new to the practice?" with anything but a yes: the team.
        return handoff(conv, idnv.FAILED_REASON_NOT_FOUND, FAIL_UTTERANCE)

    try:
        result = idnv.verify_lax(
            conv,
            phone_number,
            full_name,
            lookup=_lookup(conv),
            caller_cannot_verify=str(caller_cannot_verify).strip().lower() == "true",
            phone_confirmed=str(phone_confirmed).strip().lower() == "true",
            caller_id_question=appointments.CALLER_ID_QUESTION,
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return handoff(conv, "IDNV_API_ERROR", LOOKUP_ERROR_UTTERANCE)

    if result.failed:
        if result.handoff_reason == idnv.FAILED_REASON_NOT_FOUND:
            # The second number with no record: ask whether they're new before the team.
            conv.state.idnv_new_asked = True
            question = appointments.say_line(
                conv, appointments.for_patient(conv, NEW_TO_US)
            )
            return (
                f'NO RECORD (attempt 2 of 2). Say: "{question}" Then wait for their answer, and '
                "call verify_caller with new_patient='true' if they're new, else 'false'."
            )
        line = {
            idnv.FAILED_REASON_DECLINED: DECLINED_UTTERANCE,
            idnv.FAILED_REASON_UNCLEAR: NOT_CAUGHT_UTTERANCE,
        }.get(result.handoff_reason, FAIL_UTTERANCE)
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

    say = _in_our_words(result)
    question = appointments.say_line(conv, _question(say, result.missing))
    if conv.state.patient_pronoun:
        say += f" The record is the patient's, not the caller's: say \"{question}\""
    return appointments.for_patient(conv, f"{idnv.state_line(conv)}.\n{say}")
