from _gen import *  # <AUTO GENERATED>
from functions import api_client, billing, idnv, moves, tickets
from functions.handoff import required_transfer as transfer

FAILED_LINE = (
    "I'm sorry, I couldn't put that move through. I'll put you through to a colleague who can "
    "sort it out. One moment, please."
)


@func_description(
    "Set up the caller's home move: call with the details as they give them; it returns the readback, then sends it on a yes."
)
@func_parameter(
    "move_out_date",
    "The move-out day as YYYY-MM-DD, worked out from the date guide (past days included), or empty.",
)
@func_parameter(
    "new_address",
    "The new street address as said, 'none' if they have none yet, or empty.",
)
@func_parameter(
    "new_postcode", "The new address's ZIP code or postcode as said, or empty."
)
@func_parameter(
    "service_at_new_address",
    "yes=wants us to supply the new address, no=doesn't, empty=not said. Only yes or no.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to this tool's readback question; otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[
        ("Just a moment while I put that through.", 3),
        ("Nearly there.", 3),
    ],
)
def request_move(
    conv: Conversation,
    flow: Flow,
    move_out_date: str,
    new_address: str,
    new_postcode: str,
    service_at_new_address: str,
    caller_confirmed: str,
):
    if not idnv.is_verified(conv, idnv.STRICT):
        return billing.gate(conv, "moving_home")
    if tickets.already_sent(conv, moves.KEY):
        return "ALREADY SENT: the move is with the team; don't send it again."

    service = str(service_at_new_address or "").strip().lower()
    if service and service not in ("yes", "no"):
        return (
            "NOT SAVED: service_at_new_address must be yes, no or empty. Ask whether they'd like "
            "us to supply the new address if it isn't clear, then call again."
        )
    move = dict(conv.state.move) if isinstance(conv.state.move, dict) else {}
    for key, value in (
        ("address", new_address),
        ("postcode", new_postcode),
        ("service", service),
    ):
        if str(value or "").strip():
            move[key] = str(value).strip()
    conv.state.move = move
    if str(move_out_date or "").strip():
        iso, problem = moves.date_problem(conv, move_out_date)
        if problem:
            return problem
        move["date"] = iso
        conv.state.move = move

    iso = move.get("date", "")
    if not iso:
        return f'Ask: "{moves.ASK}"'
    address = move.get("address", "")
    if address.lower() == "none":
        address = ""
    if not move.get("address"):
        return 'Ask: "And what\'s the new address?"'
    if address and not move.get("postcode"):
        return f'Ask: "And the {billing.postcode_label(conv)} there?"'
    service = move.get("service", "")
    if service not in ("yes", "no"):
        return 'Ask: "Would you like us to supply your new address too?"'

    fields = {
        "date": iso,
        "address": address,
        "postcode": move.get("postcode", "") if address else "",
        "service": service == "yes",
    }
    if not tickets.agreed(conv, moves.KEY, fields, caller_confirmed):
        sentence = moves.readback_sentence(
            conv, iso, address, fields["postcode"], fields["service"]
        )
        return tickets.readback(conv, moves.KEY, fields, sentence, moves.QUESTION)

    customer = idnv.customer(conv) or {}
    try:
        result = api_client.request_move(conv, customer.get("id", ""), fields)
    except Exception:
        conv.log.warning("request_move: the system did not take the move")
        conv.write_metric("MOVE_FAILED")
        return transfer(conv, "MOVING_HOME", FAILED_LINE)
    tickets.done(conv, moves.KEY)
    conv.write_metric("MOVE_REQUESTED")
    conv.exit_flow()
    line = (
        "That's all sent through to the team, and your reference is "
        f"{billing.say_digits(result['reference'])}. They'll be in touch if they need anything "
        "else. Is there anything else I can help with?"
    )
    return f'SENT. Say: "{line}" Then wait for their answer.'
