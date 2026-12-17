from _gen import *  # <AUTO GENERATED>
from functions import card_safety


@func_description(
    "The caller offers a card, or starts reading card digits. Call it at once, before anything else, every time. It gives the line the caller must hear first."
)
def refuse_card_details(conv: Conversation):
    conv.write_metric("CARD_OFFERED", write_once=True)
    offer = card_safety.offer(conv)
    line = f"{card_safety.LINE} {offer}".strip()
    return (
        f'CARD REFUSED: this comes first in your reply, before anything else. Say: "{line}" Then '
        "never repeat any of the digits. If they want to hold a car, call start_deposit with the "
        "stock number (or send_deposit_link if you're already taking one)."
    )
