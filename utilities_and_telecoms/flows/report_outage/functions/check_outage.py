from _gen import *  # <AUTO GENERATED>
from functions import billing, outages
from functions.handoff import required_transfer as transfer

API_ERROR_LINE = (
    "I'm sorry, I can't check outages right now, so I'll put you through to our faults team. "
    "One moment, please."
)


@func_description(
    "Check for a known outage in the caller's area. Call it before taking any fault report, and again if the ZIP code or service changes."
)
@func_parameter(
    "postcode",
    "ZIP code or postcode where the problem is, in digits and letters (07030, SW1A 1AA).",
)
@func_parameter(
    "service",
    "What isn't working, exactly one of: power, gas, water, broadband, phone line, mobile; or empty if not said.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me check that for you.", 3), ("Still checking.", 3)],
)
def check_outage(conv: Conversation, flow: Flow, postcode: str, service: str):
    label = billing.postcode_label(conv)
    if outages.service_name(service) is None:
        return outages.NOT_A_SERVICE
    try:
        area, outage = outages.known(conv, postcode, service)
    except Exception:
        conv.log.warning("check_outage: outage lookup failed")
        return transfer(conv, "FAULT_REPORT", API_ERROR_LINE)
    if not area:
        return f'NOT CHECKED: that isn\'t a full {label}. Ask: "Sorry, could you say the {label} again?"'
    conv.write_metric("OUTAGE_CHECKED", "known" if outage else "none")
    if outage:
        conv.state.known_outage = True
        return (
            f"KNOWN OUTAGE: a {outage['service']} outage in that area, expected back "
            f"{outage['restore']}. Tell the caller in a sentence, say the team is already on it so "
            "there's no need to report it, and ask if there's anything else. Someone there relies "
            "on medical equipment that needs power → hand the call off."
        )
    conv.state.known_outage = False
    return (
        "NO KNOWN OUTAGE in that area. Say so in a sentence, then take a fault report: what's "
        "happening (if you don't know yet), the street address, their full name and the best "
        "number to call them back on, one at a time. Then call report_fault."
    )
