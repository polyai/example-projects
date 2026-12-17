from _gen import *  # <AUTO GENERATED>
from functions import dates, idnv, repairs
from functions.handoff import required_handoff as handoff


def _entry(value) -> str:
    """'yes' or 'no' exactly as passed (any case); "" for anything else."""
    text = str(value or "").strip().lower()
    return text if text in ("yes", "no") else ""


@func_description(
    "Save the tenant's name, best number, and for an apartment whether maintenance may go in and any pets. Call it whenever the caller gives or corrects any of these."
)
@func_parameter("tenant_name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "callback_number",
    "The number to reach them that the caller gave, as digits, e.g. '3125550142'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "permission_to_enter",
    "'yes' or 'no': may maintenance go in if nobody's home? 'I want to be home' is 'no'. Empty if not asked yet.",
)
@func_parameter(
    "pets", "'none' or a short description of the pets. Empty if not asked yet."
)
def update_contact(
    conv: Conversation,
    flow: Flow,
    tenant_name: str,
    callback_number: str,
    permission_to_enter: str,
    pets: str,
):
    req = repairs.request(conv)
    if req["ticket"]:
        return (
            f"Work order {req['ticket']} is already open. For another problem, call "
            "start_repair first."
        )
    name = " ".join(str(tenant_name or "").split())
    if not dates.blank(name):
        req["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    entry = _entry(permission_to_enter)
    if not dates.blank(permission_to_enter) and not entry:
        repairs.save(conv, req)
        return (
            "permission_to_enter must be 'yes' or 'no' ('I want to be home' is 'no'). Ask "
            "whether maintenance may go in if nobody's home, then call update_contact again."
            f"\n\n{repairs.request_state(conv)}"
        )
    if entry:
        req["entry"] = entry
    pet_text = " ".join(str(pets or "").split())
    if pet_text and not dates.blank(pet_text):
        req["pets"] = pet_text
    elif str(pets or "").strip().lower() in ("none", "no", "n/a"):
        req["pets"] = "none"
    if str(callback_number or "").strip() and not dates.blank(callback_number):
        digits = idnv.read_phone(conv, callback_number)
        if digits:
            req["phone"], req["phone_from_caller_id"] = digits, False
        else:
            req["phone_unclear"] += 1
            repairs.save(conv, req)
            if req["phone_unclear"] >= repairs.MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "REPAIR_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to "
                    "the office. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of "
                f"{repairs.MAX_UNCLEAR_PHONE}): ask for the full number, starting with the "
                "area code. Then call update_contact again with whatever they say, even if it's "
                f"the same.\n\n{repairs.request_state(conv)}"
            )
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not req["phone"] and req["name"] and calling:
        req["phone"], req["phone_from_caller_id"] = calling, True
    return repairs.next_step(conv, req)
