from _gen import *  # <AUTO GENERATED>


@func_description(
    "[DO NOT CALL] Reminder to call tools instead of writing them out as text."
)
def handle_hallucinated_tool_call(conv: Conversation):
    # The suppressed reply never reached the caller, so the model must be told
    # what to do instead - with only "call a tool" as an option, a natural
    # opening with no tool behind it got rephrased, re-filtered, and the turn's
    # LLM-step budget burned until the turn died.
    return (
        "Your reply was suppressed because it sounded like you were announcing a tool call. "
        "If there is a tool that does what you were about to describe, call it now without "
        "saying anything. If there is no such tool, say what you needed to say directly, "
        "without any holding phrase."
    )
