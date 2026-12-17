from _gen import *  # <AUTO GENERATED>
from functions import api_client, dates, emergency, idnv, repairs
from functions.handoff import required_handoff


def _flag(conv, rep: dict) -> str:
    order = {
        "category": emergency.CATEGORY[rep["kind"]],
        "summary": rep["details"],
        "hazard": rep["kind"],
        "priority": "emergency",
        "building": rep["building"],
        "unit": rep["unit"],
        "on_roster": rep["on_roster"],
        "name": rep["name"],
        "phone": rep["phone"],
    }
    try:
        if rep["ticket"]:
            api_client.update_work_order(conv, rep["ticket"], order)
        else:
            rep["ticket"] = api_client.create_work_order(conv, order)
    except Exception:
        # Never stop at a failed write: the caller still gets the safety step.
        conv.log.error("emergency work order failed", exc_info=True)
    rep["flagged"] = {k: rep[k] for k in ("building", "unit", "name", "phone")}
    emergency.save(conv, rep)
    conv.write_metric("EMERGENCY_FLAGGED", rep["kind"])
    return rep["ticket"]


def _not_transferred(conv, step: str, said: str) -> str:
    """No on-call number: the safety step first, then the flag and its work order number, then
    that no one can be put through."""
    from functions import policy

    num = policy.emergency_number(conv)
    danger = "" if num in step else f" If anyone is in danger, please call {num} now."
    line = f"{step}{danger} {said} I can't put you through to anyone on this call."
    return (
        f'NOT TRANSFERRED: there is no on-call number to connect them to. Say: "{line}" Then ask '
        "if there's anything else. If they ask who is coming, when, or for anyone to call them, "
        f'say only: "{emergency.CANT_CONFIRM}" and repeat the safety step. {emergency.NO_PROMISES}'
    )


@func_description(
    "Flag the emergency as urgent for the maintenance team once you have the building, apartment and best number. Call it whenever the caller gives or corrects any of these. There is no yes-or-no question: it flags as soon as it can."
)
@func_parameter(
    "building", "The building name or street as the caller said it. Empty if not given."
)
@func_parameter(
    "unit",
    "The apartment as the caller said it, or 'common area' for a hallway, garage or other shared space. Empty if not given.",
)
@func_parameter("tenant_name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "callback_number",
    "The number to reach them that the caller gave, as digits, e.g. '3125550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "details", "What's happening, briefly, in the caller's words. Empty if nothing new."
)
def flag_emergency(
    conv: Conversation,
    flow: Flow,
    building: str,
    unit: str,
    tenant_name: str,
    callback_number: str,
    details: str,
):
    rep = emergency.report(conv)
    if rep is None:
        return "No emergency has been started: call start_emergency with the hazard."
    name = api_client.match_building(conv, building)
    if name:
        rep["building"] = name
    elif str(building or "").strip() and not dates.blank(building):
        # Off the roster: still flagged (never hold up an emergency), noted for the team.
        rep["building"] = " ".join(str(building).split())
    u = repairs.normalise_unit(unit)
    if u:
        rep["unit"] = u
    rep["on_roster"] = bool(
        name
        and (
            rep["unit"] == "common area" or api_client.has_unit(conv, name, rep["unit"])
        )
    )
    who = " ".join(str(tenant_name or "").split())
    if not dates.blank(who):
        rep["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in who.split()
        )
    text = " ".join(str(details or "").split())
    if not dates.blank(text):
        rep["details"] = text
    if str(callback_number or "").strip() and not dates.blank(callback_number):
        digits = idnv.read_phone(conv, callback_number)
        if digits:
            rep["phone"], rep["phone_from_caller_id"] = digits, False
        else:
            rep["phone_unclear"] += 1
            if rep["phone_unclear"] >= emergency.MAX_UNCLEAR_PHONE:
                # Never hold up an emergency on a number: flag it without one.
                rep["phone_given_up"] = True
            else:
                emergency.save(conv, rep)
                return (
                    f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of "
                    f"{emergency.MAX_UNCLEAR_PHONE}): ask for the full number, starting with "
                    "the area code. Then call flag_emergency again with whatever they say, even "
                    "if it's the same. On the last attempt it flags without a number.\n\n"
                    f"{emergency.report_state(conv)}"
                )
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not rep["phone"] and calling:
        rep["phone"], rep["phone_from_caller_id"] = calling, True
    emergency.save(conv, rep)

    gap = emergency.missing(rep)
    if gap and not rep["flagged"]:
        return (
            f"Not flagged yet. Ask for {gap}, then call flag_emergency with it.\n\n"
            f"{emergency.report_state(conv)}"
        )
    current = {k: rep[k] for k in ("building", "unit", "name", "phone")}
    if rep["flagged"] == current:
        return emergency.already_flagged(conv, rep)
    updated = bool(rep["flagged"])
    ticket = _flag(conv, rep)
    spoken = (
        f" Your work order number is {repairs.say_ticket(ticket)}." if ticket else ""
    )
    if updated:
        said = "I've updated your urgent work order"
        number = emergency.contact(rep)
        said += f" with the number {number}." if number else "."
    else:
        said = (
            f"I've flagged this emergency as urgent for the maintenance team.{spoken}"
        )
        # First flag: straight through to the on-call team, at any hour.
        step = emergency.say(conv, emergency.SAFETY_STEP, rep["kind"])
        result = required_handoff(
            conv, "EMERGENCY", f"{said} {step} {emergency.ON_CALL_LINE}"
        )
        if isinstance(result, dict) and set(result) == {"content"}:
            return _not_transferred(conv, step, said)
        return result
    return (
        f"FLAG UPDATED: work order {ticket}. Say: "
        f'"{said} {emergency.say(conv, emergency.SAFETY_STEP, rep["kind"])}" Then ask if '
        "there's anything else. If they ask who is coming, when, or for anyone to call them, say "
        f'only: "{emergency.CANT_CONFIRM}" and repeat the safety step. {emergency.NO_PROMISES}'
    )
