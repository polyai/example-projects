from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, dates, handoff, idnv, urgent

NUMBER_ASK = "What's the best number to reach you?"


def _flag(conv, rep: dict) -> bool:
    """Flag the report. False when it couldn't be (e.g. the Slack send failed): the caller
    must not be told it was flagged."""
    try:
        api_client.flag_urgent(
            conv, {k: rep[k] for k in ("situation", "name", "phone", "details")}
        )
    except Exception:
        conv.log.error("flag_urgent failed", exc_info=True)
        conv.write_metric("URGENT_FLAG_FAILED", rep["situation"])
        return False
    rep["flagged"] = {k: rep[k] for k in ("name", "phone", "details")}
    urgent.save(conv, rep)
    conv.write_metric("URGENT_FLAGGED", rep["situation"])
    return True


def _take_phone(conv, rep: dict, phone_number) -> str | None:
    """Store a usable number; count an unusable one. Returns what to say on a miss."""
    if not str(phone_number or "").strip() or dates.blank(phone_number):
        return None
    digits = idnv.read_phone(conv, phone_number)
    if digits:
        rep["phone"], rep["phone_from_caller_id"] = digits, False
        return None
    rep["phone_unclear"] += 1
    if rep["phone_unclear"] >= urgent.MAX_UNCLEAR_PHONE:
        # Never hold up an urgent flag on a number: flag it without one.
        rep["phone_given_up"] = True
        return None
    return (
        f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of {urgent.MAX_UNCLEAR_PHONE}): ask "
        "for the full number, starting with the area code. Then call flag_urgent again with "
        "whatever they say, even if it's the same. On the last attempt it flags without a number."
    )


@func_description(
    "Flag the urgent problem for the owner. Call it whenever the caller gives or corrects their name, number or what's wrong. In danger it flags as soon as it can; for an order or a delivery it gives you the question, and flags when called again after a yes."
)
@func_parameter(
    "name", "The caller's name as they said it. Empty if not given or refused."
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "details",
    "What's wrong and when they need it, briefly, in the caller's words. Empty if nothing new.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def flag_urgent(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    details: str,
    caller_confirmed: str,
):
    rep = urgent.report(conv)
    if rep is None:
        return "Nothing urgent has been started: call start_urgent with the situation."
    danger = rep["situation"] == urgent.DANGER

    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        rep["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    text = " ".join(str(details or "").split())
    if not dates.blank(text):
        rep["details"] = text
    miss = _take_phone(conv, rep, phone_number)
    urgent.save(conv, rep)
    if miss:
        return f"{miss}\n\n{urgent.report_state(conv)}"

    if rep["flagged"]:
        current = {k: rep[k] for k in ("name", "phone", "details")}
        if rep["flagged"] == current:
            return urgent.already_flagged(conv, rep)

    gap = urgent.missing(rep)
    if danger:
        if gap == "the best number to reach them":
            # Asked once; a later call without a number flags without one.
            rep["phone_asked"] = True
            urgent.save(conv, rep)
            return (
                f'NOT FLAGGED YET: Ask: "{NUMBER_ASK}" and wait for the answer, then call '
                "flag_urgent with the number (empty if they won't give one)."
                f"\n\n{urgent.report_state(conv)}"
            )
        if gap:
            return f"Not flagged yet. Ask for {gap}, then call flag_urgent with it.\n\n{urgent.report_state(conv)}"
        flagged = _flag(conv, rep)
        # The safety line comes first and the call ends, so the caller can ring the emergency
        # number. A failed flag never stops it; the caller just isn't told it was flagged.
        said = urgent.FLAGGED if flagged else urgent.NOT_FLAGGED
        return {
            "utterance": f"{urgent.danger_line(conv, bool(rep['gas']))} {said}",
            "hangup": True,
        }

    if gap:
        return f"Not flagged yet. Ask for {gap}, then call flag_urgent with it.\n\n{urgent.report_state(conv)}"

    q = urgent.question(rep)
    fields = urgent.fields(rep)
    if not confirm.readback_is_current(conv, urgent.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, urgent.READBACK_KEY, fields)
        rep["heard_contact"] = urgent.contact(rep)
        urgent.save(conv, rep)
        extra = changed.get("details", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(q, f"what's wrong: {extra}" if extra else "")
        return f"NOT FLAGGED YET. {ask} {urgent.ON_YES}\n\n{urgent.report_state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, urgent.ON_YES, "flag_urgent")

    updated = bool(rep["flagged"])
    if not _flag(conv, rep):
        return handoff.cant_finish(
            conv, "API_ERROR", "I couldn't flag that for the owner just now"
        )
    confirm.forget_readback(conv, urgent.READBACK_KEY)
    said = "I've updated your urgent flag for the owner." if updated else urgent.FLAGGED
    return (
        f'FLAGGED (demo record): Say: "{said}" Then ask if there\'s anything else. '
        f"{urgent.NO_PROMISES} If the caller wants to add a message, call start_message; it goes "
        "on this flag."
    )
