import hashlib
import json
from dataclasses import dataclass
from enum import StrEnum
from urllib.parse import quote

from _gen import *  # <AUTO GENERATED>


@func_description("[UTIL] Restaurant provider resolution; do not call directly.")
def provider_utils(conv: Conversation):
    pass


class ProviderConfigurationError(RuntimeError):
    pass


class ProviderMode(StrEnum):
    SIMULATION = "simulation"
    # conv.connectors.opentable: the OpenTable connector attached in Agent Studio.
    CONNECTOR = "connector"
    # conv.integrations.opentable with the project's `opentable_api` secret, for a project
    # without the connector that sets settings.opentable_via_integration.
    INTEGRATION = "integration"


REAL_MODES = frozenset({ProviderMode.CONNECTOR, ProviderMode.INTEGRATION})


@dataclass(frozen=True)
class ProviderDecision:
    mode: ProviderMode
    variant_id: str | None
    restaurant_id: str | None = None
    writes_authorized: bool = False
    qa_scenario_id: int | None = None
    variant_name: str | None = None
    environment: str | None = None


_PLATFORM_URL = "https://platform.opentable.com"
_INHOUSE_URL = f"{_PLATFORM_URL}/inhouse/v1"
_GUEST_SEARCH_URL = f"{_PLATFORM_URL}/api/v1/guestsearch"
# Where each OpenTable operation goes on the integration route: method, base URL and path.
# The connector's operations of the same names carry their own routes.
OPERATION_ROUTES = {
    "availability_get": ("GET", _INHOUSE_URL, "availability/{rid}"),
    "consumer_availability_get": ("GET", _PLATFORM_URL, "availability/{rid}"),
    "experiences_get": ("GET", _INHOUSE_URL, "booking/experiences/{rid}"),
    "availability_metadata_get": (
        "GET",
        _PLATFORM_URL,
        "v2/availability-metadata/{rid}",
    ),
    "slot_lock": ("POST", _INHOUSE_URL, "booking/{rid}/locks"),
    "reservation_create": ("POST", _INHOUSE_URL, "booking/{rid}/reservations"),
    "reservations_search": ("POST", _INHOUSE_URL, "booking/{rid}/reservations/search"),
    "reservation_update": (
        "PUT",
        _INHOUSE_URL,
        "booking/{rid}/reservations/{reservation_id}",
    ),
    "reservation_cancel": (
        "DELETE",
        _INHOUSE_URL,
        "booking/{rid}/reservations/{reservation_id}",
    ),
    "guests_search": (
        "POST",
        _GUEST_SEARCH_URL,
        "restaurants/{rid}/guests/structuredSearch",
    ),
    "private_dining_lead_create": (
        "POST",
        _PLATFORM_URL,
        "privatedining/restaurant/{rid}/leads",
    ),
}
OPERATIONS = frozenset(OPERATION_ROUTES)
READ_OPERATIONS = frozenset(
    {
        "availability_get",
        "consumer_availability_get",
        "experiences_get",
        "availability_metadata_get",
        "reservations_search",
        "guests_search",
    }
)


# The dev Restaurant project tests against OpenTable's sandbox restaurant, whatever
# RID its variants carry. Every other project books against its variant's own RID.
DEV_PROJECT_IDS = frozenset({"PROJECT-ONILHMAZ"})
DEV_TEST_RID = "266641"
CONNECTOR_NAME = "opentable"


def restaurant_rid(conv):
    """The OpenTable restaurant ID for this call: the dev test RID, else the variant's rid."""
    if conv.project_id in DEV_PROJECT_IDS:
        return DEV_TEST_RID
    rid = conv.variant.rid
    if isinstance(rid, str):
        rid = rid.strip()
    if rid is None or not str(rid):
        return None
    if (
        not isinstance(rid, (str, int))
        or isinstance(rid, bool)
        or not str(rid).isascii()
        or not str(rid).isdigit()
        or not str(rid).strip("0")
    ):
        raise ProviderConfigurationError("Selected restaurant RID is invalid")
    return str(rid)


