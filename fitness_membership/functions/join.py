"""The join-a-plan task, shared by start_join and send_join_link."""

from _gen import *  # <AUTO GENERATED>
from functions import gym, idnv


@func_description("[UTIL] Join link helpers, not callable directly")
def join(conv: Conversation):
    return "Join link helpers module."


READBACK_KEY = "join_link"
MAX_UNCLEAR = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call send_join_link again with "
    "caller_confirmed='true'."
)


def join_request(conv) -> dict:
    req = conv.state.join
    if not isinstance(req, dict):
        req = {"plan": "", "phone": "", "phone_source": "", "unclear": 0, "sent": False}
    return dict(req)


def contact(req: dict) -> str:
    if req["phone_source"] == "caller_id":
        return "the number you're calling from"
    return idnv.spell_phone(req["phone"]) if req["phone"] else ""


def join_question(req: dict) -> str:
    """'Shall I text the Anytime join link to three zero three, five five five, zero one three
    five'."""
    return f"Shall I text the {gym.plan_label(req['plan'])} join link to {contact(req)}"


def next_line(conv, req: dict) -> str:
    if not req["plan"]:
        return (
            "Ask which plan they'd like, Off-Peak or Anytime, answering any question about them "
            "from the topics. Then call send_join_link with it."
        )
    if not req["phone"]:
        return "Ask which mobile number to text the join link to. Then call send_join_link with it."
    return (
        "Wait for the answer to the text. A yes or an acknowledgement ('okay', 'sure') is a yes: "
        "call send_join_link with caller_confirmed='true'. A hedge or a question back: answer "
        "or wait, then call send_join_link with caller_confirmed='false' and ask the question "
        "it gives."
    )


def join_state(conv) -> str:
    req = join_request(conv)
    lines = [
        "Task: text a join link",
        "Plan: " + (gym.plan_label(req["plan"]) if req["plan"] else "not chosen"),
        "Number to text: " + (contact(req) or "not given"),
    ]
    return gym.call_state(conv, lines, next_line(conv, req))


def use_calling_number(conv, req: dict) -> None:
    """No number given yet: text the number they're calling from (asked as the question)."""
    calling = conv.state.caller_phone or ""
    if not req["phone"] and idnv.is_valid_phone(calling):
        req["phone"], req["phone_source"] = calling, "caller_id"


def ask_to_send(conv, req: dict) -> str:
    """Record the readback and give the question."""
    fields = [("plan", req["plan"]), ("contact", contact(req))]
    gym.readback_changes(conv, READBACK_KEY, fields)
    return f"NOT SENT YET. {gym.ask_yes_no(join_question(req))} {ON_YES}\n\n{join_state(conv)}"
