from _gen import *  # <AUTO GENERATED>
from functions.cross_sell_utils import set_other_sites_line
from functions.handoff_utterances import get_handoff_prompt
from functions.mock_api_service import (
    SCENARIO_MENU,
    apply_test_scenario,
    get_scenario_by_id,
    get_scenario_menu_text,
)
from functions.provider_utils import invalidate_provider_context, qa_menu_enabled
from functions.start_function import set_max_bookable_party_size


@func_description(
    "Set the test scenario based on user selection. Use 0 to skip and use defaults."
)
@func_parameter(
    "scenario_number",
    "The scenario ID selected by the user (e.g., 101, 301), or 0 to skip/use defaults",
)
def set_test_scenario(conv: Conversation, flow: Flow, scenario_number: int):
    """Set the mock scenario and continue with testing.

    Pass 0 to skip scenario selection and use flow-based defaults.
    """

    if not qa_menu_enabled(conv):
        return "Test scenarios are unavailable in this environment. Continue the caller's task without selecting a scenario."

    # Handle skip/default case
    if scenario_number == 0:
        conv.log.info("Skipping test mode - using default scenarios")
        invalidate_provider_context(conv)
        conv.state.restaurant_qa_receipt = None
        conv.state.mock_scenario = None
        conv.state.test_scenario_id = 0
        conv.state.test_scenario_name = "Default (flow-based)"
        conv.state.transfer_disabled = False
        conv.state.contextual_handoff_utterance = get_handoff_prompt(conv)
        # start_function returned into test mode before setting it.
        set_max_bookable_party_size(conv)
        conv.exit_flow()
        line = f"Using default scenarios. BEEP {conv.state.greeting}"
        return f'DEFAULT SCENARIOS SET. Say: "{line}" Then wait for their answer.'

    # Handle "list" request (e.g., user says 999 or similar to see menu)
    if scenario_number == 999:
        return f"Here are all available scenarios:\n\n{get_scenario_menu_text()}\n\nPlease select a scenario number."

    # Look up the scenario
    scenario = get_scenario_by_id(scenario_number)

    if not scenario:
        conv.log.warning(
            "Invalid scenario number provided",
            scenario_number=scenario_number,
            scenario_number_type=type(scenario_number).__name__,
            available_scenarios=list(SCENARIO_MENU.keys())[
                :20
            ],  # Log first 20 for debugging
        )
        return f"Invalid scenario {scenario_number}. Say 'list' to see the full list."

    _, scenario_data = apply_test_scenario(conv, scenario_number)
    set_max_bookable_party_size(conv)
    set_other_sites_line(conv)

    # Exit the test_mode flow and let user proceed with their request
    conv.exit_flow()

    line = f"Test scenario {scenario_number} set. BEEP {conv.state.greeting}"
    # If this scenario has a test-only disclaimer (e.g. site closure), append it to the greeting
    test_disclaimer = scenario_data.get("test_greeting_disclaimer")
    if test_disclaimer:
        line = f"{line} {test_disclaimer}"
    return f'SCENARIO {scenario_number} SET. Say: "{line}" Then wait for their answer.'
