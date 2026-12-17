from _gen import *  # <AUTO GENERATED>
from functions import api_client, claims


def claim_entry(conv: Conversation, flow: Flow):
    """Entry gate: claims switched off transfer; unverified callers go to verify_caller and come
    back here. Then the claim goes on the caller's policy for this kind of loss (car or home)."""
    gate = claims.gate(conv)
    if gate:
        return gate

    c = claims.claim(conv)
    holder = claims.policyholder(conv) or {}
    household = api_client.household_policies(conv, holder)
    policy = claims.matching_policy(conv, c, household)
    if policy is None:
        have = sorted({p["policy_type"] for p in household}) or ["no"]
        conv.exit_flow()
        return (
            f"NO MATCHING POLICY: this is a {claims.kind(c['loss_type'])} loss, but the caller "
            f"has only a {' and '.join(have)} policy with us. Tell them you can't report a "
            f"{claims.kind(c['loss_type'])} claim on their {' and '.join(have)} policy, and offer "
            "to take a message for our team (start_message, topic 'other'). Never say what any "
            "policy covers."
        )
    c["policy_number"] = policy["policy_number"]
    if not c["callback"]:
        c["callback"] = holder.get("phone", "")
    claims.save(conv, c)
    conv.write_metric("CLAIM_FLOW_INITIATED", write_once=True)
    flow.goto_step("Report Claim", "caller verified")
    _field, ask = claims.next_ask(c)
    return (
        f"The claim goes on their {claims.kind(c['loss_type'])} policy. If the caller has already "
        "said when or where it happened, whether there's a police report, the other driver's "
        "details or whether the car can be driven or the home lived in tonight, call update_claim "
        f"with all of it now; otherwise: {ask}\n\n{claims.claim_state(conv)}"
    )
