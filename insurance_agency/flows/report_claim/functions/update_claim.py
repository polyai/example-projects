from _gen import *  # <AUTO GENERATED>
from functions import claims, confirm, dates


@func_description(
    "Save the claim details the caller gives: when and where it happened, a police report, the other driver's details, and whether the car can be driven or the home lived in tonight. Call it whenever they give or change any of these; it says what to ask next, and gives the question to agree to once everything is in."
)
@func_parameter(
    "loss_date",
    "The day it happened, as YYYY-MM-DD, worked out from the dates in your instructions (they list the last week: 'yesterday' or 'Sunday' is the date listed for it). If it was found today and they can't say exactly when (a leak overnight, found this morning), use today's date. If you can't tell which day, ask. Empty if not said.",
)
@func_parameter(
    "loss_time", "Roughly what time it happened, e.g. '5:30pm'. Empty if not said."
)
@func_parameter(
    "location", "Where it happened, in the caller's words. Empty if not said."
)
@func_parameter(
    "police_report",
    "'true' if a police report was made, 'false' if not, empty if not said.",
)
@func_parameter(
    "other_driver",
    "The other driver's details, or 'has the details', or 'none' if no other driver was involved. Empty if not said.",
)
@func_parameter(
    "can_use_tonight",
    "'true' if the car can be driven or the home lived in tonight, 'false' if not, empty if not said.",
)
def update_claim(
    conv: Conversation,
    flow: Flow,
    loss_date: str,
    loss_time: str,
    location: str,
    police_report: str,
    other_driver: str,
    can_use_tonight: str,
):
    gate = claims.gate(conv)
    if gate:
        return gate
    c = claims.claim(conv)
    if c["reference"]:
        return (
            f"This claim is already reported ({claims.spell_reference(c['reference'])}); don't "
            "report it again. Ask if there's anything else."
        )
    notes = []
    if not dates.blank(loss_date):
        problem = claims.take_loss_date(conv, c, loss_date)
        if problem:
            notes.append(problem)
    for key, value in (("loss_time", loss_time), ("location", location)):
        text = " ".join(str(value or "").split())
        if not dates.blank(text):
            c[key] = text
    said = " ".join(str(other_driver or "").split())
    if said:
        c["other_driver"] = said
    for key, value in (
        ("police_report", police_report),
        ("usable_tonight", can_use_tonight),
    ):
        answer = claims.tri(value)
        if answer is not None:
            c[key] = answer
    claims.save(conv, c)

    if notes:
        return (
            " ".join(notes)
            + f" Then call update_claim with it.\n\n{claims.claim_state(conv)}"
        )
    _field, ask = claims.next_ask(c)
    if ask:
        return f"{ask} Then call update_claim with the answer.\n\n{claims.claim_state(conv)}"

    fields = claims.fields(conv, c)
    changed, mode = confirm.readback_changes(conv, claims.KEY, fields)
    if mode == "none":
        return (
            "Nothing you passed changes the claim. If the caller changed what happened (a "
            "different kind of loss), call start_claim now with it. If their latest reply agreed "
            "to the claim question, call confirm_claim with caller_confirmed='true'; otherwise "
            f"call confirm_claim with caller_confirmed='false'.\n\n{claims.claim_state(conv)}"
        )
    only = list(changed) if mode == "changes" else None
    return confirm.ask(claims.question(conv, c, only), claims.ON_YES)
