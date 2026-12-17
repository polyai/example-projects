from _gen import *  # <AUTO GENERATED>


@func_description("Leave a wrong or abandoned task and ask what the caller needs.")
def backout(conv: Conversation):
    conv.write_metric("BACKOUT")
    conv.exit_flow()
    return (
        'LEFT THAT TASK. Say: "Sorry about that! What can I help you with?" Then wait for their '
        "answer."
    )
