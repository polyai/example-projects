from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, dates, idnv, job_site


def _flag(conv, rep: dict) -> None:
    try:
        api_client.flag_job_site_issue(
            conv,
            {k: rep[k] for k in ("kinds", "name", "address", "phone", "details")},
        )
    except Exception:
        # Never stop at a failed flag: the caller still gets the safety line.
        conv.log.error("flag_job_site_issue failed", exc_info=True)
    rep["flagged"] = {k: rep[k] for k in ("name", "address", "phone")}
    job_site.save(conv, rep)
    conv.write_metric("JOB_SITE_FLAGGED", ",".join(rep["kinds"]))


def _flagged_line(rep: dict, updated: bool) -> str:
    said = (
        "I've updated the urgent flag for our project manager"
        if updated
        else job_site.FLAGGED
    )
    if rep["phone"] and not rep["phone_from_caller_id"]:
        said += f", with the number {idnv.spell_phone(rep['phone'])}"
    said += "."
    if job_site.PAGING_CONNECTED:
        said += " The project manager on call has been paged."
    return said


@func_description(
    "Flag a problem at one of our active job sites as urgent for the project manager, once you have the caller's name, the street address and the best number. Call it whenever the caller gives or corrects any of these, or says whether we're working at that home. There is no yes-or-no question: it flags as soon as it can."
)
@func_parameter("name", "The caller's name as they said it. Empty if not given.")
@func_parameter(
    "street_address",
    "The street address of the home, as they said it. Empty if not given.",
)
@func_parameter(
    "phone_number",
    "The number to reach them that the caller gave, as digits, e.g. '6145550171'. Never add or guess digits. Only the number, no words around it; start with + if the caller gives a country code. Empty if none.",
)
@func_parameter(
    "details", "What's happening, briefly, in the caller's words. Empty if nothing new."
)
@func_parameter(
    "active_job",
    "'yes' if the caller said we're doing work at that home now, 'no' if it isn't one of our jobs. Empty if not said.",
)
def report_job_site_issue(
    conv: Conversation,
    flow: Flow,
    name: str,
    street_address: str,
    phone_number: str,
    details: str,
    active_job: str,
):
    rep = job_site.report(conv)
    if rep is None:
        return (
            "No job-site report has been started. Call start_job_site_issue first with the kinds "
            "of problem; it gives the safety steps to say."
        )
    if job_site.bad_active(active_job):
        return job_site.BAD_ACTIVE
    active = job_site.active_of(active_job)
    if active is not None and not rep["flagged"]:
        rep["active"] = active
    if rep["active"] is False:
        job_site.save(conv, rep)
        if conv.current_flow:
            conv.exit_flow()
        return job_site.not_ours(conv, rep)
    off = connector_flows.switched_off(conv, "job_site_issue")
    if off:
        return off
    name = " ".join(str(name or "").split())
    if not dates.blank(name):
        rep["name"] = " ".join(
            w.capitalize() if w.islower() else w for w in name.split()
        )
    address = " ".join(str(street_address or "").split())
    if not dates.blank(address):
        rep["address"] = address
    text = " ".join(str(details or "").split())
    if not dates.blank(text):
        rep["details"] = text
    if str(phone_number or "").strip() and not dates.blank(phone_number):
        digits = idnv.read_phone(conv, phone_number)
        if digits:
            rep["phone"], rep["phone_from_caller_id"] = digits, False
        else:
            rep["phone_unclear"] += 1
            if rep["phone_unclear"] >= job_site.MAX_UNCLEAR_PHONE:
                # Never hold up an urgent report on a number: flag it without one.
                rep["phone_given_up"] = True
            else:
                job_site.save(conv, rep)
                return (
                    f"NOT A FULL NUMBER (attempt {rep['phone_unclear']} of "
                    f"{job_site.MAX_UNCLEAR_PHONE}): ask for the full number, starting with "
                    "the area code. Then call report_job_site_issue again with whatever they say, "
                    "even if it's the same. On the last attempt it flags the call without a "
                    f"number.\n\n{job_site.report_state(conv)}"
                )
    calling = conv.state.caller_phone or ""  # checked by read_phone at the start
    if not rep["phone"] and calling:
        rep["phone"], rep["phone_from_caller_id"] = calling, True
    job_site.save(conv, rep)

    gap = job_site.missing(rep)
    if gap and not rep["flagged"]:
        return (
            f"Not flagged yet. Ask for {gap}, then call report_job_site_issue with it.\n\n"
            f"{job_site.report_state(conv)}"
        )

    current = {k: rep[k] for k in ("name", "address", "phone")}
    if rep["flagged"] == current:
        return job_site.already_flagged(
            f"This is flagged as urgent for our project manager. {job_site.stay_safe(conv, rep['kinds'])}"
        )
    updated = bool(rep["flagged"])
    _flag(conv, rep)
    said = f"{_flagged_line(rep, updated)} {job_site.stay_safe(conv, rep['kinds'])}"
    return (
        f'FLAGGED: Say: "{said}" {job_site.NO_PROMISES} If they ask what happens now, say: '
        '"This is flagged as urgent for our project manager." If they correct the name, address '
        "or number, call report_job_site_issue again with it. If they need nothing else, call "
        "end_call."
    )
