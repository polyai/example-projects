from _gen import *  # <AUTO GENERATED>
from functions import booking, idnv
from functions.handoff import required_handoff as handoff


@func_description(
    "Save who the booking is for: whether they're a member, and for a trial class their name and phone number. Call it whenever the caller gives or corrects any of these."
)
@func_parameter(
    "is_member",
    "'yes' if the caller says they're a member, 'no' if they say they're not or want a trial class. Empty string if not said this time.",
)
@func_parameter(
    "full_name",
    "The caller's first and last name as they said it. Empty string if not given.",
)
@func_parameter(
    "phone_number",
    "The phone number the caller gave THIS time, as they said it (words or digits). Never add or guess digits. Empty string if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
def update_booking_details(
    conv: Conversation, flow: Flow, is_member: str, full_name: str, phone_number: str
):
    if conv.state.booked_class_id:
        return (
            "This class is already booked. For another class, call start_booking. Otherwise ask "
            "if there's anything else."
        )
    req = booking.booking_request(conv)
    said = str(is_member or "").strip().lower()
    if said in ("yes", "no") and not idnv.is_verified(conv):
        req["member"] = said
    name = " ".join(str(full_name or "").split())
    if name and name.lower() not in ("na", "none", "unknown"):
        req["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    if str(phone_number or "").strip() and not idnv.is_verified(conv):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            req["phone"], req["phone_source"] = digits, "given"
        else:
            req["phone_unclear"] += 1
            booking.save(conv, req)
            if req["phone_unclear"] >= booking.MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "BOOKING_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to the "
                    "front desk. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {req['phone_unclear']} of {booking.MAX_UNCLEAR_PHONE}): "
                "ask for the full number, including the area code. Then call "
                "update_booking_details again with whatever they say, even if it's the same."
                f"\n\n{booking.request_state(conv)}"
            )
    booking.save(conv, req)
    return booking.advance(conv, req, [], search=False)
