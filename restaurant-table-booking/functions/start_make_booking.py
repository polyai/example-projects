from _gen import *  # <AUTO GENERATED>
from functions import connector_flows
from functions.config_utils import is_web_chat
from functions.guest_search import is_guest_search_enabled, run_guest_search
from functions.write_confirmation_utils import withdraw_pending


@func_description("Enter new-table booking before checking availability.")
def start_make_booking(conv: Conversation):
    off = connector_flows.switched_off(conv, "make_booking")
    if off:
        return off
    # A previous confirm/cancel/modify must not make this new booking look like an amend.
    conv.state.pop("cca_intent", None)
    if conv.current_flow != "make_booking":
        # A read-back from an earlier visit to a task isn't an answer waiting now.
        withdraw_pending(conv)
    conv.goto_flow("make_booking")

    # Run unconditionally here (not just behind the call-start proactive-
    # greeting toggle) so a confident guest-search match is available for
    # customer_name_given to offer by the time name collection runs, even on
    # calls where the greeting recognition feature is off or never fired.
    if is_guest_search_enabled(conv) and not is_web_chat(conv):
        phone = conv.state.get("phone_number")
        if (
            conv.state.get("guest_search_name_hints") is None
            and phone
            and "@" not in phone
            and str(phone).lower() != "anonymous"
        ):
            try:
                run_guest_search(conv, phone_number=phone)
                primary = conv.state.get("guest_search_primary") or {}
                candidates = conv.state.get("guest_search_candidates") or []
                candidate_names = [
                    f"{(c.get('firstName') or '').strip()} {(c.get('lastName') or '').strip()}".strip()
                    for c in candidates
                ]
                conv.log.info(
                    "Guest search results in start_make_booking",
                    candidate_count=len(candidates),
                    candidates=candidate_names,
                    primary_first_name=primary.get("firstName"),
                    primary_last_name=primary.get("lastName"),
                    has_confident_match=bool(primary.get("firstName")),
                    name_hints=conv.state.get("guest_search_name_hints"),
                    is_pii=True,
                )
            except Exception as e:
                conv.log.error(
                    "Guest search failed in start_make_booking", error=str(e)
                )
