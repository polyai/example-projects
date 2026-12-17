from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.result_helpers import is_deflected_handoff, unwrap_tool_result
from functions.submit_large_party_inquiry import _submit_large_party_inquiry


@func_description(
    "Submit a large-party or private-dining inquiry for the events team to follow up. This is not a booking — never say the table is reserved or confirmed. Call only after customer_name_given and collect_phone_number have both finished, and you have the event date, time, party size, and a short description."
)
@func_parameter("event_date", "Event date as YYYY-MM-DD")
@func_parameter("event_time", "Event time as 24-hour HH:MM")
@func_parameter("party_size", "Number of guests")
@func_parameter(
    "event_description",
    "Short description of the event, e.g. birthday, corporate dinner, wedding",
)
@func_parameter(
    "email_address",
    'The email address alone (name@domain) if they gave one, or "-" if not',
)
@func_parameter("additional_notes", 'Any extra notes, or "-" if none')
@func_parameter(
    "caller_confirmed",
    "false until the caller says yes to this tool's inquiry readback; then true.",
)
@func_parameter(
    "caller_declined",
    "True only if the caller turned this tool's readback down (a no, or leave it); otherwise false.",
)
def handle_submit_large_party_inquiry(
    conv: Conversation,
    flow: Flow,
    event_date: str,
    event_time: str,
    party_size: int,
    event_description: str,
    email_address: str,
    additional_notes: str,
    caller_confirmed: bool,
    caller_declined: bool,
):
    off = connector_flows.switched_off(conv, "large_party")
    if off:
        conv.exit_flow()
        return off
    result = _submit_large_party_inquiry(
        conv,
        event_date,
        event_time,
        party_size,
        event_description,
        email_address,
        additional_notes,
        caller_confirmed,
        caller_declined,
    )
    if isinstance(result, dict):
        # `_submit_large_party_inquiry` only returns a "normal" result once
        # the inquiry succeeded. Failure paths return either an "error"
        # result (stay in flow, retry) or a raw transfer_call/do_handoff
        # dict (terminal — has a "handoff" key, not a "type" key).
        if result.get("type") in {"normal", "transfer"} or "handoff" in result:
            conv.exit_flow()
        elif is_deflected_handoff(result):
            # Nobody could take the call and nothing was sent. Given only the handoff line, the
            # model told the caller the details it had just taken were passed on.
            result["content"] = (
                "The inquiry was NOT submitted: the details have not been passed on to anyone, "
                f"and nobody will be in touch about it. {result['content']}"
            )
    return unwrap_tool_result(result)
