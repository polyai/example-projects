# Legal Receptionist template

Books first consultations, takes messages for people at the firm, flags urgent matters, and answers questions about the firm. No legal advice and no case details on the line.

- **Shape (flat):** three flows, each one advanced step with a short numbered prompt: `book_consultation` (entered by `start_consultation`), `take_message` (`start_message`) and `urgent_matter` (`start_urgent`). Rules live in tool code (`functions/consults.py`, `functions/messages.py`, `functions/urgent.py`); tools say what to ask next and end with a CALL STATE block.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads) with `ready_with` (`calcom` for booking), `suggest` (`googleCalendar` for booking; `slack` for messages and urgent alerts), `custom_integration` (Clio Grow, Lawmatics, MyCase, Clio, PracticePanther, on-call alerts) and its switch, `settings.<flow>_flow_enabled` (on unless false). Off, the start tool transfers when `front_desk` has a number and the office is open, otherwise says "please call the office". Danger still gets the emergency line when `urgent_matter` is off. Attaching any other connector wires nothing: replace the helpers in `functions/api_client.py` first.
- **Cal.com (pre-release and live only):** with it attached, only consultation times with a free Cal.com slot starting then are offered, and the consultation is booked there (a rebooking moves it, keeping its reference). Event type: `calcom_event_type_id`, else the account's only visible one, else the caller picks one after the email (three unclear tries transfer, `CONSULT_TYPE_NOT_CAPTURED`). With Cal.com only, the caller's email is asked after the conflict-check name (the model spells it; code checks the format) and read back in the booking question; no email, or three unclear tries, books nothing and transfers (`CONSULT_EMAIL_NOT_CAPTURED`). Any Cal.com failure transfers, never a claimed booking. `functions/connectors_calendar.py` is shared: change it in the Home Repair template (AGENT-071QY30D) and copy it here.
- **No ID&V:** nothing reads or changes an existing client, case or invoice; existing clients get a message. No fixture callers.
- **Lenient until go-live:** on mock data any name and any usable number books, leaves a message or raises a flag. `api_client` is mocked off live, and on live until `USE_MOCK_API` in `functions/api_client.py` is set to False.
- **Writes:** one question (25 words or fewer, from the tool, reading back any number; never "yes or no?"); a yes or an acknowledgement ("okay", "sure") to it writes; a hedge or a question back re-asks. An urgent flag asks no question.
- **Safety:** danger, a protective order breach, an ICE detention or a hearing within 48 hours go to `start_urgent`; danger hears "If you're in danger right now, please hang up and call <the emergency number>." first. The emergency line and the urgent situations are in `functions/urgent.py`. Paging is not connected (`urgent.PAGING_CONNECTED`), so nobody is promised a call.
- **Legal questions** get one fixed reply (rules.txt and the Practice Areas topic); after it, no consultation is offered unless the caller asks to book.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks. `front_desk` in `config/handoffs.yaml` ships with no number; with none, it goes to the first other handoff with a number.
- **SMS:** the consultation confirmation goes through the platform template `consultation_confirmation` (`config/sms_templates.yaml`) via `functions/sms_capability.py`. Off until the project has an SMS number set up (the template's sender, blank in the template), so no text is offered.
- **Firm copy:** only fields a tool, rule or the greeting reads are attributes; the firm's connected website answers everything else (team, languages, billing, what to bring). Address and phone ship blank; rules and the location topic read them through the `contact_details` state variable, so a blank is never spoken.

## Defaults to confirm

Template defaults, not the firm's real policies: confirm each with the firm and change it in Studio (onboarding never fills `policy_*`).

| Setting | Default | Controls |
| --- | --- | --- |
| `policy_emergency_number` | (blank) | The number in the danger lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |
| `policy_consultation_fee` | (blank) | The fee said once while booking (blank: no fee mentioned; asked, the website's answer or "I don't have that detail") |
| `consults.AREAS` (code) | Immigration (phone, video, in person); family and employment (in person, video) | What can be booked and how; anything else gets the state bar referral line |
| SMS sender (`config/sms_templates.yaml`) | blank (off) | The text confirmation after a booking |
| Connector suggestions | `googleCalendar` (booking); `slack` (messages and urgent alerts) | What onboarding suggests to wire each flow |
| `timezone` | America/New_York | The call's date and time, hours and consultation days |
| `calcom_event_type_id` | (blank) | Cal.com event type consultations book (blank: the only visible one, or the caller chooses) |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes; `test_suite/card_*.yaml` are the same cards (tag `starter`).

## Reference

- `README.md`: what each task does, the attribute table and how the tools are built.
- `functions/consults.py`: practice areas, formats, consultation times (weekdays from tomorrow, three weeks ahead), the conflict check, the booking question.
- `functions/urgent.py`: urgent situations, the emergency and next-step lines, the no-contact rule.
- `functions/handoff.py`, `functions/hours.py`: transfers, the "please call the office" line, office hours.
