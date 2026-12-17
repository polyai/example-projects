from _gen import *  # <AUTO GENERATED>
from functions import quotes


@func_description(
    "Save the caller's name, best number, permission for a licensed agent to call or text, and whether they'd rather be called later. Call it whenever they give or change any of these."
)
@func_parameter(
    "name", "The caller's name as they said it. Empty if not given or unchanged."
)
@func_parameter(
    "phone_number",
    "The best number to reach them, as they said it. Empty if not given, unchanged, or if they said the number they're calling from. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "consent_to_contact",
    "'yes' if they agreed (a yes, or 'okay' or 'sure' in answer) that a licensed agent may call or text them; 'no' if they refused. Empty if not asked yet.",
)
@func_parameter(
    "call_later",
    "'yes' if they'd rather a licensed agent called them back later than be put through now. Empty otherwise.",
)
def update_contact(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    consent_to_contact: str,
    call_later: str,
):
    req = quotes.request(conv)
    if req["booked"] or req["transferred"]:
        return "This quote request is already done. Ask if there's anything else."
    retry = quotes.take_contact(
        conv, req, name, phone_number, consent_to_contact, call_later
    )
    if retry:
        if req["phone_unclear"] < quotes.MAX_UNCLEAR_PHONE:
            quotes.save(conv, req)
            return f"{retry}\n\n{quotes.request_state(conv)}"
        # The last attempt: use the number they're calling from if there is one, and go on.
    return quotes.offer_next(conv, req)
