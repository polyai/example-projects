from _gen import *  # <AUTO GENERATED>
from functions import clients, connector_flows, idnv

FAIL_LINE = "I'm sorry, I wasn't able to confirm your details."


@func_description(
    "Confirm who the caller is: their policy number or the phone number on the policy, their full name and their date of birth. Call it with whatever they've given, every time they answer; it says what to ask next."
)
@func_parameter(
    "policy_number",
    "The policy number as letters and digits, e.g. 'A-20417' for 'A two oh four one seven'. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The phone number on the policy, as digits, e.g. '6145550171'. Empty if not given, or when caller_answer is 'yes'. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "full_name", "The policyholder's full name as the caller said it, or empty."
)
@func_parameter(
    "date_of_birth",
    "The policyholder's date of birth as YYYY-MM-DD (March 2nd 1985 is 1985-03-02), or empty. If the caller didn't give the year, ask for it.",
)
@func_parameter(
    "caller_answer",
    "'yes' when the caller said yes, or an acknowledgement ('okay', 'sure', 'yeah'), to whether their policy is under the number they're calling from; 'no_details' if they don't have, or won't give, the details; otherwise empty.",
)
def verify_caller(
    conv: Conversation,
    flow: Flow,
    policy_number: str,
    phone_number: str,
    full_name: str,
    date_of_birth: str,
    caller_answer: str,
):
    answer = str(caller_answer or "").strip().lower()
    result = clients.verify(
        conv,
        policy_number,
        phone_number,
        full_name,
        date_of_birth,
        answer == "yes",
        answer in ("no_details", "no details", "cannot", "declined"),
    )
    outcome = result["outcome"]
    if outcome == "verified":
        resume = idnv.take_resume(conv)
        thanks = clients.thanks(conv)
        if resume:
            conv.goto_flow(resume)
            return (
                f'VERIFIED. Start your reply with "{thanks}" and carry on with what they called '
                "about. Never read back any detail they gave for the check."
            )
        conv.exit_flow()
        return f'VERIFIED. Say "{thanks}" and ask how you can help.'
    if outcome == "failed":
        idnv.take_resume(conv)
        conv.exit_flow()
        if connector_flows.flow_enabled(conv, "take_message"):
            conv.write_metric("IDNV_FAIL_MESSAGE_OFFERED")
        return (
            f'NOT VERIFIED, and no more tries. Say: "{FAIL_LINE}" Never say which detail was wrong '
            f"or whether there's a policy. {clients.after_failure(conv)}"
        )
    return result["say"]
