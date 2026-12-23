import datetime as dt
from abc import ABC, abstractmethod
from http import HTTPStatus

from _gen import *  # <AUTO GENERATED>
from functions.api_utils import ErrorCode, ServiceResponse
from functions.config_utils import (
    get_current_time,
    get_large_party_email_recipient,
    get_large_party_phone_number_type,
    get_large_party_service_type,
    is_write_enabled,
)
from functions.provider_utils import (
    ProviderMode,
    provider_transport,
    resolve_conversation_provider,
)
from functions.transfer_call_custom_number import (
    _transfer_required_custom as transfer_call_custom_number,
)
from pydantic import BaseModel, Field
from requests import Response


class CreateLeadRequest(BaseModel):
    first_name: str | None = None
    last_name: str | None = None
    email_address: str | None = None
    phone_number: int
    country_code: int
    event_description: str | None = None
    # Not used by the services here; project-specific lead services read it.
    event_type: str | None = None
    start_datetime: dt.datetime | None = None
    guest_count: int | None = Field(default=None, gt=0)
    additional_info: str | None = None
    location_id: int | None = None


class CreateLeadPayload(BaseModel):
    lead_id: str


CreateLeadResponse = ServiceResponse[CreateLeadPayload]


class LargePartyService(ABC):
    def __init__(self, conv: Conversation):
        self.conv = conv  # Only for error logging. Please do not abuse conv.state to store variables :(

    def _get_json_from_response(self, res: Response) -> dict:
        try:
            return res.json() or {}
        except Exception as e:
            self.conv.log.error("Malformed JSON response", error=str(e))
            return {}

    def _lead_request_error(self, request: CreateLeadRequest) -> ErrorCode | None:
        required_fields = [
            (request.first_name, ErrorCode.MISSING_FIRST_NAME),
            (request.last_name, ErrorCode.MISSING_LAST_NAME),
            (request.event_description, ErrorCode.MISSING_EVENT_DESCRIPTION),
            (request.start_datetime, ErrorCode.MISSING_DATE_TIME),
            (request.guest_count, ErrorCode.MISSING_PARTY_SIZE),
        ]

        for value, error in required_fields:
            if value is None:
                return error

        now = get_current_time(self.conv)
        tz = request.start_datetime.tzinfo
        today = (now.astimezone(tz) if tz else now).date()
        if request.start_datetime.date() < today:
            return ErrorCode.DATE_TIME_IN_PAST
        return None

    @abstractmethod
    def create_lead(self, request: CreateLeadRequest) -> CreateLeadResponse:
        pass


