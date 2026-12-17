import functions.service as shop
from _gen import *  # <AUTO GENERATED>


@func_description(
    "The caller has nothing else: end the call. Call it when they say no to 'anything else?' or say goodbye."
)
def end_call(conv: Conversation):
    name = shop.attr(conv, "site_name")
    goodbye = (
        f"Thanks for calling {name}. Goodbye."
        if name
        else "Thanks for calling. Goodbye."
    )
    # A do-not-drive call: the goodbye repeats the safety line, so ending the call in the same
    # turn as the tow-in can never leave the caller without it.
    if conv.state.do_not_drive_sign:
        towing = shop.attr(conv, "towing_info")
        goodbye = (
            f"Please don't drive the car; it needs to be towed in. {towing} {goodbye}"
        )
    return {"utterance": " ".join(goodbye.split()), "hangup": True}