def has_connector(conv):
    """True when the project has an `opentable` connector, added in Agent Studio."""
    try:
        return getattr(conv.connectors, CONNECTOR_NAME, None) is not None
    except (AttributeError, NotImplementedError):
        return False


def parse_request(*, base_url, endpoint, method):
    """The OpenTable operation a booking-service request names: (name, rid, reservation_id)."""
    parts = endpoint.split("/")
    reservation_id = None
    if parts[0] == "availability" and len(parts) == 2:
        rid = parts[1]
        name = (
            "availability_get"
            if "/inhouse/v1" in base_url
            else "consumer_availability_get"
        )
    elif parts[:2] == ["booking", "experiences"] and len(parts) == 3:
        rid, name = parts[2], "experiences_get"
    elif (
        parts[:2] == ["v2", "availability-metadata"]
        and len(parts) == 3
        and method == "GET"
    ):
        rid, name = parts[2], "availability_metadata_get"
    elif parts[0] == "booking" and len(parts) >= 3:
        rid = parts[1]
        if parts[2:] == ["locks"] and method == "POST":
            name = "slot_lock"
        elif parts[2:] == ["reservations", "search"] and method == "POST":
            name = "reservations_search"
        elif parts[2:] == ["reservations"] and method == "POST":
            name = "reservation_create"
        elif (
            len(parts) == 4
            and parts[2] == "reservations"
            and method in {"PUT", "DELETE"}
        ):
            name = "reservation_update" if method == "PUT" else "reservation_cancel"
            reservation_id = parts[3]
        else:
            raise ProviderConfigurationError("Unsupported reservation operation")
    elif (
        parts[:2] == ["privatedining", "restaurant"]
        and len(parts) == 4
        and parts[3] == "leads"
    ):
        rid, name = parts[2], "private_dining_lead_create"
    else:
        raise ProviderConfigurationError("Unsupported OpenTable operation")
    return name, rid, reservation_id


def _path_segment(value):
    text = "" if value is None else str(value)
    if not text.strip() or text in {".", ".."}:
        raise ProviderConfigurationError("OpenTable reservation ID is invalid")
    return quote(text, safe="")


class OpenTableTransport:
    """OpenTable calls, through the connector or the integration the decision picked.

    CONNECTOR calls the attached connector's operation of the same name,
    conv.connectors.opentable.<operation>(rid=..., reservationId=..., params=..., json=...);
    Janus holds the credential. INTEGRATION calls conv.integrations.opentable.proxy_request on
    the operation's route in OPERATION_ROUTES with the project's `opentable_api` secret. Either
    way, an operation is sent only for the decision's RID, only if it is a known operation, a
    write only when the decision authorizes writes, and only while the call still resolves to
    the same decision; never to a URL the caller passed in. Responses are requests.Response.

    A failed call (a missing secret included) is a provider failure in every environment:
    callers report an API error, and a branch call does not switch to simulation.
    """

    def __init__(self, conv, decision):
        self.conv = conv
        self.decision = decision

    def operation(self, name, *, rid, params=None, json=None, reservation_id=None):
        d = self.decision
        if (
            d.mode not in REAL_MODES
            or str(rid) != d.restaurant_id
            or name not in OPERATIONS
            or (name not in READ_OPERATIONS and not d.writes_authorized)
        ):
            raise ProviderConfigurationError("OpenTable operation is not authorized")
        if resolve_conversation_provider(self.conv) != d:
            raise ProviderConfigurationError("Selected restaurant capability changed")
        # Imported here: booking_service and guest_search import this module (circular import).
        from functions.booking_service import DINING_AREA_LOOKUP_TIMEOUT, TIMEOUT
        from functions.guest_search import GUEST_SEARCH_TIMEOUT

        method, base_url, path = OPERATION_ROUTES[name]
        timeouts = {
            "guests_search": GUEST_SEARCH_TIMEOUT,
            "availability_metadata_get": DINING_AREA_LOOKUP_TIMEOUT,
        }
        segment = _path_segment(reservation_id) if "{reservation_id}" in path else None
        if d.mode == ProviderMode.CONNECTOR:
            kwargs = {"rid": str(rid)}
            if segment is not None:
                kwargs["reservationId"] = segment
            if params is not None:
                kwargs["params"] = params
            if json is not None:
                kwargs["json"] = json
            return getattr(self.conv.connectors.opentable, name)(**kwargs)
        return self.conv.integrations.opentable.proxy_request(
            endpoint=path.format(rid=rid, reservation_id=segment),
            http_method=method,
            base_url=base_url,
            params=params,
            body=json,
            timeout=timeouts.get(name, TIMEOUT),
        )

    def request(self, *, base_url, endpoint, method, data, params):
        name, rid, reservation_id = parse_request(
            base_url=base_url, endpoint=endpoint, method=method
        )
        return self.operation(
            name,
            rid=rid,
            params=params,
            json=data if data else None,
            reservation_id=reservation_id,
        )