class TripleSeatLargePartyService(LargePartyService):
    def __init__(self, conv: Conversation):
        super().__init__(conv)

        self.tripleseat = conv.integrations.tripleseat

        self.phone_number_type = get_large_party_phone_number_type(conv)

    def do_handoff(self) -> dict:
        """Fall back to restaurant handoff when Tripleseat integration fails."""
        self.conv.log.info(
            "Performing restaurant handoff as Tripleseat fallback",
            phone_number_type=self.phone_number_type,
        )
        handoff_to = (
            "LARGE_PARTY_CUSTOM" if self.phone_number_type == "custom" else "STANDARD"
        )
        return transfer_call_custom_number(
            self.conv, "large_party_submission_failed", handoff_to=handoff_to
        )

    def _map_error_codes(self, res: Response) -> ErrorCode:
        # The reply can quote the lead, the caller's contact details included: Studio only.
        self.conv.log.error("Tripleseat error reply", response=res.text, is_pii=True)
        if res.status_code == HTTPStatus.UNAUTHORIZED:
            self.conv.log.error("Invalid or expired token", status_code=res.status_code)
            return ErrorCode.INVALID_TOKEN

        self.conv.log.error("Unexpected API error", status_code=res.status_code)
        return ErrorCode.API_EXCEPTION

    def create_lead(self, request: CreateLeadRequest) -> CreateLeadResponse:
        error = self._lead_request_error(request)
        if error:
            return CreateLeadResponse(success=False, error_code=error)

        additional_fields = {
            "event_description": request.event_description,
            "event_date": request.start_datetime.strftime("%Y-%m-%d"),
            "start_time": request.start_datetime.strftime("%I:%M %p"),
            "guest_count": request.guest_count,
            "lead_source": "Phone",
        }

        if request.additional_info is not None:
            additional_fields["additional_information"] = request.additional_info
        lead_source_id = self._get_lead_source_id_from_lead_name("Phone")
        if lead_source_id is not None:
            additional_fields["lead_source_id"] = lead_source_id

        self.conv.log.info(
            "Creating Tripleseat lead via Paragon",
            endpoint="/v1/leads/create.json",
            is_pii=True,
        )

        try:
            res = self.tripleseat.create_lead(
                first_name=request.first_name,
                last_name=request.last_name,
                email_address=request.email_address,
                phone_number=f"+{request.country_code!s} {request.phone_number!s}",
                location_id=str(request.location_id) if request.location_id else None,
                additional_fields=additional_fields,
            )
        except Exception as e:
            self.conv.log.error("Tripleseat create_lead request failed", error=str(e))
            return CreateLeadResponse(success=False, error_code=ErrorCode.API_EXCEPTION)

        self.conv.log.info(
            "Received Tripleseat create_lead response",
            status_code=res.status_code,
            response_ok=res.ok,
            is_pii=True,
        )

        body = self._get_json_from_response(res)

        if res.ok:
            return CreateLeadResponse(
                success=True,
                data=CreateLeadPayload(lead_id=str(body.get("lead_id"))),
            )

        error_code = self._map_error_codes(res)
        return CreateLeadResponse(success=False, error_code=error_code)

    def _get_lead_source_id_from_lead_name(self, lead_name: str) -> int:
        self.conv.log.info(
            "Fetching Tripleseat sites via Paragon",
            endpoint="/v1/sites.json",
        )

        try:
            res = self.tripleseat.proxy_request(
                endpoint="/v1/sites.json",
                http_method="GET",
            )
        except Exception as e:
            self.conv.log.error(
                "Failed to get lead id. Skipping lead ID inclusion in lead requests.",
                error=str(e),
            )
            return None

        if not res.ok:
            self.conv.log.error(
                "Failed to get lead id. Skipping lead ID inclusion in lead requests.",
                status_code=res.status_code,
            )
            return None

        body = self._get_json_from_response(res)

        try:
            lead_source_name_to_id = {
                source.get("name"): source.get("id")
                for source in body[0]["site"]["lead_sources"]
            }
        except (AttributeError, IndexError, KeyError, TypeError) as e:
            self.conv.log.error(
                "Failed to read lead sources. Skipping lead ID inclusion in lead requests.",
                error=str(e),
                error_type=type(e).__name__,
            )
            return None

        lead_id = lead_source_name_to_id.get(lead_name)

        if not lead_id:
            self.conv.log.error(
                "Failed to find requested lead name. Skipping lead ID inclusion in lead requests.",
                lead_sources=lead_source_name_to_id,
            )

        return lead_id


