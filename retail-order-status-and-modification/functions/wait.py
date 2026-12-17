from _gen import *  # <AUTO GENERATED>

WAIT_LINE = "Sure, take your time."
STILL_WAITING_LINE = "No rush, I'm still here whenever you're ready."


@func_description(
    'The caller needs a moment ("hang on", "let me find the email"). Call it instead of replying.'
)
def wait(conv: Conversation):
    if conv.state.wait_counter is None:
        conv.state.wait_counter = 0

    conv.state.wait_counter += 1
    if conv.state.wait_counter % 3 == 1:
        return f'WAITING. Say: "{WAIT_LINE}" Then wait for them to speak.'
    if conv.state.wait_counter % 3 == 0:
        return (
            f'STILL WAITING. Say: "{STILL_WAITING_LINE}" Then wait for them to speak.'
        )
    return 'STILL WAITING. You\'ve told them to take their time. Say just "Sure." and wait for them to speak.'
