"""Message delivery: sends a caller's message or urgent flag to the business through the
messaging connector the project has attached. Every template that takes messages has this file
byte for byte (scripts/check_onboarding_templates.py checks each copy against the General
Receptionist's, AGENT-XMY3MGYC): change that one and copy it to the others.

Delivery happens only when all of these hold on this call:
- the call is in pre-release or live (LIVE_ENVS). Never branch, draft or sandbox, so editing,
  starter tests, Smart QA and other test runs never post a test caller to the business;
- a supported connector is attached under conv.connectors (PROVIDERS, in order);
- the variant attribute `message_channel` says where to post (a Slack channel, e.g.
  "#front-desk", or its ID). Blank leaves delivery off.

Otherwise nothing is sent and the template keeps the message on the call. deliver() never
raises: a failed send is logged by type only (never the vendor's error text or the message) and
counted. api_client writes through send_or_raise(), which raises when a send fails, so the
caller is never told a message reached the business when it didn't, and keeps the write on the
call (conv.state.undelivered_messages) so it isn't lost.

Caller-supplied text is escaped for Slack (&, <, >), so a caller can't ping the channel
(<!channel>, <@U…>) or post a disguised link. The send runs inside the tool turn; it is bounded
by the connector proxy's timeout (10 s), and a timeout counts as a failed send.

Providers: Slack (`chat_post_message`). Gmail has no operations in the connector catalogue yet
and Outlook has no send operation, so email is not supported until those exist. TEMPLATE: add an
adapter to PROVIDERS for a new provider and its test in tests/test_connectors_message.py.
"""

from _gen import *  # <AUTO GENERATED>

# Environments that deliver; api_client and connector_flows use the same list.
LIVE_ENVS = ("pre-release", "pre_release", "live")
CHANNEL_ATTRIBUTE = "message_channel"
HEADINGS = {
    "message": "New message",
    "urgent": "URGENT",
    "note": "Added to the urgent flag",
}


@func_description(
    "[UTIL] Message delivery through attached connectors, not callable directly"
)
def connectors_message(conv: Conversation):
    return "Message delivery module."


def _connector(conv, name: str):
    try:
        connectors = conv.connectors
    except (AttributeError, NotImplementedError):
        return None
    try:
        return getattr(connectors, name, None)
    except (AttributeError, NotImplementedError):
        return None


def channel(conv) -> str:
    variant = getattr(conv, "variant", None)
    if isinstance(variant, dict):
        value = variant.get(CHANNEL_ATTRIBUTE, "")
    else:
        value = getattr(variant, CHANNEL_ATTRIBUTE, "") if variant else ""
    return value.strip() if isinstance(value, str) else ""


def resolve(conv) -> str | None:
    """The provider this call delivers through, or None: delivery is off on this call."""
    if (getattr(conv, "env", "") or "").lower() not in LIVE_ENVS or not channel(conv):
        return None
    for name in PROVIDERS:
        if _connector(conv, name) is not None:
            return name
    return None


def escape(value) -> str:
    """Slack's escaping for text it would otherwise parse as a mention, link or command."""
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def text_of(kind: str, fields: list[tuple[str, str]]) -> str:
    lines = [f"*{HEADINGS.get(kind, 'New message')}*"]
    lines += [
        f"{label}: {escape(value)}"
        for label, value in fields
        if str(value or "").strip()
    ]
    return "\n".join(lines)


def _body(response):
    """A connector call answers with a requests.Response or its decoded JSON."""
    if isinstance(response, dict):
        return response, 200
    status = getattr(response, "status_code", 200)
    try:
        body = response.json()
    except Exception:
        body = None
    return (body if isinstance(body, dict) else {}), status


def _send_slack(conv, where: str, text: str) -> bool:
    response = conv.connectors.slack.chat_post_message(
        json={"channel": where, "text": text}
    )
    body, status = _body(response)
    if isinstance(status, int) and status >= 300:
        conv.log.warning("Message delivery failed", provider="slack", status=status)
        return False
    if body.get("ok") is not True:
        # Slack answers 200 with ok false; its error code names no caller data.
        conv.log.warning(
            "Message delivery failed",
            provider="slack",
            error=str(body.get("error") or "")[:60],
        )
        return False
    return True


PROVIDERS = {"slack": _send_slack}


def deliver(
    conv, kind: str, fields: list[tuple[str, str]], provider: str | None = None
) -> str | None:
    """Send one message, urgent flag or note, through `provider` (resolved here when not
    given). Returns the provider it went through, or None when delivery is off on this call
    or the send failed."""
    provider = provider or resolve(conv)
    if not provider:
        return None
    try:
        sent = PROVIDERS[provider](conv, channel(conv), text_of(kind, fields))
    except Exception as error:
        conv.log.warning(
            "Message delivery failed",
            provider=provider,
            error_type=type(error).__name__,
        )
        sent = False
    conv.write_metric(
        "MESSAGE_DELIVERED" if sent else "MESSAGE_DELIVERY_FAILED", provider
    )
    return provider if sent else None


def keep_undelivered(conv, kind: str, fields) -> None:
    """Keep a write whose send failed on the call (conv.state.undelivered_messages, seen on the
    conversation in Studio), so it isn't lost: the log carries no caller data."""
    kept = getattr(conv.state, "undelivered_messages", None)
    kept = list(kept) if isinstance(kept, list) else []
    kept.append(
        {"kind": kind, **{label: str(value) for label, value in fields if value}}
    )
    conv.state.undelivered_messages = kept


def send_or_raise(conv, name: str, kind: str, fields, use_mock: bool, real_api_missing):
    """Send one write for api_client when delivery is on. Returns the provider it went through,
    or None. Raises ConnectionError when the send failed, and calls real_api_missing(name),
    which raises, when nothing was sent and use_mock is False."""
    provider = resolve(conv)
    sent = deliver(conv, kind, fields, provider) if provider else None
    if provider and not sent:
        keep_undelivered(conv, kind, fields)
        raise ConnectionError(f"{name}: the {provider} send failed")
    if not sent and not use_mock:
        real_api_missing(name)
    return sent
