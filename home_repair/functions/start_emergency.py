from _gen import *  # <AUTO GENERATED>
from functions import urgent, visits


@func_description(
    "Danger at the home now: a gas smell (rotten eggs), a carbon-monoxide alarm, sparks, a burning smell from wiring, a hot or buzzing panel or outlet, an exposed live wire, a burst pipe or flooding, or sewage coming up. Call it at once, before you say anything else; it gives you the safety step to say first."
)
@func_parameter(
    "kind",
    "One of: gas_smell, co_alarm, electrical (sparks, burning smell, hot panel or outlet, exposed wire), flooding (burst pipe, water spreading or through a ceiling, a water heater pouring water), sewage_backup.",
)
def start_emergency(conv: Conversation, kind: str):
    wanted = urgent.kind_of(kind)
    if wanted not in urgent.HAZARDS:
        return (
            f"kind must be one of {', '.join(urgent.HAZARDS)}. Call start_emergency again at "
            "once with the one that fits, before you say anything; for any smell of gas or a "
            "carbon-monoxide alarm, use gas_smell or co_alarm."
        )
    conv.write_metric("PRIMARY_INTENT", "URGENT_REPORT")
    rep = urgent.report(conv)
    if rep and rep["flagged"] and rep["kind"] in urgent.HAZARDS:
        conv.goto_flow("urgent_report")
        follow = urgent.FOLLOW_UP["gas" if rep["kind"] in urgent.GAS_KINDS else "other"]
        return (
            f'ALREADY FLAGGED: don\'t flag it again. Say: "{follow}" {urgent.NO_PROMISES}\n\n'
            f"{urgent.report_state(conv)}"
        )
    rep = urgent.new_report(wanted)
    req = visits.request(conv)
    rep["name"], rep["address"] = req["name"], req["address"]
    rep["phone"], rep["phone_from_caller_id"] = (
        req["phone"],
        req["phone_from_caller_id"],
    )
    rep["details"] = req["problem"]
    urgent.save(conv, rep)
    conv.write_metric("SAFETY_HAZARD", wanted)
    conv.goto_flow("urgent_report")
    return (
        f"SAFETY STEP FIRST. {urgent.first_reply(conv, wanted)} {urgent.NO_PROMISES}\n\n"
        f"{urgent.report_state(conv)}"
    )
