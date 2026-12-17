"""One first-contact triage surface; the main agent owns meaning.

The complete outcome space separates danger from repair urgency. The caller's words are
the model's to classify; the transcript is never checked here.
The signed-off hazard dispatcher and elective repair-choice guards remain intact.
"""

import functions.report_hazard as safety
import functions.start_make_appointment as booking
from _gen import *  # <AUTO GENERATED>

REPAIR_OUTCOMES = {
    "urgent_repair",
    "routine_repair",
    "made_safe",
    "information_only",
    "unclear",
}


@func_description("[UTIL] Not callable directly; use handle_service_request.")
@func_parameter(
    "classification",
    "Choose one: gas=current gas smell; co_alarm=current CO alarm; fire=current smoke/flames; electrical=current sparks/burning electrical smell or water on outlet/switch/panel; medical=current injury/not breathing; urgent_repair=urgent repair without reported active danger (leak/no heat/no AC/cannot wait); routine_repair=current nonurgent repair; made_safe=emergency services/gas company already resolved the danger; information_only=public/quoted/hypothetical/past-only discussion without current incident; unclear=current problem cannot be classified. Severe water leakage alone is urgent_repair, never evidence of fire/electrical danger.",
)
@func_parameter("user_query", "Complete current caller message, exactly as heard.")
def triage_service_problem(conv: Conversation, classification: str, user_query: str):
    key = str(classification or "").strip().lower()
    if key not in safety.SAFETY_LINES and key not in REPAIR_OUTCOMES:
        return {
            "content": "NOT TRIAGED: unsupported classification; no route or task was performed. Use the complete triage categories from actual caller facts. Do not substitute a hazard for an urgent repair."
        }
    if key in safety.SAFETY_LINES:
        # No extra question or extra model turn before the existing safety action.
        return safety.report_hazard(conv, key)
    if key in {"urgent_repair", "made_safe"}:
        if conv.state.urgent_offered:
            return {
                "content": "URGENT OPTIONS ALREADY ISSUED. No appointment or transfer was performed by this triage. Retain the current task and options. Answer any actual question from established facts, then handle their actual choice through start_make_appointment; never infer a choice or issue another menu independently."
            }
        # Use the existing read-only offer directly: do not reset a live task,
        # enter verification, or manufacture a regular/emergency choice.
        return booking.urgent_offer(conv, "made_safe" if key == "made_safe" else "yes")
    if key == "routine_repair":
        return {
            "content": "ROUTINE REPAIR: no active hazard or urgent route was selected; no appointment, verification or transfer was started. If the actual caller requested an eligible visit, use start_make_appointment with urgent=no and their supplied details. Otherwise ask whether they want help arranging a regular visit; a problem report alone is not booking permission."
        }
    if key == "information_only":
        return {
            "content": "INFORMATION ONLY: no current incident or task was selected; no safety action, appointment, verification or transfer was performed. Answer the actual question from applicable established facts. Quoted, hypothetical and past-only danger are not a current emergency. Do not invent a safety line or start a task from an acknowledgement."
        }
    return {
        "content": "CURRENT PROBLEM UNCLEAR: no action was performed. Ask what is happening; do not guess a danger or urgency category. If the caller reports actual active danger, triage it immediately before any other questions."
    }
