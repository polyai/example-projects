from _gen import *  # <AUTO GENERATED>
from functions import api_client, policy, visits

TOPICS = (
    "fees",
    "estimates",
    "emergency",
    "services",
    "area",
    "cancellation",
    "home",
    "booking",
)
THEN = " This answers only what was asked; jobs we don't do and the area we cover still apply."


def _services(conv) -> str:
    declined = policy.services_not_offered(conv)
    if not declined:
        return (
            "No jobs are listed as excluded here; that does not confirm we offer a requested job. "
            "Use the facts you have. If you don't know whether we do it, say so, and offer the team "
            "only if they haven't already declined."
        )
    return (
        f"Jobs we don't do: {'; '.join(declined)}. If they asked about one of these, say so in one "
        "sentence and do not offer to book it. For other jobs use the facts you have; not being on "
        "this list doesn't mean we do it. If you don't know, say so, and offer the team only if they "
        "haven't already declined."
    )


def _area(conv) -> str:
    area = policy.service_area(conv)
    if not area:
        return (
            "No service area is listed here. Use the facts you have; do not assume an address is "
            "covered. If you don't know, say so, and offer the team only if they haven't already "
            "declined."
        )
    return (
        f"The area we cover: {'; '.join(area)}. Say in one sentence whether the place they asked "
        "about is in it. If you can't tell, say so, and offer the team only if they haven't already "
        "declined."
    )


def _emergency(conv) -> str:
    service = policy.emergency_service(conv)
    if not service:
        return "Say: \"We don't have an emergency call-out service, I'm afraid.\""
    return f'Say: "{service} {policy.after_hours_line(conv)}"'


def _booking(conv) -> str:
    notice = policy.notice_phrase(policy.min_booking_notice_minutes(conv))
    ahead = policy.say_ahead(api_client.horizon_days(conv))
    earliest = visits.regular_from(conv).removeprefix("from ")
    return (
        f"Regular visits need {notice}, so the earliest is {earliest}, and can be booked up "
        f"to {ahead} ahead. This doesn't mean we do the job or cover the address. "
        "Say only the timing they asked about."
    )


def answer(conv, about: str) -> str:
    """The requested policy and its scope. Unknown topics ask for clarification."""
    lines = {
        "fees": lambda: f'Say: "{policy.callout_line(conv)}"',
        "estimates": lambda: (
            f"Estimates: {policy.estimate_line(conv)} Say it in your own words."
        ),
        "emergency": lambda: _emergency(conv),
        "services": lambda: _services(conv),
        "area": lambda: _area(conv),
        "cancellation": lambda: f'Say: "{policy.cancellation_line(conv)}"',
        "home": lambda: (
            f'Say: "{policy.home_sentence(conv)}"'
            if policy.home_sentence(conv)
            else 'Say: "Nobody needs to be home for the visit."'
        ),
        "booking": lambda: _booking(conv),
    }
    key = str(about or "").strip().lower()
    if key not in lines:
        conv.log.warning("Unknown policy topic", about=key)
        return (
            f"NOT A TOPIC: about must be one of {', '.join(TOPICS)}. If their question is one of "
            "these, call again with it; otherwise ask what they'd like to know: the fees, what we "
            "do, the area we cover, or cancelling."
        )
    return lines[key]() + THEN


@func_description(
    "Our policy on one subject: fees, estimates, emergency call-outs, which jobs we do, the area we cover, cancelling, who needs to be home, or booking notice."
)
@func_parameter(
    "about",
    "fees=call-out; estimates=free estimates; emergency=service/charge; services=job types; area=coverage; cancellation=cancel/move; home=attendance; booking=notice/horizon.",
)
def get_policy(conv: Conversation, about: str):
    conv.write_metric("POLICY_ASKED", str(about or "").strip().lower()[:40])
    return answer(conv, about)
