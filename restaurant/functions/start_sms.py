from _gen import *  # <AUTO GENERATED>
from functions.send_sms import _send_sms
from functions.sms_capability import TASK_ONLY, decline


# Sends the text itself: the caller stays in the flow they are in, so a text asked for during a
# booking keeps the booking. The deadline covers two phone validator calls.
@func_description(
    "After texting consent, send the offered sms_id only. Its result may ask the caller a send question."
)
@func_parameter(
    "phone_number",
    'Mobile digits; "-" uses caller number; N/A uses the number confirmed for the booking.',
)
@func_parameter("sms_id", "Which text you offered, e.g. email/address/menu.")
@func_parameter(
    "number_confirmed",
    "false on the first call; true only when the caller said yes to the send question it gave.",
)
@func_parameter(
    "number_declined",
    "true only if the caller said no to the send question it gave; otherwise false.",
)
@func_latency_control(
    delay_before_responses_start=0,
    silence_after_each_response=4,
    delay_responses=[
        ("$delay_control_sms_1", 2),
        ("$just_a_second_utterance", 2),
        ("$delay_control_sms_1", 2),
    ],
)
def start_sms(
    conv: Conversation,
    phone_number: str,
    sms_id: str,
    number_confirmed: bool,
    number_declined: bool,
):
    # A task-only text (the payment link) is sent by its own task, never on request.
    if sms_id in TASK_ONLY:
        return decline(conv)
    return _send_sms(conv, phone_number, sms_id, number_confirmed, number_declined)
