"""The freeze and cancel tasks, shared by start_freeze, start_cancel, their entry steps and
their tools. Both need a verified member (lax ID&V); the rules are in functions/gym.py."""

from datetime import timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, gym, idnv, policy

FREEZE_KEY = "freeze"
CANCEL_KEY = "cancel"
SWITCH_KEY = "switch"
MONTH_WORDS = {1: "one month", 2: "two months", 3: "three months"}


@func_description("[UTIL] Freeze and cancel helpers, not callable directly")
def membership(conv: Conversation):
    return "Freeze and cancel helpers module."


def member(conv) -> dict | None:
    """The verified member's record, as the membership system has it now."""
    verified = idnv.customer(conv)
    if not verified:
        return None
    return api_client.get_member(conv, verified["id"]) or verified


def parse_months(value) -> int:
    """The months the model passed as digits ('2'); 0 for blank or anything else."""
    text = str(value or "").strip()
    return int(text) if text.isdigit() else 0


def months_words(n: int) -> str:
    return MONTH_WORDS.get(n, f"{n} months")


def not_active_line(conv, record: dict) -> str:
    """What to say when the membership can't be frozen or cancelled any more, or ''."""
    if record.get("status") == "cancelled":
        until = gym.say_date(conv, record["access_until"])
        return (
            f"This membership is already cancelled, with access until {until}. Say so."
        )
    if record.get("status") == "frozen":
        resumes = gym.say_date(conv, record["billing_resumes"])
        return f"This membership is already frozen; billing resumes {resumes}. Say so."
    return ""


# --- Freeze -------------------------------------------------------------------


def freeze_request(conv) -> dict:
    req = conv.state.freeze
    return dict(req) if isinstance(req, dict) else {"months": 0, "done": ""}


def freeze_dates(conv, record: dict, months: int) -> tuple[str, str]:
    """When the freeze starts (the next billing date) and when billing resumes."""
    starts = gym.next_billing(record, gym.today(conv))
    return starts.isoformat(), gym.add_months(starts, months).isoformat()


def freeze_problem(conv, record: dict, months: int) -> str:
    """Why this freeze can't be done, or ''."""
    left = gym.freeze_months_left(conv, record)
    if not left:
        return (
            f"This member has used all {policy.freeze_months_per_year(conv)} freeze months for this year, so "
            "it can't be frozen again until next year. Say so, and ask if there's anything else."
        )
    if not months:
        return (
            f"Ask how many months they'd like to freeze for: {gym.FREEZE_MIN_MONTHS} to "
            f"{min(left, gym.FREEZE_MAX_MONTHS)}. Then call freeze_membership with it."
        )
    if months < gym.FREEZE_MIN_MONTHS or months > gym.FREEZE_MAX_MONTHS:
        return (
            f"A freeze is {gym.FREEZE_MIN_MONTHS} to {gym.FREEZE_MAX_MONTHS} months. Say so, and "
            "ask how many months they'd like. Then call freeze_membership with it."
        )
    if months > left:
        return (
            f"Only {months_words(left)} of freeze {'is' if left == 1 else 'are'} left this year. "
            "Say so, and ask if they'd like that instead. Then call freeze_membership with it."
        )
    return ""


def freeze_question(conv, record: dict, months: int) -> str:
    """'Shall I freeze your membership for two months from Friday, November 20th, at 10 dollars
    a month' (no fee part when a freeze is free)."""
    starts, _ = freeze_dates(conv, record, months)
    fee = policy.freeze_fee_words(conv)
    return (
        f"Shall I freeze your membership for {months_words(months)} from "
        f"{gym.short_date(conv, starts)}{', ' + fee if fee else ''}"
    )


def freeze_fields(conv, record: dict, months: int) -> list[tuple[str, str]]:
    starts, _ = freeze_dates(conv, record, months)
    return [("months", str(months)), ("starts", starts)]


def freeze_state(conv, months: int, next_line: str) -> str:
    return gym.call_state(
        conv,
        ["Task: freeze the membership", f"Months: {months or 'not given'}"],
        next_line,
    )


