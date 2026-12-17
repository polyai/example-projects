from _gen import *  # <AUTO GENERATED>
from functions import api_client, checklists, confirm
from functions.handoff import cant_finish


@func_description(
    "Email the caller the document checklist. Call it whenever they give or correct which checklist or their email address; it gives you the question, and sends the checklist when called again after a yes."
)
@func_parameter(
    "checklist", "'individual', 'business' or 'notice'. Empty if unchanged."
)
@func_parameter(
    "email",
    "The caller's email address written out as an address ('sam.rivera@example.com', with @ and dots, never 'at' or 'dot'). Empty if unchanged or not given.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
def send_document_checklist(
    conv: Conversation, flow: Flow, checklist: str, email: str, caller_confirmed: str
):
    req = checklists.request(conv)
    if req["sent"]:
        return "The checklist is already on its way; don't send it again. Ask if there's anything else."
    retry = checklists.take(conv, req, checklist, email, "send_document_checklist")
    if retry:
        checklists.save(conv, req)
        if req["email_unclear"] >= checklists.MAX_UNCLEAR_EMAIL:
            return cant_finish(
                conv, "EMAIL_NOT_CAPTURED", "I couldn't take your email address"
            )
        return f"{retry}\n\n{checklists.state(conv, req)}"
    fields = [("kind", req["kind"]), ("email", req["email"])]
    if checklists.missing(req) or not confirm.readback_is_current(
        conv, checklists.KEY, fields
    ):
        return checklists.next_step(conv, req)
    q = checklists.question(req)
    if not confirm.is_true(caller_confirmed):
        return confirm.ask_again(conv, q, checklists.ON_YES)
    try:
        api_client.send_checklist(
            conv, req["email"], req["kind"], checklists.body(conv, req)
        )
    except Exception:
        conv.log.error("send_checklist failed", exc_info=True)
        return cant_finish(conv, "API_ERROR", "I couldn't send that just now")
    req["sent"] = True
    checklists.save(conv, req)
    confirm.forget_readback(conv, checklists.KEY)
    conv.write_metric("CHECKLIST_SENT", req["kind"])
    conv.exit_flow()
    done = f"Done, the {checklists.KINDS[req['kind']]} checklist is on its way."
    return (
        f'SENT: the checklist is emailed. Say: "{done}" Then ask if there\'s anything else. '
        "Don't offer it again."
    )
