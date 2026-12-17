from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, follow_ups


@func_description(
    "Save the details for a licensed agent to get in touch later, and save the follow-up once the caller agrees to the question this tool speaks. Call it whenever they give or change a detail."
)
@func_parameter(
    "line",
    "One of: auto, home, renters, life, business, other. Empty if not given or unchanged.",
)
@func_parameter(
    "contact_when",
    "When they'd like to be contacted, as a phrase that reads after 'a licensed agent will get in touch', e.g. 'around March', 'a month before your renewal', 'next week'. Empty if not given or unchanged.",
)
@func_parameter(
    "name", "The caller's name as they said it. Empty if not given or unchanged."
)
@func_parameter(
    "phone_number",
    "The best number to reach them, as they said it. Empty if not given, unchanged, or if they said the number they're calling from. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "consent_to_contact",
    "'yes' if they agreed that a licensed agent may call or text them; 'no' if they refused. Empty if not asked yet.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to the readback question this tool returned. A yes, or an acknowledgement in answer to it ('okay', 'sure', 'go ahead'), is agreement. A correction, a question or silence is not: 'false'.",
)
def save_follow_up(
    conv: Conversation,
    flow: Flow,
    line: str,
    contact_when: str,
    name: str,
    phone_number: str,
    consent_to_contact: str,
    caller_confirmed: str,
):
    f = follow_ups.follow_up(conv)
    if f["saved"]:
        return "The follow-up is already saved; don't save it again. Ask if there's anything else."
    retry = follow_ups.take(
        conv, f, line, contact_when, name, phone_number, consent_to_contact
    )
    follow_ups.save(conv, f)
    if retry and f["phone_unclear"] < follow_ups.MAX_UNCLEAR_PHONE:
        return f"{retry}\n\n{follow_ups.follow_up_state(conv)}"
    gap = follow_ups.missing(f)
    if gap:
        return (
            f"Saved. Still needed: {gap}. If the caller has already said it, call save_follow_up "
            f"with it now; otherwise ask for it.\n\n{follow_ups.follow_up_state(conv)}"
        )
    if f["consent"] is False:
        conv.exit_flow()
        return (
            "They haven't agreed to be contacted, so nothing is saved. Don't push; ask if there's "
            "anything else."
        )

    fields = follow_ups.fields(f)
    question = follow_ups.question(f)
    if not confirm.readback_is_current(conv, follow_ups.KEY, fields):
        confirm.readback_changes(conv, follow_ups.KEY, fields)
        return confirm.ask(question, follow_ups.ON_YES)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask(question, follow_ups.ON_YES)

    try:
        api_client.save_lead(
            conv,
            {
                "kind": "follow_up",
                "line": f["line"],
                "contact_when": f["when"],
                "name": f["name"],
                "phone": f["phone"],
                "consent_to_contact": True,
            },
        )
    except Exception:
        conv.log.error("save_follow_up failed", exc_info=True)
        return (
            "The follow-up couldn't be saved. Say sorry, and offer to take a message for our "
            "licensed agents instead (start_message, topic 'quote_follow_up')."
        )
    f["saved"] = True
    follow_ups.save(conv, f)
    confirm.forget_readback(conv, follow_ups.KEY)
    conv.write_metric("FOLLOW_UP_SAVED", f["line"])
    when = f["when"]
    line_said = f"That's noted. A licensed agent will get in touch {when} about your {follow_ups.label(f)}."
    conv.exit_flow()
    return (
        f'SAVED: the follow-up. Say: "{line_said}" Then ask if there\'s anything else. Never give '
        "a price."
    )
