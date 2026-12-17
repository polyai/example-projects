from _gen import *  # <AUTO GENERATED>
from functions.start_function import start_function


@func_description("Select a location from the list provided, or NA")
@func_parameter(
    "restaurant_name",
    "Default to \"NA\" if user didn't explicitly specify the location. The restaurant the user is calling about, if they explicitly mention a valid location. Choose the location most similar to the user's response.",
)
def match_location_provided(conv: Conversation, flow: Flow, restaurant_name: str):
    if restaurant_name.upper() not in ["NA", "NONE", ""]:
        if restaurant_name in conv.state.disambiguate_site_names:
            conv.state.has_disambiguated_site = True
            conv.set_variant(restaurant_name)
            conv.exit_flow()
            return start_function(conv)
        else:
            return f"The specified restaurant name must be one of: {conv.state.disambiguate_site_names}"
    return "Ask the user again for which site they are calling about."
