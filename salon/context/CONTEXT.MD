# Salon template

Books, moves and cancels hair and brow appointments at one salon site, takes messages for the manager, tells callers with a serious reaction to call the emergency number, and answers salon questions from the salon's website. Converted from Wren's `template-salon-booking` rebuild.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. `move_booking` and `cancel_booking` start with an entry function step that checks the connector switch and ID&V, then picks the booking. Rules live in tool code (`functions/bookings.py`, `functions/patch_test.py`, `functions/hours.py`, `functions/idnv.py`); tools say what to ask next and end with a CALL STATE block.
- **ID&V (lax):** only to move or cancel: caller ID with one client record, or the phone number on the record plus the client's name. The number is never read back. A new booking or a message needs none. `functions/idnv.py` is the shared module; don't edit it here.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default. On mock data any phone number verifies under whatever name the caller gives (a demo copy of the first fixture client, with his men's cut); 201-555-0199 stays a no-record number for the fail path.
- **Connectors:** `functions/connector_flows.py` tags `book_appointment`, `move_booking` and `cancel_booking` (suggest `googleCalendar`) and `take_message` (suggest `slack`), each with a custom-integration line naming salon booking systems (Fresha, Vagaro, Phorest) and a switch, `settings.<flow>_flow_enabled` (on unless false). Off, the start tool and entry step transfer to the salon team before ID&V. Wiring a system means replacing the helpers in `functions/api_client.py` and testing the flow.
- **Message delivery:** attach Slack and set the variant's `message_channel`, and in pre-release and live each message is also posted there (`functions/connectors_message.py`, byte for byte the General Receptionist's). A failed send transfers with the existing "couldn't save that" line, never a claim the message was passed on. In pre-release and live, `take_message` runs only while it can deliver (`connector_flows.DELIVERY_FLOWS`); otherwise its start tool transfers.
- **Safety:** swelling or trouble breathing or swallowing after a color, bleach, tint or wax gets "Please call <emergency number> now." as the first sentence, with no question; burning, a rash or itching alone gets "see a doctor or pharmacist today". Either way the next turn flags an urgent note for the salon team. No treatment advice, no promised result, no callback.
- **Transfers:** one salon team destination (`config/handoffs.yaml`). Out of hours `handoff` says we're closed and when we open, and offers a message; `API_ERROR` still transfers. No number configured: it says so and keeps helping. Fees are never waived; only the manager can, by message.
- **Facts:** only fields a tool, rule or the greeting reads are attributes, blank by default except `site_name`, `opening_hours` and `timezone`. Rules and topics read state the start function sets (`contact_details`, `cancellation_policy_spoken`, `patch_test_rule`), so a blank is never spoken. Topics hold question shapes and code-enforced facts only; the website answers services, prices, the team and parking.
- **SMS:** the template sends no texts.

## Defaults to confirm

Template defaults, not the salon's real policies: confirm each with the salon and change it in Studio (the scrape never fills `policy_*`). Blank means no such rule.

| Attribute                    | Default  | Controls                                                                 |
| ---------------------------- | -------- | ------------------------------------------------------------------------ |
| `policy_cancellation_notice` | 24 hours | Late-change window: inside it the policy is said before a move or cancel |
| `policy_cancellation_fee`    | (blank)  | Fee said with the policy (blank: no fee mentioned)                       |
| `policy_emergency_number`    | (blank)  | Number in the reaction safety line (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

Tools take what the model works out: a `YYYY-MM-DD` date from the date guide (or 'any'), a time as morning/afternoon/evening/any, `HH:MM` or `after HH:MM`, the service as an exact id (`cut` when they haven't said whose, `not_offered` for something we don't do), stylist and color history as exact values, phone numbers as digits. Code checks them and returns an error naming the allowed values; it never parses the caller's words.

Operational values stay in code (`functions/bookings.py`, `functions/api_client.py`): the service menu and which stylists do each service, the mock stylists' working days, service lengths, 2 hours' minimum notice, the 60-day window, and the patch test (a first color at least 3 days out, the walk-in test 48 hours before).

## Reference

- Onboarding test calls: `context/ONBOARDING_SCENARIOS.MD` (mirrors the `starter` cases in `test_suite/`).
- Fixtures: Marcus Reed 503-555-0148 (men's cut with Theo, Theo's second working day, 3pm); Elena Ruiz 503-555-0172 (color with Imani, Imani's next working day, 9am); Priya Nair 503-555-0124 (none booked); 201-555-0199 (no record).
- Real-time config: `settings.<flow>_flow_enabled` (true). The mock: `USE_MOCK_API` in `functions/api_client.py` (True).
