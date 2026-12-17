from _gen import *  # <AUTO GENERATED>


@func_description("Leave a wrong or abandoned task and ask what the caller needs.")
def backout(conv: Conversation):
    conv.exit_flow()
    conv.write_metric("ESCAPED_PRIMARY_INTENT", None)
    conv.state.task = ""
    return 'Say: "Sorry about that! What can I help you with?"'
