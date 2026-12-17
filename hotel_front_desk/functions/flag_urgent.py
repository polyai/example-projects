from _gen import *  # <AUTO GENERATED>
from functions import api_client, policy

FLAG_LINE = "I've flagged this call as urgent for the team."


def _flagged(conv) -> str:
    """The flagged instruction, with the hotel's emergency number."""
    return (
        f'Flagged. Your reply must include, word for word: "{FLAG_LINE}" If you haven\'t yet given the safety instruction from your rules, give it first. If '
        f"they're already on their way out, end with \"Please keep going, and call "
        f"{policy.emergency_number(conv)} once you're out.\" and call end_call. Never say anyone "
        "was told, is on the way, or will call back, and ask nothing else."
    )


@func_description(
    "Flag an emergency as urgent for the hotel team: smoke, fire, an alarm, a gas smell, someone hurt or in danger. Call it in your next reply after the safety instruction, without asking anything first. It needs no name or number."
)
@func_parameter(
    "room_number", "The room number if the caller said one, else empty string."
)
@func_parameter("what_happened", "What the caller reported, briefly, in their words.")
def flag_urgent(conv: Conversation, room_number: str, what_happened: str):
    if conv.state.urgent_flagged:
        return (
            "Already flagged; don't flag it again. Repeat the safety instruction, and never say "
            "anyone was told, is on the way or will call."
        )
    try:
        api_client.flag_urgent(
            conv,
            {
                "room_number": str(room_number or "").strip(),
                "what_happened": " ".join(str(what_happened or "").split()),
                "caller_phone": conv.state.caller_phone or "",
            },
        )
    except Exception:
        conv.log.error("flag_urgent failed", exc_info=True)
        return (
            "NOT FLAGGED: the flag didn't go through. Say: \"Please get yourself to safety now "
            f'and call {policy.emergency_number(conv)}." Never say anyone was told, is on the way '
            "or will call."
        )
    conv.state.urgent_flagged = True
    conv.write_metric("URGENT_FLAGGED", write_once=True)
    if conv.current_flow:
        conv.exit_flow()
    return _flagged(conv)
