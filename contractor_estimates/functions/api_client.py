"""CRM and messaging client: site-visit bookings, job-site flags and office messages.

Every tool writes through this module, so connecting a CRM (Jobber requests, a calendar), the
project manager's pager and the office inbox means replacing the bodies of the helpers below
and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes (bookings, job-site flags, messages) in conv.state, so two
test calls never see each other's changes. There are no fixture customers: the template never
looks up an existing customer, job or booking.
"""

import hashlib

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")
REFERENCE_PREFIX = "PR"


@func_description("[UTIL] CRM and messaging client, not callable directly")
def api_client(conv: Conversation):
    return "CRM client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your CRM or messaging here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {
            "bookings": [],
            "cancelled": [],
            "job_site_flags": [],
            "messages": [],
        }
    return dict(changes)


def create_site_visit(conv, booking: dict, replaces: str = "") -> str:
    """Book a site visit. Returns the reference callers are given ("PR-1234").
    `replaces` is an earlier booking on this call that the new one replaces.
    TEMPLATE: create the request in your CRM or the estimators' calendar here."""
    if not use_mock_api(conv):
        _real_api_missing("create_site_visit")
    seed = f"{booking['name']}|{booking['date']}|{booking['time']}".encode()
    ref = f"{REFERENCE_PREFIX}-{int(hashlib.md5(seed).hexdigest(), 16) % 10000:04d}"
    changes = _changes(conv)
    changes["bookings"] = changes["bookings"] + [{"ref": ref, **booking}]
    if replaces and replaces != ref:
        changes["cancelled"] = changes["cancelled"] + [replaces]
    conv.state.mock_changes = changes
    conv.log.info(
        "Mock site visit", ref=ref, date=booking["date"], time=booking["time"]
    )
    return ref


def flag_job_site_issue(conv, report: dict) -> str:
    """Flag a problem at an active job site as urgent for the project manager. Returns its id.
    TEMPLATE: page or text the project manager on call here."""
    if not use_mock_api(conv):
        _real_api_missing("flag_job_site_issue")
    changes = _changes(conv)
    record = {"id": f"JOB-{len(changes['job_site_flags']) + 1}", **report}
    changes["job_site_flags"] = changes["job_site_flags"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock job-site flag", kinds=report.get("kinds"))
    return record["id"]


def save_message(conv, message: dict) -> str:
    """Leave a message for the office or the project manager. Returns its id.
    TEMPLATE: connect your inbox or CRM."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.mock_changes = changes
    conv.log.info("Mock message", for_whom=message.get("for_whom"))
    return record["id"]
