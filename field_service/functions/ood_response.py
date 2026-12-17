from _gen import *  # <AUTO GENERATED>


@func_description(
    "Ask for clarification only when the caller's words are unintelligible. Never call for a clear question whose answer is unavailable, an understood yes/no, a declined transfer, or a request to repeat information. A declined team offer means stay on the caller's task; acknowledge it and ask what else you can help with."
)
def ood_response(conv: Conversation):
    conv.state.ood_counter = (conv.state.ood_counter or 0) + 1
    if conv.state.ood_counter > 2:
        return (
            "CLARIFICATION EXHAUSTED. Stay on the caller's task using known facts or phone guidance; "
            "if the information is unavailable, say so. Do not ask for clarification or offer the team again. "
            'Ask "Is there anything else I can help with?" If they are finished, call hangup.'
        )
    if conv.state.ood_counter == 2:
        return (
            'STILL NOT UNDERSTOOD. Offer the team once: "Would you like me to put you through '
            'to someone who can help?" Only hand the call off if they agree in a later turn. A no: '
            "do not transfer or repeat the offer; ask what else you can help with."
        )
    return (
        'NOT UNDERSTOOD. Say: "Sorry, I didn\'t quite catch that. Could you say it again?" '
        "Then wait for their answer; do not call this again in the same turn."
    )
