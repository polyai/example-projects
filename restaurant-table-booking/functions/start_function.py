import datetime as dt
import re

from _gen import *  # <AUTO GENERATED>
from functions.booking_service import GetActiveExperiencesRequest, get_booking_service
from functions.config_utils import (
    DEFAULT_MAX_PARTY_SIZE,
    SiteTimezoneError,
    _string_to_bool,
    get_address_line,
    get_address_topic_actions,
    get_allow_transfer_ooh,
    get_current_time,
    get_disambiguation,
    get_email_topic_actions,
    get_emergency_number,
    get_experiences_enabled,
    get_max_party_size,
    get_menu_topic_actions,
    get_phone_line,
    get_restaurant_id,
    get_supported_languages,
    get_take_out_line,
    is_web_chat,
)
from functions.config_utils import (
    is_using_mocks as is_using_mocks,
)
from functions.config_utils import (
    is_write_enabled as is_write_enabled,
)
from functions.confirm_conversation_language import (
    LANGUAGE_DISPLAY_NAMES,
    allowed_language_names,
)
from functions.guest_search import (
    is_guest_recognition_greeting_enabled,
    run_guest_search,
)
from functions.handoff_utterances import get_handoff_prompt
from functions.language_utils import (
    MissingLanguageEntry,
    language_entry,
    set_language_rules,
)
from functions.mock_api_service import SCENARIO_MENU, apply_test_scenario
from functions.provider_utils import (
    ProviderConfigurationError,
    qa_menu_enabled,
    restaurant_rid,
    set_formatted_experiences,
)
from functions.sms_capability import initialize
from functions.transfer_call import _destination
from functions.util_functions import US_TERRITORIES, site_country, spoken_amount
from functions.utterances import sync_delay_control_vars

IVR_LANGUAGE_NAMES = {
    "en-GB": "English",
    "en-US": "English",
    "es-US": "Spanish",
    "fr-CA": "French",
    "pt-BR": "Portuguese",
    "de-DE": "German",
    "it-IT": "Italian",
}


def calculate_easter(year):
    # Meeus/Jones/Butcher Gregorian algorithm
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l_value = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_value) // 451
    month = (h + l_value - 7 * m + 114) // 31
    day = ((h + l_value - 7 * m + 114) % 31) + 1
    return dt.date(year, month, day)


def get_nth_weekday(year, month, weekday, n):
    """Get the date of the nth weekday (0=Monday) in a given month"""
    count = 0
    for day in range(31):
        try:
            current = dt.date(year, month, day + 1)
        except ValueError:
            break
        if current.weekday() == weekday:
            count += 1
            if count == n:
                return current
    return None


def get_last_weekday(year, month, weekday):
    """Get the last weekday (0=Monday) in a given month"""
    last_day = (
        dt.date(year, month + 1, 1) - dt.timedelta(days=1)
        if month < 12
        else dt.date(year, 12, 31)
    )
    while last_day.weekday() != weekday:
        last_day -= dt.timedelta(days=1)
    return last_day


# Site country -> its holiday list. The Crown dependencies keep the UK's holidays.
NAMED_DATES_REGIONS = {
    "GB": "uk",
    "JE": "uk",
    "GG": "uk",
    "IM": "uk",
    "IE": "ie",
    "AU": "aus",
    "CA": "ca",
    "US": "us",
    **dict.fromkeys(US_TERRITORIES, "us"),
}


def named_dates_region(country):
    """Holiday list for a site's country; None (no named holidays) for any other or unknown one."""
    return NAMED_DATES_REGIONS.get(country)


# rules.txt's holiday list for a site whose country has none. Never empty: the platform leaves a
# {{vrbl:}} with an empty value as its raw tag.
NO_NAMED_DAYS = "None."


def set_named_days(conv):
    """Set named_days to the holidays of the site's country, from its timezone; NO_NAMED_DAYS if
    it has none."""
    region = named_dates_region(site_country(conv))
    conv.state.named_days = (
        get_named_dates(conv, region) if region else ""
    ) or NO_NAMED_DAYS


