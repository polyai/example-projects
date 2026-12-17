from _gen import *  # <AUTO GENERATED>
from functions import appointments, checklists, confirm, connector_flows
from functions.handoff import cant_finish


@func_description(
    "The caller wants a document checklist by email (what to bring or send for a tax return, a business consult or a notice review), after a booking or on its own."
)
@func_parameter(
    "checklist",
    "'individual' (a tax return), 'business' or 'notice'. Empty if not clear; after a booking it is the booked meeting's.",
)
@func_parameter(
    "email",
    "The caller's email address written out as an address ('sam.rivera@example.com', with @ and dots, never 'at' or 'dot'). Empty if not given.",
)
def start_checklist(conv: Conversation, checklist: str, email: str):
    conv.write_metric("PRIMARY_INTENT", "CHECKLIST")
    off = connector_flows.gate(conv, "document_checklist")
    if off:
        return off
    req = checklists.request(conv)
    if req["sent"]:
        return "The checklist is already on its way; don't send it again. Ask if there's anything else."
    if conv.current_flow != "document_checklist":
        req = checklists.new_request()
        confirm.forget_readback(conv, checklists.KEY)
        booked = appointments.request(conv)
        if booked["booked"]:
            req["kind"] = appointments.checklist_for(booked)
    retry = checklists.take(conv, req, checklist, email, "send_document_checklist")
    conv.goto_flow("document_checklist")
    if retry:
        checklists.save(conv, req)
        if req["email_unclear"] >= checklists.MAX_UNCLEAR_EMAIL:
            return cant_finish(
                conv, "EMAIL_NOT_CAPTURED", "I couldn't take your email address"
            )
        return f"{retry}\n\n{checklists.state(conv, req)}"
    return checklists.next_step(conv, req)
