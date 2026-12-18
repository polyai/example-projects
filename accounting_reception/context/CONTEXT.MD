# Accounting Reception template

Books meetings with a tax and accounting firm, emails document checklists, takes messages for the team and answers firm questions. No tax advice and no client files on the line.

- **Shape (flat):** three flows, each one advanced step with a short numbered prompt: `book_appointment` (entered by `start_appointment`), `document_checklist` (`start_checklist`) and `take_message` (`start_message`). Rules live in tool code (`functions/appointments.py`, `functions/messages.py`, `functions/checklists.py`); tools say what to ask next and end with a CALL STATE block.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads) with `ready_with` (`calcom` for booking), `suggest` (`googleCalendar` for booking, `slack` for messages; the checklist email needs a custom integration), `custom_integration` (TaxDome, Karbon, Canopy) and its switch, `settings.<flow>_flow_enabled` (on unless false). Off, the start tool transfers when `office` has a number, otherwise says "please call the office". Attaching any other connector wires nothing: replace the helpers in `functions/api_client.py` first.
- **Cal.com (pre-release and live only):** with it attached, only meeting times with a free Cal.com slot starting then are offered, and the meeting is booked there (a rebooking moves it, keeping its reference). Event type: `calcom_event_type_id`, else the account's only visible one, else the caller picks one before times are offered (three unclear tries transfer, `BOOKING_MEETING_TYPE_NOT_CAPTURED`). With Cal.com only, the caller's email is asked last (the model spells it; code checks the format) and read back in the booking question; no email, or three unclear tries, books nothing and transfers (`BOOKING_EMAIL_NOT_CAPTURED`). Any Cal.com failure transfers, never a claimed booking. `functions/connectors_calendar.py` is shared: change it in the Home Repair template (AGENT-071QY30D) and copy it here.
- **No ID&V:** nothing reads or changes an existing record. Client status is the caller's own word and only changes the October rule. No fixture callers.
- **Lenient until go-live:** on mock data any name and any usable number books, emails or leaves a message. `api_client` is mocked off live, and on live until `USE_MOCK_API` in `functions/api_client.py` is set to False.
- **Structured values:** the model passes dates as YYYY-MM-DD (from the date guide in state), `time_of_day` (morning/afternoon/evening/any), `earliest`, the offered slot's id (`YYYY-MM-DDTHH:MM`) as `chosen_time`, exact enums (service, client status, format, checklist), `urgent` true/false, phone digits and a written email. Code checks them and returns an error naming what to pass; it never parses the caller's words.
- **Writes:** one question (25 words or fewer, which the tool gives and the agent asks word for word, reading back any number or email; never "yes or no?"); a yes or an acknowledgement ("okay", "sure") to it writes; a hedge or a question back re-asks.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks. `cant_finish` gives "To finish this, please call us on {phone}" (or "please call the office" when the number is blank).
- **Safety:** `stop_sensitive_number` for Social Security, ITIN, bank or card numbers; long digit runs are removed from messages.
- **Company copy:** only fields a tool, rule or the greeting reads are attributes; the firm's connected website answers everything else. Address, phone and team ship blank; topics read them through state variables the start function sets, so a blank is never spoken. A blank team sends every message to "the team".
- **Yearly:** `EXTENDED_DEADLINE` (the IRS extended deadline) in `functions/appointments.py`; the Tax Deadlines topic ships blank.

## Defaults to confirm

Template defaults, not the firm's real policies: confirm each with the business and change it in Studio (onboarding never fills `policy_*`).

| Attribute | Default | Controls |
| --- | --- | --- |
| `policy_meeting_fees` | (blank) | The fee said once before a booking, and the fees answer (blank: no fee mentioned; asked, "I don't have the fees to hand") |
| `policy_documents_to_bring` | Photo ID, last year's return, W-2s and 1099s; P&L and bank statements; the letter and the return it mentions | Checklist email body and the what-to-bring answer |
| `policy_new_client_cutoff_days` | (blank) | Days before the extended deadline from which a new client's tax return meeting goes after it, e.g. `14` (blank: no cutoff) |
| `calcom_event_type_id` | (blank) | Cal.com event type meetings book (blank: the only visible one, or the caller chooses) |
| `policy_emergency_number` | (blank) | The number said to anyone in danger (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |
| `team_info` (filled from the website) | (blank) | Who a message is for and who a meeting is with (blank: "the team") |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes; `test_suite/card_*.yaml` are the same cards (tag `starter`).
