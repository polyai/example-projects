from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv, safety


@func_description(
    "Something urgent: a cleaning product swallowed, splashed on skin or in eyes, strong fumes, a pet that got into a product, or anyone hurt (call it at once, before you say anything: it gives the safety step); or damage, something missing, or a crew that hasn't arrived."
)
@func_parameter(
    "kind",
    "Exactly one of: swallowed (a product swallowed, or splashed on skin or in eyes), fumes (strong fumes breathed), pet (a pet got into a product), injury (anyone hurt), damage, missing_item, no_show (the crew hasn't arrived).",
)
@func_parameter("details", "What happened, briefly, in the caller's words.")
def start_urgent(conv: Conversation, kind: str, details: str):
    wanted = safety.norm_kind(kind)
    if not wanted:
        return (
            "kind must be one of: swallowed, fumes, pet, injury, damage, missing_item, no_show. "
            "A product swallowed or splashed on skin or in eyes is 'swallowed'. Call start_urgent "
            "again now with the kind that fits, before you say anything."
        )
    conv.write_metric("PRIMARY_INTENT", "URGENT_REPORT")
    rep = safety.report(conv)
    if rep and rep["flagged"]:
        conv.goto_flow("urgent_report")
        return (
            f'Already flagged; don\'t flag it again. Say: "{safety.flagged_line(conv, rep)}"\n\n'
            f"{safety.report_state(conv)}"
        )
    rep = safety.new_report(wanted)
    rep["details"] = " ".join(str(details or "").split())
    calling = conv.state.caller_phone or ""
    if idnv.is_valid_phone(calling):
        rep["phone"], rep["phone_from_caller_id"] = calling, True
    safety.save(conv, rep)
    conv.goto_flow("urgent_report")
    step = safety.safety_step(conv, wanted)
    if step:
        conv.state.safety_repeat = safety.repeat_step(conv, wanted)
    if not connector_flows.flow_enabled(conv, "urgent_report"):
        # Switched off: the safety step still comes first, then the transfer. Nothing is flagged.
        if step:
            conv.write_metric("CONNECTOR_FLOW_OFF", "urgent_report")
            return (
                "NOT FLAGGED: urgent reports are switched off, so nothing is flagged. Say, with "
                f'nothing before it: "{step}" Then hand the call off.'
                f" {safety.NO_PROMISES}"
            )
        return connector_flows.switched_off(conv, "urgent_report")
    if step and not safety.missing(rep):
        # The safety step and the flag in the same reply, with nothing before them.
        safety.flag(conv, rep)
        return (
            "FLAGGED. Say, with nothing before it: "
            f'"{step} {safety.flagged_line(conv, rep, repeat=False)}" Then wait for the caller. '
            f"{safety.NO_PROMISES}"
        )
    if step:
        return (
            f"NOT FLAGGED YET: no number. Say, with nothing before it: \"{step} What's the best "
            f'number to reach you, so I can flag this as urgent for {safety.team(conv)}?" Then '
            f"wait; when they give a number, call report_urgent with it. {safety.NO_PROMISES}"
        )
    return (
        f"Say you're sorry about {safety.KIND_WORDS[wanted]}, then ask for {safety.missing(rep)} "
        "and call report_urgent with what they say. Never promise anyone will call or come.\n\n"
        f"{safety.report_state(conv)}"
    )
