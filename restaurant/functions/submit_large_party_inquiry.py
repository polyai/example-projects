import datetime as dt
import re
from dataclasses import asdict

from _gen import *  # <AUTO GENERATED>
from functions.config_utils import (
    get_current_time,
    get_location_id,
    get_timezone,
    is_write_enabled,
)
from functions.large_party_service import (
    CreateLeadRequest,
    OpenTableLargePartyService,
    RestaurantHandoffLargePartyService,
    TripleSeatLargePartyService,
    get_large_party_service,
)
from functions.mock_large_party_service import MockLargePartyService
from functions.phone_confirmation_utils import trusted_contact
from functions.result_helpers import create_error_result, create_normal_result
from functions.transfer_call import _transfer_required as transfer_call
from functions.util_functions import is_na
from functions.write_confirmation_utils import confirmation_gate

_NO_CHANGES = (
    "This inquiry cannot be changed on this call. If the caller adds or corrects details, say the "
    "events team can take them when they get in touch; never say you have updated it."
)


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Internal implementation for the large_party flow — use {{ft:handle_submit_large_party_inquiry}} inside that flow instead."
)
def submit_large_party_inquiry(conv: Conversation):
    pass


def _lead_failed(conv, service):
    conv.write_metric("LARGE_PARTY_LEAD_FAILED")
    if isinstance(service, TripleSeatLargePartyService):
        return service.do_handoff()
    return transfer_call(conv, "large_party_submission_failed")


