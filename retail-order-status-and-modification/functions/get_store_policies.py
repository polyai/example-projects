from _gen import *  # <AUTO GENERATED>
from functions import policy
from functions.store_info import attr


def _changes(conv) -> str:
    minutes = policy.change_cutoff_minutes(conv)
    when = (
        f"within {policy.say_minutes(minutes)} of ordering, and only if it hasn't shipped"
        if minutes
        else "until it ships"
    )
    single = (
        "single items through the team"
        if policy.partial_cancellation(conv)
        else "the whole order only, not single items"
    )
    return f"Cancelling or changing the delivery address: {when}; cancelling is for {single}."


def _returns(conv) -> str:
    ways = []
    if policy.instore_returns(conv):
        ways.append("in any store")
    if attr(conv, "returns_url"):
        ways.append("online through the returns portal (link: returns_portal)")
    window = policy.return_window_days(conv)
    bits = []
    if ways:
        bits.append("returned " + " or ".join(ways))
    if window:
        bits.append(f"within {window} day{'' if window == 1 else 's'}")
    if not bits:
        return ""
    return "Returns: items can be " + ", ".join(bits) + "."


def _pickup(conv) -> str:
    bits = []
    hold = policy.pickup_hold_days(conv)
    if hold:
        bits.append(f"held for {hold} day{'' if hold == 1 else 's'}")
    if policy.uncollected_pickup_cancelled(conv):
        bits.append("cancelled if not collected")
    needed = policy.id_required(conv)
    if needed:
        bits.append(f"bring {needed} to collect")
    return ("Pickup orders: " + "; ".join(bits) + ".") if bits else ""


@func_description(
    "Get this store's policies on returns, cancelling or changing an order, and collecting a pickup order. Call it whenever the caller asks about any of these."
)
def get_store_policies(conv: Conversation):
    lines = [line for line in (_returns(conv), _changes(conv), _pickup(conv)) if line]
    if not attr(conv, "returns_url"):
        lines.append("There's no returns link, so don't offer to text one.")
    return (
        " ".join(lines)
        + " Give only the part they asked about, in a sentence or two. Anything else (costs, "
        "condition, refunds, exchanges): if you don't know, say you don't have that detail to hand "
        "and offer to put them through to the team; if they accept, hand the call off. "
        "Never guess."
    )
