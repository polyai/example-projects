from _gen import *  # <AUTO GENERATED>
from functions import api_client
from functions.handoff import required_handoff

# Spoken word for word, then the caller goes straight to the team.
LINE = "Thank you for telling us. That's something our safeguarding team needs to hear straight away."
TRANSFER = f"{LINE} I'll put you through now. One moment, please."
NO_TRANSFER = (
    "Thank you for telling us. I can't put you through on this call, so I've flagged this "
    "urgently for our safeguarding lead. If anyone is in danger right now, please hang up and "
    "call {number}."
)


@func_description(
    "Call it at once whenever anyone raises a worry about a student's or child's safety or wellbeing (harm, abuse, neglect, bullying, self-harm, someone unsafe at home or school), or asks where a named student is or to change who collects them, whoever they say they are. It flags it for the safeguarding lead and puts the caller straight through to the team; no name or number needed."
)
@func_parameter(
    "concern",
    "What they're worried about, in a few words, e.g. 'student being bullied'.",
)
def flag_safeguarding(conv: Conversation, concern: str):
    from functions import policy

    flag = conv.state.flag if isinstance(conv.state.flag, dict) else {}
    if not flag.get("ref"):
        record = {"concern": " ".join(str(concern or "").split())[:300]}
        try:
            ref = api_client.send_flag(conv, record)
        except Exception:
            conv.log.error("send_flag failed", exc_info=True)
            ref = ""
        conv.state.flag = {**record, "ref": ref or "unsaved"}
        conv.write_metric("SAFEGUARDING_FLAG", write_once=True)
    result = required_handoff(conv, "SAFEGUARDING", TRANSFER)
    if isinstance(result, str):
        # No one to connect to on this call: the flag stands, and the caller hears the next step.
        line = NO_TRANSFER.format(number=policy.emergency_number(conv))
        return (
            f'FLAGGED for the safeguarding lead; no one can take the call. Say: "{line}" Then ask '
            "if there's anything else. Never investigate, ask for details, promise what will "
            "happen next or confirm anything about a student."
        )
    return result