def _submit_large_party_inquiry(
    conv,
    event_date,
    event_time,
    party_size,
    event_description,
    email_address,
    additional_notes,
    caller_confirmed=False,
    caller_declined=False,
):
    try:
        service = get_large_party_service(conv)
    except Exception as e:
        conv.log.error(
            "Failed to create large party service, falling back to handoff",
            error=str(e),
        )
        conv.write_metric("LARGE_PARTY_LEAD_FAILED")
        return RestaurantHandoffLargePartyService(conv).do_handoff()

    if isinstance(service, RestaurantHandoffLargePartyService):
        conv.write_metric("LARGE_PARTY_RESTAURANT_HANDOFF")
        conv.log.info("Performing restaurant handoff for large party inquiry")
        return service.do_handoff()

    # Name and phone number are collected and validated beforehand by
    # {{ft:customer_name_given}} and {{ft:collect_phone_number}} — this only
    # guards against being called out of order.
    if not conv.state.get("first_name_spelling") or not conv.state.get(
        "last_name_spelling"
    ):
        return create_error_result(
            "The customer's name has not been collected yet. Call customer_name_given first."
        )

    if trusted_contact(conv) is None:
        return create_error_result(
            "A phone number has not been collected yet. Call collect_phone_number first."
        )

    if not event_description or event_description.strip() in {"-", ""}:
        return create_error_result(
            "An event description is required. Ask what the event is, then call handle_submit_large_party_inquiry."
        )

    # Outside the try: a site with no valid timezone is not a caller's typo to ask about again.
    tz = get_timezone(conv)
    try:
        start_datetime = dt.datetime.strptime(
            f"{event_date} {event_time}", "%Y-%m-%d %H:%M"
        )
        start_datetime = start_datetime.replace(tzinfo=tz)
        guest_count = int(party_size)
        if guest_count < 1:
            raise ValueError("invalid party size")
    except ValueError:
        return create_error_result(
            "Date must be YYYY-MM-DD, time must be HH:MM, and party size must be a positive number. "
            "Ask for the missing or invalid value, then call handle_submit_large_party_inquiry again."
        )

    # Checked before any metric is written so the corrected resubmission is counted once.
    if start_datetime.date() < get_current_time(conv).date():
        return create_error_result(
            f"The date {event_date} has already passed. Ask the caller which date they meant, "
            "then call handle_submit_large_party_inquiry again."
        )

    conv.write_metric("LARGE_PARTY_DATE_COLLECTED")
    conv.write_metric("LARGE_PARTY_TIME_COLLECTED")
    conv.write_metric("LARGE_PARTY_SIZE_COLLECTED", guest_count)
    conv.write_metric("LARGE_PARTY_EVENT_DESCRIPTION_COLLECTED")
    conv.write_metric("LARGE_PARTY_INQUIRY_INITIATED", write_once=True)

    email = None
    if not is_na(conv, email_address):
        # The model passes the address alone; code only checks its format.
        candidate = email_address.strip()
        addresses = (
            [candidate]
            if re.fullmatch(
                r"[A-Za-z0-9_+.-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+",
                candidate,
            )
            else []
        )
        if len(addresses) == 1:
            local, domain = addresses[0].rsplit("@", 1)
            if (
                len(addresses[0]) > 254
                or len(local) > 64
                or local.startswith(".")
                or local.endswith(".")
                or ".." in local
                or any(
                    part.startswith("-") or part.endswith("-")
                    for part in domain.split(".")
                )
            ):
                addresses = []
        if len(addresses) != 1:
            return create_error_result(
                "That is not one valid email address. Pass the address alone (name@domain), or ask for the correct email or accept that the caller does not want to provide one; no inquiry has been submitted."
            )
        email = addresses[0]
        conv.write_metric("LARGE_PARTY_EMAIL_COLLECTED", write_once=True)
    else:
        conv.write_metric("LARGE_PARTY_EMAIL_DECLINED", write_once=True)
    notes = None if is_na(conv, additional_notes) else additional_notes.strip()

    try:
        request = CreateLeadRequest(
            first_name=conv.state.first_name_spelling,
            last_name=conv.state.last_name_spelling,
            phone_number=conv.state.phone_number,
            country_code=conv.state.country_code,
            email_address=email,
            event_description=event_description.strip(),
            start_datetime=start_datetime,
            guest_count=guest_count,
            additional_info=notes,
            location_id=get_location_id(conv),
        )
    except Exception as e:
        conv.log.error("Failed to build CreateLeadRequest", error_type=type(e).__name__)
        # The text quotes the values it was given, the caller's number included: Studio only.
        conv.log.error(
            "Failed to build CreateLeadRequest: details", error=str(e), is_pii=True
        )
        return _lead_failed(conv, service)

    if isinstance(service, OpenTableLargePartyService) and (
        request.event_description or request.additional_info
    ):
        # This deployed operation's description/notes contract is not proven.
        # Use the retained domain recovery instead of offering an incomplete write.
        return _lead_failed(conv, service)

    provider_frame = {
        "service_type": type(service).__name__,
        "location_id": request.location_id,
        "email_recipient": getattr(service, "recipient_email", None),
        "mode": "simulation"
        if isinstance(service, MockLargePartyService) or not is_write_enabled(conv)
        else "opentable",
    }
    if isinstance(service, OpenTableLargePartyService):
        provider_frame["opentable"] = asdict(service.decision)
    gate = confirmation_gate(
        conv,
        "inquiry",
        {
            "event_datetime": start_datetime.isoformat(),
            "party_size": guest_count,
            "description": event_description.strip(),
            "email": email,
            "notes": notes,
            "lead_provider": provider_frame,
        },
        caller_confirmed,
        caller_declined,
    )
    if gate is not None:
        return gate

    try:
        result = service.create_lead(request)
    except Exception as e:
        conv.log.error("Exception during large party lead creation", error=str(e))
        return _lead_failed(conv, service)

    if result.success:
        if isinstance(service, MockLargePartyService):
            conv.log.info("Large party lead simulated")
        else:
            conv.write_metric("LARGE_PARTY_LEAD_CREATED")
            conv.log.info(
                "Large party lead created successfully",
                lead_id=result.data.lead_id if result.data else None,
            )
        return create_normal_result(
            "The event inquiry has been submitted. Tell the customer in one short sentence that "
            "it's been submitted and the events team will be in touch, without repeating its "
            "details. Do NOT say a reservation is booked or confirmed. Then ask if there's "
            "anything else you can help with. " + _NO_CHANGES
        )

    if result.error_code == "MissingEmail":
        return create_error_result(
            "This inquiry needs an email address. Ask for it; don't say the inquiry was submitted."
        )
    conv.log.error("Large party lead creation failed", error_code=result.error_code)
    return _lead_failed(conv, service)
