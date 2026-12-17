from _gen import *  # <AUTO GENERATED>
from functions import api_client, confirm, tickets
from functions.handoff import SUPPORT, cant_finish


@func_description(
    "Log a support ticket. Call it whenever the caller gives or corrects the problem, their name, account email or how urgent it is; it gives you the question, and logs the ticket when called again after a yes."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "account_email",
    "The email on their account written out as an address ('sam.rivera@example.com', with @ and dots, never 'at' or 'dot'). Empty if not given.",
)
@func_parameter(
    "issue", "The problem, briefly in the caller's words. Empty if unchanged."
)
@func_parameter(
    "urgency",
    "'urgent' if the product is down or they can't work at all (including can't log in), 'normal' for anything else. Empty if not clear yet.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def log_ticket(
    conv: Conversation,
    flow: Flow,
    name: str,
    account_email: str,
    issue: str,
    urgency: str,
    caller_confirmed: str,
):
    current = tickets.ticket(conv)
    if current["saved"]:
        return "This ticket is already logged; don't log it again. Ask if there's anything else."
    bad = tickets.bad_urgency(urgency)
    if bad:
        return bad
    retry = tickets.take(current, name, account_email, issue, urgency)
    tickets.save(conv, current)
    if retry:
        if current["email_unclear"] >= tickets.MAX_UNCLEAR_EMAIL:
            return cant_finish(
                conv,
                "TICKET_EMAIL_NOT_CAPTURED",
                "I couldn't take your email address",
                SUPPORT,
            )
        return f"{retry}\n\n{tickets.ticket_state(conv)}"

    gap = tickets.missing(current)
    if gap:
        return f"Saved so far. Ask for {gap}, then call log_ticket with it.\n\n{tickets.ticket_state(conv)}"

    q = tickets.question(current)
    fields = tickets.fields(current)
    if not confirm.readback_is_current(conv, tickets.READBACK_KEY, fields):
        changed, mode = confirm.readback_changes(conv, tickets.READBACK_KEY, fields)
        extra = changed.get("issue", "") if mode == "changes" else ""
        ask = confirm.ask_yes_no(q, f"the problem: {extra}" if extra else "")
        return f"NOT LOGGED YET. {ask} {tickets.ON_YES}\n\n{tickets.ticket_state(conv)}"
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(q, tickets.ON_YES, "log_ticket")

    record = {
        "name": current["name"],
        "email": current["email"],
        "issue": current["issue"],
        "urgency": current["urgency"],
    }
    try:
        ref = api_client.create_ticket(conv, record)
    except Exception:
        conv.log.error("create_ticket failed", exc_info=True)
        return cant_finish(conv, "API_ERROR", "I couldn't log that just now", SUPPORT)
    current["saved"] = ref
    tickets.save(conv, current)
    confirm.forget_readback(conv, tickets.READBACK_KEY)
    conv.write_metric("TICKET_LOGGED", current["urgency"])
    conv.exit_flow()
    flagged = " and marked urgent" if current["urgency"] == "urgent" else ""
    said = f"Your ticket is logged{flagged}. The reference is {tickets.say_reference(ref)}."
    return (
        f'LOGGED: Say: "{said}" Then ask if there\'s anything else. Give no technical advice, '
        "and never promise a fix, a reply time or a call back."
    )
