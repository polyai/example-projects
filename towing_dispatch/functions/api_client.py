"""Dispatch and messaging client: roadside jobs and messages for the office or dispatch team.

Every tool writes through this module, so connecting the dispatch board (Beacon, Omadi,
TowBook) and the office inbox means replacing the bodies of the helpers below and nothing
else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (jobs, messages) in conv.state, so two test calls never see
each other's changes. There are no fixture customers: the template never looks up an existing
customer or job.
"""

import hashlib

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")
REFERENCE_PREFIX = "TD"


@func_description("[UTIL] Dispatch and messaging client, not callable directly")
def api_client(conv: Conversation):
    return "Dispatch client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your dispatch board or messaging here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {"jobs": [], "messages": []}
    return dict(changes)


def log_job(conv, job: dict) -> str:
    """Log a roadside job on the dispatch board. Returns the job number callers are given
    ("TD-1234"). TEMPLATE: create the job on your dispatch board here."""
    if not use_mock_api(conv):
        _real_api_missing("log_job")
    seed = f"{job['name']}|{job['phone']}|{job['service']}|{job['location']}".encode()
    ref = f"{REFERENCE_PREFIX}-{1000 + int(hashlib.sha256(seed).hexdigest()[:8], 16) % 9000}"
    changes = _changes(conv)
    changes["jobs"] = changes["jobs"] + [{"ref": ref, **job}]
    conv.state.mock_changes = changes
    conv.log.info("Mock job", ref=ref, service=job["service"], urgent=job.get("urgent"))
    return ref


def save_message(conv, message: dict) -> str:
    """Leave a message for the office or the dispatch team. Returns its id. TEMPLATE: your
    office inbox or CRM."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock message", topic=message.get("topic"))
    return record["id"]
