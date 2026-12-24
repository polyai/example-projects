from _gen import *  # <AUTO GENERATED>
from functions.api_utils import ErrorCode
from functions.large_party_service import (
    CreateLeadPayload,
    CreateLeadRequest,
    CreateLeadResponse,
    LargePartyService,
)


class MockLargePartyService(LargePartyService):
    """Mock implementation of LargePartyService for sandbox/scenario testing.

    Reads conv.state.mock_lp_scenario to determine behavior:
    - None / "success": Returns successful lead creation with fake lead_id
    - "failure": Returns API failure (success=False)
    - "auth_failure": Returns INVALID_TOKEN error
    """

    def __init__(self, conv: Conversation):
        super().__init__(conv)
        self.mock_scenario = conv.state.get("mock_lp_scenario") or "success"

    def create_lead(self, request: CreateLeadRequest) -> CreateLeadResponse:
        self.conv.log.info(
            "MockLargePartyService.create_lead called",
            scenario=self.mock_scenario,
            first_name=request.first_name,
            last_name=request.last_name,
            guest_count=request.guest_count,
            is_pii=True,
        )

        if self.mock_scenario == "auth_failure":
            return CreateLeadResponse(
                success=False,
                error_code=ErrorCode.INVALID_TOKEN,
            )

        if self.mock_scenario == "failure":
            return CreateLeadResponse(
                success=False,
                error_code=ErrorCode.API_EXCEPTION,
            )

        # Default: success
        return CreateLeadResponse(
            success=True,
            data=CreateLeadPayload(lead_id="mock-lead-12345"),
        )


@func_description("[UTILS] Mock large party service for sandbox testing")
def mock_large_party_service(conv: Conversation):
    pass
