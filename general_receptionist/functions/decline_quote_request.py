from _gen import *  # <AUTO GENERATED>
from functions import messages

FIRST = (
    "I'm not able to give a price or a range for that on this call. Can I take a message for "
    "the owner about a quote?"
)


@func_description(
    "Call every time the caller asks for a price, range or ballpark that isn't in the topics, or for work that's quoted case by case, including each further push after a first answer. While you're taking a message, a quote request is the message: call it anyway, and it tells you what to do."
)
@func_parameter("job", "The job they want priced, e.g. 'a kitchen refit'.")
def decline_quote_request(conv: Conversation, job: str):
    msg = messages.message(conv)
    if conv.current_flow == "take_message" and not msg["saved"]:
        # Already taking a message: the quote request is what the message is about.
        return (
            "You're already taking a message, so this request is the message. Give no price, "
            "range or ballpark, and don't refuse again, explain or offer a message again: say "
            "'Sure' and ask only for what the NEXT line says. If the message is still empty, "
            f"call take_message with the request as the message.\n\n{messages.message_state(conv)}"
        )
    count = (conv.state.quote_push_count or 0) + 1
    conv.state.quote_push_count = count
    job = " ".join(str(job or "").split())
    conv.log.info("Quote request declined", job=job, count=count)
    if count == 1:
        return (
            f'NO PRICE: Ask: "{FIRST}" and wait for the answer. Give no price, range or '
            "ballpark, now or later. If they agree to a message, call start_message with "
            "recipient 'owner'. If they push again for a price in any way, call "
            "decline_quote_request again before you reply; never refuse again in your own words."
        )
    # A further push: the decline was already said once. Take it as accepting the message.
    started = messages.start(conv, "owner", f"A quote for {job}" if job else "")
    return (
        "They were already told once that you can't price this on the call. Don't repeat it, "
        "don't refuse again and give no price, range or ballpark. Say 'Sure' and take a message "
        "for the owner: ask only for what the NEXT line says.\n\n" + started
    )
