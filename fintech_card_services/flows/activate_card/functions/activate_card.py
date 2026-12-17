from _gen import *  # <AUTO GENERATED>
from functions import api_client, cards
from functions.handoff import transfer

READBACK_KEY = "activate"


def _fields(card) -> list[tuple[str, str]]:
    return [("card", cards.describe_card(card))] if card else []


def _build(card, declined: bool):
    def build(changed) -> str:
        if declined:
            return (
                f"Your {cards.describe_card(card)} hasn't been activated yet, which is why it was "
                "declined. Shall I activate it now?"
            )
        return f"Your {cards.describe_card(card)} isn't active yet. Shall I activate it now?"

    return build


def activate_readback(conv) -> str:
    card = cards.selected_card(conv)
    declined = bool(card) and conv.state.declined_card_id == card["id"]
    return cards.ask(
        conv, READBACK_KEY, _fields(card), _build(card, declined), "NOT ACTIVATED YET"
    )


@func_description(
    "Activate the card you read back, once the caller has agreed to the readback question. Called first, or after a change of card, it activates nothing and returns the readback."
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. 'Okay', 'sure' or 'sounds good' to that question is agreement; an answer to something else, or real hesitation, is not. Otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Okay, activating that now.", 3), ("Just a moment.", 3)],
)
def activate_card(conv: Conversation, flow: Flow, caller_confirmed: str):
    if not cards.verified(conv):
        return cards.gate(conv, "activate_card")
    conv.state.task = "activate"
    card = cards.selected_card(conv)
    if not card:
        return cards.select_card_for_task(conv, "activate") or activate_readback(conv)
    if card["status"] != "inactive":
        line = (
            cards.NOT_ELIGIBLE["activate"]
            .get(card["status"], "")
            .format(card=cards.describe_card(card))
        )
        return cards.tell(line)
    if not cards.readback_is_current(conv, READBACK_KEY, _fields(card)):
        return activate_readback(conv)
    problem = cards.confirm_problem(conv, READBACK_KEY, caller_confirmed)
    if problem:
        return problem

    try:
        api_client.activate_card(conv, card["id"])
    except Exception:
        conv.log.error("activate_card failed", exc_info=True)
        return transfer(conv, "API_ERROR")

    conv.write_metric("CARD_ACTIVATED")
    conv.state.task = ""
    cards.forget_readback(conv, READBACK_KEY)
    conv.exit_flow()
    return (
        f'ACTIVATED. Say: "Your {cards.describe_card(card)} is now active and ready to use. Is '
        'there anything else I can help with?"'
    )
