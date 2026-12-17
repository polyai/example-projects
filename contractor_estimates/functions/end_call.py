from _gen import *  # <AUTO GENERATED>
from functions import dates, job_site


@func_description(
    "The caller has nothing else: end the call. Call it when they say no to 'anything else?' or say goodbye."
)
def end_call(conv: Conversation):
    name = dates.attr(conv, "site_name")
    goodbye = (
        f"Thanks for calling {name}. Goodbye."
        if name
        else "Thanks for calling. Goodbye."
    )
    # On a call about a problem at a home, the safety line is part of the goodbye, so it is
    # still said if end_call runs in the same turn as start_job_site_issue or
    # report_job_site_issue and its words replace theirs.
    rep = job_site.report(conv)
    if rep:
        kinds = rep["kinds"]
        line = (
            job_site.stay_safe(conv, kinds)
            if rep["flagged"]
            else job_site.safety_step(conv, kinds)
        )
        goodbye = f"{line} {goodbye}"
    return {"utterance": goodbye, "hangup": True}