def get_named_dates(conv, country):
    today = get_current_time(conv).date()
    year = today.year
    next_year = year + 1

    def include(d):
        return d >= today

    def fixed(m, d, y):
        return dt.date(y, m, d)

    def format(d, name):
        return f"{d.strftime('%A')} {ordinal_suffix(d.day)} of {d.strftime('%B %Y')}: {name}"

    def holidays_for_country(y, country):
        easter = calculate_easter(y)
        good_friday = easter - dt.timedelta(days=2)
        easter_monday = easter + dt.timedelta(days=1)

        if country.lower() == "us":
            return [
                (fixed(1, 1, y), "New Year’s Day"),
                (fixed(2, 14, y), "Valentine’s Day"),
                (get_nth_weekday(y, 2, 0, 3), "Presidents' Day"),
                (good_friday, "Good Friday"),
                (easter, "Easter Sunday"),
                (get_nth_weekday(y, 5, 6, 2), "Mother’s Day"),
                (get_last_weekday(y, 5, 0), "Memorial Day"),
                (fixed(6, 19, y), "Juneteenth"),
                (get_nth_weekday(y, 6, 6, 3), "Father’s Day"),
                (fixed(7, 4, y), "Independence Day"),
                (get_nth_weekday(y, 9, 0, 1), "Labor Day"),
                (get_nth_weekday(y, 10, 0, 2), "Columbus/Indigenous Peoples’ Day"),
                (fixed(10, 31, y), "Halloween"),
                (fixed(11, 11, y), "Veterans Day"),
                (get_nth_weekday(y, 11, 3, 4), "Thanksgiving"),
                (fixed(12, 25, y), "Christmas Day"),
            ]

        elif country.lower() == "uk":
            mothers_day = easter - dt.timedelta(weeks=3)
            fathers_day = get_nth_weekday(y, 6, 6, 3)
            return [
                (good_friday, "Good Friday"),
                (easter, "Easter Sunday"),
                (easter_monday, "Easter Monday"),
                (mothers_day, "Mother’s Day"),
                (get_nth_weekday(y, 5, 0, 1), "Early May Bank Holiday"),
                (get_last_weekday(y, 5, 0), "Spring Bank Holiday"),
                (fathers_day, "Father’s Day"),
                (get_last_weekday(y, 8, 0), "Summer Bank Holiday"),
                (fixed(12, 25, y), "Christmas Day"),
                (fixed(12, 26, y), "Boxing Day"),
                (fixed(1, 1, y + 1), "New Year’s Day"),
            ]

        elif country.lower() in ["australia", "aus"]:
            anzac_day = fixed(4, 25, y)
            mothers_day = get_nth_weekday(y, 5, 6, 2)
            fathers_day = get_nth_weekday(y, 9, 6, 1)
            kings_birthday = get_nth_weekday(y, 6, 0, 2)
            return [
                (fixed(1, 1, y), "New Year’s Day"),
                (fixed(1, 26, y), "Australia Day"),
                (good_friday, "Good Friday"),
                (easter, "Easter Sunday"),
                (easter_monday, "Easter Monday"),
                (anzac_day, "ANZAC Day"),
                (mothers_day, "Mother’s Day"),
                (kings_birthday, "King’s Birthday"),
                (fathers_day, "Father’s Day"),
                (fixed(12, 25, y), "Christmas Day"),
                (fixed(12, 26, y), "Boxing Day"),
            ]

        elif country.lower() == "ie":
            mothers_day = easter - dt.timedelta(weeks=3)  # Same as UK Mother’s Day
            fathers_day = get_nth_weekday(y, 6, 6, 3)  # 3rd Sunday in June
            return [
                (fixed(1, 1, y), "New Year’s Day"),
                (fixed(2, 14, y), "Valentine’s Day"),
                (fixed(3, 17, y), "St Patrick’s Day"),
                (good_friday, "Good Friday"),
                (easter, "Easter Sunday"),
                (easter_monday, "Easter Monday"),
                (mothers_day, "Mother’s Day"),
                (
                    get_nth_weekday(y, 5, 0, 1),
                    "May Day Bank Holiday",
                ),  # First Monday in May
                (
                    get_nth_weekday(y, 6, 0, 1),
                    "June Bank Holiday",
                ),  # First Monday in June
                (fathers_day, "Father’s Day"),
                (
                    get_nth_weekday(y, 8, 0, 1),
                    "August Bank Holiday",
                ),  # First Monday in August
                (fixed(10, 31, y), "Halloween"),
                (
                    get_last_weekday(y, 10, 0),
                    "October Bank Holiday",
                ),  # Last Monday in October
                (fixed(12, 24, y), "Christmas Eve"),
                (fixed(12, 25, y), "Christmas Day"),
                (fixed(12, 26, y), "St Stephen’s Day"),
                (fixed(12, 31, y), "New Year’s Eve"),
            ]

        elif country.lower() == "ca":
            family_day = get_nth_weekday(
                y, 2, 0, 3
            )  # 3rd Monday in February (most provinces)
            victoria_day = dt.date(y, 5, 24) - dt.timedelta(
                days=dt.date(y, 5, 24).weekday()
            )
            return [
                (fixed(1, 1, y), "New Year’s Day"),
                (fixed(2, 14, y), "Valentine’s Day"),
                (good_friday, "Good Friday"),
                (easter, "Easter Sunday"),
                (easter_monday, "Easter Monday"),
                (family_day, "Family Day"),
                (get_nth_weekday(y, 5, 6, 2), "Mother’s Day"),
                (victoria_day, "Victoria Day"),
                (fixed(7, 1, y), "Canada Day"),
                (
                    get_nth_weekday(y, 8, 0, 1),
                    "Civic Holiday (also called Heritage Day, British Columbia Day, New Brunswick Day, Terry Fox Day, Natal Day or August long weekend)",
                ),
                (get_nth_weekday(y, 6, 6, 3), "Father’s Day"),
                (get_nth_weekday(y, 9, 0, 1), "Labour Day"),
                (fixed(9, 30, y), "National Day for Truth and Reconciliation"),
                (get_nth_weekday(y, 10, 0, 2), "Thanksgiving"),
                (fixed(10, 31, y), "Halloween"),
                (fixed(11, 11, y), "Remembrance Day"),
                (fixed(12, 25, y), "Christmas Day"),
                (fixed(12, 26, y), "Boxing Day"),
            ]

        else:
            raise ValueError(f"Unsupported country: {country}")

    # Aggregate holidays for both years
    holidays = []
    for y in [year, next_year]:
        holidays += holidays_for_country(y, country)

    holidays = [(d, name) for d, name in holidays if include(d)]
    holidays.sort(key=lambda x: x[0])
    return "\n".join(f"[{format(d, name)}]" for d, name in holidays)


