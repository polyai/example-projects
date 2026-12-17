from _gen import *  # <AUTO GENERATED>
from functions import appointments, cars, connector_flows, dates, policy


@func_description(
    "The caller wants a test drive or a trade-in appraisal. Call it as soon as that's clear, and again if they switch to another car or add a trade-in; it keeps the day, name and number already given."
)
@func_parameter(
    "appointment_type",
    "test_drive (driving a car on the lot) or trade_in_appraisal (valuing the car they'd trade in). Empty to keep the visit already started.",
)
@func_parameter(
    "stock_number",
    "The stock number of the car to test-drive, digits only. Empty if not said.",
)
@func_parameter(
    "trade_in_vehicle",
    "The car they want to trade in, as they described it (year, make, model, miles). Empty if none.",
)
def start_appointment(
    conv: Conversation, appointment_type: str, stock_number: str, trade_in_vehicle: str
):
    gate = connector_flows.gate(conv, "book_appointment")
    if gate:
        return gate
    appt = appointments.request(conv)
    if appt["ref"]:
        conv.goto_flow("book_appointment")
        return (
            f"It's already booked ({appt['ref']}); don't book it again. For another visit, the "
            "sales team can help: offer to take a message (start_message). Ask if there's anything "
            "else."
        )
    kind = appointments.type_key(appointment_type)
    if not kind and not dates.blank(appointment_type):
        return (
            "appointment_type must be test_drive or trade_in_appraisal. Call start_appointment "
            "again with one of those."
        )
    kind = kind or appt["kind"] or "test_drive"
    trade = " ".join(str(trade_in_vehicle or "").split())
    if not dates.blank(trade):
        appt["trade_in"] = trade
    if cars.digits(stock_number) and not cars.heard(conv, cars.digits(stock_number)):
        # The caller hears the car's status from search_inventory first (available today, never
        # held without a deposit; or sale pending, with alternatives).
        appointments.save(conv, appt)
        return (
            f"Call search_inventory with stock_number='{cars.digits(stock_number)}' first and say "
            "what it returns; then call start_appointment again if the car is available."
        )
    if cars.digits(stock_number):
        car = cars.find(conv, stock_number)
        if car is None:
            appointments.save(conv, appt)
            return (
                f"No car has stock number {cars.digits(stock_number)}. Ask the caller to check it, "
                "or call search_inventory with the kind of car and budget."
            )
        if car["status"] != "available":
            appointments.save(conv, appt)
            return f"{cars.not_available(conv, car)} Book nothing for {cars.say_stock(car)}."
        appt["stock"] = car["stock"]
        kind = "test_drive"
    appt["kind"] = kind
    appointments.save(conv, appt)
    conv.write_metric("PRIMARY_INTENT", kind.upper())
    conv.goto_flow("book_appointment")
    if kind == "trade_in_appraisal":
        lead = "Never give a value or a range for their car."
    else:
        lead = "The trade-in appraisal can share the visit." if appt["trade_in"] else ""
    ahead = policy.booking_horizon_days(conv)
    lead = f"{lead} Visits can be booked up to {ahead} days ahead.".strip()
    if appt["offered"]:
        # A switch of car or an added trade-in mid-booking: keep the time, name and number.
        return f"{lead} {appointments.next_or_question(conv, appt)}".strip()
    gap = appointments.missing(conv, appt)
    return (
        f"{lead} Ask for {gap}, unless the caller has already said it; if they have, call the "
        f"matching tool with it now.\n\n{appointments.state(conv)}"
    ).strip()
