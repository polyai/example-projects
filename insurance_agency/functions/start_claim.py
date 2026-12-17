from _gen import *  # <AUTO GENERATED>
from functions import api_client, claims, confirm, connector_flows


@func_description(
    "The caller wants to report damage, a loss, an accident, a theft or a break-in (a new claim). Call it as soon as they've said what happened, and again if what happened changes. Not for a question about whether something is covered: that's start_message, coverage_question."
)
@func_parameter(
    "loss_type",
    "One of: auto_accident (any crash with a vehicle, animal or object), auto_theft_vandalism (the car or anything in it stolen, a break-in, a smashed window with something taken, keying or other vandalism), auto_glass (glass damage only, nothing stolen), auto_other, home_water, home_fire_smoke, home_storm, home_theft, home_other. Empty if they haven't said what happened.",
)
@func_parameter("what_happened", "What happened, briefly, in the caller's words.")
@func_parameter(
    "anyone_hurt",
    "'true' if anyone was hurt, 'false' if nobody was, empty if not said.",
)
@func_parameter(
    "still_happening",
    "'true' if the damage is still happening (water still coming in, a fire still burning), 'false' if it has stopped, empty if not said.",
)
def start_claim(
    conv: Conversation,
    loss_type: str,
    what_happened: str,
    anyone_hurt: str,
    still_happening: str,
):
    conv.write_metric("PRIMARY_INTENT", "REPORT_CLAIM")
    before = claims.claim(conv)
    if before["reference"]:
        before = claims.new_claim()
    hurt = claims.tri(anyone_hurt)
    ongoing = claims.tri(still_happening)
    hurt = before["anyone_hurt"] if hurt is None else hurt
    ongoing = before["still_happening"] if ongoing is None else ongoing
    if hurt is not True and ongoing is not True:
        conv.state.safety_line = (
            ""  # nobody hurt and nothing ongoing: no safety line at goodbye
        )
    off = connector_flows.gate(
        conv, "report_claim"
    )  # switched off: the claims team, at once
    if off:
        return off
    c = claims.claim(conv)
    if c["reference"]:
        c = claims.new_claim()  # a second claim in the same call starts fresh
    lt = str(loss_type or "").strip().lower()
    if lt and lt not in claims.LOSS_TYPES:
        return f"Unknown loss_type. Call start_claim again with one of: {', '.join(claims.LOSS_TYPES)}."
    if lt and lt != c["loss_type"]:
        if c["loss_type"] and claims.kind(lt) != claims.kind(c["loss_type"]):
            c["policy_number"] = (
                ""  # a car loss and a home loss go on different policies
            )
        c["loss_type"] = lt
    text = " ".join(str(what_happened or "").split())
    if text:
        c["what_happened"] = text
    for key, value in (
        ("anyone_hurt", anyone_hurt),
        ("still_happening", still_happening),
    ):
        said = claims.tri(value)
        if said is not None:
            c[key] = said
    claims.save(conv, c)

    if not c["loss_type"]:
        return (
            "Ask what happened, briefly and kindly, then call start_claim again with it. Ask "
            "nothing about the policy yet."
        )
    if c["loss_type"] in claims.ASK_HURT and c["anyone_hurt"] is None:
        return (
            "If the caller hasn't told you what happened yet, ask what happened and whether "
            "anyone was hurt, in one short question; otherwise acknowledge it in a few words and "
            "ask only whether anyone was hurt. Then call start_claim again with the answer. Ask "
            "nothing about the policy yet."
        )
    gate = claims.gate(conv)
    if gate:
        return (
            gate
            if isinstance(gate, dict)
            else f"Acknowledge what happened in a few words. {gate}"
        )
    if conv.current_flow == "report_claim" and c["policy_number"]:
        return _changed_in_flow(conv, c)
    conv.goto_flow("report_claim")
    return "Carry on with the claim report."


def _changed_in_flow(conv, c: dict):
    """What happened changed during the report: stay in the flow, keep everything else, and
    ask about only what changed."""
    holder = claims.policyholder(conv) or {}
    policy = claims.matching_policy(
        conv, c, api_client.household_policies(conv, holder)
    )
    if policy is None:
        conv.exit_flow()
        return (
            f"NO POLICY OF THIS KIND: the caller has no {claims.kind(c['loss_type'])} policy with "
            "us. Tell them you can't report that claim on their policy, and offer to take a "
            "message for our team (start_message, topic 'other'). Never say what any policy covers."
        )
    c["policy_number"] = policy["policy_number"]
    claims.save(conv, c)
    _field, ask = claims.next_ask(c)
    if ask:
        return f"{ask} Then call update_claim with the answer.\n\n{claims.claim_state(conv)}"
    changed, mode = confirm.readback_changes(conv, claims.KEY, claims.fields(conv, c))
    if mode == "none":
        return f"Nothing the caller hears has changed.\n\n{claims.claim_state(conv)}"
    only = list(changed) if mode == "changes" else None
    return confirm.ask(claims.question(conv, c, only), claims.ON_YES)
