"""What the caller confirms before a write, shared by the booking tools and take_message.

- One short question naming the action and the item (ask_yes_no); nothing is read
  back before it.
- Which details the caller has heard, so a later change is asked about again and only the
  change is said (readback_changes).
- A 'true' writes only what the caller heard (readback_is_current); whether the caller said
  yes is the model's call, and the caller's turns are never counted for it.
- The CALL STATE block every task tool response ends with.
"""

from _gen import *  # <AUTO GENERATED>


@func_description("[UTIL] Confirmation helpers, not callable directly")
def confirm(conv: Conversation):
    return "Confirmation helpers module."


def is_true(value) -> bool:
    return str(value or "").strip().lower() == "true"


def readback_changes(conv, key: str, fields: list[tuple[str, str]]) -> tuple[dict, str]:
    """{label: value} for what the caller hasn't heard yet, and the mode: "full" the first
    time, "changes" when some fields changed, "none" when nothing did."""
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    last = store.get(key)
    current = {name: value for name, value in fields if value}
    conv.state.readbacks = {**store, key: current}
    if last is None:
        return current, "full"
    changed = {
        name: value for name, value in current.items() if last.get(name) != value
    }
    return changed, ("changes" if changed else "none")


def readback_is_current(conv, key: str, fields: list[tuple[str, str]]) -> bool:
    store = conv.state.readbacks if isinstance(conv.state.readbacks, dict) else {}
    return store.get(key) == {name: value for name, value in fields if value}


def forget_readback(conv, key: str) -> None:
    store = dict(conv.state.readbacks) if isinstance(conv.state.readbacks, dict) else {}
    store.pop(key, None)
    conv.state.readbacks = store


def ask_yes_no(question: str, also_changed: str = "", lead: str = "") -> str:
    """The write's confirmation. Only a changed detail the question doesn't name
    (also_changed) or a required line (lead) comes before it."""
    before = " ".join(
        x
        for x in (
            lead,
            f"Say only what else changed ({also_changed})." if also_changed else "",
        )
        if x
    )
    if before:
        return (
            f"{before} Then ask: '{question}?' End your reply with that question and "
            "wait for the answer."
        )
    return (
        f"Ask just this, with no readback before it: '{question}?' End your reply "
        "with that question and wait for the answer."
    )


def ask_again(question: str, on_yes: str) -> str:
    """The caller hedged ("hmm", "I think so?") or asked something back, so there's no yes
    yet: write nothing and have the same question asked word for word, so it isn't reworded
    into something that isn't a question. An acknowledgement ("okay", "sure") to the question
    is a yes and never comes here."""
    return (
        "NOT DONE YET: no yes yet, nothing is written. Answer anything they asked, then ask "
        f'"{question}?" word for word and wait for their answer. {on_yes}'
    )


def call_state(task_lines: list[str], next_line: str) -> str:
    lines = ["CALL STATE (this replaces any earlier copy; never read it aloud)"]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
