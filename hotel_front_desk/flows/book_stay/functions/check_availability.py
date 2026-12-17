from datetime import date, timedelta

from _gen import *  # <AUTO GENERATED>
from functions import api_client, booking_link, dates, stays


def stay_request(conv) -> dict:
    stay = conv.state.stay
    return dict(stay) if isinstance(stay, dict) else {}


def stay_state(conv) -> str:
    stay = stay_request(conv)
    lines = ["Task: quote a stay and text a booking link"]
    if stay.get("room"):
        lines.append(
            f"Quoted: {stays.room_label(stay['room'])}, {stay['guests']} guests, check-in "
            f"{stay['check_in']}, {stays.nights_word(stay['nights'])}, ${stay['total']} before taxes"
        )
    else:
        said = [
            f"{k}: {stay[k]}"
            for k in ("check_in", "nights", "guests")
            if stay.get(k) is not None
        ]
        lines.append("So far: " + (", ".join(said) if said else "nothing"))
    contact = (
        conv.state.booking_contact
        if isinstance(conv.state.booking_contact, dict)
        else {}
    )
    if not stay.get("room"):
        nxt = "Ask for what check_availability says is missing."
    elif contact.get("name"):
        nxt = "Ask for what send_booking_link says is missing, or its question."
    else:
        nxt = "Ask for their name, then call send_booking_link with it; it says if a number is needed."
    return stays.call_state(conv, lines, nxt)


def quote_line(conv, stay: dict) -> str:
    rates = stay["rates"]
    if len(set(rates)) == 1:
        rate = f"${rates[0]} a night"
    else:
        rate = (
            " and ".join(f"${r}" for r in sorted(set(rates)))
            + " a night, depending on the night"
        )
    check_in = date.fromisoformat(stay["check_in"])
    return (
        f"A {stays.room_label(stay['room'])} for {stay['guests']} guests, checking in "
        f"{stays.say_date(conv, check_in)} for {stays.nights_word(stay['nights'])}, is {rate}, "
        f"${stay['total']} in total before taxes."
    )


def _missing(stay: dict) -> str:
    if not stay.get("check_in"):
        return "which day they'd like to check in"
    if not stay.get("nights"):
        return "how many nights"
    if not stay.get("guests"):
        return "how many guests"
    return ""


