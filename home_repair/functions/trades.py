"""Which trades the company does, read from the `services_offered` variant attribute.

Onboarding fills `services_offered` from the company's website, as plain text ("Heating and
cooling, plumbing" or "We're a licensed electrician"). The booking tools ask code, not the
model, whether a trade is on that list:
- blank: every trade is offered (lenient until the business fills it in);
- filled: a trade is offered only when one of its words appears in the text. A trade that
  isn't there books nothing; the caller is told plainly and offered a message.
"""

from _gen import *  # <AUTO GENERATED>

TRADES = ("hvac", "plumbing", "electrical")
WORDS = {
    "hvac": "heating and cooling",
    "plumbing": "plumbing",
    "electrical": "electrical",
}
# Words that mark a trade as offered in the scraped text.
MARKERS = {
    "hvac": (
        "hvac", "heating", "cooling", "air condition", "air-condition", "a/c", "furnace",
        "heat pump", "ac repair", "mini-split", "ductless",
    ),
    "plumbing": ("plumb", "drain", "water heater", "pipe", "sewer", "toilet", "faucet"),
    "electrical": ("electric", "wiring", "panel", "outlet", "ev charger"),
}  # fmt: skip


@func_description("[UTIL] Trades offered, not callable directly")
def trades(conv: Conversation):
    return "Trades offered module."


def _offered_text(conv) -> str:
    variant = getattr(conv, "variant", None)
    return str(getattr(variant, "services_offered", "") or "").strip().lower()


def offered(conv, trade: str) -> bool:
    if trade not in TRADES:
        return False  # any other kind of work is never booked here
    text = _offered_text(conv)
    if not text or text in ("na", "n/a", "none", "-"):
        return True
    return any(word in text for word in MARKERS.get(trade, ()))


def offered_words(conv) -> str:
    """'heating and cooling, plumbing and electrical' for the trades offered."""
    names = [WORDS[t] for t in TRADES if offered(conv, t)]
    if len(names) <= 1:
        return "".join(names)
    return f"{', '.join(names[:-1])} and {names[-1]}"