def ask_freeze(conv, record: dict, months: int) -> str:
    """Record the readback and give the question."""
    gym.readback_changes(conv, FREEZE_KEY, freeze_fields(conv, record, months))
    ask = gym.ask_yes_no(freeze_question(conv, record, months))
    return (
        f"NOT FROZEN YET. {ask} On a yes or an 'okay', call freeze_membership with months={months} and "
        "caller_confirmed='true'.\n\n"
        + freeze_state(
            conv,
            months,
            "Wait for the answer. A yes or an acknowledgement ('okay', 'sure') is a yes: "
            "call freeze_membership with caller_confirmed='true'. A hedge or a question back: answer "
            "or wait, then call freeze_membership with caller_confirmed='false' and ask the question "
            "it gives.",
        )
    )


# --- Cancel and the retention offer ---------------------------------------------


def access_until(conv, record: dict) -> str:
    """Access lasts until the day before the next billing date."""
    return (gym.next_billing(record, gym.today(conv)) - timedelta(days=1)).isoformat()


def cancel_question(conv, record: dict) -> str:
    """'Shall I cancel your Anytime membership, with access until Wednesday, November 11th'."""
    until = gym.short_date(conv, access_until(conv, record))
    return f"Shall I cancel your {gym.plan_label(record['plan'])} membership, with access until {until}"


def cancel_state(conv, next_line: str) -> str:
    return gym.call_state(conv, ["Task: cancel the membership"], next_line)


def ask_cancel(conv, record: dict, lead: str = "") -> str:
    gym.readback_changes(conv, CANCEL_KEY, [("cancel", access_until(conv, record))])
    ask = gym.ask_yes_no(cancel_question(conv, record), lead=lead)
    return (
        f"NOT CANCELLED YET. {ask} On a yes or an 'okay', call cancel_membership with "
        "caller_confirmed='true'.\n\n"
        + cancel_state(
            conv,
            "Wait for the answer. A yes or an acknowledgement ('okay', 'sure') is a yes: "
            "call cancel_membership with caller_confirmed='true'. A hedge or a question back: answer "
            "or wait, then call cancel_membership with caller_confirmed='false' and ask the question "
            "it gives.",
        )
    )


def switch_starts(conv, record: dict) -> str:
    return gym.next_billing(record, gym.today(conv)).isoformat()


def switch_question(conv, record: dict) -> str:
    """'Shall I switch you to Off-Peak from Tuesday, December 8th'."""
    return f"Shall I switch you to Off-Peak from {gym.short_date(conv, switch_starts(conv, record))}"


def ask_switch(conv, record: dict) -> str:
    gym.readback_changes(conv, SWITCH_KEY, [("switch", switch_starts(conv, record))])
    ask = gym.ask_yes_no(switch_question(conv, record))
    return (
        f"NOT SWITCHED YET. {ask} On a yes or an 'okay', call switch_to_off_peak with "
        "caller_confirmed='true'.\n\n"
        + cancel_state(
            conv,
            "Wait for the answer. A yes or an acknowledgement ('okay', 'sure') is a yes: "
            "call switch_to_off_peak with caller_confirmed='true'. A hedge or a question back: answer "
            "or wait, then call switch_to_off_peak with caller_confirmed='false' and ask the question "
            "it gives.",
        )
    )


def offer_line(conv, record: dict) -> str:
    """The cancel entry: the one retention offer, or straight to the cancel question."""
    kind, text = gym.retention_offer(conv, record)
    conv.state.cancel = {"offer": kind}
    if not kind:
        return ask_cancel(conv, record)
    take = (
        "They take the freeze → call start_freeze with the months if they said."
        if kind == "freeze"
        else "They take the switch → call switch_to_off_peak with caller_confirmed='false'."
    )
    return (
        "Make this one offer, word for word, and nothing else: "
        f"\"I could {text}, or I can cancel it now.\" Never ask why they're cancelling. If they've "
        "already said they're moving away or don't want offers, skip the offer and call "
        f"cancel_membership with caller_confirmed='false' instead. {take} They decline or still "
        "want to cancel → call cancel_membership with caller_confirmed='false'.\n\n"
        + cancel_state(conv, "Wait for their answer to the offer.")
    )
