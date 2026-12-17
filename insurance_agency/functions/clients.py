"""Existing-client verification (strict): a policy number or the phone number on the policy, plus
the policyholder's full name and date of birth, all on one record.

Built on the shared functions/idnv.py (unchanged): its normalisers and name match, and its state
(conv.state.idnv), so idnv.is_verified(conv, idnv.STRICT), idnv.customer and idnv.state_line work
as in every template. idnv's own verify_strict needs the phone number AND an ID; an agency's
clients more often know one or the other, so the check here takes either, and the name and date
of birth must then match the record found by it.

- Nothing given for the check is read back; the number they're calling from is never said.
- A miss never says which detail was wrong or whether there's a policy, and clears everything,
  so the retry starts again from the policy number. Two misses fail.
- Three unusable phone numbers fail. Declining after hearing why fails.
- The fail path never transfers on its own: the agent offers a message for the team
  (start_message, topic 'unverified'), which needs no verification, while the take_message flow
  is on; off, it says what it can still help with instead. A caller can still ask for a person
  (the human help rules).
- Lenient until go-live: on mock data an identifier that matches no fixture verifies under the
  caller's own name and date of birth (api_client.demo_client).
"""

from _gen import *  # <AUTO GENERATED>
from functions import api_client, connector_flows, idnv

TOOL = "verify_caller"
FLOW = "verify_caller"
MAX_MISMATCHES = 2
MAX_UNCLEAR = 3

CALLER_ID_QUESTION = "Is your policy under the number you're calling from?"
IDENTIFIER_QUESTION = (
    "Could I have your policy number? If you don't have it to hand, the phone number on the "
    "policy is fine."
)
MISMATCH_LINE = (
    "I'm sorry, those details don't match what we have. Could you give me your policy number "
    "again, or the phone number on the policy?"
)
CALL_AGAIN = (
    f"Then call {TOOL} again with whatever they say, even if it's the same as before."
)


@func_description("[UTIL] Client verification helpers, not callable directly")
def clients(conv: Conversation):
    return "Client verification helpers module."


def _say(text: str, label: str = "", attempt: int = 0, limit: int = 0) -> str:
    head = f"{label} (attempt {attempt} of {limit}): " if label else ""
    return f"{head}{text} {CALL_AGAIN}"


def _caller_id(conv) -> str:
    digits = conv.state.caller_phone or ""  # the caller ID, read by idnv.read_phone
    return digits if idnv.is_valid_phone(digits) else ""


def is_verified(conv) -> bool:
    return idnv.is_verified(conv, idnv.STRICT)


def policyholder(conv) -> dict | None:
    return idnv.customer(conv) if is_verified(conv) else None


def gate(conv, resume: str) -> str | None:
    """None when the caller is verified. Otherwise sends them to verify_caller, remembers the
    task to resume, and returns what to say."""
    if is_verified(conv):
        return None
    s = idnv.state(conv)
    s["resume"] = resume
    conv.state.idnv = s
    conv.goto_flow(FLOW)
    if idnv.has_failed(conv):
        return (
            "NOT VERIFIED: their details couldn't be confirmed earlier in this call, so this can't "
            f"be done for them. Say so. {after_failure(conv)}"
        )
    lead = (
        "NOT VERIFIED. Before you can help with this you need to confirm who the caller is: their "
        "policy number (or the phone number on the policy), their full name and their date of "
        f"birth. If they already gave any of these, call {TOOL} with them now, before you reply. "
    )
    if _caller_id(conv) and not s["caller_id_offered"]:
        s.update(caller_id_offered=True, pending="caller_id")
        _asked(conv, s, CALLER_ID_QUESTION)
        return (
            f'{lead}Otherwise ask: "{CALLER_ID_QUESTION}" Never say the number. A yes or an '
            "acknowledgement means it is: pass caller_answer='yes'."
        )
    return f'{lead}Otherwise ask: "{IDENTIFIER_QUESTION}"'


def after_failure(conv) -> str:
    """What a caller whose check failed is offered: a message for the team while the take_message
    flow is on, and anything that doesn't need their policy. Never a transfer."""
    if connector_flows.flow_enabled(conv, "quote_request"):
        other, line = (
            "a question, a quote",
            "with questions about the agency, or with a quote",
        )
    else:
        other, line = "a question", "with questions about the agency"
    if connector_flows.flow_enabled(conv, "take_message"):
        return (
            "Then offer to take a message for our team; if they want one, call start_message "
            f"with topic 'unverified'. Anything that doesn't need their policy ({other}) you can "
            "still help with."
        )
    return (
        f'Then say: "I can still help {line}. Is there anything like that I can do for you?" '
        "Never offer to take a message, and never say the team will be in touch."
    )


def _asked(conv, s: dict, question: str) -> None:
    s["question"] = question
    conv.state.idnv = s


def _fail(conv, s: dict, reason: str) -> dict:
    s["status"] = "failed"
    conv.state.idnv = s
    conv.write_metric("IDNV_FAILED", reason)
    return {"outcome": "failed", "reason": reason}


def _verified(conv, s: dict, record: dict, method: str) -> dict:
    s.update(status="verified", strength=idnv.STRICT, method=method, customer=record)
    conv.state.idnv = s
    conv.write_metric("IDNV_SUCCESS", method)
    return {"outcome": "verified", "customer": record}


