"""
Result helpers — standardized function return values.

This module provides utilities to standardize how lower-level functions
communicate different types of results (normal returns, transfers, errors)
to flow functions, making flow traversal less brittle.
"""

from typing import Any

from _gen import *  # <AUTO GENERATED>

# Result type markers
RESULT_TYPE_NORMAL = "normal"
RESULT_TYPE_TRANSFER = "transfer"
RESULT_TYPE_ERROR = "error"


def create_normal_result(
    message: str | None = None, outcome: str | None = None
) -> dict[str, Any]:
    """
    Create a normal result wrapped in a structured dict.

    Args:
        message: Optional message/prompt to return
        outcome: Optional outcome indicator (e.g., "slot_locked", "deposit_required", "table_selection_needed")
                  Flow functions use this to make navigation decisions

    Returns:
        Dict with type="normal" and the result data
    """
    result = {"type": RESULT_TYPE_NORMAL, "message": message}
    if outcome:
        result["outcome"] = outcome
    return result


def is_deflected_handoff(result: Any) -> bool:
    """Whether a transfer_call result is a deflection: nobody could take the call.

    A transfer carries a "handoff"; a deflection carries only what the agent says, so it is
    told apart by shape rather than by a marker key the platform would reject as unknown.
    """
    return (
        isinstance(result, dict)
        and "content" in result
        and "handoff" not in result
        and "type" not in result
    )


def create_transfer_result(transfer_dict: dict[str, Any]) -> dict[str, Any]:
    """
    Wrap a transfer_call result in the appropriate structured result type.

    - Actual transfers (has "handoff" key) -> transfer result
    - Deflected (no one to connect to, see is_deflected_handoff) -> error result with message

    Args:
        transfer_dict: The dict returned by transfer_call

    Returns:
        Structured result dict (transfer or error type)
    """
    # OOH with transfer disabled - caller should surface the message, not proceed
    if is_deflected_handoff(transfer_dict):
        return create_error_result(
            transfer_dict.get("content"), reason="transfer_ooh_disabled"
        )

    # Actual transfer - wrap in transfer result
    return {"type": RESULT_TYPE_TRANSFER, "data": transfer_dict}


def create_error_result(
    error_message: str, reason: str | None = None
) -> dict[str, Any]:
    """
    Create an error result.

    Args:
        error_message: Error message/prompt to return
        reason: Optional error subtype (e.g., "early_validation", "not_mobile")
                Flow functions use this to decide retry vs transfer vs skip

    Returns:
        Dict with type="error" and the error message
    """
    result = {"type": RESULT_TYPE_ERROR, "message": error_message}
    if reason:
        result["reason"] = reason
    return result


def unwrap_tool_result(result: Any) -> Any:
    """Turn a structured helper result into what the LLM/platform should see.

    Tools either succeed (instructional message) or fail (specific error
    message). Transfers are passed through as the handoff payload.
    """
    if result is None:
        return (
            "The request could not be completed. Tell the user something went wrong "
            "and ask if there's anything else you can help with."
        )
    if isinstance(result, dict):
        result_type = result.get("type")
        if result_type == RESULT_TYPE_TRANSFER:
            return result.get("data", result)
        if result_type in {RESULT_TYPE_NORMAL, RESULT_TYPE_ERROR}:
            return result.get("message") or (
                "The request could not be completed. Ask the user to try again."
            )
        if "handoff" in result or "hangup" in result or "content" in result:
            return result
        return "The request could not be completed. Ask the user to try again."
    return result


@func_description(
    "[DO NOT CALL UNDER ANY CIRCUMSTANCES]. Helper functions for handling function return values in a structured way."
)
def result_helpers(conv: Conversation):
    pass
