from _gen import *  # <AUTO GENERATED>
from functions import confirm, connector_flows, idnv, urgent


@func_description(
    "Something urgent, at any hour: anyone in danger right now (someone at the door or outside, threats, violence, abuse, being followed, feeling unsafe), a protective order, someone detained by immigration (ICE), or a court hearing within 48 hours. Call it at once, before you say anything; if anyone is in danger it gives the emergency line, which comes first."
)
@func_parameter(
    "situation",
    "One of: immigration_detention, court_hearing_within_48_hours, protective_order (any danger or a protective order), other_urgent.",
)
@func_parameter(
    "danger_now",
    "'true' if anyone may be in danger right now (someone at the door or outside, threats, violence, abuse, being followed, feeling unsafe), from what the caller said. Otherwise 'false'.",
)
@func_parameter(
    "wants_consultation",
    "'true' only if the caller wants to book a consultation about getting a protective order (not reporting a breach or anything happening now). Otherwise 'false'.",
)
@func_parameter("details", "What's happening, briefly, in the caller's words.")
def start_urgent(
    conv: Conversation,
    situation: str,
    danger_now: str,
    wants_consultation: str,
    details: str,
):
    conv.write_metric("PRIMARY_INTENT", "URGENT_MATTER")
    wanted = urgent.norm_situation(situation)
    danger = confirm.is_true(danger_now)
    if not wanted:
        if danger:
            return (
                "DANGER: your reply starts with the emergency line, before any other words. Say: "
                f'"{urgent.danger_line(conv)}" Then call start_urgent again at once. '
                + urgent.NOT_A_SITUATION
            )
        return urgent.NOT_A_SITUATION
    if (
        wanted == "protective_order"
        and not danger
        and confirm.is_true(wants_consultation)
    ):
        return (
            "NOT URGENT: they want a consultation about a protective order and nobody is in "
            "danger right now, so nothing was flagged. Call start_consultation with "
            "practice_area='family' now."
        )
    if not connector_flows.flow_enabled(conv, "urgent_matter"):
        if danger:
            # Switched off, danger still gets the emergency line first; nothing is flagged.
            conv.write_metric("CONNECTOR_FLOW_OFF", "urgent_matter")
            return {"utterance": urgent.danger_line(conv), "hangup": True}
        return connector_flows.switched_off(conv, "urgent_matter")
    rep = urgent.report(conv)
    if rep and rep["flagged"]:
        conv.goto_flow("urgent_matter")
        if danger and not rep["danger"]:
            rep["danger"] = True
            urgent.save(conv, rep)
            conv.state.safety_repeat = urgent.goodbye_repeat(conv, rep)
            rep["danger_line_given"] = True
            urgent.save(conv, rep)
            return (
                "ALREADY FLAGGED: don't flag it again. Your reply starts with the emergency line. Say: "
                f'"{urgent.danger_line(conv)} This is already flagged as urgent for the firm." '
                f"{urgent.NO_PROMISES}"
            )
        return (
            f'ALREADY FLAGGED: don\'t flag it again. Say: "{urgent.repeat_line(conv, rep)}" '
            f"{urgent.NO_PROMISES}"
        )
    if rep is None or conv.current_flow != "urgent_matter":
        rep = urgent.new_report(wanted)
        calling = idnv.normalize_phone(conv.state.caller_phone or "")
        if idnv.is_valid_phone(calling):
            rep["phone"], rep["phone_from_caller_id"] = calling, True
    else:
        rep["situation"] = wanted
    rep["danger"] = rep["danger"] or danger
    text = " ".join(str(details or "").split())
    if text and not rep["details"]:
        rep["details"] = text
    urgent.save(conv, rep)
    conv.goto_flow("urgent_matter")
    if rep["danger"] and not rep["danger_line_given"]:
        # The emergency line first, before any other words, once. end_call says it again before a
        # goodbye.
        conv.state.safety_repeat = urgent.danger_repeat(conv)
        rep["danger_line_given"] = True
        urgent.save(conv, rep)
        return (
            "DANGER: someone may be in danger right now. Your reply starts with the emergency line, "
            f"before any other words. Say: \"{urgent.danger_line(conv)} If you can talk safely, I'll "
            "flag this as urgent for the firm. What's your name?\" Then collect what "
            "report_urgent asks for, one question at a time, and pass each answer to it. "
            f"{urgent.NO_PROMISES}"
        )
    return (
        "Say you'll treat this as urgent. If they've already given their name, a number or the "
        "key facts, call report_urgent with them now; otherwise "
        f"{urgent.next_step_line(rep)[0].lower()}{urgent.next_step_line(rep)[1:]} Give no legal "
        f"advice. {urgent.NO_PROMISES}\n\n{urgent.report_state(conv)}"
    )