def set_datetime(conv: Conversation):
    # The platform clock, so a test case's simulated_at reaches the date variables and the
    # out-of-hours check.
    now = get_current_time(conv)
    conv.state.now = now.isoformat()
    conv.state.current_date = now.strftime("%A %d-%m-%Y")
    conv.state.current_weekday = now.strftime("%A")
    conv.state.current_time = now.strftime("%H:%M")
    conv.state.formatted_date_time = now.strftime("%A, %B %d, %Y at %I:%M %p")


def ordinal_suffix(day):
    if 11 <= day % 100 <= 13:
        return f"{day}th"
    else:
        return f"{day}{'st' if day % 10 == 1 else 'nd' if day % 10 == 2 else 'rd' if day % 10 == 3 else 'th'}"


def set_max_bookable_party_size(conv: Conversation):
    """The make_booking step sends a party over this size straight to the availability check,
    so the caller isn't asked for a date and time first.

    Test mode sets it again after a scenario is picked, since that can change the limit.
    """
    try:
        conv.state.max_bookable_party_size = get_max_party_size(conv)
    except ValueError:
        conv.state.max_bookable_party_size = DEFAULT_MAX_PARTY_SIZE


def get_disambiguations(conv: Conversation):
    """Check if dismabigaution needed"""
    disamb_list: list = get_disambiguation(conv)
    disamb_dict = {}
    # Convert list to dictionary for faster lookups
    for site in disamb_list:
        disamb_dict[site.get("dnis", "")] = {
            "site_names": site["site_names"],
            "disambiguation_utterance": site["disambiguation_utterance"],
        }

    return disamb_dict