def resolve_conversation_provider(conv):
    """Pick how this call reaches OpenTable, or that it simulates.

    A QA fixture (sandbox/draft only) selects simulation. With a
    restaurant RID, the attached OpenTable connector selects CONNECTOR; without it,
    settings.opentable_via_integration set to true selects INTEGRATION. With neither, a write
    environment fails closed and anything else simulates. Writes are allowed only in live
    and pre-release. The `opentable_api` secret can't be seen from here: a missing one fails
    each INTEGRATION call, never simulates.
    """
    # Imported here: config_utils imports this module (circular import).
    from functions.config_utils import (
        is_using_mocks,
        is_write_enabled,
        opentable_via_integration,
    )

    name = conv.variant_name
    variants = conv.variants
    if (
        not isinstance(name, str)
        or not isinstance(variants, dict)
        or name not in variants
    ):
        raise ProviderConfigurationError(
            "Select a restaurant before resolving its provider"
        )
    receipt = valid_qa_receipt(conv)
    if receipt is not None:
        return ProviderDecision(
            ProviderMode.SIMULATION, None, qa_scenario_id=receipt["scenario_id"]
        )
    if conv.state.get("restaurant_qa_receipt") is not None:
        invalidate_provider_context(conv)
        conv.state.restaurant_qa_receipt = None
    if is_using_mocks(conv):
        return ProviderDecision(ProviderMode.SIMULATION, None)
    rid = restaurant_rid(conv)
    mode = None
    if rid is not None:
        if has_connector(conv):
            mode = ProviderMode.CONNECTOR
        elif opentable_via_integration(conv):
            mode = ProviderMode.INTEGRATION
    if mode is not None:
        return ProviderDecision(
            mode,
            None,
            restaurant_id=rid,
            writes_authorized=is_write_enabled(conv),
            variant_name=name,
            environment=conv.env,
        )
    if is_write_enabled(conv):
        raise ProviderConfigurationError(
            "Disconnected live restaurant cannot confirm bookings"
        )
    return ProviderDecision(ProviderMode.SIMULATION, None)


def qa_menu_enabled(conv):
    config = conv.real_time_config if isinstance(conv.real_time_config, dict) else {}
    settings = config.get("settings", {})
    if conv.env not in {"sandbox", "draft"}:
        return False
    if not isinstance(settings, dict):
        return False
    if settings.get("restaurant_qa_menu") is not None:
        return settings.get("restaurant_qa_menu") is True
    # Setting left unset: a test case that names its fixture
    # (integration_attributes.test_scenario_id) selects it, but only where the call wouldn't
    # reach OpenTable (a connector with no RID for the site simulates anyway), so real
    # OpenTable calls are never replaced.
    attributes = conv.integration_attributes
    return (
        not _connected_with_rid(conv)
        and isinstance(attributes, dict)
        and attributes.get("test_scenario_id") not in (None, "")
        and not _opted_in_with_rid(conv)
    )


def _connected_with_rid(conv):
    """True when the OpenTable connector is attached and the selected site has a RID."""
    if not has_connector(conv):
        return False
    try:
        return restaurant_rid(conv) is not None
    except ProviderConfigurationError:
        return True


def _opted_in_with_rid(conv):
    """True when settings.opentable_via_integration is on and the selected site has a RID."""
    # Imported here: config_utils imports this module (circular import).
    from functions.config_utils import opentable_via_integration

    if not opentable_via_integration(conv) or conv.variant is None:
        return False
    try:
        return restaurant_rid(conv) is not None
    except ProviderConfigurationError:
        return True


