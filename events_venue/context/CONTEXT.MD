# Events Venue template

For event and wedding venues: checks dates and places tentative holds for new events, books venue tours, takes messages for the events team (booked events, catering, vendors), flags event-day emergencies and problems after the emergency line, and answers venue questions from the website. Converted from Wren's flat rebuild.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt, entered by a global `start_*` tool: `event_hold` (`start_event_inquiry`), `book_tour` (`start_tour`), `take_message` (`start_message`). Rules live in tool code (`functions/holds.py`, `functions/tours.py`, `functions/venue.py`, `functions/policy.py`, `functions/hours.py`, `functions/dates.py`); tools say what to ask next and end with a CALL STATE block.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads) with the connectors its code already calls (`ready_with`: `calcom` for tours and `slack` for messages, in pre-release and live), catalogue connectors worth suggesting (`suggest`: `googleCalendar` for tours, `slack` for messages; none for holds), what a custom API integration would have to do (`custom_integration`: an event booking CRM such as Tripleseat or Perfect Venue), and its switch, `settings.<flow>_flow_enabled` in real-time config (on unless false). Off, the flow's start tool transfers to the events team straight away. Event-day alerts are never gated. Wiring any other system in means replacing the matching helpers in `functions/api_client.py` and testing the flow.
- **Cal.com (pre-release and live only):** with it attached, only the tour starts Cal.com has free (inside the tour hours) are offered, and the tour is booked there. Event type: `calcom_event_type_id`, else the account's only visible one, else the caller picks one before times are offered (three unclear tries transfer, `TOUR_TYPE_NOT_CAPTURED`). With Cal.com only, the caller's email is asked last (the model spells it; code checks the format) and read back in the booking question; no email, or three unclear tries, books nothing and transfers (`TOUR_EMAIL_NOT_CAPTURED`). Any Cal.com failure transfers, never a claimed booking. `functions/connectors_calendar.py` is shared: change it in the Home Repair template (AGENT-071QY30D) and copy it here.
- **Message delivery:** attach Slack and set the variant's `message_channel`, and in pre-release and live each message is also posted there (`functions/connectors_message.py`, byte for byte the General Receptionist's). A failed send transfers with the existing "couldn't save that" line, never a claim the message was passed on. In pre-release and live, `take_message` runs only while it can deliver (`connector_flows.DELIVERY_FLOWS`); otherwise its start tool transfers. Event-day alerts are posted the same way; a failed send is counted, never raised, so the emergency line is still said, and no one is said to be paged.
- **ID&V:** none. The template never reads or changes an existing booking; booked-event changes go to the events team as a message. `functions/idnv.py` is shared and used for phone helpers only; don't edit it here.
- **Consent:** each hold, tour and message ends with one yes-or-no question naming the action and the item (a number the caller gave is read back); a yes or an acknowledgement ("okay", "sure") writes, "hmm" or a question back doesn't.
- **Prices:** never in code or topics. Rates, packages and catering prices come only from the venue's website knowledge; otherwise the agent says it doesn't have them and offers a message. A discount request gets one kind refusal (`record_discount_request`), then a tour, another date or a message.
- **Spaces:** `event_spaces` (scrape-ready, "Name: up to N guests" per line) picks the smallest space that fits and caps the guest count. Blank (the default) checks the venue as a whole with no cap.
- **Safety:** someone hurt or unwell, or fire, smoke or gas: `alert_event_manager` speaks the emergency line first (`policy_emergency_number`), then flags it for the venue team with no name needed. Paging isn't connected, so the agent never says anyone was told or is coming.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Company copy:** only fields a tool, flow, rule or the greeting reads are attributes; the venue's connected website answers everything else (prices, catering, parking, house rules, what a tour involves). Address, phone and spaces ship blank; topics read them through state variables the start function sets, so a blank is never spoken. Blank or unreadable hours are never "closed" and never spoken.
- **Mock data:** the whole venue (or the largest configured space) is taken on dates whose ordinal is divisible by 4, a smaller space on 5: Saturday 22 May 2027 is free, Saturday 15 May 2027 is taken (nearest free: 8 and 22 May). Tours start at 11am, 2pm and 4pm on office days, from tomorrow to two weeks ahead; one start in four is taken. Writes live in `conv.state`. `USE_MOCK_API` in `functions/api_client.py` is on by default; with it off, nothing is made up.
- **Test callers:** any name and any valid number work on mock data; with `event_spaces` blank, any guest count is taken.

## Defaults to confirm

These are template defaults, not the venue's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                       | Default | Controls                                                                    |
| ------------------------------- | ------- | --------------------------------------------------------------------------- |
| `policy_min_notice_days`        | 14      | How soon a date can be checked or held by phone; sooner gets a message (blank: 14) |
| `policy_booking_horizon_months` | 18      | How far ahead the bookable calendar runs; later gets a message (blank: 18)   |
| `policy_hold_days`              | 7       | How long a tentative hold lasts (blank: 7)                                   |
| `policy_emergency_number`       | blank   | Number in the event-day emergency line (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)        |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

The template sends no texts.

## Reference

- `README.md`: what each flow does and how it's built.
- `tests/test_connector_flows.py`, `tests/test_human_help.py`, `tests/test_lenient.py`, `tests/test_public_policy_ownership.py`: the launch-pattern contracts.
- `test_suite/card_*.yaml`: the starter cases copied into new projects.
