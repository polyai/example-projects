from _gen import *  # <AUTO GENERATED>
from functions import job_site, visits


@func_description(
    "Danger or damage at a home: a water leak, a smell of gas, water near lights or outlets, a sagging ceiling, someone hurt or trapped, or an unsecured work area. Call it at once, before you say anything else; it gives you every safety step to say first."
)
@func_parameter(
    "issue_kinds",
    "Every one that applies, separated by commas: injury, gas_smell, water_leak, electrical, structural, site_unsecured, other. E.g. 'water_leak, electrical'.",
)
@func_parameter(
    "active_job",
    "'yes' if the caller said we're doing work at that home now, 'no' if it isn't one of our jobs. Empty if not said.",
)
def start_job_site_issue(conv: Conversation, issue_kinds: str, active_job: str):
    conv.write_metric("PRIMARY_INTENT", "JOB_SITE_ISSUE")
    kinds = job_site.kinds_of(issue_kinds)
    if kinds is None:
        return job_site.BAD_KINDS
    if job_site.bad_active(active_job):
        return job_site.BAD_ACTIVE
    active = job_site.active_of(active_job)
    rep = job_site.report(conv)
    if rep and rep["flagged"]:
        rep["kinds"] = [
            k for k in job_site.KINDS if k in set(rep["kinds"]) | set(kinds)
        ]
        job_site.save(conv, rep)
        conv.goto_flow("job_site_issue")
        line = f"{job_site.safety_step(conv, kinds)} This is already flagged as urgent for our project manager."
        return f"{job_site.already_flagged(line)}\n\n{job_site.report_state(conv)}"
    rep = job_site.new_report(kinds, active)
    req = visits.request(conv)
    rep["name"], rep["address"] = req["name"], req["address"]
    rep["phone"], rep["phone_from_caller_id"] = (
        req["phone"],
        req["phone_from_caller_id"],
    )
    job_site.save(conv, rep)
    if active is not False:
        conv.goto_flow("job_site_issue")
    elif conv.current_flow:
        conv.exit_flow()
    return job_site.first_reply(conv, rep)