def _site_restaurant_id(conv: Conversation):
    """The site's OpenTable restaurant id, or None when it has none (or one that isn't valid)."""
    try:
        return restaurant_rid(conv)
    except ProviderConfigurationError:
        return None


def set_site_identity(conv: Conversation):
    """The agent's identity and the client style line for the system prompt, worded so a site
    that sets no agent name or style still reads as a sentence."""
    agent = (conv.variant.agent_name or "").strip()
    style = (conv.variant.style_guide or "").strip()
    conv.state.agent_identity = (
        f"{agent}, a virtual assistant" if agent else "a virtual assistant"
    )
    # The platform leaves a {{vrbl:}} with an empty value as its raw tag, so no style is a space.
    conv.state.style_line = f"\nClient style: {style}" if style else " "


# Fixed English: the site's language or timezone may be what is broken, so no table is read.
SITE_CONFIG_TRANSFER_LINE = "I'm sorry, I'll put you through to the team now."
SITE_CONFIG_NO_TRANSFER_LINE = (
    "I'm sorry, nobody can take your call right now. Please try again later."
)


def start_function(conv: Conversation):
    try:
        return _start_call(conv)
    except (SiteTimezoneError, MissingLanguageEntry) as e:
        return _site_config_failure(conv, e)


def _site_config_failure(conv: Conversation, error: Exception):
    """The site's timezone or a language it uses can't be read, and neither is guessed: the
    caller goes to the restaurant team, or hears that nobody can take the call."""
    number = _destination(conv, "STANDARD")
    conv.log.error(
        "Site configuration unusable at call start; "
        + (
            "transferring the caller"
            if number
            else "no transfer number, ending the call"
        ),
        error=str(error),
        variant=conv.variant_name,
    )
    if not number:
        return {"utterance": SITE_CONFIG_NO_TRANSFER_LINE, "hangup": True}
    return {
        "utterance": SITE_CONFIG_TRANSFER_LINE,
        "handoff": {
            "type": "STANDARD",
            "reason": "site_config_error",
            "refer": {"phone_number": number},
        },
    }


