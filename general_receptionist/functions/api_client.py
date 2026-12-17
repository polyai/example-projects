"""Messaging and alerts client: messages for the team and urgent flags for the owner.

Every tool writes through this module. Each write is kept on the call (conv.state.mock_changes,
seen on the conversation in Studio) and, when a messaging connector is attached and the variant
says where to post, also sent to the business (functions/connectors_message.py): connect Slack,
set `message_channel`, publish, and the next call delivers. Nothing else needs changing.

A write raises, so the caller is told to call us rather than told it was passed on, when a
connector was set up to deliver it and the send failed, and (with `USE_MOCK_API` below set to
False) in pre-release or live whenever it wasn't delivered.

Kept on the call, two test calls never see each other's changes. There are no fixture
customers: the template never looks up an existing customer or order.
"""

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message

LIVE_ENVS = connectors_message.LIVE_ENVS


@func_description("[UTIL] Messaging and alerts client, not callable directly")
def api_client(conv: Conversation):
    return "Messaging client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: not delivered (no messaging connector or message_channel); "
        "keep USE_MOCK_API on to keep messages on the call"
    )


def _kept_or_sent(conv, name: str, kind: str, fields: list) -> str | None:
    return connectors_message.send_or_raise(
        conv, name, kind, fields, use_mock_api(conv), _real_api_missing
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"messages": [], "urgent": [], "notes": []}
    return dict(changes)


def save_message(conv, message: dict) -> str:
    """Leave a message for the owner or the team. Returns its id.
    Delivered through functions/connectors_message.py when a connector is attached."""
    sent = _kept_or_sent(
        conv,
        "save_message",
        "message",
        [
            ("For", message.get("recipient")),
            ("From", message.get("name")),
            ("Number", message.get("phone")),
            ("Message", message.get("message")),
        ],
    )
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message, "delivered": sent}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock message", recipient=message.get("recipient"))
    return record["id"]


def flag_urgent(conv, report: dict) -> str:
    """Flag an urgent problem for the owner. Returns its id.
    Delivered through functions/connectors_message.py when a connector is attached."""
    sent = _kept_or_sent(
        conv,
        "flag_urgent",
        "urgent",
        [
            ("Situation", str(report.get("situation") or "").replace("_", " ")),
            ("From", report.get("name")),
            ("Number", report.get("phone")),
            ("What's wrong", report.get("details")),
        ],
    )
    changes = _changes(conv)
    record = {"id": f"URG-{len(changes['urgent']) + 1}", **report, "delivered": sent}
    changes["urgent"] = changes["urgent"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock urgent flag", situation=report.get("situation"))
    return record["id"]


def add_to_flag(conv, note: dict) -> str:
    """Add a caller's message to the urgent flag already raised on this call. Returns its id.
    Delivered as a follow-up post when a connector is attached."""
    sent = _kept_or_sent(
        conv,
        "add_to_flag",
        "note",
        [
            ("From", note.get("name")),
            ("Number", note.get("phone")),
            ("Message", note.get("message")),
        ],
    )
    changes = _changes(conv)
    record = {"id": f"NOTE-{len(changes['notes']) + 1}", **note, "delivered": sent}
    changes["notes"] = changes["notes"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock note on urgent flag")
    return record["id"]
