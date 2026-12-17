from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, idnv
from functions.handoff import required_handoff as handoff

FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to confirm your details. I'll put you through to our scheduling "
    "team, who can help. One moment, please."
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


def _lookup(conv):
    """Patients on the number. On the mock, a number with no patient on file finds the demo
    patient with the date of birth and member ID the caller gave, so a test call verifies with
    any details; the strict no-patient number still finds nothing. With the real EHR, only
    real records."""

    def find(phone):
        found = api_client.find_patients_by_phone(conv, phone)
        if found or not api_client.use_mock_api(conv):
            return found
        s = idnv.state(conv)
        demo = api_client.demo_patient(
            conv, phone, s.get("dob", ""), s.get("member_id", "")
        )
        return [demo] if demo else []

    return find


@func_description(
    "Check who the caller is from the phone number on their patient record, their date of birth and their member ID. Call it whenever the caller gives or corrects any of these, or answers the question it asked."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave this time, as digits or E.164 (2015550123). Never add, guess or repeat digits.",
)
@func_parameter("date_of_birth", "Their date of birth as YYYY-MM-DD.")
@func_parameter(
    "member_id", "Their member ID, letters and digits only, e.g. 'HC48213'."
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked about their number: whether the number they're calling from is the one on their record, or (after a miss) that it's the same one. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question is agreement; pass no phone number with it.",
)
@func_parameter(
    "patient",
    "Who the record is for: 'her', 'his' or 'their' when the caller is calling for someone else (their daughter, son, partner); otherwise 'self'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("One moment while I check those details.", 3),
        ("Nearly there.", 3),
    ],
)
def verify_caller(
    conv: Conversation,
    flow: Flow,
    phone_number: str,
    date_of_birth: str,
    member_id: str,
    caller_cannot_verify: str,
    phone_confirmed: str,
    patient: str,
):
    who = str(patient or "").strip().lower()
    if who in appointments.PRONOUNS:
        conv.state.patient_pronoun = who

    # After a miss the model tends to pass the failed details again. The design asks for them
    # again one at a time (number, date of birth, member ID), so until each has been asked
    # again, a call keeps only the next one.
    redo = list(conv.state.idnv_redo or [])
    if redo:
        given = {
            "phone": bool(str(phone_number or "").strip()) or phone_confirmed == "true",
            "date_of_birth": bool(str(date_of_birth or "").strip()),
            "member_id": bool(str(member_id or "").strip()),
        }
        if redo[0] != "date_of_birth":
            date_of_birth = ""
        if redo[0] != "member_id":
            member_id = ""
        if redo[0] != "phone":
            phone_number, phone_confirmed = "", "false"
        if given[redo[0]]:
            redo.pop(0)
        conv.state.idnv_redo = redo
    try:
        result = idnv.verify_strict(
            conv,
            phone_number,
            date_of_birth,
            member_id,
            lookup=_lookup(conv),
            caller_cannot_verify=str(caller_cannot_verify).strip().lower() == "true",
            phone_confirmed=str(phone_confirmed).strip().lower() == "true",
            caller_id_question=appointments.CALLER_ID_QUESTION,
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return handoff(conv, "IDNV_API_ERROR", LOOKUP_ERROR_UTTERANCE)

    if result.failed:
        line = {
            idnv.FAILED_REASON_DECLINED: DECLINED_UTTERANCE,
            idnv.FAILED_REASON_UNCLEAR: NOT_CAUGHT_UTTERANCE,
        }.get(result.handoff_reason, FAIL_UTTERANCE)
        return handoff(conv, result.handoff_reason, line)

    if result.verified:
        target = idnv.take_resume(conv)
        first = (result.customer or {}).get("first_name", "")
        # No first name on the record (a demo patient on the mock): thank them without one.
        thanks = f"Thanks, {first}." if first else "Thanks."
        who = f"VERIFIED as {first}." if first else "VERIFIED."
        if target:
            conv.goto_flow(target)
            return (
                f'{who} Say "{thanks}" and carry on with their request in this same reply, '
                "without asking again for anything they've already told you."
            )
        conv.exit_flow()
        return f'{who} Say "{thanks}" and ask how you can help.'

    if result.outcome == "retry" and result.missing == [
        "phone",
        "date_of_birth",
        "member_id",
    ]:
        # A miss: every detail is asked again, one at a time.
        conv.state.idnv_redo = ["phone", "date_of_birth", "member_id"]
    say = appointments.idnv_wording(result.say)
    redo = list(conv.state.idnv_redo or [])
    if redo and result.outcome != "retry":
        say += (
            f" After a miss each detail is asked again: the {REDO_LABELS[redo[0]]} from before "
            "the miss isn't an answer. Call verify_caller again only with what the caller says next."
        )
    question = appointments.say_line(conv, _question(say, result.missing))
    if conv.state.patient_pronoun:
        say += f" The record is the patient's, not the caller's: say \"{question}\""
    return appointments.for_patient(conv, f"{idnv.state_line(conv)}.\n{say}")


REDO_LABELS = {
    "phone": "phone number",
    "date_of_birth": "date of birth",
    "member_id": "member ID",
}


def _question(say: str, missing: list) -> str:
    """The question this return has the agent ask, for repeat_last."""
    for line in (
        appointments.CALLER_ID_QUESTION,
        appointments.MISMATCH_LINE,
        "Sorry, I didn't catch all of that. Could you say the number again for me?",
    ):
        if line in say:
            return line
    first = (missing or ["phone"])[0]
    return {
        "phone": "What's the phone number on your patient record?",
        "date_of_birth": "And what's your date of birth?",
        "member_id": "And your member ID?",
    }.get(first, "What's the phone number on your patient record?")