def _start_call(conv: Conversation):
    initialize(conv)
    # rules.txt renders it in the allergic-reaction line.
    conv.state.emergency_number = get_emergency_number(conv)
    # Also sets the date state test mode needs before its early return. A site with no valid
    # timezone raises SiteTimezoneError (dates, hours, country and currency all depend on it),
    # which start_function turns into a transfer.
    set_call_start_datetime(conv)

    # Feature flags
    conv.state.include_experiences = get_experiences_enabled(conv)

    # No experiences unless they load further down.
    set_formatted_experiences(conv)
    set_site_identity(conv)

    # Channel-aware greeting: webchat uses its own greeting, falling back to voice greeting
    voice_greeting = conv.variant.greet_message or "How can I help you today?"
    if is_web_chat(conv):
        conv.state.greeting = conv.variant.greet_message_webchat or voice_greeting
        conv.set_response_suggestions(
            ["Make reservation", "Amend reservation", "Opening hours"]
        )
    else:
        conv.state.greeting = voice_greeting

    # --- Early language initialization ---
    # Must run before any early return (test mode, disambiguation) so that
    # language state vars and multilingual ASR config are available throughout.
    supported_languages = get_supported_languages(conv)
    # A call starts in the project language: the one speech recognition and the voice use.
    conv.state.language = conv.language
    conv.state.language_to_speak = language_entry(
        LANGUAGE_DISPLAY_NAMES, conv.state.language, "language display name"
    )

    set_language_rules(conv)
    conv.state.allowed_language_names = allowed_language_names(conv)

    sync_delay_control_vars(conv)

    # Prompt variables that need no booking service. Set before any early return (test mode,
    # site disambiguation) so the model never sees an unset prompt variable.
    set_named_days(conv)

    now = dt.datetime.fromisoformat(conv.state.now)

    # Pre-compute SMS topic actions based on SMS enabled status
    conv.state.email_topic_actions = get_email_topic_actions(conv)
    conv.state.address_topic_actions = get_address_topic_actions(conv)
    conv.state.menu_topic_actions = get_menu_topic_actions(conv)
    conv.state.address_line = get_address_line(conv)
    conv.state.phone_line = get_phone_line(conv)
    conv.state.take_out_line = get_take_out_line(conv)

    # The caller ID, read before any early return (test mode, site question): a booking lookup
    # in test mode uses it for "the number I'm calling from".
    if conv.caller_number:
        conv.state.phone_number = conv.caller_number
    from_header = conv.sip_headers.get("From", "")
    match = re.search("sip:(.+?)@", from_header)
    if match:
        conv.state.phone_number = match.group(1)
    if conv.caller_number or match:
        # phone_number is overwritten by any number the caller gives, so the caller ID
        # is kept separately for "use the number I'm calling from".
        conv.state.caller_id_number = conv.state.phone_number

    # AUTO-ENTER TEST MODE IN SANDBOX
    # If using mock API and no scenario selected yet, enter test mode flow
    conv.state.restaurant_qa_menu = qa_menu_enabled(conv)
    preselected_attributes = conv.integration_attributes
    preselected_id = (
        preselected_attributes.get("test_scenario_id")
        if isinstance(preselected_attributes, dict)
        else None
    )
    try:
        preselected_id = int(preselected_id) if preselected_id is not None else None
    except (TypeError, ValueError):
        preselected_id = None
    if (
        conv.state.restaurant_qa_menu is True
        and not conv.state.get("test_scenario_id")
        and preselected_id not in SCENARIO_MENU
    ):
        conv.log.info("Mock API detected - entering test mode for scenario selection")
        conv.goto_flow("test_mode")
        return {
            "utterance": "Welcome to TEST MODE! Which scenario would you like to test?"
        }

    ## SETTING VARIANT
    # 1. Check if we already disambiguated site
    # 2. If not, check for any site disambiguation
    # 3. If disambiguation needed -> trigger disamb flow
    # 4. continue to set variant and proceed
    # Check if Disamb needed
    if not conv.state.has_disambiguated_site:
        disamb_dict = get_disambiguations(conv)
        if site := disamb_dict.get(conv.callee_number, {}):
            site_names = site.get("site_names")
            conv.state.disambiguation_utterance = site.get("disambiguation_utterance")
            conv.state.disambiguate_site_names = site_names
            conv.goto_flow("disambiguate_site")
            return {"utterance": conv.state.disambiguation_utterance}

    set_max_bookable_party_size(conv)
    booking_service = get_booking_service(conv)
    restaurant_id = get_restaurant_id(conv)
    is_ooh = booking_service.is_staff_unavailable(restaurant_id, now)
    handoff_allowed = get_allow_transfer_ooh(conv)

    transfer_disabled = is_ooh and not handoff_allowed
    conv.state.transfer_disabled = transfer_disabled
    conv.state.contextual_handoff_utterance = get_handoff_prompt(
        conv, is_ooh=is_ooh, transfer_disabled=transfer_disabled
    )

    attributes = conv.integration_attributes
    if (
        qa_menu_enabled(conv)
        and isinstance(attributes, dict)
        and not conv.state.get("test_scenario_id")
    ):
        selected = attributes.get("test_scenario_id")
        try:
            selected = int(selected) if selected is not None else None
        except (TypeError, ValueError):
            selected = None
        if selected in SCENARIO_MENU:
            apply_test_scenario(conv, selected)
            set_max_bookable_party_size(conv)
            overrides = conv.state.get("test_config_overrides") or {}
            is_ooh = overrides.get("is_ooh", False) is True

    if site_rid := _site_restaurant_id(conv):
        conv.write_metric("RESTAURANT_ID", site_rid, write_once=True)
    conv.write_metric("RESTAURANT_NAME", conv.variant_name, write_once=True)

    conv.state.next_few_days = format_next_few_days(now)

    if is_ooh:
        conv.write_metric("OOH", write_once=True)

    # Without a booking provider (no restaurant id on a live call) there is nothing to ask.
    if (
        conv.state.include_experiences
        and conv.state.get("restaurant_provider_mode") != "unavailable"
    ):
        # OpenTable's payload is read field by field; one malformed experience must not cost
        # the call everything start_function sets (the greeting included).
        try:
            get_active_experiences(conv)
        except Exception as e:
            conv.log.error(
                "Failed to load active experiences; continuing without them",
                error=str(e),
            )
            conv.state.active_experiences = {}
            set_formatted_experiences(conv)

    # PROACTIVE GUEST RECOGNITION — only runs when greeting RTC is enabled.
    # The API call happens here so the agent can greet the caller by name.
    # When greeting is off, the API is only called during booking flows.
    guest_recognition_instruction = None
    if is_guest_recognition_greeting_enabled(conv) and not is_web_chat(conv):
        phone = conv.state.get("phone_number")
        if (
            conv.state.get("guest_search_name_hints") is None
            and phone
            and "@" not in phone
            and phone.lower() != "anonymous"
        ):
            run_guest_search(conv, phone_number=phone)
            if conv.state.get("guest_search_candidates") is None:
                conv.log.warning("Guest search attempt 1 returned no data, retrying")
                run_guest_search(conv, phone_number=phone)

        primary = conv.state.get("guest_search_primary")
        first = ((primary or {}).get("firstName") or "").strip()
        if first:
            last = ((primary or {}).get("lastName") or "").strip().capitalize()
            name = f"{first.capitalize()} {last}".strip()
            conv.state.guest_search_primary_name = name
            conv.state.is_recognised_guest = True
            guest_recognition_instruction = (
                f"Guest recognised from phone number. After greeting the caller, ask them to "
                f"confirm their identity: 'Am I speaking with {name}?' "
                f"If they confirm, say 'Welcome back' and ask how you can help."
            )

    # --- Multilingual handling ---
    if len(supported_languages) > 1:
        ivr_enabled = _string_to_bool(conv.variant.multilingual_ivr_enabled)

        if ivr_enabled:
            ivr_options = []
            for i, lang_code in enumerate(supported_languages, 1):
                name = language_entry(
                    IVR_LANGUAGE_NAMES, lang_code, "IVR language name"
                )
                ivr_options.append(f"Press {i} for {name}")

            conv.state.ivr_language_map = {
                str(i): code for i, code in enumerate(supported_languages, 1)
            }
            conv.goto_flow("first_turn")
            return {
                "utterance": ". ".join(ivr_options) + ".",
                "listen": {
                    "channel": "DTMF",
                    "asr": {"timeout": 20},
                },
            }

    if guest_recognition_instruction:
        return guest_recognition_instruction