@func_description(
    "Check a stay against the hotel's rules and quote the nightly rate and the total before taxes. Call it whenever the caller says or changes the check-in day, nights, guests or a room type, with everything known so far."
)
@func_parameter(
    "check_in",
    "The check-in day as YYYY-MM-DD, worked out with the date guide ('next Friday', 'October 23rd'). Empty if not said yet.",
)
@func_parameter(
    "check_out",
    "The check-out day as YYYY-MM-DD, if the caller gave one ('until Sunday'). Empty if they gave a number of nights instead, or not said yet.",
)
@func_parameter(
    "nights",
    "How many nights, as digits ('a week' is '7'). Empty if not said or check_out given.",
)
@func_parameter(
    "guests", "How many guests, as digits, e.g. '2'. Empty if not said yet."
)
@func_parameter(
    "room_type",
    "Exactly one of: king, double_queen (two queen beds), suite (the courtyard suite), or any (no preference, the cheapest). Empty if not said.",
)
@func_parameter(
    "caller_name", "The caller's name, if they've said it on this call. Empty if not."
)
def check_availability(
    conv: Conversation,
    flow: Flow,
    check_in: str,
    check_out: str,
    nights: str,
    guests: str,
    room_type: str,
    caller_name: str,
):
    stay = stay_request(conv)
    name = " ".join(str(caller_name or "").split())
    if name and not stays.blank(name):
        contact = (
            conv.state.booking_contact
            if isinstance(conv.state.booking_contact, dict)
            else {}
        )
        if not contact.get("name"):
            conv.state.booking_contact = {
                "name": " ".join(
                    w.capitalize() if w.islower() else w for w in name.split()
                ),
                "phone": "",
                "from_caller_id": False,
                "unclear": 0,
                **{k: v for k, v in contact.items() if k != "name"},
            }
    if not stays.blank(check_in):
        day, error = dates.check_day(conv, check_in)
        if error:
            return f"{error}\n\n{stay_state(conv)}"
        if day > dates.today(conv) + timedelta(days=stays.MAX_DAYS_AHEAD):
            return (
                f"This call can check dates up to {stays.MAX_DAYS_AHEAD} days ahead. Ask for an "
                f"earlier date.\n\n{stay_state(conv)}"
            )
        stay["check_in"] = day.isoformat()
    count = None
    if not stays.blank(check_out):
        if not stay.get("check_in"):
            return f"Ask which day they'd like to check in.\n\n{stay_state(conv)}"
        first, last, error = dates.check_range(conv, stay["check_in"], check_out)
        if error:
            return f"{error}\n\n{stay_state(conv)}"
        count = (last - first).days
    elif not stays.blank(nights):
        count = stays.parse_count(nights)
        if count is None:
            return f"nights must be a whole number as digits. Call again.\n\n{stay_state(conv)}"
    if count is not None:
        if not stays.MIN_NIGHTS <= count <= stays.MAX_NIGHTS:
            return (
                f"This call can check stays of {stays.MIN_NIGHTS} to {stays.MAX_NIGHTS} nights. Ask "
                f"how many nights within that.\n\n{stay_state(conv)}"
            )
        stay["nights"] = count
    people = stays.parse_count(guests)
    if not stays.blank(guests) and people is None:
        return f"guests must be a whole number as digits. Call again.\n\n{stay_state(conv)}"
    if people is not None:
        most = max(r["max_guests"] for r in api_client.ROOMS.values())
        if people < 1:
            return f"Ask how many guests.\n\n{stay_state(conv)}"
        if people > most:
            return (
                f"No room holds more than {most} guests. Say so, and offer to take a message for "
                "the front desk about more than one room (call start_message)."
            )
        stay["guests"] = people
    room = stays.parse_room(room_type)
    if room is None:
        names = ", ".join(r["label"] for r in api_client.ROOMS.values())
        return (
            f"room_type must be exactly {stays.ROOM_CHOICES}. If the caller asked for a room we "
            f"don't have, say so: our rooms are {names}; ask which they'd like."
        )
    if room or "wanted_room" not in stay:
        stay["wanted_room"] = room or stay.get("wanted_room", "")
    stay.pop("room", None)
    conv.state.stay = stay

    missing = _missing(stay)
    if missing:
        return f"Saved so far. Ask {missing}.\n\n{stay_state(conv)}"

    wanted = stay.get("wanted_room", "")
    if wanted and stay["guests"] > api_client.ROOMS[wanted]["max_guests"]:
        fits = [
            r["label"]
            for r in api_client.ROOMS.values()
            if r["max_guests"] >= stay["guests"]
        ]
        return (
            f"The {stays.room_label(wanted)} holds up to {api_client.ROOMS[wanted]['max_guests']} "
            f"guests. Say so and suggest the {' or the '.join(fits)}; call check_availability "
            "again with the room they pick."
        )
    room = wanted or next(
        k for k, r in api_client.ROOMS.items() if r["max_guests"] >= stay["guests"]
    )
    rates = api_client.nightly_rates(
        conv, room, date.fromisoformat(stay["check_in"]), stay["nights"]
    )
    stay.update(room=room, rates=rates, total=sum(rates))
    conv.state.stay = stay
    others = "" if wanted else " Mention the other room types only if they ask."
    if booking_link.mode(conv) != booking_link.TEXT:
        return (
            f'Say: "{quote_line(conv, stay)}"{others} {booking_link.without_text(conv)}\n\n'
            + (stay_state(conv))
        )
    contact = (
        conv.state.booking_contact
        if isinstance(conv.state.booking_contact, dict)
        else {}
    )
    if contact.get("name"):
        # The name is known: go straight to the link's own next step (the number to text, or
        # its question), so the agent never asks a confirmation question of its own.
        from flows.book_stay.functions.send_booking_link import send_booking_link

        nxt = send_booking_link(conv, flow, "", "", "false", "false")
        if isinstance(nxt, dict):
            return nxt
        return f'Say: "{quote_line(conv, stay)}"{others} Then, in the same reply: {nxt}'
    then = (
        " Unless they only wanted a price, ask for their name so you can text them a secure "
        "link to book it with a card, and call send_booking_link as soon as they give it. It "
        "uses the number they're calling from when it can, so don't ask for a number yourself, "
        "and don't ask whether they'd like the link: its question does that. Never "
        "take card details by phone."
    )
    return f'Say: "{quote_line(conv, stay)}"{others}{then}\n\n{stay_state(conv)}'
