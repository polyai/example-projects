from _gen import *  # <AUTO GENERATED>
from functions import api_client, claims, confirm, dates, idnv


@func_description(
    "Report the claim the caller heard in the claim question, once they've agreed to it. Also call it when they give a different number to reach them."
)
@func_parameter(
    "callback_number",
    "A different number to reach them that the caller gave, as digits, e.g. '6145550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if they gave none.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. A yes, or an acknowledgement in answer to it ('okay', 'sure', 'go ahead'), is agreement. A correction, a question or silence is not: 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Saving your report now.", 3), ("Nearly done.", 3)],
)
def confirm_claim(
    conv: Conversation, flow: Flow, callback_number: str, caller_confirmed: str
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
    _field, ask = claims.next_ask(c)
    if ask or not c["policy_number"]:
        return f"Not ready to report: {ask} Then call update_claim.\n\n{claims.claim_state(conv)}"

    if str(callback_number or "").strip() and not dates.blank(callback_number):
        digits = idnv.read_phone(conv, callback_number)
        if idnv.is_valid_phone(digits):
            if digits != c["callback"]:
                c["callback"], c["callback_given"] = digits, True
        else:
            c["callback_unclear"] += 1
            claims.save(conv, c)
            if c["callback_unclear"] < claims.MAX_UNCLEAR_PHONE:
                return (
                    f"NOT A FULL NUMBER (attempt {c['callback_unclear']} of "
                    f"{claims.MAX_UNCLEAR_PHONE}): ask for the full number, starting with the "
                    "area code. Then call confirm_claim again with whatever they say, even if "
                    f"it's the same.\n\n{claims.claim_state(conv)}"
                )
            # The last attempt: keep the number on the policy and carry on with the question.
    claims.save(conv, c)

    fields = claims.fields(conv, c)
    if not confirm.readback_is_current(conv, claims.KEY, fields):
        changed, mode = confirm.readback_changes(conv, claims.KEY, fields)
        only = list(changed) if mode == "changes" else None
        return confirm.ask(claims.question(conv, c, only), claims.ON_YES)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask(claims.question(conv, c), claims.ON_YES)

    try:
        saved = api_client.save_claim(
            conv,
            {
                "policy_number": c["policy_number"],
                "loss_type": c["loss_type"],
                "what_happened": c["what_happened"],
                "loss_date": c["loss_date"],
                "loss_time": c["loss_time"],
                "location": c["location"],
                "anyone_hurt": c["anyone_hurt"],
                "police_report": c["police_report"],
                "other_driver": c["other_driver"],
                "usable_tonight": c["usable_tonight"],
                "urgent": claims.is_urgent(c),
                "callback": c["callback"],
                "connected": claims.CONNECTED,
            },
        )
    except Exception:
        conv.log.error("save_claim failed", exc_info=True)
        return (
            "The report couldn't be saved. Say sorry, and offer to take a message for our team "
            "(start_message, topic 'other')."
        )
    c["reference"] = saved["reference"]
    claims.save(conv, c)
    confirm.forget_readback(conv, claims.KEY)
    conv.write_metric("CLAIM_REPORTED", c["loss_type"])
    if claims.is_urgent(c):
        conv.write_metric("CLAIM_URGENT")
    line = claims.done_line(conv, c)
    conv.exit_flow()
    return (
        f'REPORTED: the claim. Say: "{line}" Then ask if there\'s anything else. Never say what '
        "is covered, and never say anyone was alerted, is on the way or will call tonight."
    )