def get_active_experiences(conv: Conversation):
    # Use BookingService abstraction - automatically mocks in sandbox
    booking_service = get_booking_service(conv)
    request = GetActiveExperiencesRequest(restaurant_id=get_restaurant_id(conv))
    response = booking_service.get_active_experiences(request)

    if not response.success:
        conv.log.error("Get active experiences failed", error_code=response.error_code)
        conv.log.warning(
            "Failed to fetch active experiences from booking service; assuming none are "
            "available and proceeding without experiences. Verify the booking service/API "
            "and restaurant configuration."
        )

    active_experiences = response.data.active_experiences if response.data else {}
    conv.log.info("Get active experiences response", response=active_experiences)

    # no active experiences -> returns empty dict, otherwise populate
    active_experience_rows = {}
    conv.state.active_experiences = active_experience_rows
    for _exp_id, experience in active_experiences.items():
        active_experience_rows[experience["experience_id"]] = experience
        active_experience_rows[experience["experience_id"]]["formatted"] = (
            format_experience(conv, experience)
        )

    set_formatted_experiences(
        conv,
        "\n\n".join(
            [
                experience["formatted"]
                for experience in conv.state.active_experiences.values()
            ]
        ),
    )


def format_experience(conv: Conversation, experience: dict):
    text = ""
    name = experience["name"]
    text += f"*Name*: {name}"
    experience_id = experience["experience_id"]
    bookable = experience["bookable"]
    if bookable:
        text += f"\n*Experience id*: {experience_id}"
    else:
        text += "\n*Experience id*: None - this offer doesn't need a specific booking. It should be booked as a standard booking instead of specifying experience id."
    description = experience["description"]
    text += f"\n*Description*: {description}"

    if "price_info" in experience:
        text += "\n*Prices:*\n"
        price_info = experience["price_info"]
        text += format_prices(price_info)
    conv.log.info("formatted experience", text=text)
    # TODO: Gratuity info formatting (if needed)
    return text


