from _gen import *  # <AUTO GENERATED>
from functions import dates, idnv, safety


@func_description(
    "Add a name, a number or more detail the caller offers to an urgent report already flagged. Call it whenever the caller gives or corrects any of these. There is no yes-or-no question."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '7205550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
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
            safety.save(conv, rep)
            if rep["phone_unclear"] >= safety.MAX_UNCLEAR_PHONE:
                # Never hold up an urgent report on a number: it's flagged already.
                return (
                    f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of "
                    f"{safety.MAX_UNCLEAR_PHONE}, the last): the report stays flagged without "
                    "it. Don't ask for the number again; ask if there's anything else. "
                    f"{safety.NO_PROMISES}"
                )
            return (
                f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of "
                f"{safety.MAX_UNCLEAR_PHONE}): ask for the full number, starting with the "
                "area code. Then call report_urgent again with whatever they say, even if it's "
                f"the same.\n\n{safety.report_state(conv)}"
            )
    safety.save(conv, rep)
    current = {k: rep[k] for k in ("name", "phone")}
    if rep["flagged"] == current and dates.blank(text):
        return (
            "Already flagged; don't flag it again. If they ask what happens now, say: \"It's "
            f"flagged as urgent.\" Then ask if there's anything else. {safety.NO_PROMISES}"
        )
    safety.flag(conv, rep)
    return (
        f'FLAGGED: added to the urgent flag. Say: "{safety.flagged_line(rep, updated=True)}" '
        "Then ask if there's anything else; if they correct the name or number, call "
        f"report_urgent again with it. {safety.NO_PROMISES}"
    )
