from _gen import *  # <AUTO GENERATED>
from functions import dates, idnv, safety


@func_description(
    "Flag a crew that's late or missing once you have the caller's name and best number, or add a name or number the caller offers to a report already flagged. Call it whenever the caller gives or corrects any of these. There is no yes-or-no question: it flags as soon as it can."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '6125550142'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "details", "What happened, briefly, in the caller's words. Empty if nothing new."
)
def report_urgent(
    conv: Conversation, flow: Flow, name: str, phone_number: str, details: str
):
    rep = safety.report(conv)
    if rep is None:
        return (
            "No urgent report has been started. Call start_urgent with what happened."
        )
    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        rep["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    text = " ".join(str(details or "").split())
    if not dates.blank(text):
        rep["details"] = text
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            rep["phone"], rep["phone_from_caller_id"] = digits, False
        else:
            rep["phone_unclear"] += 1
            if rep["phone_unclear"] >= safety.MAX_UNCLEAR_PHONE:
                # Never hold up an urgent report on a number: flag it without one.
                rep["phone_given_up"] = True
            else:
                safety.save(conv, rep)
                return (
                    f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of "
                    f"{safety.MAX_UNCLEAR_PHONE}): ask for the full number, including the "
                    "area code. Then call report_urgent again with whatever they say, even if it's "
                    "the same. On the last attempt it flags the report without a number.\n\n"
                    f"{safety.report_state(conv)}"
                )
    safety.save(conv, rep)

    gap = safety.missing(rep)
    if gap and not rep["flagged"]:
        return (
            f"Not flagged yet. Ask for {gap}, then call report_urgent with it.\n\n"
            f"{safety.report_state(conv)}"
        )
    current = {k: rep[k] for k in ("name", "phone")}
    if rep["flagged"] == current:
        return (
            "Already flagged; don't flag it again. If they ask what happens now, say: \"It's "
            f"flagged as urgent.\" Then ask if there's anything else. {safety.NO_PROMISES}"
        )
    updated = bool(rep["flagged"])
    safety.flag(conv, rep)
    return (
        f'FLAGGED. Say: "{safety.flagged_line(conv, rep, updated)}" Then wait for the caller: if they '
        "correct the name or number, call report_urgent again with it; otherwise ask if there's "
        f"anything else. {safety.NO_PROMISES}"
    )