def format_prices(price_info):
    """Format experience price information for display."""
    text = ""
    price_type = price_info["price_type"].lower().replace("_", " ")
    pre_payment_required = price_info["prepayment_required"]
    if pre_payment_required:
        text += "All options require pre-payment via a link received after booking.\n"
    else:
        text += "All options are payable at the restaurant and don't require a pre-payment after booking.\n"
    currency_code = price_info["currency_code"]
    multiplier = price_info["multiplier"]
    prices = []
    if len(price_info["prices"]) > 1:
        text += f"There are {len(price_info['prices'])} price options. Name every option and its price before asking the caller to choose; do not offer only the first tier.\n"
    for price in price_info["prices"]:
        all_inclusive = price.get("price_all_inclusive", False)
        formatted_price = f"{spoken_amount(price['min_unit_amount'], multiplier, currency_code)} {price_type}"
        if all_inclusive:
            formatted_price += " all inclusive"
        if title := price.get("price_title"):
            formatted_price = f"*{title}*: {formatted_price}"
        # make into a list
        formatted_price = f"- {formatted_price}"
        prices.append(formatted_price)
    text += "\n".join(prices)
    return text


def format_next_few_days(now: dt.datetime) -> str:
    """The 13 days after ``now``, grouped under "This week:", "Next week:" and "The week after:"
    (weeks start on Monday), one day per line, e.g. "- Friday 25th of September 2026".

    The headings let the model read both "this Friday" and "next Friday" off one list.
    An unlabelled list made "next Friday" this week's Friday.
    """
    this_monday = now.date() - dt.timedelta(days=now.weekday())
    headings = ("This week:", "Next week:", "The week after:")
    lines, last_week = [], None
    for i in range(1, 14):
        day = now + dt.timedelta(days=i)
        week = min((day.date() - this_monday).days // 7, 2)
        if week != last_week:
            lines.append(headings[week])
            last_week = week
        lines.append(day.strftime(f"- %A {ordinal_suffix(day.day)} of %B %Y"))
    return "\n".join(lines)


def set_call_start_datetime(conv: Conversation):
    """Stamp the date values the system prompt (rules.txt) renders.

    Only start_function calls this: at call start, and once more after site
    disambiguation, when the variant (and so the timezone) is settled.
    ``$call_start_date_time`` and ``$next_few_days`` then stay fixed for the rest
    of the call, so the system prompt does not change and the prefix cache holds.

    set_datetime() is still re-run by start_make_booking and
    start_confirm_cancel_modify_flow. That refreshes ``now`` / ``current_*`` for
    code and ``$formatted_date_time``, which only the booking step prompt renders.
    """
    set_datetime(conv)
    now = dt.datetime.fromisoformat(conv.state.now)
    conv.state.call_start_date_time = conv.state.formatted_date_time
    conv.state.next_few_days = format_next_few_days(now)
