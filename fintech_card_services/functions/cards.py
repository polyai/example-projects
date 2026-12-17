"""Card rules, readbacks and spoken forms, shared by every task flow.

The flows stay one prompt and a few tools each because the rules live here:
- the strict ID&V gate every card task goes through (gate), and the caller-ID question;
- which of the member's cards a task can act on, and which one the caller means
  (select_card_for_task, choose), including "both" for a block;
- the readback before a write: one sentence and a natural question, built here
  (readback / confirm_problem). The write goes ahead only on caller_confirmed 'true', the
  model's reading of the caller's answer; any other answer gives the readback again;
- spoken forms: cards ("debit card ending in seven eight two one"), money in words,
  charge days ("yesterday", "on Saturday") and references ("D S P, one zero zero zero").
"""

from datetime import date

from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, idnv

DIGIT_WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]

CALLER_ID_QUESTION = "Is your account under the number you're calling from?"
PHONE_QUESTION = "What's the phone number on your account?"

# What each card task can act on, and what to say about a card it can't.
TASKS = {
    "activate": {"label": "activate a card"},
    "report": {"label": "block a lost, stolen or compromised card"},
    "freeze": {"label": "freeze a card"},
    "unfreeze": {"label": "unfreeze a card"},
    "limits": {"label": "check or change spending limits"},
    "check": {"label": "check a card's status"},
}

ELIGIBLE = {
    "activate": lambda card: card["status"] == "inactive",
    "report": lambda card: card["status"] != "blocked",
    "freeze": lambda card: card["status"] == "active",
    "unfreeze": lambda card: card["status"] == "frozen",
    "limits": lambda card: card["status"] == "active",
    "check": lambda card: True,
}

# Said when the card the caller means can't be used for the task, by task and card status.
NOT_ELIGIBLE = {
    "activate": {
        "active": "Your {card} is already active, so there's nothing to do there.",
        "frozen": "Your {card} has already been activated. It's frozen at the moment, so it "
        "can't be used until it's unfrozen.",
        "blocked": "That card's been blocked, so it can't be used, but your new one is on its way.",
    },
    "report": {
        "blocked": "That card's already blocked, and your new one is on its way."
    },
    "freeze": {
        "frozen": "That card's already frozen.",
        "inactive": "That card isn't active yet, so it can't be used anyway.",
        "blocked": "That card's been blocked, so it can't be used anyway, and your new one is on "
        "its way.",
    },
    "unfreeze": {
        "active": "Your {card} isn't frozen, so it's ready to use.",
        "inactive": "Your {card} isn't frozen. It hasn't been activated yet.",
        "blocked": "That card's been blocked, so it can't be switched back on, but your new one is "
        "on its way.",
    },
    "limits": {
        "frozen": "That card's frozen, so its limits can't be changed until it's unfrozen.",
        "inactive": "That card isn't active yet, so its limits can't be changed until it's "
        "activated.",
        "blocked": "That card's been blocked, so its limits can't be changed.",
    },
}


@func_description("[UTIL] Card rules and readback helpers, not callable directly")
def cards(conv: Conversation):
    return "Card helpers module."


# --- ID&V gate --------------------------------------------------------------


# What the reply that starts the check opens with, by task (the design's openers).
OPENERS = {
    "report_card": '"I\'m sorry to hear that. I can block it for you right now."',
    "dispute_transaction": '"I\'m sorry to hear that. I can help you dispute it." for a charge '
    'they didn\'t make, otherwise "Of course."',
    "check_cards": '"Sorry about that. Let me take a look."',
}


def gate(conv, resume: str):
    """Strict ID&V gate. None when the caller is verified; otherwise sends them to
    verify_caller (resuming `resume` afterwards) and returns what to say. Whether the
    caller ID is usable is decided in idnv; the model never sees the number. A task switched
    off in real-time config (functions/connector_flows.py) transfers first."""
    off = connector_flows.switched_off(conv, resume)
    if off:
        return off
    if not idnv.require(
        conv, resume, strength=idnv.STRICT, caller_id_question=CALLER_ID_QUESTION
    ):
        return None
    offered = idnv.state(conv)["pending"] == "caller_id"
    question = CALLER_ID_QUESTION if offered else PHONE_QUESTION
    return (
        "NOT CHECKED YET. Details they've already given → call verify_caller with them now. "
        "If they ask for a person instead, hand the call off straight "
        "away; don't ask why. Otherwise reply in one turn. If they just read out more than four digits of a card "
        "number, open with \"Sorry to stop you there. Please don't read out your full card "
        "number. I'll only ever need the last four digits.\" (a PIN or code: \"Please don't "
        'share your PIN with anyone, including us."); in distress (mugged, attacked), open with the distress line. '
        "Then say (if they've just said yes to a block you offered, no opener; otherwise) "
        + OPENERS.get(resume, '"Of course."')
        + ', then "First I just need to confirm a few details, to keep your account safe. '
        + question
        + '"'
    )