class EmailLargePartyService(LargePartyService):
    """Sends large party leads via conv.send_email() (platform SES integration).

    Formats lead details into a plain-text email and sends it to the recipient
    configured in ``large_party_handling.handoff_details.email_recipient`` (or the
    legacy ``large_party_email_recipient`` variant attribute).

    Requires ``experimental_config.json`` with ``email.sending_enabled: true``.
    """

    def __init__(self, conv: Conversation):
        super().__init__(conv)
        self.recipient_email = self._get_recipient_email(conv)
        self.site_name = conv.variant.site_name or "Restaurant"

    @staticmethod
    def _get_recipient_email(conv) -> str:
        recipient = get_large_party_email_recipient(conv)
        if not recipient:
            raise ValueError(
                "EmailLargePartyService requires an email_recipient in large_party_handling "
                "handoff_details or the legacy 'large_party_email_recipient' variant attribute"
            )
        return recipient

    def create_lead(self, request: CreateLeadRequest) -> CreateLeadResponse:
        error = self._lead_request_error(request)
        if error:
            return CreateLeadResponse(success=False, error_code=error)

        subject = f"Large Party Inquiry - {self.site_name}"
        body = self._format_email_body(request)

        try:
            self.conv.send_email(
                to=self.recipient_email,
                subject=subject,
                body=body,
            )
        except Exception as e:
            self.conv.log.error(
                "Failed to send large party email",
                error=str(e),
                recipient=self.recipient_email,
            )
            return CreateLeadResponse(success=False, error_code=ErrorCode.API_EXCEPTION)

        self.conv.log.info(
            "Large party email sent",
            recipient=self.recipient_email,
            guest_count=request.guest_count,
        )
        return CreateLeadResponse(
            success=True,
            data=CreateLeadPayload(lead_id="email-sent"),
        )

    def _format_email_body(self, request: CreateLeadRequest) -> str:
        phone = f"+{request.country_code} {request.phone_number}"
        event_date = request.start_datetime.strftime("%A, %B %d, %Y")
        event_time = request.start_datetime.strftime("%I:%M %p")

        lines = [
            f"New Large Party Inquiry - {self.site_name}",
            "",
            "Customer Details:",
            "─────────────────",
            f"Name: {request.first_name} {request.last_name}",
            f"Phone: {phone}",
        ]

        if request.email_address:
            lines.append(f"Email: {request.email_address}")

        lines += [
            "",
            "Event Details:",
            "──────────────",
            f"Date: {event_date}",
            f"Time: {event_time}",
            f"Party Size: {request.guest_count} guests",
            f"Event Description: {request.event_description}",
        ]

        if request.additional_info:
            lines += [
                "",
                "Additional Notes:",
                "─────────────────",
                request.additional_info,
            ]

        lines += [
            "",
            "─────────────────",
            "This inquiry was submitted via phone through PolyAI.",
            f"Conversation ID: {self.conv.id}",
        ]

        return "\n".join(lines)


class RestaurantHandoffLargePartyService(LargePartyService):
    """Handles large party inquiries by transferring the call to the restaurant.

    Used when handoff_method is 'restaurant' in the large_party_handling JSON.
    Rather than creating a Tripleseat lead, this service transfers the caller
    directly to the restaurant phone number.

    phone_number_type controls which number is used:
      'default' — the standard transfer number configured on the variant
      'custom'  — the explicit custom_phone_number from handoff_details
    """

    def __init__(self, conv: Conversation):
        super().__init__(conv)
        self.phone_number_type = get_large_party_phone_number_type(conv)

    def create_lead(self, request: CreateLeadRequest) -> CreateLeadResponse:
        """Not used for restaurant handoff — callers should use do_handoff() instead."""
        return CreateLeadResponse(
            success=True, data=CreateLeadPayload(lead_id="restaurant-handoff")
        )

    def do_handoff(self, reason: str = "restaurant_max_group_size") -> dict:
        """Transfer the call to the restaurant phone number."""
        self.conv.log.info(
            "Performing restaurant handoff for large party",
            phone_number_type=self.phone_number_type,
        )

        handoff_to = (
            "LARGE_PARTY_CUSTOM" if self.phone_number_type == "custom" else "STANDARD"
        )
        return transfer_call_custom_number(self.conv, reason, handoff_to=handoff_to)


