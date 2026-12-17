from _gen import *  # <AUTO GENERATED>

TAKE_YOUR_TIME = "No problem, take your time."


@func_description(
    "[Agent Behaviour] Call when the caller asks you to wait ('hang on', 'let me find my card'), or stays silent after you said you're happy to wait. Not when you need time yourself."
)
@func_parameter(
    "caller_silent",
    "'true' if the caller said nothing this turn (the silence after you said you're happy to wait); '' if they've just asked you to wait.",
)
def user_needs_time(conv: Conversation, caller_silent: str):
    conv.write_metric("USER_REQUESTED_TIME", True)
    listen = {"asr": {"timeout": 20}}
    if str(caller_silent or "").strip().lower() != "true":
        conv.state.user_requested_wait = True
        return {
            "content": f'WAITING. Say: "{TAKE_YOUR_TIME}" Then wait for them.',
            "listen": listen,
        }
    if not conv.state.user_requested_wait:
        return (
            "user_needs_time was called but the caller didn't ask for time. Say your last "
            "question again, shorter."
        )
    return {
        "content": "STILL WAITING: they asked for time and are still looking. Say nothing; keep waiting.",
        "listen": listen,
    }
