from _gen import *  # <AUTO GENERATED>
from functions import api_client, billing, outages, tickets
from functions.handoff import required_transfer as transfer

FAILED_LINE = (
    "I'm sorry, I couldn't log that report. I'll put you through to our faults team so they can "
    "take it. One moment, please."
)


@func_description(
    "Log a fault report once check_outage found no known outage: returns the readback, then logs it on a yes."
)
@func_parameter(
    "postcode",
    "ZIP code or postcode where the problem is, in digits and letters (07030).",
)
@func_parameter(
    "street_address", "Street address where the problem is, as said, or empty."
)
@func_parameter(
    "problem", "What's happening, in a few of the caller's words, or empty."
)
@func_parameter("full_name", "The caller's full name, or empty.")
@func_parameter(
    "callback_number",
    "Number to call back in digits (start with + if the caller gives a country code), 'calling number' for the number they're calling from, or empty.",
)
@func_parameter(
    "caller_confirmed",
    "'true' only if the caller's latest reply agreed to this tool's readback question; otherwise 'false'.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Just a moment while I log that.", 3), ("Nearly there.", 3)],
)
def report_fault(
    conv: Conversation,
    flow: Flow,
    postcode: str,
    street_address: str,
    problem: str,
    full_name: str,
    callback_number: str,
    caller_confirmed: str,
):
    if tickets.already_sent(conv, outages.KEY):
        return "ALREADY REPORTED: the fault is logged; don't log it again."
    area = api_client.area_key(postcode)
    if not area or area != outages.checked_area(conv):
        return "NOT CHECKED: call check_outage with the ZIP code first."
    if conv.state.known_outage:
        return "KNOWN OUTAGE: there's nothing to report. Follow check_outage's last result."

    name = conv.state.outage_service or ""
    missing = [
        (not str(problem or "").strip(), 'Ask: "What\'s happening?"'),
        (not str(street_address or "").strip(), 'Ask: "What\'s the street address?"'),
        (not str(full_name or "").strip(), 'Ask: "And your full name?"'),
    ]
    for gap, ask in missing:
        if gap:
            return ask
    digits, spoken = tickets.callback_number(conv, callback_number)
    if not digits:
        return (
            "Ask: \"What's the best number to call you back on?\" If they say the number they're "
            "calling from, pass callback_number 'calling number'."
        )

    fields = {
        "service": name,
        "postcode": str(postcode).strip().upper(),
        "street": str(street_address).strip(),
        "problem": str(problem).strip(),
        "name": str(full_name).strip(),
        "callback": digits,
    }
    if not tickets.agreed(conv, outages.KEY, fields, caller_confirmed):
        sentence = outages.readback_sentence(
            name, fields["street"], fields["postcode"], fields["problem"], spoken
        )
        return tickets.readback(conv, outages.KEY, fields, sentence, outages.QUESTION)

    try:
        result = api_client.report_fault(conv, fields)
    except Exception:
        conv.log.warning("report_fault: the system did not take the report")
        conv.write_metric("FAULT_REPORT_FAILED")
        return transfer(conv, "FAULT_REPORT", FAILED_LINE)
    tickets.done(conv, outages.KEY)
    conv.write_metric("FAULT_REPORTED", name or "unknown")
    conv.exit_flow()
    line = (
        f"That's reported, and your reference is {billing.say_digits(result['reference'])}. Our "
        "faults team will be in touch on that number. Is there anything else I can help with?"
    )
    return f'REPORTED. Say: "{line}" Then wait for their answer.'
