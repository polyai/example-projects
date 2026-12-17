from _gen import *  # <AUTO GENERATED>


@func_description("[DO NOT CALL] Internal metric helper.")
@func_parameter("name", "metric key")
@func_parameter("value", "metric value")
@func_parameter("write_once", "whether to write only once")
def write_booking_metric(conv: Conversation, name: str, value: str, write_once: bool):
    conv.write_metric(name, value, write_once=write_once)
