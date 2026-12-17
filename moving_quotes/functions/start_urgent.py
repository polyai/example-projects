from _gen import *  # <AUTO GENERATED>
from functions import idnv, safety


@func_description(
    "Something urgent: a gas smell, anyone hurt, or a crash with the truck (call it at once, before you say anything: it gives the safety step and flags it); or a crew that's late or hasn't arrived today."
)
@func_parameter("reason", "One of: gas, injury, vehicle_accident, crew_late.")
@func_parameter("details", "What happened, briefly, in the caller's words.")
def start_urgent(conv: Conversation, reason: str, details: str):
    wanted = safety.norm_kind(reason)
    if wanted is None:
        return (
            f"reason must be one of: {', '.join(safety.KINDS)}. Call start_urgent again now, "
            "before saying anything, with the one that fits."
        )
    conv.write_metric("PRIMARY_INTENT", "URGENT_REPORT")
    rep = safety.report(conv)
    if rep and rep["flagged"]:
        conv.goto_flow("urgent_report")
        again = safety.repeat_step(conv, rep["kind"])
        line = f"This is already flagged as urgent. {again}".strip()
        return (
            f'ALREADY FLAGGED; don\'t flag it again. Say: "{line}" Then wait for the caller. '
            f"{safety.NO_PROMISES}"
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
        # The safety step and the flag in the same reply, with nothing before them, and the
        # step said again last. end_call says it once more before any goodbye.
        conv.state.safety_repeat = safety.repeat_step(conv, wanted)
        safety.flag(conv, rep)
        return (
            f'FLAGGED. Say, with nothing before it: "{step} {safety.flagged_line(conv, rep)}" Then ask '
            "for nothing more; if they offer a name or number, call report_urgent with it. "
            f"{safety.NO_PROMISES}"
        )
    return (
        f"Say you're sorry about {safety.KIND_WORDS[wanted]}, then ask for "
        f"{safety.missing(rep) or 'nothing more'} and call report_urgent with what they say. Never "
        f"promise anyone will call or come.\n\n{safety.report_state(conv)}"
    )
