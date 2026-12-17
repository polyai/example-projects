"""Store facts in code: read from the variant attributes, never hardcoded.

The store facts a tool reads (address, phone, email, links, pickup, hours) are
variant attributes in config/variant_attributes.yaml, so onboarding can fill them
and a chain can give each site its own. Everything else about the store comes
from the store's website, connected as knowledge. Python reads the attributes
through attr(); any of them can be blank, so every reader here says it doesn't
have the detail rather than render an empty value.

Store policies the tools enforce or quote (return window, change cutoff, pickup rules and
so on) are policy_* attributes, read through functions/policy.py.
"""

import re

from _gen import *  # <AUTO GENERATED>

# Links the agent can text: sms_id -> (variant attribute holding the URL, message body).
LINKS = {
    "website": ("website_url", "Shop online at {url}."),
    "returns_portal": ("returns_url", "Start or track a return or exchange at {url}."),
    "store_locator": ("store_locator_url", "Find a store at {url}."),
    "promotions": (
        "promotions_url",
        "See our current offers and discount codes at {url}.",
    ),
}


@func_description("[UTIL] Store facts helpers, not callable directly")
def store_info(conv: Conversation):
    return "Store facts module."


def attr(conv, name: str) -> str:
    """A variant attribute's value, or '' if the variant doesn't set it."""
    value = getattr(conv.variant, name, "") if conv.variant else ""
    return str(value or "").strip()


TEAM_OFFER = "but the team can help. Would you like me to put you through?"
TEAM_FOLLOW = " On a yes: hand the call off."


def spoken_url(url: str) -> str:
    """'https://www.example.com/stores' -> 'example dot com slash stores', for saying aloud."""
    text = re.sub(r"^\s*https?://", "", str(url or "").strip(), flags=re.IGNORECASE)
    text = re.sub(r"^www\.", "", text, flags=re.IGNORECASE).rstrip("/")
    return text.replace(".", " dot ").replace("/", " slash ").replace("@", " at ")


def not_to_hand(conv, what: str) -> str:
    """The line for a store detail we don't have: the website when there is one, else the
    team. Never a guess."""
    if attr(conv, "website_url"):
        return (
            f"I'm afraid I don't have {what} to hand, but it should be on our website."
        )
    return f"I'm afraid I don't have {what} to hand, {TEAM_OFFER}"


def sms_body(conv, sms_id: str) -> str:
    """The text for a store link, or '' if the variant has no URL for it."""
    attribute, text = LINKS[sms_id]
    url = attr(conv, attribute)
    return text.format(url=url) if url else ""
