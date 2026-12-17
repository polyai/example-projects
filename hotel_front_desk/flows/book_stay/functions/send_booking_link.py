from datetime import date

from _gen import *  # <AUTO GENERATED>
from flows.book_stay.functions.check_availability import stay_request, stay_state
from functions import booking_link, idnv, sms_capability, stays
from functions.handoff import required_handoff as handoff

READBACK_KEY = "booking_link"
MAX_UNCLEAR_PHONE = 3
ON_YES = (
    "On a yes or an acknowledgement ('okay', 'sure'), call send_booking_link again with "
    "caller_confirmed='true'."
)


def contact(conv) -> dict:
    c = conv.state.booking_contact
    if not isinstance(c, dict):
        c = {"name": "", "phone": "", "from_caller_id": False, "unclear": 0}
    return dict(c)


def _to(c: dict) -> str:
    if not c["phone"]:
        return ""
    return (
        "the number you're calling from"
        if c["from_caller_id"]
        else idnv.spell_phone(c["phone"])
    )


def link_fields(stay: dict, c: dict) -> list[tuple[str, str]]:
    return [
        ("stay", f"{stay['room']} {stay['check_in']} {stay['nights']}"),
        ("name", c["name"]),
        ("to", _to(c)),
    ]


def link_question(conv, stay: dict, c: dict) -> str:
    """'Shall I text a link to book the King, Friday the 6th for 2 nights, to nine one two,
    five five five, zero one four two'."""
    check_in = date.fromisoformat(stay["check_in"])
    return (
        f"Shall I text a link to book the {stays.room_label(stay['room'])}, "
        f"{stays.short_date(conv, check_in)} for {stays.nights_word(stay['nights'])}, to {_to(c)}"
    )


def _card_first(stop_card: str) -> str:
    """The card stop goes before anything else in the reply."""
    return f'First say: "{stop_card.strip()}" ' if stop_card else ""


def _missing(c: dict) -> str:
    if not c["name"]:
        return "their name"
    if not c["phone"]:
        return "the mobile number to text the link to"
    return ""


@func_description(
    "Text the caller a secure link to book the stay check_availability quoted. Call it whenever the caller gives or corrects their name or a number to text; it gives you the question, and sends the link when called again after a yes."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "phone_number",
    "The mobile number the caller gave for the link, as digits, e.g. '3159969220'. Never add or guess digits. Empty if none. Only the number, no words around it; start with + if the caller gives a country code.",
)
@func_parameter(
    "caller_confirmed",
    "'true' if the caller's latest reply agreed to the question this tool asked: a yes, or an acknowledgement ('okay', 'sure', 'sounds good', 'perfect', 'go on'). A hedge ('hmm', 'I think so?'), silence or a question back is not: answer or wait, then ask the question again. Otherwise 'false'.",
)
@func_parameter(
    "card_digits_heard",
    "'true' if the caller's latest reply began reading out a card number or any card detail. Otherwise 'false'. Never pass the digits.",
)
@func_latency_control(
    delay_before_responses_start=1,
    silence_after_each_response=3,
    delay_responses=[("One moment.", 3), ("Nearly there.", 3)],
)
def send_booking_link(
    conv: Conversation,
    flow: Flow,
    name: str,
    phone_number: str,
    caller_confirmed: str,
    card_digits_heard: str,
):
    stop_card = (
        booking_link.card_stop(conv) + " " if stays.is_true(card_digits_heard) else ""
    )
    if booking_link.mode(conv) != booking_link.TEXT:
        # Texting is off (the default) or there's no booking page: never collect a number.
        return f"NO TEXT. {_card_first(stop_card)}{booking_link.without_text(conv)}"
    if conv.state.link_sent:
        return "The link has already been sent; don't send it again. Ask if there's anything else."
    stay = stay_request(conv)
    c = contact(conv)
    name = " ".join(str(name or "").split())
    if name and not stays.blank(name):
        c["name"] = " ".join(w.capitalize() if w.islower() else w for w in name.split())
    if str(phone_number or "").strip():
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            c["phone"], c["from_caller_id"] = digits, False
        elif not stays.blank(phone_number):
            c["unclear"] += 1
            conv.state.booking_contact = c
            if c["unclear"] >= MAX_UNCLEAR_PHONE:
                return handoff(
                    conv,
                    "LINK_PHONE_NOT_CAPTURED",
                    "Sorry, I'm having trouble getting your number. Let me put you through to the "
                    "front desk. One moment please.",
                )
            return (
                f"NOT A FULL NUMBER (attempt {c['unclear']} of {MAX_UNCLEAR_PHONE}): ask for the "
                "whole mobile number, starting with the area code. Then call "
                "send_booking_link again with whatever they say, even if it's the same."
            )
    calling = idnv.normalize_phone(conv.state.caller_phone)
    if not c["phone"] and c["name"] and idnv.is_valid_phone(calling):
        c["phone"], c["from_caller_id"] = calling, True
    conv.state.booking_contact = c

    if not stay.get("room"):
        return (
            "No stay has been quoted yet. Call check_availability with the check-in day, nights "
            f"and guests first.\n\n{stay_state(conv)}"
        )
    missing = _missing(c)
    if missing:
        return f"Saved. Ask for {missing}, then call send_booking_link with it.\n\n{stay_state(conv)}"

    question = link_question(conv, stay, c)
    fields = link_fields(stay, c)
    if not stays.readback_is_current(conv, READBACK_KEY, fields):
        stays.readback_changes(conv, READBACK_KEY, fields)
        return (
            f"NOT SENT YET. {stays.ask_yes_no(question)} {ON_YES}\n\n{stay_state(conv)}"
        )
    if not stays.is_true(caller_confirmed):
        return _card_first(stop_card) + stays.ask_again(
            question, ON_YES, "send_booking_link"
        )

    if not sms_capability.send(conv, idnv.to_e164(c["phone"]), booking_link.TEMPLATE):
        conv.write_metric("BOOKING_LINK_FAILED")
        stays.forget_readback(conv, READBACK_KEY)
        conv.exit_flow()
        return (
            f"NOT SENT: the text failed. Say: \"{stop_card}I'm sorry, I couldn't send the text "
            f'just now. You can book on our website, {booking_link.spoken_url(conv)}." Then ask if '
            "there's anything else. Never say a text was sent, and never take card details by phone."
        )
    conv.state.link_sent = True
    stays.forget_readback(conv, READBACK_KEY)
    conv.write_metric("BOOKING_LINK_SENT")
    conv.exit_flow()
    return (
        f"SENT: the booking link is texted. Say: \"{stop_card}Done. I've texted you a link to "
        "book it securely online.\" Then ask if there's anything else. Never take card details "
        "by phone."
    )