def _split_name(name: str) -> tuple[str, str]:
    words = [w for w in str(name or "").split() if w]
    if not words:
        return "", ""
    if len(words) == 1:
        return "", words[0].capitalize() if words[0].islower() else words[0]
    tidy = [w.capitalize() if w.islower() else w for w in words]
    return tidy[0], " ".join(tidy[1:])


def _lookup(conv, s: dict) -> list[dict]:
    if s["member_id"]:
        return api_client.find_policy_by_number(conv, s["member_id"])
    return api_client.find_policies_by_phone(conv, s["phone"])


def verify(
    conv, policy_number, phone, full_name, date_of_birth, phone_confirmed, cannot_verify
) -> dict:
    """{"outcome": verified | need | retry | failed, "say": what to do next}."""
    s = idnv.state(conv)
    if s["status"] == "verified" and s["strength"] == idnv.STRICT:
        return {"outcome": "verified", "customer": s["customer"]}
    if s["status"] == "failed":
        return {"outcome": "failed", "reason": idnv.FAILED_REASON_MISMATCH}
    if cannot_verify:
        return _fail(conv, s, idnv.FAILED_REASON_DECLINED)

    # The identifier: a policy number, a phone number, or a yes to the caller-ID question.
    if str(policy_number or "").strip():
        key = idnv.normalize_id(policy_number)
        if key:
            s.update(member_id=key, pending="")
    if str(phone or "").strip():
        if not idnv.digits_of(phone):
            return {
                "outcome": "need",
                "say": _say('Say "Go ahead" and wait for the number.'),
            }
        digits = idnv.read_phone(conv, phone)
        if not idnv.is_valid_phone(digits):
            s["unclear"] += 1
            conv.state.idnv = s
            if s["unclear"] >= MAX_UNCLEAR:
                return _fail(conv, s, idnv.FAILED_REASON_UNCLEAR)
            return {
                "outcome": "retry",
                "say": _say(
                    "That wasn't a full phone number. Say: \"Sorry, I didn't catch all of "
                    'that. Could you say the full number again for me?" Never repeat the digits.',
                    "NOT A FULL NUMBER",
                    s["unclear"],
                    MAX_UNCLEAR,
                ),
            }
        s.update(phone=digits, pending="")
    elif s["pending"] == "caller_id" and not s["member_id"]:
        if phone_confirmed:
            s["phone"] = _caller_id(conv)
        s["pending"] = ""
    if str(full_name or "").strip():
        s["name"] = " ".join(str(full_name).split())
    bad_dob = False
    if str(date_of_birth or "").strip():
        dob = idnv.normalize_dob(date_of_birth)
        bad_dob = not dob
        if dob:
            s["dob"] = dob
    conv.state.idnv = s

    if not s["member_id"] and not s["phone"]:
        if s["question"] == CALLER_ID_QUESTION and s["pending"] == "caller_id":
            ask = f'Ask: "{CALLER_ID_QUESTION}" Never say the number.'
        else:
            ask = f'Ask: "{IDENTIFIER_QUESTION}"'
        return {"outcome": "need", "say": _say(ask)}
    if bad_dob:
        return {
            "outcome": "retry",
            "say": _say("Ask for their full date of birth: day, month and year."),
        }
    if not s["name"]:
        return {
            "outcome": "need",
            "say": _say('Ask: "Thanks. And the policyholder\'s full name?"'),
        }
    if not s["dob"]:
        return {
            "outcome": "need",
            "say": _say(
                'Ask: "And your date of birth?" Never say their name or anything they gave back.'
            ),
        }

    records = _lookup(conv, s)
    record = next(
        (
            r
            for r in records
            if idnv.name_matches(
                s["name"], r.get("first_name", ""), r.get("last_name", "")
            )
            and idnv.normalize_dob(r.get("dob")) == s["dob"]
        ),
        None,
    )
    method = "policy_number" if s["member_id"] else "phone"
    if record:
        return _verified(conv, s, record, f"{method}_name_dob")
    if not records:
        first, last = _split_name(s["name"])
        demo = api_client.demo_client(
            conv, s["phone"], s["member_id"], first, last, s["dob"]
        )
        if demo:
            return _verified(conv, s, demo, f"{method}_name_dob")

    # No policy on the identifier and a wrong detail get the same reply.
    s["mismatches"] += 1
    s.update(phone="", member_id="", name="", dob="", pending="")
    conv.state.idnv = s
    if s["mismatches"] >= MAX_MISMATCHES:
        return _fail(conv, s, idnv.FAILED_REASON_MISMATCH)
    _asked(conv, s, MISMATCH_LINE)
    return {
        "outcome": "retry",
        "say": _say(
            "Those details don't match our records; never say which one, or whether there's a "
            f'policy. Say: "{MISMATCH_LINE}" Then ask again for their full name and date of '
            "birth, one at a time. Never read anything back. Pass only what they say from now on.",
            "NOT VERIFIED",
            s["mismatches"],
            MAX_MISMATCHES,
        ),
    }


def thanks(conv) -> str:
    holder = policyholder(conv) or {}
    first = str(holder.get("first_name") or "").strip()
    return f"Thanks, {first}." if first else "Thanks."
