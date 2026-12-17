from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, safety
from functions.handoff import required_handoff

OFFER_TEAM = (
    "Then offer once to put them through to our team now. If they want that, hand the call "
    "off. If they don't, ask for nothing more."
)


@func_description(
    "Something urgent: new or changed wiring instructions, money already wired after such a message, or anyone hurt or threatened, or a break-in or damage at a home right now. Call it at once, before you say anything: it gives the safety step and flags it for the team. A request for an access code, a seller's details or a change of role, with nothing about money or danger, is reason 'not_urgent'."
)
@func_parameter(
    "reason",
    "One of: wire_fraud (new or changed wiring instructions, no money sent yet), wire_sent (they say they already sent or wired money), danger (anyone hurt or threatened, or a break-in or damage at a home right now), not_urgent (only a request for a lockbox, door or access code, a seller's details or lowest price, or a change of role; nothing about money or danger).",
)
@func_parameter("details", "What happened, briefly, in the caller's words.")
def start_urgent(conv: Conversation, reason: str, details: str):
    wanted = safety.norm_kind(reason)
    if not wanted:
        return (
            "reason must be one of: wire_fraud, wire_sent, danger, not_urgent. Pick the one that "
            "fits what the caller said, then call start_urgent again at once."
        )
    if wanted == "not_urgent":
        return (
            "NOT URGENT: nothing here is about wiring money or danger, so nothing was flagged. "
            "Refuse the access code or the seller's details in one short sentence. If they asked "
            "whether you're a person, say you're the virtual assistant. Then help with anything "
            "else they want, such as a showing (start_buyer)."
        )
    conv.write_metric("PRIMARY_INTENT", "URGENT_REPORT")
    if not connector_flows.flow_enabled(conv, "urgent_report"):
        # Switched off: the safety step still comes first, then straight to the team.
        conv.state.safety_repeat = safety.repeat(conv, wanted)
        conv.write_metric("CONNECTOR_FLOW_OFF", "urgent_report")
        _, line = connector_flows.SWITCHED_OFF["urgent_report"]
        return required_handoff(conv, "URGENT", f"{safety.step(conv, wanted)} {line}")
    rep = safety.report(conv)
    if rep and rep["flagged"]:
        conv.goto_flow("urgent_report")
        if wanted == "wire_sent" and rep["kind"] == "wire_fraud":
            # They've now said the money already went: the bank step comes first.
            rep["kind"] = "wire_sent"
            safety.save(conv, rep)
            conv.state.safety_repeat = safety.repeat(conv, "wire_sent")
            return (
                "FLAGGED: updated to money already wired. Say: "
                f'"{safety.step(conv, "wire_sent")} I\'ve added that to the urgent flag." Then '
                f"ask if there's anything else. {safety.NO_PROMISES}"
            )
        return (
            "ALREADY FLAGGED: don't flag it again. Say: \"This is already flagged as urgent. "
            f"{safety.repeat(conv, rep['kind'])}\" Then ask if there's anything else. "
            f"{safety.NO_PROMISES}"
        )
    rep = safety.new_report(wanted)
    rep["details"] = " ".join(str(details or "").split())
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if calling:
        rep["phone"], rep["phone_from_caller_id"] = calling, True
    safety.save(conv, rep)
    conv.goto_flow("urgent_report")
    # The safety step and the flag go back as the line to say first; the report's flagged state
    # stops it being given twice. end_call says the step again before any goodbye.
    conv.state.safety_repeat = safety.repeat(conv, wanted)
    safety.flag(conv, rep)
    return (
        "FLAGGED for the team. Say this first, before anything else: "
        f'"{safety.step(conv, wanted)} {safety.flagged_line(rep)}" {OFFER_TEAM} If they offer '
        "a name or number, call report_urgent with it. Never confirm, change or read out any "
        f"wiring instructions. {safety.NO_PROMISES}"
    )
