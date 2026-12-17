from _gen import *  # <AUTO GENERATED>
from functions import api_client, handoff, quotes

UTTERANCE = (
    "Thanks{name}. I'll put you through to one of our licensed agents now, and they'll have your "
    "details. One moment, please."
)


@func_description(
    "Put the caller through to a licensed agent with a summary of the quote request. Call it when the latest tool response says to connect them."
)
def connect_to_agent(conv: Conversation, flow: Flow):
    req = quotes.request(conv)
    if req["transferred"]:
        return "They're already being put through."
    if (
        quotes.missing(conv, req)
        or quotes.blocked(conv, req)
        or quotes.wants_callback(conv, req)
        or req["consent"] is False
    ):
        return quotes.offer_next(conv, req)

    summary = quotes.summary(conv, req)
    try:
        api_client.save_lead(
            conv,
            {
                "kind": "transfer",
                "line": req["line"],
                "name": req["name"],
                "phone": req["phone"],
                "consent_to_contact": bool(req["consent"]),
                "summary": summary,
            },
        )
    except Exception:
        conv.log.error("save_lead failed", exc_info=True)
    conv.state.handoff_summary = summary
    conv.write_metric("QUOTE_TRANSFER", req["line"])
    first = (req["name"].split() or [""])[0]
    result = handoff.required_handoff(
        conv,
        "QUALIFIED_LEAD",
        UTTERANCE.format(name=f", {first}" if first else ""),
        "LICENSED_AGENTS",
    )
    if result in (handoff.NO_NUMBER, handoff.NO_NUMBER_NO_MESSAGE):
        # Nobody to put them through to: book a licensed agent's callback instead.
        req["call_later"] = True
        return quotes.offer_next(conv, req)
    req["transferred"] = True
    quotes.save(conv, req)
    conv.exit_flow()
    return result
