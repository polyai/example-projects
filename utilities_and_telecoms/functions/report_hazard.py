"""Safety lines, held in code. Danger is never a ticket: the caller is told to get clear and
call the emergency line now, and the call ends so they aren't kept on the phone.

- gas: a gas smell, a hissing pipe, a carbon monoxide alarm. The emergency gas line comes from
  the variant (`emergency_gas_phone_number`).
- electrical: exposed, fallen or damaged cables, sparking, a burning smell from electrics or
  the meter. The emergency power line comes from the variant (`emergency_power_phone_number`).
- medical: someone hurt or not breathing.
A blank emergency line is never said: the line gives the emergency number instead
(policy.emergency_number: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise, unless set).
"""

from _gen import *  # <AUTO GENERATED>
from functions import billing, policy

HAZARDS = ("gas", "electrical", "medical")


def _number(conv, attribute: str) -> str:
    value = getattr(conv.variant, attribute, "") if conv.variant else ""
    return billing.say_phone(str(value or "").strip())


def safety_line(conv, hazard: str) -> str:
    emergency = policy.emergency_number(conv)
    if hazard == "gas":
        number = _number(conv, "emergency_gas_phone_number")
        call = f"our gas emergency line on {number}" if number else emergency
        return (
            "Please leave the property now, and don't use light switches, flames or anything "
            f"electrical on the way out. Once you're outside, call {call}. Please go now."
        )
    if hazard == "electrical":
        number = _number(conv, "emergency_power_phone_number")
        call = f"our power emergency line on {number}" if number else emergency
        return (
            "Please keep well away from it, and keep everyone else away too. Don't touch it or "
            f"anything it's touching. Call {call} now, and if anyone's hurt or there's a fire, "
            f"call {emergency}."
        )
    return f"Please hang up and call {emergency} now."


@func_description(
    "Immediately on any danger: a gas smell, a CO alarm, exposed or fallen cables, sparking or burning electrics, or someone hurt. Never a ticket."
)
@func_parameter(
    "hazard",
    "Exactly one of: gas=gas smell/hissing/CO alarm; electrical=exposed or fallen cables, sparking, burning electrics; medical=someone hurt or not breathing.",
)
def report_hazard(conv: Conversation, hazard: str):
    key = str(hazard or "").strip().lower()
    if key not in HAZARDS:
        conv.log.warning("Unsupported hazard category; no safety line said", hazard=key)
        return {
            "content": "No safety line was said: the hazard category is unsupported. If the "
            "caller reports a gas smell, exposed or fallen cables, sparking or someone hurt, call "
            "report_hazard with gas, electrical or medical. Something just not working goes to "
            "start_report_outage. Never make up a safety line."
        }
    line = safety_line(conv, key)
    conv.write_metric("SAFETY_HAZARD", key)
    if conv.current_flow:
        conv.exit_flow()
    return {"utterance": line, "hangup": True}
