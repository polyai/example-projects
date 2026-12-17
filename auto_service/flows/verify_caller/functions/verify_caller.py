from _gen import *  # <AUTO GENERATED>
from functions import api_client, idnv
from functions.handoff import transfer as handoff

FAIL_UTTERANCE = (
    "I'm sorry, I wasn't able to find your account with those details. Let me put you through "
    "to the service desk, who can help. One moment please."
)
# The number was never confirmed (unclear digits, or no clear yes to the readback): nothing was
# looked up against a confirmed number, so don't say no account was found.
UNCONFIRMED_UTTERANCE = (
    "I'm sorry, I wasn't able to confirm your number. Let me put you through to the service "
    "desk, who can help. One moment please."
)


def _lookup(conv):
    """Customers on the number. On the mock, a number with no customer on file finds the demo
    customer under the name the caller gave, so a test call verifies with any details; the
    no-customer number still finds nothing. With the real system, only real records."""

    def find(phone):
        found = api_client.find_customers_by_phone(conv, phone)
        if found or not api_client.use_mock_api(conv):
            return found
        demo = api_client.demo_customer(conv, phone, idnv.state(conv).get("name", ""))
        return [demo] if demo else []

    return find


@func_description(
    "Find who the caller is from the phone number on their account and their name. Call it whenever the caller gives either one, or answers or corrects a number you read back."
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as digits, e.g. '3035550131'. Never add, guess or repeat digits. Empty string if they gave no number. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "full_name",
    "The caller's name as they said it, e.g. 'Dana Brennan'. Empty string if not given.",
)
@func_parameter(
    "caller_cannot_verify",
    "'true' only if the caller says they don't have or won't give these details, or that there is no other number to try. Otherwise 'false'.",
)
@func_parameter(
    "phone_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked about their number: whether the number they're calling from is the one on the account, or (after a miss) that it's the same one. A yes or an acknowledgement ('okay', 'sure', 'yeah') to that question is agreement; pass no phone number with it. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("One moment while I find your account.", 3),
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
        )
    except Exception:
        conv.log.error("verify_caller lookup failed", exc_info=True)
        return handoff(
            conv,
            "API_ERROR",
            "I'm sorry, I'm having trouble looking up accounts right now. Let me put you through "
            "to the service desk. One moment please.",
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