def _qa_variant_fingerprint(conv):
    return hashlib.sha256(
        json.dumps(
            {
                "name": conv.variant_name,
                "record": dict(conv.variants[conv.variant_name]),
            },
            sort_keys=True,
        ).encode()
    ).hexdigest()


def valid_qa_receipt(conv):
    receipt = conv.state.get("restaurant_qa_receipt")
    if not qa_menu_enabled(conv) or not isinstance(receipt, dict):
        return None
    # Imported here: mock_api_service imports this module (circular import).
    from functions.mock_api_service import SCENARIO_MENU

    number = receipt.get("scenario_id")
    if type(number) is not int or number not in SCENARIO_MENU:
        return None
    scenario = SCENARIO_MENU[number][0]
    try:
        if (
            receipt.get("origin") != "apply_test_scenario"
            or receipt.get("env") != conv.env
            or receipt.get("variant") != conv.variant_name
            or receipt.get("variant_fingerprint") != _qa_variant_fingerprint(conv)
            or receipt.get("scenario_name") != scenario.name
            or conv.state.get("mock_scenario") != scenario.name
            or conv.state.get("test_scenario_id") != number
        ):
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return receipt


def booking_phase_scope(conv):
    """The call, site and provider the booking work in progress belongs to.

    An equality witness for navigation, never permission to read or write. Includes environment
    and selected name even for blank-RID demonstration mode. Raises ProviderConfigurationError
    when the site has no usable provider.
    """
    return {
        "account": conv.account_id,
        "project": conv.project_id,
        "call": conv.id,
        "variant": conv.variant_name,
        "environment": conv.env,
        "provider": repr(resolve_conversation_provider(conv)),
    }


# What the system prompt and the experiences topic show when the site lists none.
NO_EXPERIENCES = "No bookable experiences are listed."


def set_formatted_experiences(conv, formatted=""):
    """Set the site's bookable experiences, which the system prompt and the experiences topic
    render, or NO_EXPERIENCES when there are none. Every write goes through here, so the value is
    never empty: the platform leaves a {{vrbl:}} with an empty value as its raw tag."""
    conv.state.formatted_experiences = formatted or NO_EXPERIENCES


def invalidate_provider_context(conv):
    """Mode transitions cannot reuse an earlier provider's proposals or data."""
    overrides = conv.state.get("test_config_overrides")
    if isinstance(overrides, dict):
        for key in overrides:
            conv.state.pop(key, None)
    for key in (
        "make_booking_enabled",
        "experiences_enabled",
        "private_events_enabled",
        "amend_booking_enabled",
        "cancel_booking_enabled",
        "sister_site_bookings_enabled",
        "max_party_size",
    ):
        conv.state.pop(key, None)
    conv.state.test_config_overrides = None
    conv.state.mock_current_time = None
    conv.state.mock_scenario = None
    conv.state.test_scenario_id = None
    conv.state.test_scenario_name = None
    conv.state.test_scenario_description = None
    conv.state.restaurant_write_proposal = None
    conv.state.restaurant_modify_availability = None
    conv.state.restaurant_modify_write_authorization = None
    conv.state.restaurant_phone_proposal = None
    conv.state.restaurant_phone_authorization = None
    conv.state.restaurant_collected_contact = None
    conv.state.restaurant_lookup_contact = None
    conv.state.availability_data = None
    conv.state.restaurant_selected_availability = None
    conv.state.res_token = None
    conv.state.bookings = None
    conv.state.booking = None
    conv.state.active_experiences = None
    conv.state.experience_availability = None
    conv.state.selected_experience = None
    conv.state.selected_experience_name = None
    conv.state.party_size_per_price_type = None
    set_formatted_experiences(conv)
    # Imported here: guest_search imports this module (circular import).
    from functions.guest_search import clear_guest_identity

    clear_guest_identity(conv)


def provider_transport(conv, decision):
    if decision.mode not in REAL_MODES:
        raise ProviderConfigurationError("OpenTable calls need a restaurant RID")
    return OpenTableTransport(conv, decision)
