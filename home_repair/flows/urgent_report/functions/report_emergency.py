from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, dates, idnv, urgent, visits


def _flag(conv, rep: dict) -> None:
    try:
        api_client.flag_urgent(
            conv,
            {k: rep[k] for k in ("kind", "name", "address", "phone", "details")},
        )
    except Exception:
        # Never stop at a failed flag: the caller still gets the safety line.
        conv.log.error("flag_urgent failed", exc_info=True)
    rep["flagged"] = {k: rep[k] for k in ("name", "address", "phone")}
    urgent.save(conv, rep)
    conv.write_metric("URGENT_FLAGGED", rep["kind"])


def _flagged_line(rep: dict, updated: bool) -> str:
    said = "I've updated your urgent flag" if updated else urgent.FLAGGED[:-1]
    if rep["phone"] and not rep["phone_from_caller_id"]:
        said += f", with the number {idnv.spell_phone(rep['phone'])}"
    said += "."
    if urgent.PAGING_CONNECTED:
        said += " The on-call technician has been paged."
    return said


def _back_to_booking(conv, rep: dict, said: str) -> str:
    """No heat or no cooling: carry on to the earliest window with what the report has."""
    req = visits.request(conv)
    req["need"] = req["need"] or rep["kind"]
    req["trade"] = req["trade"] or "hvac"
    if req["at_risk"] is None:
        req["at_risk"] = True
    if req["temp_f"] is None:
        req["temp_f"] = "unknown"
    req["urgent_reported"] = True
    req["name"] = req["name"] or rep["name"]
    req["address"] = req["address"] or rep["address"]
    if rep["phone"] and not req["phone"]:
        req["phone"], req["phone_from_caller_id"] = (
            rep["phone"],
            rep["phone_from_caller_id"],
        )
    if not req["problem"] and rep["details"]:
        req["problem"] = rep["details"]
    if rep.get("zip") and not req["zip"]:
        req["zip_ok"], req["zip"] = visits.zip_in_area(conv, rep["zip"])
    conv.goto_flow("book_visit")
    nxt = visits.offer_next(conv, req, said=said)
    if req["diary_down"]:
        return nxt
    return (
        f'Flagged. Say "{said}" Then, in the same reply, offer the earliest visit window as '
        f"below. {urgent.NO_PROMISES}\n\n{nxt}"
    )


@func_description(
    "Flag the urgent report for the team once you have the caller's name, the street address and the best number. Call it whenever the caller gives or corrects any of these. There is no yes-or-no question: it flags as soon as it can."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "street_address",
    "The street address of the home, as they said it. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '8165550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "details", "What's happening, briefly, in the caller's words. Empty if nothing new."
)
@func_parameter(
    "zip_code",
    "The home's five-digit ZIP code if the caller said it, as digits. Empty if not given; don't ask for it here.",
)
def report_emergency(
    conv: Conversation,
    flow: Flow,
    name: str,
    street_address: str,
    phone_number: str,
    details: str,
    zip_code: str,
):
    rep = urgent.report(conv)
    if rep is None:
        return (
            "No urgent report has been started. For danger at the home, call start_emergency; "
            "for no heat or no cooling, call start_booking."
        )
    off = connector_flows.switched_off(conv, "urgent_report")
    if off:
        return off
    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        rep["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    address = " ".join(str(street_address or "").split())
    if not dates.blank(address):
        rep["address"] = address
    text = " ".join(str(details or "").split())
    if not dates.blank(text):
        rep["details"] = text
    zip_digits = str(zip_code or "").strip()
    if zip_digits.isdigit() and len(zip_digits) == 5:
        rep["zip"] = zip_digits
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if idnv.is_valid_phone(digits):
            rep["phone"], rep["phone_from_caller_id"] = digits, False
        else:
            rep["phone_unclear"] += 1
            if rep["phone_unclear"] >= urgent.MAX_UNCLEAR_PHONE:
                # Never hold up an urgent report on a number: flag it without one.
                rep["phone_given_up"] = True
            else:
                urgent.save(conv, rep)
                return (
                    f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of "
                    f"{urgent.MAX_UNCLEAR_PHONE}): ask for the full number, including the "
                    "area code. Then call report_emergency again with whatever they say, even if "
                    f"it's the same. On the last attempt it flags the call without a number.\n\n"
                    f"{urgent.report_state(conv)}"
                )
    calling = conv.state.caller_phone or ""
    if not rep["phone"] and idnv.is_valid_phone(calling):
        rep["phone"], rep["phone_from_caller_id"] = calling, True
    urgent.save(conv, rep)

    gap = urgent.missing(rep)
    if gap and not rep["flagged"]:
        return f"Not flagged yet. Ask for {gap}, then call report_emergency with it.\n\n{urgent.report_state(conv)}"

    gas = rep["kind"] in urgent.GAS_KINDS
    hazard = rep["kind"] in urgent.HAZARDS
    current = {k: rep[k] for k in ("name", "address", "phone")}
    if rep["flagged"] == current:
        follow = urgent.FOLLOW_UP["gas" if gas else "other"]
        return f'Already flagged; don\'t flag it again. If they ask what happens now, say: "{follow}"'
    updated = bool(rep["flagged"])
    _flag(conv, rep)
    said = _flagged_line(rep, updated)
    if gas:
        return (
            f'FLAGGED. Say: "{said} {urgent.STAY_OUT}" If they ask a follow-up, say: '
            f'"{urgent.FOLLOW_UP["gas"]}" If they correct the name, address or number, call '
            f"report_emergency again with it. {urgent.NO_PROMISES}"
        )
    if updated:
        return f'Updated. Say "{said}" Then carry on where you left off.'
    if hazard:
        return (
            f'FLAGGED. Say: "{said} {urgent.FIRST_AGAIN[rep["kind"]]}" Then ask if there\'s '
            "anything else. Book nothing for this. If they ask a follow-up, say: "
            f'"{urgent.FOLLOW_UP["other"]}" If they correct the name, address or number, call '
            f"report_emergency again with it. {urgent.NO_PROMISES}"
        )
    return _back_to_booking(conv, rep, said)
