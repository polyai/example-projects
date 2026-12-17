"""Point-of-sale and manager's-inbox client for pickup orders and messages.

Every order and message tool writes through this module, so connecting a point of sale (Toast,
Square, Clover) and the manager's inbox means replacing the bodies below, and nothing else.
Orders arrive as the caller named the dishes, with no prices (functions/menu.py): the point of
sale matches them to its menu and prices them.

Mock or real (use_mock), as in the other templates:
- sandbox, draft and branch calls never write (config_utils.is_write_enabled), so they always
  use the mock;
- live and pre-release use the mock until the real systems are connected and
  `USE_MOCK_API` below is set to False. Off with nothing connected, a write raises and the
  tool transfers to the team.

What keeps a live agent from taking pretend orders is the flow switch, not this module:
take_order and take_message have no `ready_with` connector (functions/connector_flows.py), so
the platform switches them off when the user finishes or skips the connector step and again
before go-live. Turn a switch back on for a live project only once the flow is wired and tested.

On the mock any dish a caller names is taken, so a first test call passes with the
restaurant's real dishes, and the total is confirmed at pickup. The mock keeps what a call writes in
conv.state and never makes a payment link: a link is only texted from a real point of sale.
"""

import hashlib

from _gen import *  # <AUTO GENERATED>
from functions.config_utils import is_write_enabled


@func_description(
    "[UTIL] Point-of-sale and manager's-inbox client, not callable directly"
)
def takeout_client(conv: Conversation):
    return "Point-of-sale client module."


# The mock serves pre-release and live too until the helpers below call your real systems;
# then set this to False. Branch, draft and sandbox always use the mock.
USE_MOCK_API = True


def use_mock(conv) -> bool:
    """True off the write environments, and on live and pre-release while USE_MOCK_API is on."""
    if not is_write_enabled(conv):
        return True
    return USE_MOCK_API


def _real_api_missing(name: str):
    raise NotImplementedError(
        f"{name}: connect your point of sale or the manager's inbox here, or keep USE_MOCK_API on"
    )


def _changes(conv) -> dict:
    changes = conv.state.get("takeout_mock_changes")
    if not isinstance(changes, dict):
        changes = {"orders": [], "messages": []}
    return changes


def create_order(conv, order: dict) -> str:
    """Send a reviewed order to the kitchen. Returns the order number callers are given."""
    if not use_mock(conv):
        _real_api_missing("create_order")
    seed = f"{order['name']}{order['phone']}{order['items']}{order['pickup']}".encode()
    number = str(100 + int(hashlib.md5(seed).hexdigest(), 16) % 900)
    changes = _changes(conv)
    changes["orders"] = changes["orders"] + [{"number": number, **order}]
    conv.state.takeout_mock_changes = changes
    conv.log.info("Mock order", number=number, items=len(order.get("items") or []))
    return number


def send_payment_link(conv, phone: str, order_number: str) -> str:
    """The point of sale's secure payment link for the order, for the payment_link text.
    Empty when there is none. The mock has none."""
    if use_mock(conv):
        return ""
    _real_api_missing("send_payment_link")
    return ""


def save_message(conv, message: dict) -> str:
    """Leave a message for the manager. Returns its id."""
    if not use_mock(conv):
        _real_api_missing("save_message")
    changes = _changes(conv)
    record = {"id": f"MSG-{len(changes['messages']) + 1}", **message}
    changes["messages"] = changes["messages"] + [record]
    conv.state.takeout_mock_changes = changes
    conv.log.info(
        "Mock message", topic=message.get("topic"), urgent=message.get("urgent")
    )
    return record["id"]
