from _gen import *  # <AUTO GENERATED>
from functions.store_info import attr, spoken_url

DETAILS = (
    ("address", "our address"),
    ("phone_number", "our phone number"),
    ("email", "our email address"),
)


@func_description(
    "Get this store's address, phone number and customer-service email. Call it whenever the caller asks where the store is or how to contact it."
)
def get_store_contact(conv: Conversation):
    known, unknown = [], []
    for name, what in DETAILS:
        value = attr(conv, name)
        if not value:
            unknown.append(what)
        elif name == "email":
            known.append(f"Email: {spoken_url(value)}.")
        elif name == "address":
            directions = attr(conv, "address_info")
            known.append(
                f"Address: {value}."
                + (f" Directions: {directions}" if directions else "")
            )
        else:
            known.append(f"Phone: {value}, read digit by digit.")
    lines = " ".join(known)
    if lines:
        lines = f"{lines} Give only what they asked for. "
    if not unknown:
        return lines.strip()
    missing = " or ".join(unknown)
    where = " It may be on our website." if attr(conv, "website_url") else ""
    return (
        f"{lines}Not to hand: {missing}. If they asked for one of those, say you don't have it "
        f"to hand; never make one up.{where}"
    )
