"""Card details by phone: the line the caller hears.

refuse_card_details gives the line for the agent to say word for word, before anything else.
end_call says it only when the caller offers a card in their goodbye reply (card_offered).
"""

from _gen import *  # <AUTO GENERATED>
from functions import deposits, policy

LINE = "Please don't read card details over the phone; I can't take cards by phone."


@func_description("[UTIL] Card safety helpers, not callable directly")
def card_safety(conv: Conversation):
    return "Card safety helpers module."


def offer(conv) -> str:
    """What the dealership can do instead: text the deposit link, point to the website, or
    nothing (no deposit set, or neither texting nor a website)."""
    if not policy.deposit_amount(conv):
        return ""
    amount = policy.say_deposit(conv)
    if deposits.can_text(conv):
        return f"I can text you a secure link to pay the {amount} deposit instead. Would you like me to do that?"
    website = deposits.spoken_website(conv)
    if website:
        return f"You can pay the {amount} deposit securely on our website, {website}."
    return ""
