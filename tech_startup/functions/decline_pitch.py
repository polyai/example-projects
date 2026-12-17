from _gen import *  # <AUTO GENERATED>
from functions import dates, messages

DEFAULT_POLICY = "decline"
LINE = (
    "Thanks for thinking of us, but we don't take vendor or recruitment pitches on this line. "
    "Please take this number off your list. Goodbye."
)


def pitch_policy(conv) -> str:
    """'message' passes pitches to the team as a message; anything else declines. From the
    `policy_pitch_calls` attribute."""
    value = dates.attr(conv, "policy_pitch_calls").lower()
    return "message" if value == "message" else DEFAULT_POLICY


@func_description(
    "Politely decline a pitch and end the call: someone selling the business a product or service (software, agencies, lead lists, advertising, outsourcing) or a recruiter offering candidates. Never for prospects who want to buy from us, existing customers, partners, press or job applicants."
)
@func_parameter("company", "The caller's company. Empty if not given.")
def decline_pitch(conv: Conversation, company: str):
    """TEMPLATE: connect your phone system's block list."""
    conv.log.info("Pitch call", company=str(company or ""))
    conv.write_metric("PITCH_DECLINED")
    if pitch_policy(conv) == "message":
        return messages.start(conv, "team")
    return {"utterance": LINE, "hangup": True}