def verified(conv) -> bool:
    return idnv.is_verified(conv, idnv.STRICT)


# --- Spoken forms -----------------------------------------------------------

_ONES = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"]
_TENS = ["_", "_", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]


def number_words(n: int) -> str:
    """0 to 999,999 in words: 347 -> 'three hundred forty-seven'."""
    n = int(n)
    if n < 20:
        return _ONES[n]
    if n < 100:
        return _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])
    if n < 1000:
        rest = n % 100
        return _ONES[n // 100] + " hundred" + (f" {number_words(rest)}" if rest else "")
    rest = n % 1000
    return (
        number_words(n // 1000)
        + " thousand"
        + (f" {number_words(rest)}" if rest else "")
    )


def _dollars(n: int) -> str:
    # 2,500 -> "twenty-five hundred"; whole thousands stay "three thousand".
    if 1100 <= n < 10000 and n % 100 == 0 and n % 1000:
        return f"{number_words(n // 100)} hundred"
    return number_words(n)


def money_words(amount, unit: bool = True) -> str:
    """347.82 -> 'three hundred forty-seven dollars and eighty-two cents'; 2500 ->
    'twenty-five hundred dollars'. Cents only when they're not zero. unit=False drops
    'dollars' from a whole amount ('from three thousand to ten thousand dollars')."""
    cents_total = round(float(amount) * 100)
    dollars, cents = divmod(cents_total, 100)
    text = _dollars(dollars)
    if cents:
        return f"{text} dollar{'' if dollars == 1 else 's'} and {number_words(cents)} cents"
    return f"{text} dollar{'' if dollars == 1 else 's'}" if unit else text


def money_casual(amount) -> str:
    """For a quick list of charges: 89.99 -> 'eighty-nine ninety-nine'."""
    cents_total = round(float(amount) * 100)
    dollars, cents = divmod(cents_total, 100)
    if cents < 10:
        return money_words(cents_total / 100)
    return f"{_dollars(dollars)} {number_words(cents)}"


def say_digits(digits: str) -> str:
    return " ".join(DIGIT_WORDS[int(d)] for d in str(digits) if d.isdigit())


def say_reference(reference: str) -> str:
    """'DSP-1000' -> 'D S P, one zero zero zero'."""
    letters = " ".join(c for c in reference if c.isalpha())
    digits = say_digits(reference)
    return ", ".join(part for part in (letters, digits) if part)


def ordinal(n: int) -> str:
    suffix = (
        "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    )
    return f"{n}{suffix}"


def say_day(iso: str, today: date) -> str:
    """A charge's day: 'today', 'yesterday', 'on Saturday' within the week, else
    'on October 28th'. Never the year."""
    day = date.fromisoformat(iso)
    ago = (today - day).days
    if ago == 0:
        return "today"
    if ago == 1:
        return "yesterday"
    if 1 < ago < 7:
        return f"on {day.strftime('%A')}"
    return f"on {day.strftime('%B')} {ordinal(day.day)}"


def describe_card(card: dict) -> str:
    return f"{card['type']} card ending in {say_digits(card['last_four'])}"


def card_status_text(card: dict) -> str:
    return {
        "inactive": "not activated yet",
        "blocked": "blocked",
        "frozen": "frozen",
    }.get(card["status"], "active")


# --- The member's cards -----------------------------------------------------


def member_cards(conv) -> list[dict]:
    member = idnv.customer(conv) if verified(conv) else None
    if not member:
        return []
    return api_client.list_cards(conv, member["id"])


def selected_card(conv) -> dict | None:
    wanted = conv.state.selected_card_id
    return next((c for c in member_cards(conv) if c["id"] == wanted), None)


def selected_cards(conv) -> list[dict]:
    """The cards the current task acts on: every card that can be blocked after 'both',
    otherwise the one selected card."""
    if conv.state.both_cards and conv.state.task == "report":
        return [c for c in member_cards(conv) if ELIGIBLE["report"](c)]
    card = selected_card(conv)
    return [card] if card else []


CARD_KINDS = ("debit", "credit")


def card_kind(value, allow_both: bool = False) -> tuple[str, str]:
    """(kind, problem). The model passes card_type as exactly 'debit', 'credit', 'both' (where
    allowed) or empty; case and surrounding spaces are ignored. Anything else is not guessed at:
    the problem names the allowed values so the model calls again."""
    kind = str(value or "").strip().lower()
    allowed = CARD_KINDS + (("both",) if allow_both else ())
    if not kind or kind in allowed:
        return kind, ""
    names = ", ".join(f"'{k}'" for k in allowed)
    return "", (
        f"NOT DONE: card_type must be exactly one of {names}, or empty if they haven't said "
        f"which card; '{value}' isn't one. Call again with one of those."
    )


def _two_card_question(found: list[dict]) -> str:
    if len(found) == 2:
        return (
            f"Is it your {describe_card(found[0])}, or your {describe_card(found[1])}?"
        )
    return "Which card is it? The last four digits are fine."


def tell(line: str) -> str:
    return f'Say: "{line} Is there anything else I can help with?"'


def none_eligible(conv, task: str) -> str:
    """What to say when no card can be used for the task."""
    found = member_cards(conv)
    conv.write_metric("NO_ELIGIBLE_CARD", task.upper())
    if task == "activate":
        active = [c for c in found if c["status"] == "active"]
        if len(active) == 1:
            return tell(
                NOT_ELIGIBLE["activate"]["active"].format(card=describe_card(active[0]))
            )
        return tell(
            "Your cards are all activated already, so there's nothing to do there."
        )
    if task == "report":
        return tell(
            "Your cards are already blocked, and your new ones are on their way."
        )
    if task == "freeze":
        if any(c["status"] == "frozen" for c in found):
            return tell("Your card's already frozen.")
        return tell(
            "None of your cards is active at the moment, so there's nothing to freeze."
        )
    if task == "unfreeze":
        return tell("None of your cards is frozen at the moment.")
    if task == "limits":
        return tell(
            "None of your cards is active at the moment, so there are no limits to change."
        )
    return tell("There are no cards on this account.")


def select_card_for_task(conv, task: str) -> str:
    """Pick the card a task is about. Returns "" once a card is selected (or both, for a
    block); otherwise what to ask or say.

    In order: a card the agent has just offered to block (after a dispute or a freeze); the
    card type the caller named at the start ("both" for a block); one card the task can act
    on; two or more: ask which."""
    conv.state.task = task
    conv.state.selected_card_id = ""
    conv.state.both_cards = False
    found = member_cards(conv)
    eligible = [c for c in found if ELIGIBLE[task](c)]
    offered = conv.state.block_offer_card_id if task == "report" else ""
    conv.state.block_offer_card_id = ""
    kind, _ = card_kind(conv.state.requested_card_type, allow_both=True)
    offered_card = next((c for c in eligible if c["id"] == offered), None)
    if offered_card and kind in ("", offered_card["type"]):
        conv.state.selected_card_id = offered
        return ""
    if kind == "both" and task == "report" and len(eligible) > 1:
        conv.state.both_cards = True
        conv.state.selected_card_id = eligible[0]["id"]
        return ""
    if (
        kind in ("debit", "credit")
        and len([c for c in found if c["type"] == kind]) == 1
    ):
        card, problem = choose(conv, kind, "")
        return "" if card else problem
    if not eligible:
        return none_eligible(conv, task)
    if len(eligible) == 1:
        conv.state.selected_card_id = eligible[0]["id"]
        return ""
    return f'Ask: "{_two_card_question(eligible)}" Then call choose_card with what they say.'


def choose(conv, card_type: str, last_four: str) -> tuple[dict | None, str]:
    """The member's card matching what the caller said, or (None, what to say)."""
    task = conv.state.task or ""
    all_cards = member_cards(conv)
    kind, problem = card_kind(card_type, allow_both=True)
    if problem:
        return None, problem
    if kind == "both":
        eligible = [c for c in all_cards if ELIGIBLE.get(task, ELIGIBLE["check"])(c)]
        if task == "report" and len(eligible) > 1:
            conv.state.both_cards = True
            conv.state.selected_card_id = eligible[0]["id"]
            return eligible[0], ""
        return None, 'Only one card at a time for this. Ask: "' + _two_card_question(
            eligible or all_cards
        ) + '"'
    conv.state.both_cards = False
    digits = str(last_four or "").replace(" ", "").replace("-", "")
    if digits and not (digits.isascii() and digits.isdigit() and len(digits) == 4):
        return None, (
            "Pass last_four as the four digits the caller said, like 7821, never as words. If "
            "you didn't catch four digits, ask which card they mean."
        )
    matches = [
        c
        for c in all_cards
        if (not digits or c["last_four"] == digits) and (not kind or c["type"] == kind)
    ]
    if task in TASKS and len(matches) > 1:
        matches = [c for c in matches if ELIGIBLE[task](c)] or matches
    if len(matches) != 1:
        return (
            None,
            f'That doesn\'t pick out one card. Ask: "{_two_card_question(all_cards)}"',
        )
    card = matches[0]
    if task in TASKS and not ELIGIBLE[task](card):
        line = NOT_ELIGIBLE.get(task, {}).get(card["status"], "")
        line = (
            line.format(card=describe_card(card)) or "That card can't be used for this."
        )
        return None, f'Say: "{line}" Then ask what they\'d like to do.'
    conv.state.selected_card_id = card["id"]
    return card, ""


def several_cards(conv) -> bool:
    return len(member_cards(conv)) > 1


# --- Readbacks --------------------------------------------------------------


def _store(conv, name: str) -> dict:
    value = getattr(conv.state, name)
    return dict(value) if isinstance(value, dict) else {}


def readback(conv, key: str, fields: list[tuple[str, str]], build) -> str:
    """Remember what the caller is about to hear for `key`, and return the readback
    sentence plus question. `build(changed)` gets None the first time (say everything)
    or the list of changed labels after a correction (say only those).

    The line is kept so a no or a hedge can be answered with it again."""
    store = _store(conv, "readbacks")
    last = store.get(key)
    current = {label: value for label, value in fields if value}
    changed = (
        None if last is None else [k for k, v in current.items() if last.get(k) != v]
    )
    line = build(changed or None)
    conv.state.readbacks = {**store, key: current}
    conv.state.readback_lines = {**_store(conv, "readback_lines"), key: line}
    return line


def readback_is_current(conv, key: str, fields: list[tuple[str, str]]) -> bool:
    current = {label: value for label, value in fields if value}
    return _store(conv, "readbacks").get(key) == current


def ask(conv, key: str, fields, build, outcome: str) -> str:
    """The instruction for a readback: say the line, then wait for the answer."""
    line = readback(conv, key, fields, build)
    return f'{outcome}. Say: "{line}" Then wait for their answer.'


def confirm_problem(conv, key: str, caller_confirmed):
    """None when a write may go ahead: the caller confirmed the readback ('true').

    Otherwise what to do instead, and nothing is written. Whether the caller said yes is the
    model's call; the caller's turns are never counted."""
    if confirmed(caller_confirmed):
        return None
    line = _store(conv, "readback_lines").get(key, "")
    return f'NOT DONE: nothing changed. Answer or wait, then ask again: "{line}"'


def forget_readback(conv, key: str) -> None:
    for name in ("readbacks", "readback_lines"):
        store = _store(conv, name)
        store.pop(key, None)
        setattr(conv.state, name, store)


def confirmed(value) -> bool:
    return str(value).strip().lower() == "true"


# --- Lines that must be heard -------------------------------------------------


# --- Card status ------------------------------------------------------------


def card_status_instruction(conv, card: dict) -> str:
    """What to say about one card, for a caller whose card was declined or who's checking."""
    conv.write_metric("CARD_STATUS_GIVEN")
    described = describe_card(card)
    status = card["status"]
    if status in ("inactive", "frozen"):
        # The readback that follows gives the reason ("..., which is why it was declined.").
        conv.state.declined_card_id = card["id"]
        if status == "inactive":
            return (
                f"Their {described} hasn't been activated yet. Call start_activate_card with "
                f"card_type='{card['type']}' now, in this same turn, and say its readback."
            )
        return (
            f"Their {described} is frozen. Call start_freeze_card with card_type='{card['type']}' "
            "and action='unfreeze' now, in this same turn, and say its readback."
        )
    if status == "blocked":
        return tell(
            "That card was blocked, so it can't be used. Your new one is on its way."
        )
    return (
        f"ACTIVE. Say: \"Your {card['type']} card's active, and its daily limit is "
        f"{money_words(card['daily_limit'])}. If the payment would have taken you over that, I "
        'can raise the limit. Otherwise, I can put you through to the team." Raise it → '
        f"start_manage_limits with card_type='{card['type']}'; the team → hand the call off. "
        "Give no other cause."
    )
