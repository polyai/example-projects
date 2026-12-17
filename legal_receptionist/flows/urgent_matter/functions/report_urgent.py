from _gen import *  # <AUTO GENERATED>
from functions import confirm, dates, idnv, urgent


@func_description(
    "Save the details of an urgent matter and flag it for the firm. Call it whenever the caller gives or corrects their name, a number for the file, the detained person's name or the key facts. There is no confirmation question: it flags as soon as it has what it needs."
)
@func_parameter(
    "situation",
    "immigration_detention, court_hearing_within_48_hours, protective_order or other_urgent. Empty if unchanged.",
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "A number for the file the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "person_involved",
    "For a detention, the detained person's full name as said. Otherwise empty.",
)
@func_parameter(
    "details",
    "Key facts in the caller's words, only as they gave them: which court and when. Empty if nothing new.",
)
@func_parameter(
    "danger_now",
    "'true' if the caller has just said that anyone may be in danger right now (threats, violence, someone at the door or outside, being followed). Otherwise 'false'.",
)
def report_urgent(
    conv: Conversation,
    flow: Flow,
    situation: str,
    name: str,
    phone_number: str,
    person_involved: str,
    details: str,
    danger_now: str,
):
    rep = urgent.report(conv)
    if rep is None:
        return "No urgent matter has been started. Call start_urgent with what's happening."
    if not dates.blank(situation):
        wanted = urgent.norm_situation(situation)
        if not wanted:
            return f"{urgent.NOT_A_SITUATION}\n\n{urgent.report_state(conv)}"
        rep["situation"] = wanted
    said = " ".join(str(name or "").split())
    if not dates.blank(said):
        rep["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in said.split()
        )
    person = " ".join(str(person_involved or "").split())
    if not dates.blank(person):
        rep["person"] = " ".join(
            w.capitalize() if w.islower() else w for w in person.split()
        )
    text = " ".join(str(details or "").split())
    if not dates.blank(text):
        rep["details"] = text
    if confirm.is_true(danger_now) and not rep["danger"]:
        rep["danger"] = True
        conv.state.safety_repeat = urgent.danger_repeat(conv)
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            rep["phone"], rep["phone_from_caller_id"], rep["no_phone"] = (
                digits,
                False,
                False,
            )
        else:
            rep["phone_unclear"] += 1
            if rep["phone_unclear"] < urgent.MAX_UNCLEAR_PHONE:
                urgent.save(conv, rep)
                return (
                    f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of "
                    f"{urgent.MAX_UNCLEAR_PHONE}): ask for the full number, starting with "
                    "the area code. Then call report_urgent again with whatever they say, even "
                    "if it's the same. On the last attempt it flags the matter without a number."
                    f"\n\n{urgent.report_state(conv)}"
                )
            # Never hold up an urgent matter on a number: flag it without one.
            rep["no_phone"] = True
    urgent.save(conv, rep)

    gap = urgent.missing(rep)
    if gap and not rep["flagged"]:
        return f"Not flagged yet. {urgent.next_step_line(rep)}\n\n{urgent.report_state(conv)}"

    current = urgent.flagged_fields(rep)
    if rep["flagged"] == current:
        return (
            "Already flagged; don't flag it again. If they ask what happens now, say only: "
            f'"I\'ve flagged this as urgent for the firm." {urgent.NO_PROMISES}'
        )
    updated = bool(rep["flagged"])
    urgent.flag(conv, rep)
    conv.state.safety_repeat = urgent.goodbye_repeat(conv, rep)
    if updated:
        return (
            f'FLAG UPDATED. Say: "{urgent.updated_line(rep)}" Then ask if there\'s anything '
            f"else. {urgent.NO_PROMISES}"
        )
    return (
        f'FLAGGED: the matter is flagged as urgent for the firm. Say: "{urgent.flagged_line(conv, rep)}" '
        "Then ask for nothing more; a correction to their name, the number or the detained "
        "person's name goes to report_urgent again. If they ask what happens now or whether "
        'someone will call, say only: "I\'ve flagged this as urgent for the firm." and the line '
        "about calling if it can't wait. If they ask whether someone can help with something, "
        "say only that an attorney is the right person to advise on that. "
        f"{urgent.NO_PROMISES}"
    )
