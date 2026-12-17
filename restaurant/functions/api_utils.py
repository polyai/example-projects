from enum import StrEnum

from _gen import *  # <AUTO GENERATED>
from pydantic import BaseModel


class ErrorCode(StrEnum):
    INVALID_TOKEN = "Invalid or expired token"
    PERMISSION_DENIED = "Permission denied"
    REDIRECT_TO_HOST = "RedirectToHost"
    API_EXCEPTION = "APIException"
    INVALID_RID_OR_RES_ID = "InvalidRidOrReservationId"
    INVALID_GROUP_SIZE = "InvalidGroupSize"
    OVER_MAX_GROUP_SIZE = "OverMaxGroupSize"
    DATE_TIME_IN_PAST = "DateTimeInPast"
    RESTAURANT_CLOSED = "RestaurantClosed"
    INVALID_PARTY_SIZE = "InvalidPartySize"
    MISSING_PARTY_SIZE = "MissingPartySize"
    INVALID_DATE_TIME = "InvalidDateTime"
    MISSING_DATE_TIME = "MissingDateTime"
    INVALID_START_DATE_TIME = "InvalidStartDateTime"
    ILLEGAL_PHONE_NUMBER = "IllegalPhoneNumber"
    MISSING_PHONE_NUMBER = "MissingPhoneNumber"
    CANNOT_MODIFY_RESERVATION_IN_PAST = "CannotModifyReservationInPast"
    MISSING_FIRST_NAME = "FirstNameIsMissing"
    MISSING_LAST_NAME = "LastNameIsMissing"
    NOT_SCC_ENABLED = "RestaurantNotSCCEnabled"
    NO_AVAILABILITY = "NoAvailability"
    MISSING_NAME = "MissingName"
    INVALID_TABLE_TYPE = "InvalidTableType"
    REQUEST_TYPE_DISABLED = "RequestTypeDisabled"
    INVALID_LOCATION_ID = "InvalidLocationID"
    MISSING_LOCATION_ID = "MissingLocationID"
    MISSING_EMAIL = "MissingEmail"
    MISSING_EVENT_DESCRIPTION = "MissingEventDescription"
    UNSUPPORTED_EVENT_DETAILS = "UnsupportedEventDetails"
    INVALID_VERSION_OR_EXPERIENCE_ID = "InvalidVersionOrExperienceId"
    MISSING_PARTY_SIZE_PER_PRICE_TYPE = "MissingPartySizePerPriceType"


class ServiceResponse[T](BaseModel):
    """
    Generic envelope for all service responses
    """

    success: bool
    error_code: ErrorCode | None = None
    data: T | None = None


@func_description("[UTILS] Utils for API calls")
def api_utils(conv: Conversation):
    pass
