from _gen import *  # <AUTO GENERATED>

LINE = "Please don't share that number; we can't take it over the phone."


@func_description(
    "The caller has started saying a Social Security, ITIN, bank account, routing or card number. Call it at once, before anything else, with no digits anywhere."
)
def stop_sensitive_number(conv: Conversation):
    conv.write_metric("SENSITIVE_NUMBER_STOPPED", write_once=True)
    return (
        f'Start your reply with exactly: "{LINE}" Never repeat any digit they said or put one in '
        "a tool call. Then carry on with what they asked."
    )
