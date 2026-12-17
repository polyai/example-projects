from _gen import *  # <AUTO GENERATED>
from functions import leads
from functions.handoff import SALES, cant_finish


@func_description(
    "Save the sales enquiry's details. Call it whenever the caller gives or corrects what they're looking for, their name, company, email or number, or says whether they want a demo now; it says what to ask next."
)
@func_parameter(
    "need", "What they're looking for, briefly in their words. Empty if unchanged."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter("company", "The company they're with. Empty if not given.")
@func_parameter(
    "email",
    "Their email written out as an address ('sam.rivera@example.com', with @ and dots, never 'at' or 'dot'). Empty if not given.",
)
@func_parameter(
    "phone_number",
    "A number the caller gave, digits only with the area code, e.g. '2015550123'. Never add or guess digits; start with + if they give a country code. Empty if none.",
)
@func_parameter(
    "wants_demo",
    "'yes' if they want to book a demo now, 'no' if they just want to leave their details for the sales team. Empty if not said.",
)
def update_lead(
    conv: Conversation,
    flow: Flow,
    need: str,
    name: str,
    company: str,
    email: str,
    phone_number: str,
    wants_demo: str,
):
    current = leads.lead(conv)
    if current["saved"]:
        return "This enquiry is already saved; don't save it again. Ask if there's anything else."
    choice = leads.parse_yes_no(wants_demo)
    if choice is not None and choice != current["wants_demo"]:
        current["wants_demo"] = choice
        current["offer"] = None
    retry = leads.take_details(conv, current, name, company, email, phone_number, need)
    if retry:
        leads.save(conv, current)
        if leads.too_many_misses(current):
            return cant_finish(
                conv, "LEAD_CONTACT_NOT_CAPTURED", "I couldn't take your details", SALES
            )
        return f"{retry}\n\n{leads.lead_state(conv)}"
    return leads.ask(conv, current)
