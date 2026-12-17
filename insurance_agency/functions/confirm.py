"""What the caller agrees to before a write, shared by the claim, message, callback and
follow-up tools.

- One short question naming the action and the item (ask), handed to the model word for
  word; nothing is read back before it.
- A yes, or an acknowledgement ("okay", "sure", "go ahead") in answer to that question, is
  agreement. An "okay" to plain information, when nothing was asked, isn't.
- Which details the caller has heard, so a later change is asked about again and only the
  change is said (readback_changes).
- A 'true' writes only what the caller heard (readback_is_current); whether the caller said
  yes is the model's call, and the caller's turns are never counted for it.
- The CALL STATE block every task tool response ends with.
"""

from _gen import *  # <AUTO GENERATED>

# The caller_confirmed parameter description, the same on every write tool.
CALLER_CONFIRMED = (
    "'true' only if the caller's latest reply agreed to the readback question this tool "
    "returned. A yes, or an acknowledgement in answer to it ('okay', 'sure', 'go ahead'), is "
    "agreement. A correction, a question or silence is not: 'false'."
)


@func_description("[UTIL] Confirmation helpers, not callable directly")
def confirm(conv: Conversation):
    return "Confirmation helpers module."


def is_true(value) -> bool:
    return str(value or "").strip().lower() in ("true", "yes")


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


def ask(question: str, on_yes: str, lead: str = "") -> str:
    """The write's question, given word for word (so the model doesn't reword it into
    something that isn't a question), and nothing written."""
    said = f"{lead} {question}?" if lead else f"{question}?"
    return f'NOT DONE YET: nothing saved. Say: "{said}" Then wait for their answer. {on_yes}'


def call_state(task_lines: list[str], next_line: str) -> str:
    lines = ["CALL STATE (this replaces any earlier copy; never read it aloud)"]
    lines += [f"- {line}" for line in task_lines if line]
    lines.append(f"NEXT: {next_line}")
    return "\n".join(lines)
