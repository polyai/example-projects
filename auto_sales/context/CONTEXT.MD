# Auto Sales template (dealership sales)

For a car dealership's sales line: finds cars on the lot by stock number or by kind and budget, books test drives and trade-in appraisals, takes a deposit to hold a car through a secure link (never a card by phone), takes messages for the sales team, and answers dealership questions from the website. Never quotes finance terms, a trade-in value or a price beyond the listing.

- **Shape (flat):** one flow per task with a write (`book_appointment`, `send_deposit_link`, `take_message`), each one advanced step with a short numbered prompt, entered by a global `start_*` tool. `search_inventory`, `refuse_card_details`, `get_opening_hours`, `handoff` and `end_call` are global. Rules live in tool code (`functions/cars.py`, `functions/appointments.py`, `functions/deposits.py`, `functions/messages.py`, `functions/card_safety.py`, `functions/hours.py`, `functions/dates.py`, `functions/policy.py`); tools say what to ask next and end with a CALL STATE block.
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads): `search_inventory`, `book_appointment` (suggest `googleCalendar`), `send_deposit_link`, `take_message` (suggest `slack`), with what a custom integration to an inventory feed, VinSolutions or DealerSocket must do, and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's start tool transfers to the sales team; the flow stays in the project. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow; attaching a connector alone doesn't wire anything.
- **Message delivery:** attach Slack and set the variant's `message_channel`, and in pre-release and live each message is also posted there (`functions/connectors_message.py`, byte for byte the General Receptionist's). A failed send transfers with the existing "couldn't save that" line, never a claim the message was passed on. In pre-release and live, `take_message` runs only while it can deliver (`connector_flows.DELIVERY_FLOWS`); otherwise its start tool transfers.
- **ID&V:** none. The template never reads or changes a customer's record or an existing booking, so no task needs one; `functions/idnv.py` (shared, don't edit) is used only to normalise phone numbers.
- **Consent:** each write asks one short question naming the action and the item. A yes, or "okay"/"sure"/"go ahead" in answer to it, is agreement. A number the caller gave is in the question; the number they're calling from is never said.
- **Deposits and cards:** a caller who offers a card hears "Please don't read card details over the phone; I can't take cards by phone." first (`refuse_card_details`). SMS is off by default: a hold request is pointed to the car's listing on the website (`website_url`), or a message for the sales team when the website is blank. Once the project has an SMS number set up, the link is texted. A car is never said to be held before the deposit is paid.
- **Never:** rates, payments, terms, approvals or views on credit (finance manager in person; offer a message); trade-in values (an appraisal); unlisted discounts or fees, or agreeing a deal; promising a callback.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Facts:** only fields a tool, rule or the greeting reads are attributes; the dealership's connected website answers what it sells, prices and fees, warranty and financing. Topics read state the start function sets, so a blank is never spoken. Blank hours are never "closed".
- **Data:** `functions/api_client.py`, mocked outside pre-release and live, and there until its `USE_MOCK_API` is set to False. Mock inventory: eight cars, stock 2417 to 2458; 2433 (a minivan) has a sale pending. Mock calendar: both slots in an hour are taken when the day of the month plus the hour divides by 5. No fixture callers: any name and any full number works.

## Defaults to confirm

Template defaults, not the dealership's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                     | Default                                                        | Controls                                                                        |
| ----------------------------- | -------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| `policy_deposit_amount`       | $500                                                           | Deposit that holds a car (blank or $0: not set; the agent says it doesn't have the detail and offers a message) |
| `policy_hold_hours`           | 48                                                             | How long a paid deposit holds the car (blank: not said)                         |
| `policy_booking_horizon_days` | 7                                                              | How far ahead test drives and appraisals are booked (blank: 7)                  |
| `policy_test_drive_bring`     | a valid driver's license                                       | What a test driver brings, in the booked line (blank: nothing said)             |
| `policy_appraisal_bring`      | the title or loan details, the registration and all the keys   | What to bring to an appraisal (blank: nothing said)                             |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Reference

- `README.md`: what the agent does, how it's built, test data.
- `config/variant_attributes.yaml`: every attribute, with what reads it and what blank means.
- `functions/connector_flows.py`: the connector tags and switches.
- Visits: on the hour and half hour inside sales hours, from an hour from now to `policy_booking_horizon_days` ahead, the last an hour before closing (`functions/cars.py`). Two times are offered at once; a free time the caller asked for is taken without a choice. The model passes the day as YYYY-MM-DD from the date guide, a time of day (morning/afternoon/evening/any) and an exact HH:MM time; code checks the format, that the day isn't past and the booking horizon, and reads the date back with its weekday.
- Texting: a sender number for the `deposit_link` SMS template; a text counts as sent only when the provider returns a message ID.
