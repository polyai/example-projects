from _gen import *  # <AUTO GENERATED>
from functions import payments

WAIT_LINE = "Of course, take your time."
LISTEN = {"asr": {"timeout": 20}}


@func_description(
    "Wait on caller-requested time or subsequent silence, never agent-requested time or unrelated silence."
)
@func_parameter(
    "asked_for_time",
    "true=current wait request; false=silence since caller was told to take time.",
)
def user_needs_time(conv: Conversation, asked_for_time: str):
    conv.write_metric("USER_REQUESTED_TIME")

    if str(asked_for_time).strip().lower() == "true":
        conv.state.user_requested_wait = True
        # A wait after a payment readback: the next reply answers the wait, not the question,
        # so the readback is dropped and make_payment reads the payment back again first.
        payment = conv.state.payment
        if (
            isinstance(payment, dict)
            and payment.get("amount")
            and not payment.get("paid")
        ):
            payments.forget_readback(conv)
        return {
            "content": f'WAITING. Say: "{WAIT_LINE}" Then wait for them; nothing else.',
            "listen": LISTEN,
        }

    if not conv.state.user_requested_wait:
        return "user_requested_time called without user indicating they wanted time. Follow prompts under SILENCE BEHAVIOR instead of calling this function."

    # Still silent after asking for time: keep waiting.
    return {
        "content": "STILL WAITING: they asked for time. Say nothing this turn.",
        "listen": LISTEN,
    }
