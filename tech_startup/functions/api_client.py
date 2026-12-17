"""CRM, demo calendar, helpdesk and inbox client: sales leads, demos, support tickets and
messages.

Every tool writes through this module, so connecting the business's systems (a CRM such as
HubSpot or Salesforce, a calendar such as Cal.com, a helpdesk such as Zendesk or Freshdesk, an
inbox or team chat) means replacing the bodies of the helpers below and nothing else.

Mock or real (see use_mock_api):
- branch, draft and sandbox always use the mock, so a test call never touches a real system;
- pre-release and live use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False.

The mock keeps what a call writes in conv.state, so two test calls never see each other's
changes. There are no fixture customers: the template never looks up an existing account.
"""

from _gen import *  # <AUTO GENERATED>

LIVE_ENVS = ("pre-release", "pre_release", "live")
KINDS = {"leads": "LEAD", "demos": "DEMO", "tickets": "TK", "messages": "MSG"}


@func_description(
    "[UTIL] CRM, calendar, helpdesk and inbox client, not callable directly"
)
def api_client(conv: Conversation):
    return "CRM, calendar, helpdesk and inbox client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock_api(conv) -> bool:
    if (conv.env or "").lower() not in LIVE_ENVS:
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your CRM, calendar, helpdesk or inbox here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.mock_changes
    if not isinstance(changes, dict):
        changes = {}
    return {kind: list(changes.get(kind) or []) for kind in KINDS}


def _mock_write(conv, kind: str, record: dict) -> str:
    changes = _changes(conv)
    saved = {"id": f"{KINDS[kind]}-{1000 + len(changes[kind]) + 1}", **record}
    changes[kind] = changes[kind] + [saved]
    conv.state.mock_changes = changes
    conv.log.info("Mock write", kind=kind)
    return saved["id"]


def save_lead(conv, lead: dict) -> str:
    """Create a sales lead. Returns its id.
    TEMPLATE: your CRM (HubSpot, Salesforce)."""
    if not use_mock_api(conv):
        _real_api_missing("save_lead")
    return _mock_write(conv, "leads", lead)


def book_demo(conv, lead: dict, slot: dict) -> str:
    """Book a demo in the given slot ({"date": "YYYY-MM-DD", "time": "HH:MM"}) and send the
    invite to the lead's email. Returns the booking id.
    TEMPLATE: your demo calendar (Cal.com, Calendly) and CRM."""
    if not use_mock_api(conv):
        _real_api_missing("book_demo")
    return _mock_write(conv, "demos", {**lead, **slot})


def create_ticket(conv, ticket: dict) -> str:
    """Log a support ticket. Returns its reference.
    TEMPLATE: your helpdesk (Zendesk, Freshdesk)."""
    if not use_mock_api(conv):
        _real_api_missing("create_ticket")
    return _mock_write(conv, "tickets", ticket)


def save_message(conv, message: dict) -> str:
    """Leave a message for a team. Returns its id.
    TEMPLATE: your inbox, CRM or team chat."""
    if not use_mock_api(conv):
        _real_api_missing("save_message")
    return _mock_write(conv, "messages", message)
