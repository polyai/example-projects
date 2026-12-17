from _gen import *  # <AUTO GENERATED>

BACKOUT_LINE = "Sorry about that! What can I help you with?"


@func_description(
    "You misunderstood what the caller wants, or they no longer want the task you're on: leave it and ask what they need."
)
def backout(conv: Conversation):
    conv.write_metric("BACKOUT", True)
    conv.exit_flow()
    conv.state.task = ""
    return f'BACKED OUT of the task. Say: "{BACKOUT_LINE}" Then wait for their answer.'
