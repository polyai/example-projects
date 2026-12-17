from _gen import *  # <AUTO GENERATED>
from functions import cleans, dates


@func_description(
    "Save the booking details that don't change the size of the home: the ZIP code, any add-ons, pets and how the crew gets in. Call it whenever the caller gives or changes any of these (the day and time that suit go to find_clean_window). It says what to ask next, and offers a window once it can."
)
@func_parameter("zip_code", "The home's five-digit ZIP code. Empty if not given.")
@func_parameter(
    "add_ons",
    "Extras the caller asked for, comma-separated, from: 'oven', 'fridge', 'windows' (interior), e.g. 'oven, fridge'; 'none' to remove them. Empty if not said.",
)
@func_parameter("pets", "The pets the caller described, or 'none'. Empty if not said.")
@func_parameter(
    "access",
    "How the crew gets in: 'home', 'key', 'lockbox' or 'door_code'. Never the code itself. Empty if not said.",
)
@func_parameter(
    "said_code",
    "'true' if the caller said a door, lockbox or alarm code (the digits themselves) aloud; otherwise 'false'. Never pass the code anywhere.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("Let me see what we have.", 3), ("One more moment.", 3)],
)
def update_visit(
    conv: Conversation,
    flow: Flow,
    zip_code: str,
    add_ons: str,
    pets: str,
    access: str,
    said_code: str,
):
    req = cleans.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "This clean is already booked. If they want a different day or time, call "
            "find_clean_window with it; for anything else, take a message with start_message."
        )
    before = (req["zip"], tuple(req["add_ons"]))
    lead = cleans.CODE_LINE if str(said_code or "").strip().lower() == "true" else ""
    if str(add_ons or "").strip().lower() == "none":
        req["add_ons"] = []
    elif not dates.blank(add_ons):
        extras = cleans.add_ons_from(add_ons)
        if extras is None:
            cleans.save(conv, req)
            return (
                f"{lead} add_ons must be any of 'oven', 'fridge' or 'windows', comma-separated, or "
                "'none'. Other extras aren't add-ons we price; say so, then call update_visit "
                f"again.\n\n{cleans.request_state(conv)}"
            ).strip()
        wanted = set(req["add_ons"]) | set(extras)
        req["add_ons"] = [a for a in cleans.ADD_ON_KEYS if a in wanted]
    if not dates.blank(pets) or str(pets or "").strip().lower() == "none":
        req["pets"] = " ".join(str(pets).split())
    if not dates.blank(access):
        kind = cleans.enum_value(access, cleans.ACCESS)
        if not kind:
            cleans.save(conv, req)
            return (
                f"{lead} access must be 'home', 'key', 'lockbox' or 'door_code'. Ask how the crew "
                f"will get in, then call update_visit again.\n\n{cleans.request_state(conv)}"
            ).strip()
        req["access"] = kind
    if str(zip_code or "").strip() and not dates.blank(zip_code):
        ok, digits = cleans.zip_in_area(conv, zip_code)
        if len(digits) != 5:
            cleans.save(conv, req)
            return (
                "That isn't a five-digit ZIP code. Ask for the ZIP code again, then call "
                f"update_visit with it.\n\n{cleans.request_state(conv)}"
            )
        req["zip"], req["zip_ok"] = digits, ok
    changed = before != (req["zip"], tuple(req["add_ons"]))
    return cleans.offer_next(
        conv, req, new_window=changed and bool(req["offer"]), lead=lead
    )
