from _gen import *  # <AUTO GENERATED>

LINE = "Of course, take your time."
STILL_HERE = "No rush, I'm still here whenever you're ready."


@func_description("Caller needs time: say you will wait, then wait for speech.")
def wait(conv: Conversation):
    if conv.state.wait_counter is None:
        conv.state.wait_counter = 0

    conv.state.wait_counter += 1
    line = STILL_HERE if conv.state.wait_counter % 3 == 0 else LINE
    return f'Say: "{line}" Then wait until they speak again; call no other tool.'
