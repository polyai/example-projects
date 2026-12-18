# Hotel front desk template

For independent hotels. It quotes stays and points the caller to booking, checks and cancels reservations, and arranges late checkout and housekeeping for guests staying now. It also takes messages for the front desk, flags emergencies and answers questions about the hotel from its website. Card details are never taken by phone.

- **Shape (flat):** one flow per task, each with one advanced step and a numbered prompt of 8 lines or fewer. `check_reservation`, `cancel_reservation`, `late_checkout` and `housekeeping` start with an entry function step that checks ID&V and picks the reservation or stay. Rules live in tool code (`functions/stays.py`, `functions/policy.py`, `functions/hours.py`, `functions/idnv.py`). Tools return a status word, the data and a NEXT line.
- **Booking:** `check_availability` quotes the nightly rate and the total before taxes. Texting a booking link (`send_booking_link`) is off by default, so a quote ends with the website (`booking_url`, else `website_url`). With neither set, the agent offers the front desk (`handoff` reason `BOOKING`) when a transfer number is set, else a message for the front desk; the template ships with no number, so it offers the message.
- **ID&V (lax):** used for anything that reads or changes an existing reservation or stay. The caller passes if the caller ID matches a guest at call start. Otherwise they need the booking reference, or the phone number on the reservation, plus the guest's name. A reference is mapped to the guest's phone and checked by `idnv.verify_lax`. No number is ever read back. A quote or a message needs no ID&V. In-house tasks also check the room number, and the room on file is never said. `functions/idnv.py` is shared; don't edit it here.
- **Connectors:** `functions/connector_flows.py` tags each task with JSON the platform reads:
  - `ready_with`: connectors its code already calls (none yet);
  - `suggest`: catalogue connectors worth suggesting (`slack` for messages; the rest, housekeeping included, need a custom integration to the PMS or a ticketing system);
  - `custom_integration`: what a PMS integration such as Cloudbeds, Mews or Opera would have to do;
  - the switch: `settings.<task>_flow_enabled` in real-time config, on unless false.

  Off, the task's gate transfers to the front desk before ID&V. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow; only then does the switch go back on.
- **Safety:** for smoke, fire, an alarm, injury or gas, the first reply is the safety line with `{{vrbl:emergency_number}}`, then `flag_urgent`. Nobody is said to be on the way.
- **Privacy:** never confirm a guest is staying, give a room number or connect to a room.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Company copy:** `site_name`, `address`, `phone_number`, `website_url`, `booking_url`, `opening_hours` and `timezone` are attributes. Address, phone, website and booking page are blank by default. Rooms, amenities, breakfast, parking, pets and payment come from the hotel's connected website; with nothing retrieved, the agent says it doesn't have the detail.
- **Data:** `functions/api_client.py`. It is mocked on branch, draft and sandbox, and on pre-release and live until its `USE_MOCK_API` is set to False. Mock changes live in `conv.state`.
- **Test callers:** on mock data, any phone number or booking reference verifies under whatever name the caller gives. The demo guest has a King reservation 10 days out, free to cancel, and a stay in house, checking out tomorrow, in whatever room they say.
- **Fixtures for the fail paths:**
  - Mark Daniels, 912-555-0147: CW40217, past the free deadline.
  - Laura Fischer, 912-555-0133: CW40431.
  - Ana Morales, 912-555-0166: CW40388.
  - Rosa Alvarez, 912-555-0118: room 214.
  - Liam Brennan, 912-555-0175: room 381.
  - Kim Nguyen, 912-555-0188: room 405, weekend checkout.
  - 201-555-0199: no guest.

## Defaults to confirm

These are template defaults, not the hotel's real policies. Confirm each one with the business and change it in Studio; the scrape never fills `policy_*`. A blank attribute uses the default, except the two whose default is blank.

The UK and EUW copies ship `policy_late_checkout_fee` as £40 and €40 (their `variant_attributes` in `sync-config.yaml`), and the fee is said in the currency it is typed in ($ when it names none); the table lists the Studio and US values.

| Attribute | Default | Controls |
| --- | --- | --- |
| `policy_check_in_time` | 16:00 | Check-in answer; the cancellation deadline counts back from it |
| `policy_checkout_time` | 11:00 | Checkout answer |
| `policy_late_checkout_free_until` | 12:00 | Free late checkout |
| `policy_late_checkout_latest` | 14:00 | Latest late checkout |
| `policy_weekend_late_checkout_latest` | blank | Latest checkout on Saturdays and Sundays, e.g. 12:00 (blank: no weekend limit) |
| `policy_late_checkout_fee` | $40 | Charged on the room after the free time |
| `policy_cancellation_notice_hours` | 48 | Free cancellation until this many hours before check-in time |
| `policy_late_cancellation_fee` | blank | What cancelling after that costs: `one night` (the first night's rate) or an amount such as `$75` (blank: the agent says it isn't free and names no amount) |
| `policy_emergency_number` | blank | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

Room types and rates are mock data in `api_client.ROOMS`; a real PMS replaces them.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes (`test_suite/card_*.yaml`, tags `starter` and `onboarding_card`).

## Text messaging

SMS is off until the project has an SMS number set up, including on mock data. While it is off the agent never offers a text, collects a number to text or claims a text was sent. To turn it on, set an SMS sender on the `booking_link` template (`config/sms_templates.yaml`).

A text counts as sent only when the provider returns a message ID; otherwise the agent gives the website.

## Reference

`README.md` has the flow table, the attribute list and how to run the tests.
