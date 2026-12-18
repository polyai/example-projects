# Med spa template

Books, moves and cancels consultations (injectables, laser, skin) at one med spa site, takes messages for the team, sends callers with danger signs to the emergency number or the emergency room, puts callers with a reaction after a treatment through to the clinical team, and answers spa questions from the spa's website. Converted from Wren's `template-medspa-consultations` rebuild.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. `reschedule_consultation` and `cancel_consultation` start with an entry function step that checks the connector switch and ID&V, then picks the booking. Rules live in tool code (`functions/consultations.py`, `functions/hours.py`, `functions/idnv.py`); tools say what to ask next and end with a CALL STATE block.
- **ID&V (lax):** only to move or cancel: caller ID with one client record, or the phone number on the record plus the client's name. The number is never read back. A new booking or a message needs none. `functions/idnv.py` is the shared module; don't edit it here.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default. On mock data any phone number verifies under whatever name the caller gives (a demo copy of the first fixture client, with her skin consultation); 201-555-0199 stays a no-record number for the fail path.
- **Connectors:** `functions/connector_flows.py` tags `book_consultation`, `reschedule_consultation` and `cancel_consultation` (suggest `googleCalendar`) and `take_message` (suggest `slack`), each with a custom-integration line naming med spa systems (Boulevard, Zenoti, Mangomint) and a switch, `settings.<flow>_flow_enabled` (on unless false). Off, the start tool and entry step transfer to the front desk before ID&V. Wiring a system means replacing the helpers in `functions/api_client.py` and testing the flow.
- **Message delivery:** attach Slack and set the variant's `message_channel`, and in pre-release and live each message is also posted there (`functions/connectors_message.py`, byte for byte the General Receptionist's). A failed send transfers with the existing "couldn't save that" line, never a claim the message was passed on. In pre-release and live, `take_message` runs only while it can deliver (`connector_flows.DELIVERY_FLOWS`); otherwise its start tool transfers. Messages can hold treatment or health details: a HIPAA-covered spa should set `message_channel` only to a Slack workspace under a BAA with Slack, else leave it blank.
- **Safety:** danger signs get "hang up and call `policy_emergency_number` now" or "go to the nearest emergency room now" as the first sentence (TEMPLATE wording for the medical director). Any other reaction or problem after a treatment is never judged: "I can't give medical advice, but our clinical team can help", then `handoff` with `ADVERSE_REACTION` to the clinical team. No medical advice, candidacy, unit or session estimates, ever. Under 18 is never booked.
- **Transfers:** the agent hands off through the platform's handoff reasons, to the default destination (front desk); the clinical-team route and the out-of-hours handling in `functions/handoff.py` apply only to the transfers task tools make.
- **Deposit:** only when `policy_deposit_amount` is set, the booking system texts the deposit link (`api_client.send_deposit_link`); the platform sends no SMS. Never waived; no card details by phone.
- **Facts:** only fields a tool, rule or the greeting reads are attributes, blank by default except `site_name`, `opening_hours` and `timezone`. Rules and topics read state the start function sets (`contact_details`, `deposit_policy`, `emergency_number`), so a blank is never spoken. Topics hold question shapes and code-enforced facts only; the website answers treatments, prices and providers.

## Defaults to confirm

Template defaults, not the spa's real policies: confirm each with the spa and change the `policy_*` attributes in Studio (`MIN_AGE` is in `functions/consultations.py`). The topics read them through `deposit_policy`, so one change updates every answer.

| Setting                      | Default | Controls                                                                  |
| ---------------------------- | ------- | ------------------------------------------------------------------------- |
| `policy_deposit_amount`      | (blank) | Deposit texted after booking, in dollars, e.g. `50` (blank: no deposit, no link, nothing said) |
| `policy_change_notice_hours` | (blank) | Inside it the deposit is kept on a move or cancel, said before the question, e.g. `24` (blank: always refunded) |
| `MIN_AGE`                    | 18      | Clients younger than this are never booked                                |
| `policy_emergency_number` | blank | Number in the danger lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)               |

Operational values also in code: the mock slot calendar, the 30-minute consultation and the 30-day window.

## Reference

- Onboarding test calls: `context/ONBOARDING_SCENARIOS.MD` (mirrors the `starter` cases in `test_suite/`).
- Fixtures: Hannah Price 720-555-0147 (skin consultation, next open day, 3pm); Priya Shah 720-555-0163 (none booked); 201-555-0199 (no record).
- Real-time config: `settings.<flow>_flow_enabled` (true). The mock: `USE_MOCK_API` in `functions/api_client.py` (True).
