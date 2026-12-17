"""One public service entry: main-agent facts, code-owned policy and continuation.

Occurrence and signal remain model judgments, not proof of natural-language
meaning. The SDK supplies the actual source; copying it through a tool argument
cannot strengthen that proof. Existing safety and booking guards own effects.
"""

import hashlib
import json
from typing import cast

import functions.caller_turn as turn
import functions.report_hazard as safety
import functions.start_make_appointment as booking
from _gen import *  # <AUTO GENERATED>

HAZARD_CONTEXTS = {
    "reported_now",
    "resolved",
    "past_only",
    "hypothetical",
    "quoted",
    "negated",
    "none",
    "unclear",
}
SIGNALS = {
    "gas_smell": "gas",
    "co_alarm": "co_alarm",
    "smoke_or_flame": "fire",
    "sparks": "electrical",
    "burning_electrical": "electrical",
    "water_on_electrics": "electrical",
    "injury_or_not_breathing": "medical",
}
URGENT_CONDITIONS = {
    "water_escape",
    "drain_overflow",
    "heating_unavailable",
    "cooling_unavailable",
    "hot_water_unavailable",
    "cannot_wait",
}
SERVICE_CONDITIONS = URGENT_CONDITIONS | {
    "minor_fault",
    "maintenance",
    "none",
    "unclear",
}
INTENTS = {
    "problem_report",
    "visit_request",
    "urgent_menu_reply",
    "information",
    "unclear",
}


def _key(value):
    return value.strip().lower() if isinstance(value, str) else ""


def _public_result(result):
    # Legacy bodies stay callable for their original tests/internal callers.
    # Only their model-facing continuation spelling changes at this boundary.
    if isinstance(result, str):
        return result.replace("start_make_appointment", "handle_service_request")
    if isinstance(result, dict) and isinstance(result.get("content"), str):
        return dict(result, content=_public_result(result["content"]))
    return result


