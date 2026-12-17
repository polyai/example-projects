from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, dates, idnv, safety


@func_description(
    "Flag the urgent report for the team once you have the best number (and, for damage, something missing or a crew that hasn't arrived, the caller's name). Call it whenever the caller gives or corrects any of these. There is no yes-or-no question: it flags as soon as it can."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '5035550142'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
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
    off = connector_flows.switched_off(conv, "urgent_report")
    if off:
        return off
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
        return f"Not flagged yet. Ask for {gap}, then call report_urgent with it.\n\n{safety.report_state(conv)}"
    current = {k: rep[k] for k in ("name", "phone")}
    if rep["flagged"] == current:
        return (
            "Already flagged; don't flag it again. If they ask what happens now, say: "
            f"\"It's flagged as urgent for {safety.team(conv)}.\" Then ask if there's anything else."
        )
    updated = bool(rep["flagged"])
    safety.flag(conv, rep)
    return (
        f'FLAGGED. Say: "{safety.flagged_line(conv, rep, updated)}" Then wait for the caller: if '
        "they correct the name or number, call report_urgent again with it; otherwise ask if "
        f"there's anything else. {safety.NO_PROMISES}"
    )
