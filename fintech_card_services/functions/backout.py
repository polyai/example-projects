from _gen import *  # <AUTO GENERATED>


@func_description(
    "[Agent Behaviour] Call to exit the current flow or process. Once you call this function, you will be able to do something else, but you won't be able to continue with the current process unless you call the relevant functions again."
)
def backout(conv: Conversation):
    conv.write_metric("BACKOUT")
    conv.exit_flow()
    return "Stopped. Nothing was changed. Say what the instructions say, or ask how you can help."
