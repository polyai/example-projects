from _gen import *  # <AUTO GENERATED>


def end_function(conv: Conversation):
    # start_send_sms records the text it was asked for; the transcript is never read.
    if conv.state.sms:
        conv.write_metric("SMS_OFFERED", write_once=True)
