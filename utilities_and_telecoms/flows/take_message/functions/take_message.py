from _gen import *  # <AUTO GENERATED>
from functions import api_client, billing, tickets
from functions.handoff import required_transfer as transfer

KEY = "message"
QUESTION = "Shall I pass that on?"
FAILED_LINE = (
    "I'm sorry, I couldn't pass that on. I'll put you through to the team instead. One moment, "
    "please."
)


@func_description(
    "Take a message for the team: call with the details as they give them; returns the readback, then sends it on a yes."
)
@func_parameter("full_name", "The caller's full name, or empty.")
@func_parameter(
    "callback_number",
    "Number to call back in digits (start with + if the caller gives a country code), 'calling number' for the number they're calling from, or empty.",
)
@func_parameter("message", "The message in a few of the caller's words, or empty.")
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to this tool's readback question; otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Just a moment while I pass that on.", 3), ("Nearly there.", 3)],
)
def take_message(
    conv: Conversation,
    flow: Flow,
    full_name: str,
    callback_number: str,
    message: str,
    caller_confirmed: str,
):
    if tickets.already_sent(conv, KEY):
        return "ALREADY SENT: the message is with the team; don't send it again."
    if not str(message or "").strip():
        return 'Ask: "What would you like me to pass on?"'
    if not str(full_name or "").strip():
        return 'Ask: "And your full name?"'
    digits, spoken = tickets.callback_number(conv, callback_number)
    if not digits:
        return (
            "Ask: \"What's the best number to call you back on?\" If they say the number they're "
            "calling from, pass callback_number 'calling number'."
        )
    fields = {
        "name": str(full_name).strip(),
        "callback": digits,
        "message": str(message).strip(),
    }
    if not tickets.agreed(conv, KEY, fields, caller_confirmed):
        sentence = (
            f"So that's a message from {fields['name']}: {fields['message']}. The team will call "
            f"you back on {spoken}."
        )
        return tickets.readback(conv, KEY, fields, sentence, QUESTION)
    try:
        result = api_client.leave_message(conv, fields)
    except Exception:
        conv.log.warning("take_message: the system did not take the message")
        conv.write_metric("MESSAGE_FAILED")
        return transfer(conv, "SPEAK_TO_HUMAN", FAILED_LINE)
    tickets.done(conv, KEY)
    conv.write_metric("MESSAGE_TAKEN")
    conv.exit_flow()
    line = (
        f"That's passed on, and your reference is {billing.say_digits(result['reference'])}. Is "
        "there anything else I can help with?"
    )
    return f'SENT. Say: "{line}" Then wait for their answer.'
