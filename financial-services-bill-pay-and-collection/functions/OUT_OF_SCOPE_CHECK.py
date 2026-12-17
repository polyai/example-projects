"""Out-of-scope check (design 2.5).

The main agent selects genuinely unintelligible caller inputs. Code keeps the
clarification count and transfers after the second miss.
"""

from _gen import *  # <AUTO GENERATED>
from functions.handoff import HANDOFF_UTTERANCES
from functions.handoff import required_transfer as transfer

# Deflections before the transfer
MAX_OOS_DEFLECTIONS = 2
ASK_MORE = (
    "Sorry, I'm not sure I follow. Could you tell me a bit more about what you need?"
)
NOT_TO_HAND = (
    "I'm sorry, I don't have that information to hand, but our team can help with that. Would "
    "you like me to put you through?"
)


@func_description(
    "Unintelligible input only, called once per caller message, never understood questions, yes/no answers, unknown facts or requests for a person (those follow the human help rules)."
)
@func_parameter("user_query", "Complete latest caller message.")
@func_parameter(
    "query_topic",
    "'unclear' only for unintelligible input; otherwise the subject the caller asked about. Acknowledgements, conditions and refusals are never 'unclear'.",
)
def OUT_OF_SCOPE_CHECK(conv: Conversation, user_query: str, query_topic: str):
    conv.write_metric("MISSING_TOPIC", query_topic)
    topic = str(query_topic or "").strip().lower()
    if topic != "unclear":
        return (
            "UNDERSTOOD: this tool has no business facts. Answer with the facts you have, "
            "including anything that isn't offered. If you don't have the specific fact, say so; "
            "if you cannot help with what they need, offer to put them through to a colleague."
        )

    repeats = int(conv.state.OOS_CHECK_REPEATS or 0) + 1
    conv.state.OOS_CHECK_REPEATS = repeats
    if repeats >= MAX_OOS_DEFLECTIONS:
        return transfer(conv, "OUT_OF_SCOPE", HANDOFF_UTTERANCES["OUT_OF_SCOPE"])
    return f'NOT UNDERSTOOD (1 of {MAX_OOS_DEFLECTIONS}). Say: "{ASK_MORE}" Then wait for their answer.'