class OpenTableLargePartyService(LargePartyService):
    def __init__(self, conv, decision):
        super().__init__(conv)
        self.decision = decision

    def create_lead(self, request):
        # The installed SDK exposes dynamic operations, not this operation's
        # deployed request schema. No verified mapping carries the required
        # description/notes yet; never silently discard the caller's details.
        if request.event_description or request.additional_info:
            return CreateLeadResponse(
                success=False, error_code=ErrorCode.UNSUPPORTED_EVENT_DETAILS
            )

        if not request.email_address:
            return CreateLeadResponse(success=False, error_code=ErrorCode.MISSING_EMAIL)
        body = {
            "firstName": request.first_name,
            "lastName": request.last_name,
            "phoneNumber": f"+{request.country_code} {request.phone_number}",
            "email": request.email_address,
            "eventDate": request.start_datetime.strftime("%Y-%m-%d"),
            "eventTime": request.start_datetime.strftime("%H:%M"),
            "partySize": request.guest_count,
            "eventType": request.event_type or "Other",
            "flexibleDate": False,
        }
        try:
            response = provider_transport(self.conv, self.decision).operation(
                "private_dining_lead_create", rid=self.decision.restaurant_id, json=body
            )
        except Exception as error:
            self.conv.write_metric("API_ERROR", type(error).__name__)
            self.conv.log.error(
                "Private dining OpenTable request failed",
                error_class=type(error).__name__,
            )
            return CreateLeadResponse(success=False, error_code=ErrorCode.API_EXCEPTION)
        if not response.ok:
            self.conv.write_metric("API_ERROR", "UpstreamHTTPError")
            return CreateLeadResponse(success=False, error_code=ErrorCode.API_EXCEPTION)
        return CreateLeadResponse(success=True)


def get_large_party_service(conv: Conversation) -> LargePartyService:
    """Factory function to create and return a LargePartyService instance.

    Service type is resolved from large_party_handling.handoff_method (new) or
    the large_party_service_type variant attribute (backward compat).

    Supported types:
      'tripleseat'      — TripleSeatLargePartyService (creates a Tripleseat lead)
      'private_dining'  — TripleSeatLargePartyService (same as tripleseat)
      'restaurant'      — RestaurantHandoffLargePartyService (transfers the call)
      'email'           — EmailLargePartyService (sends an email lead)

    In any non-write-enabled environment (see config_utils.is_write_enabled),
    both lead-creation types always use MockLargePartyService: a sandbox/draft
    call must never create a real Tripleseat lead or send a real email, the same
    guarantee booking_service.get_booking_service makes for bookings.
    """
    service_type = get_large_party_service_type(conv)
    if service_type == "opentable":
        decision = resolve_conversation_provider(conv)
        if decision.mode == ProviderMode.SIMULATION:
            # Imported here: mock_large_party_service imports this module (circular import).
            from functions.mock_large_party_service import MockLargePartyService

            return MockLargePartyService(conv=conv)
        return OpenTableLargePartyService(conv, decision)

    # Restaurant handoff: transfers the call, no external API needed.
    if service_type == "restaurant":
        conv.log.info("Creating RestaurantHandoffLargePartyService")
        return RestaurantHandoffLargePartyService(conv=conv)

    # Checked before the mock so sandbox behaves like live for a mistyped method: a transfer
    # needs no integration the site may not have.
    if service_type not in ("email", "tripleseat", "private_dining"):
        conv.log.warning(
            f"Unknown large_party_service_type: {service_type}, defaulting to restaurant handoff"
        )
        return RestaurantHandoffLargePartyService(conv=conv)

    # Every remaining type creates a lead or sends an email, so outside live they are mocked.
    if not is_write_enabled(conv):
        # Imported here: mock_large_party_service imports this module (circular import).
        from functions.mock_large_party_service import MockLargePartyService

        conv.log.info(
            "Creating MockLargePartyService (non-live environment)",
            env=conv.env,
        )
        return MockLargePartyService(conv=conv)

    # Email service uses conv.send_email() (platform-internal), not an external
    # API — only reached here once write_enabled has confirmed this is real.
    if service_type == "email":
        conv.log.info("Creating EmailLargePartyService")
        return EmailLargePartyService(conv=conv)

    conv.log.info("Creating TripleSeatLargePartyService", service_type=service_type)
    return TripleSeatLargePartyService(conv=conv)


@func_description("[UTILS] Large party service")
def large_party_service(conv: Conversation):
    pass
