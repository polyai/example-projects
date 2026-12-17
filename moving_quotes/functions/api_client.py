"""Survey, alert and messaging client: survey bookings, urgent flags and office messages.

Every tool writes through this module, so connecting the moving software (SmartMoving, for
example), the estimators' calendar, the dispatcher's urgent alerts and the office inbox means
replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (surveys, urgent flags, messages) in conv.state, so two test
calls never see each other's changes. There are no fixture customers: the template never looks
up an existing customer or move.
"""

from _gen import *  # <AUTO GENERATED>
from functions import connectors_message

LIVE_ENVS = connectors_message.LIVE_ENVS


@func_description("[UTIL] Survey and messaging client, not callable directly")
def api_client(conv: Conversation):
    return "Survey client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your moving software or messaging here, or keep USE_MOCK_API on"
    )


def _kept_or_sent(conv, name: str, kind: str, fields: list) -> str | None:
    return connectors_message.send_or_raise(
        conv, name, kind, fields, use_mock_api(conv), _real_api_missing
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"surveys": [], "cancelled": [], "urgent": [], "messages": []}
    return dict(changes)


def create_survey(conv, survey: dict, replaces: dict | None = None) -> str:
    """Book an estimator survey slot (in-home or video). Returns its id. `replaces` is an
    earlier survey on this call that the new one replaces, which frees its slot. TEMPLATE:
    book it in the estimators' calendar and the moving software."""
    if not use_mock_api(conv):
        _real_api_missing("create_survey")
    changes = _changes(conv)
    record = {"id": f"SV-{len(changes['surveys']) + 1}", **survey}
    surveys = changes["surveys"]
    if replaces:
        key = (replaces["date"], replaces["start"])
        changes["cancelled"] = changes["cancelled"] + [
            s for s in surveys if (s["date"], s["start"]) == key
        ]
        surveys = [s for s in surveys if (s["date"], s["start"]) != key]
    changes["surveys"] = surveys + [record]
    conv.state.mock_changes = changes
    conv.log.info(
        "Mock survey", id=record["id"], date=survey["date"], start=survey["start"]
    )
    return record["id"]


def flag_urgent(conv, report: dict) -> str:
    """Flag an urgent report (a gas smell, an injury, a crash with the truck, a crew late or
    missing today) for the dispatcher. Returns its id. Posted through
    functions/connectors_message.py when delivery is on; a failed send never stops the safety
    step, so it is logged and counted there, not raised. safety.ALERTS_CONNECTED stays False:
    the caller is never told the dispatcher knows."""
    sent = connectors_message.deliver(
        conv,
        "urgent",
        [
            ("Situation", str(report.get("kind") or "").replace("_", " ")),
            ("From", report.get("name")),
            ("Number", report.get("phone")),
            ("What's wrong", report.get("details")),
        ],
    )
    if not sent and not use_mock_api(conv):
        _real_api_missing("flag_urgent")
    changes = _changes(conv)
    record = {"id": f"URG-{len(changes['urgent']) + 1}", **report, "delivered": sent}
    changes["urgent"] = changes["urgent"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock urgent flag", kind=report.get("kind"))
    return record["id"]


def save_message(conv, message: dict) -> str:
    """Leave a message for the office. Returns its id."""
    sent = _kept_or_sent(
        conv,
        "save_message",
        "urgent" if message.get("urgent") else "message",
        [
            ("Topic", str(message.get("topic") or "").replace("_", " ")),
            ("From", message.get("name")),
            ("Number", message.get("phone")),
            ("Message", message.get("message")),
        ],
    )
    message = {**message, "delivered": sent}
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock message", topic=message.get("topic"))
    return record["id"]
