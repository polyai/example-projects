from _gen import *  # <AUTO GENERATED>


@func_description(
    "[Agent Behaviour] Call when user explicitly requested you to wait for them, or was silent after you told them you are happy to wait. Do not call it if the agent requested time, or if user has not requested time."
)
def user_needs_time(conv: Conversation):
    conv.write_metric("USER_REQUESTED_TIME")
    conv.state.user_requested_wait = True
    return {
        "content": 'Say: "Of course, take your time." Then wait until they speak again; call no '
        "other tool.",
        "listen": {"asr": {"timeout": 20}},
    }
