from _gen import *  # <AUTO GENERATED>
from functions import connector_flows, idnv, repair_orders


def status_entry(conv: Conversation, flow: Flow):
    """Entry gate: verify, then tell the caller about their order."""
    off = connector_flows.gate(conv, "repair_status")
    if off is not None:
        return off
    gate = idnv.require(conv, "repair_status")
    if gate:
        return gate
    conv.write_metric("REPAIR_STATUS_FLOW_INITIATED", write_once=True)
    flow.goto_step("Repair Status", "caller verified")
    order, note = repair_orders.pick(conv, conv.state.status_order or "")
    if not order:
        conv.exit_flow()
        return repair_orders.no_orders_text()
    conv.state.status_order = order["number"]
    conv.write_metric("REPAIR_STATUS_SHARED", order["state"])
    return f"{note}{repair_orders.status_text(conv, order)}"