def _scope(conv):
    payload = {
        "call": conv.id,
        "variant": conv.variant_name,
        "attributes": dict(conv.variant),
        "task": conv.state.task,
        "verification": conv.state.idnv,
        "booking": conv.state.booked_appointment_id,
        "request": conv.state.visit_request,
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()


def _remember_urgent_menu(conv):
    conv.state.service_entry_offer = {
        "scope": _scope(conv),
        # One-use marker for this menu; the caller's turn is never counted.
        "source_anchor": "issued",
        "line": conv.state.urgent_line,
        "consumed_anchor": "",
    }


def _open_urgent_menu(conv):
    """This call's code-issued menu, same scope, not yet used."""
    frame = conv.state.service_entry_offer
    if not isinstance(frame, dict) or set(frame) != {
        "scope",
        "source_anchor",
        "line",
        "consumed_anchor",
    }:
        return False
    if not frame["source_anchor"] or frame["consumed_anchor"]:
        return False
    return (
        frame["scope"] == _scope(conv)
        and bool(conv.state.urgent_offered)
        and frame["line"] == conv.state.urgent_line
    )


def _offer_urgent(conv, level):
    if conv.state.urgent_offered:
        return {
            "content": "URGENT OPTIONS ALREADY ISSUED. No booking, verification or transfer was started. Keep the current task and supplied details. Answer any question, then pass their choice to handle_service_request; never guess a choice or repeat the options."
        }
    result = booking.urgent_offer(conv, level)
    _remember_urgent_menu(conv)
    return _public_result(result)


@func_description(
    "Call first, before replying, when the caller reports any danger: gas, CO alarm, fire, sparks, or a person injured, collapsed or not breathing. Also for a service problem, a visit request, an answer to the urgent options, or a service question that mentions danger (quoted, past or hypothetical), even mid-task. Say separately whether danger is happening now, which danger, and any repair needed now. Reporting a problem or asking a question isn't asking to book or be transferred. Not for a visit already booked: moving it (sooner, even if the problem got worse), checking or cancelling it uses its own task tool."
)
@func_parameter(
    "hazard_context",
    "Occurrence of the reported danger: reported_now=affirmatively happening now; resolved=emergency services/gas company confirmed safe; past_only=over with no current danger; hypothetical=conditional possibility; quoted=quoting another text without a current incident; negated=explicitly absent; none=no danger signal reported; unclear=occurrence uncertain. Judge the danger itself, not just a dangerous word. A current repair can coexist with a hypothetical/negated hazard.",
)
@func_parameter(
    "hazard_signal",
    "Signal whose occurrence hazard_context describes: gas_smell, co_alarm, smoke_or_flame, sparks, burning_electrical, water_on_electrics (outlet/switch/panel), injury_or_not_breathing, none, or unclear. Only what the caller reports; a bad problem or what might happen isn't a signal. Escaping water alone isn't electrical or fire danger.",
)
@func_parameter(
    "service_condition",
    "Actual current repair condition, separate from hazard mentions: water_escape=substantial uncontrolled leak; drain_overflow=backing-up/overflowing wastewater; heating_unavailable, cooling_unavailable, hot_water_unavailable=failed essential service even before discomfort; cannot_wait=caller says repair cannot wait; minor_fault=drip/jam/rattle/running toilet or other nonurgent fault; maintenance=regular servicing; none=no current repair; unclear=insufficient facts. Quoted/negated/past conditions are not current failures. Asking for today or the earliest visit, on its own, is none.",
)
@func_parameter(
    "intent",
    "Actual current caller purpose: problem_report, visit_request=explicitly asking to arrange a visit, urgent_menu_reply=replying to our existing options, information=asking a question about our service, or unclear. Acknowledgement, condition, quotation or question is not a visit request or an option choice.",
)
@func_parameter(
    "when_given",
    "true if they've said when they'd like a visit (a day, today or the earliest), else false. A preference, never urgency.",
)
@func_parameter(
    "urgent_choice",
    "Only the caller's answer to the urgent options we just gave: regular or emergency for an explicit selected option; otherwise blank. Bare yes to two options, acknowledgements, conditions, information questions and standalone dates choose neither.",
)
def handle_service_request(
    conv: Conversation,
    hazard_context: str,
    hazard_signal: str,
    service_condition: str,
    intent: str,
    when_given: str,
    urgent_choice: str,
):
    text = turn.current_words(conv)
    occurrence, signal = _key(hazard_context), _key(hazard_signal)
    if occurrence not in HAZARD_CONTEXTS or signal not in set(SIGNALS) | {
        "none",
        "unclear",
    }:
        return {
            "content": "NOT ASSESSED: invalid occurrence or signal. No action was performed. Call again using the listed values for each field; never default to danger."
        }
    if (
        occurrence == "none"
        and signal != "none"
        or occurrence == "resolved"
        and signal not in SIGNALS
    ):
        return {
            "content": "INCONSISTENT DANGER FIELDS: no action was performed. Work out which danger was mentioned and whether it's happening now, absent, made safe or only talked about."
        }
    if occurrence == "reported_now":
        if signal in SIGNALS:
            # No additional question or model call before the signed-off action.
            return safety.report_hazard(conv, SIGNALS[signal])
        if not (signal == "none" and _key(service_condition) in URGENT_CONDITIONS):
            return {
                "content": "CURRENT DANGER UNSPECIFIED: no hazard was selected. Ask what is happening now; do not infer a hazard label from urgency or severity."
            }
        # Otherwise the urgent repair itself is what's happening now (water pouring in, no
        # heat): no hazard signal, so it continues as a repair (urgent options, or their pick).
    if occurrence == "unclear" and signal not in {"none"}:
        return {
            "content": "DANGER OCCURRENCE UNCLEAR: ask whether the described signal is happening now. No action was performed; do not assume a quotation, possibility or past event is a current incident."
        }
    condition, purpose, choice = (
        _key(service_condition),
        _key(intent),
        _key(urgent_choice),
    )
    when = _key(when_given)
    if (
        condition not in SERVICE_CONDITIONS
        or purpose not in INTENTS
        or choice not in {"", "regular", "emergency"}
        or when not in {"true", "false"}
    ):
        return {
            "content": "NOT CONTINUED: invalid service condition, intent, option or when_given (true or false). No booking or transfer was performed. Call again using the listed values for each field."
        }
    if choice or purpose == "urgent_menu_reply":
        # A reply to our open menu that picks an option is the choice the model passed, whatever
        # it calls the intent. The regular visit keeps its own verification and readback.
        if (
            purpose not in {"urgent_menu_reply", "visit_request", "problem_report"}
            or not choice
            or not _open_urgent_menu(conv)
        ):
            return {
                "content": 'NO VERIFIED OPTION: no booking, verification or transfer was started. Answer any question they asked, then ask, in these words: "Just to check, shall I put you through to the emergency team, or book a regular visit?" and wait. Never ask for account details first, and never treat an acknowledgement, condition or question as a selection.'
            }
        frame = dict(cast(dict, conv.state.service_entry_offer))
        frame["consumed_anchor"] = "used"
        conv.state.service_entry_offer = frame
        return _public_result(
            booking.start_make_appointment(conv, when, text, "no", choice, text)
        )
    if condition in URGENT_CONDITIONS:
        return _offer_urgent(conv, "made_safe" if occurrence == "resolved" else "yes")
    if occurrence == "resolved" and (
        condition not in {"none", "unclear"}
        or purpose in {"visit_request", "problem_report"}
    ):
        return _offer_urgent(conv, "made_safe")
    if purpose == "information":
        return {
            "content": "INFORMATION ONLY: no booking, verification, safety or transfer action was performed. Answer their question with the facts you have or get_policy, and say what you don't know. Quoted, hypothetical, past-only or explicitly absent danger is not current danger."
        }
    if condition == "unclear" or purpose == "unclear":
        return {
            "content": "CURRENT REQUEST UNCLEAR: ask what is happening or what help they want. No action was performed. Do not invent danger, urgency or a task choice."
        }
    if purpose == "visit_request":
        # Condition supplies no authority: only the independently interpreted
        # explicit request reaches the unchanged IDV/task-entry implementation.
        # Asked once what it's for: whatever they say ("not sure, just take a look") goes ahead.
        problem = text if condition != "none" or conv.state.problem_asked else ""
        return _public_result(
            booking.start_make_appointment(conv, when, problem, "no", "", text)
        )
    if condition == "none":
        return {
            "content": "NO CURRENT REPAIR OR VISIT REQUEST: no task was started. Answer the actual question or acknowledge naturally; do not offer or infer a booking/transfer from a quotation, past event or acknowledgement."
        }
    return {
        "content": "ROUTINE REPAIR: no task or verification was started. If they have not requested a visit, ask whether they want help arranging one. An actual later visit request returns through handle_service_request; never treat the report itself as permission."
    }
