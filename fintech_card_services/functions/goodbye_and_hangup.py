from _gen import *  # <AUTO GENERATED>


def say_goodbye(line: str) -> dict:
    """The goodbye before a hang-up: the one line, besides a handoff's, that a tool speaks."""
    return {"utterance": line, "hangup": True}


def goodbye_line(conv) -> str:
    site = (
        (getattr(conv.variant, "site_name", "") or "").strip() if conv.variant else ""
    )
    return (
        f"Thanks for calling {site}, and take care."
        if site
        else "Thanks for calling, and take care."
    )


@func_description(
    "[Agent Behaviour] Say goodbye and end the conversation if and only if you've explicitly confirmed with the user that they don't need help with anything else"
)
def goodbye_and_hangup(conv: Conversation):
    return say_goodbye(goodbye_line(conv))
