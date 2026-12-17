from _gen import *  # <AUTO GENERATED>
from functions import api_client, appointments, idnv


def _offered(conv, times: str) -> list[dict]:
    """The slots the model says it last offered, from the latest lookup only."""
    if not idnv.is_verified(conv, idnv.STRICT):
        return []
    reqs = [(conv.state.booking_request, "booking"), (conv.state.move_request, "move")]
    known = {}
    for req, task in reqs:
        if isinstance(req, dict) and appointments.search_is_current(
            conv, req.get("search"), task
        ):
            known.update(req.get("candidates") or {})
    out = []
    for part in str(times or "").split(","):
        parsed = appointments.parse_slot(part)
        key = f"{parsed[0]} {parsed[1]}" if parsed else ""
        if key in known and known[key] not in out:
            out.append(known[key])
    return out[:2]


@func_description(
    "The caller asked to hear something again ('say that again', 'sorry?', 'what was that?'). Call it instead of answering yourself: it returns your last offer or question to say again."
)
@func_parameter(
    "times",
    "If your last line offered times, those same times as 'YYYY-MM-DD HH:MM', comma-separated (at most two). Otherwise empty.",
)
def repeat_last(conv: Conversation, times: str):
    pending = appointments.repeat_appointment_question(conv)
    if pending is not None:
        return pending
    slots = _offered(conv, times)
    if slots:
        doctor = slots[0].get("provider") or next(
            iter(api_client.providers(conv).values())
        )
        appointments.say_line(
            conv, appointments.offer_line(doctor, slots, appointments.today(conv))
        )
    last = str(conv.state.last_said or "").strip()
    if last:
        return f'Say again: "{last}" Then wait for their answer.'
    return "Nothing to repeat: say your last question again, shorter."
