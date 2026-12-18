# Vet reception template

Books, moves and cancels visits for dogs and cats at one clinic site, takes messages for the clinic team, sends callers with a pet emergency to the emergency vet, and answers clinic questions from the clinic's website. Converted from Wren's `template-vet-reception` rebuild.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. `reschedule_appointment` and `cancel_appointment` start with an entry function step that checks the connector switch and ID&V, then picks the appointment. Rules live in tool code (`functions/appointments.py`, `functions/hours.py`, `functions/idnv.py`); tools say what to ask next and end with a CALL STATE block.
- **ID&V (lax):** to move or cancel, or for a vaccine-only visit: caller ID with one client record, or the phone number on the record plus the owner's name. The number is never read back. A new booking or a message needs none. `functions/idnv.py` is the shared module; don't edit it here.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default. On mock data any phone number verifies under whatever name the caller gives (a demo copy of the first fixture client, with her cat Mochi's checkup); 201-555-0199 stays a no-record number for the fail path.
- **Connectors:** `functions/connector_flows.py` tags `book_appointment`, `reschedule_appointment` and `cancel_appointment` (suggest `googleCalendar`) and `take_message` (suggest `slack`), each with a custom-integration line naming veterinary practice systems (ezyVet, Cornerstone, Vetspire) and a switch, `settings.<flow>_flow_enabled` (on unless false). Off, the start tool and entry step transfer to the front desk before ID&V. Wiring a system means replacing the helpers in `functions/api_client.py` and testing the flow.
- **Message delivery:** attach Slack and set the variant's `message_channel`, and in pre-release and live each message is also posted there (`functions/connectors_message.py`, byte for byte the General Receptionist's). A failed send transfers with the existing "couldn't save that" line, never a claim the message was passed on. In pre-release and live, `take_message` runs only while it can deliver (`connector_flows.DELIVERY_FLOWS`); otherwise its start tool transfers.
- **Safety:** listed emergencies (toxic ingestion, trouble breathing, collapse, heavy bleeding, bloat, hit by a car, seizures, a cat straining to pee) get "Please take [pet] to the emergency vet right now" as the first sentence, then `emergency_care_info`. Other symptoms are never judged: the caller is offered the soonest sick visit. No veterinary advice, home treatment or medicine, ever. An urgent note is flagged only on request and never claims a vet was told.
- **Transfers:** one front desk (`config/handoffs.yaml`). Out of hours `handoff` says we're closed and when we open, plus `after_hours_info`, and offers a message; `EMERGENCY` and `API_ERROR` still transfer. No number configured: it says so and keeps helping.
- **Facts:** only fields a tool, rule or the greeting reads are attributes, blank by default except `site_name`, `opening_hours` and `timezone`. Rules and topics read state the start function sets (`contact_details`, `emergency_care_spoken`, `cancellation_policy_spoken`), so a blank is never spoken. Topics hold question shapes and code-enforced facts only; the website answers the rest.
- **SMS:** the template sends no texts.

## Defaults to confirm

Template defaults, not the clinic's real policies: confirm each with the clinic and change it in Studio (the scrape never fills `policy_*`). Blank means no such rule.

| Attribute                    | Default  | Controls                                                                   |
| ---------------------------- | -------- | -------------------------------------------------------------------------- |
| `policy_cancellation_notice` | 24 hours | Late-change window: inside it the policy is said before a move or cancel   |
| `policy_cancellation_fee`    | (blank)  | Fee said with the policy (blank: no fee mentioned)                         |

Operational values stay in code (`functions/appointments.py`): the mock slot calendar, visit lengths, dogs and cats only, the 12-month checkup rule for vaccine-only visits, the 30-minute same-day sick-visit lead and the 60-day window.

## Reference

- Onboarding test calls: `context/ONBOARDING_SCENARIOS.MD` (mirrors the `starter` cases in `test_suite/`).
- Fixtures: Heather Quinn 503-555-0119 (cat Mochi, checkup 4 months ago; a checkup the second weekday from today, 10am); Greg Foster 503-555-0124 (dog Biscuit, last checkup 18 months ago); 201-555-0199 (no record).
- Real-time config: `settings.<flow>_flow_enabled` (true). The mock: `USE_MOCK_API` in `functions/api_client.py` (True).
