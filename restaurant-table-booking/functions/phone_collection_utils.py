from _gen import *  # <AUTO GENERATED>
from functions.phone_confirmation_utils import prepare_contact
from functions.util_functions import (
    caller_number_is_usable_for_booking as caller_number_is_usable_for_booking,
)
from functions.util_functions import (
    is_na as is_na,
)


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Shared phone-number collection logic used by the flow-scoped collect_phone_number functions."
)
def phone_collection_utils(conv: Conversation):
    pass


def resolve_or_prompt_for_phone_number(
    conv,
    phone_number: str,
    noun: str,
    number_confirmed: bool = False,
    number_declined: bool = False,
):
    """Resolve a phone_number argument, or return a prompt if the caller
    hasn't been asked yet.

    Returns `(resolved_phone_number, None)` once ready to validate and save,
    or `(None, prompt)` if nothing has been collected yet — deciding
    deterministically, at the point this runs, whether to offer the caller's
    own number or ask for one outright, rather than trusting an instruction
    from an earlier turn (e.g. customer_name_given) that the model might
    skip or forget several turns later.

    `noun` is the caller-facing word for what's being collected ("booking"
    or "inquiry"). It also decides whether the caller ID can be offered: a
    landline will do, except for a booking whose held slot takes a card hold
    or payment, which needs a mobile where the number's country tells them
    apart (phone_confirmation_utils.needs_mobile).
    """
    return prepare_contact(
        conv,
        phone_number,
        noun,
        number_confirmed=number_confirmed,
        number_declined=number_declined,
    )
