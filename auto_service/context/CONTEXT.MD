# Auto Service template

For independent repair shops: books services, books a tow-in for a car that mustn't be driven, tells a customer about a car that's already in (after a phone-and-name check), takes messages for the service team, and answers questions from the shop's website.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt: `book_service` (`start_booking`), `tow_in` (`start_tow_in`), `repair_status` (`start_repair_status`, then the entry function step `status_entry`: ID&V gate and order pick), `take_message` (`start_message`), `verify_caller`. Rules live in tool code (`functions/service.py`, `functions/policy.py`, `functions/hours.py`, `functions/idnv.py`); tools say what to say next and end with a CALL STATE block.
- **Safety:** a do-not-drive sign (brakes failing, smoke or burning, flashing check-engine light, overheating, fuel leak, steering failure, oil pressure light) goes to `start_tow_in`, which gives the "don't drive the car" line to say first, word for word. From then on the car comes in only as a tow-in, and `end_call` repeats the safety line. A steady check-engine light is a normal diagnostic. Recalls: never say a car is affected or safe. The sign list is a TEMPLATE for the shop's technicians to approve.
- **Connectors:** `functions/connector_flows.py` tags `book_service` (suggest `calcom`), `tow_in` (suggest `zapierApp`), `repair_status` (no catalogue connector) and `take_message` (suggest `zapierApp`); custom integration: shop management systems such as Tekmetric, Shopmonkey or Mitchell 1. Each has `ready_with` (none yet) and a switch `settings.<flow>_flow_enabled` (on unless false). Off, the start tool (and `status_entry`) transfers to the service desk straight away; a tow-in switched off still says the do-not-drive line first. Wiring a system in means replacing the helpers in `functions/api_client.py` and testing the flow.
- **ID&V (lax):** caller ID match, or phone number plus name (`flows/verify_caller`, `functions/idnv.py`, the shared module: don't edit it here). Only the repair status needs it. An unknown number is never read back.
- **Writes:** every booking, tow-in or message needs a yes, or an acknowledgement ("okay", "sure"), to the tool's question.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always use the mock). On the mock, any 10-digit number and any name verify to a demo customer: a copy of the first fixture under the caller's number and name, with order 4420 (ready, 412 dollars). The fixture numbers below stay strict (their own name only), 201-555-0199 finds nothing, and the real system finds only real records. Mock writes live in `conv.state`.
- **Company copy:** only fields a tool, rule or the greeting reads are attributes (`site_name`, `address_info`, `phone_number`, `opening_hours`, `timezone`, `website_url`, `payment_info`, `towing_info`, `policy_*`). Blank phone and address are never spoken (`contact_spoken`); blank website, payment and towing lines are left out. Topics carry the question shapes; the connected website answers the facts. Prices come only from the website: the agent never gives a ballpark.
- **Hours:** from the variant. Blank or unreadable hours count as open and are never spoken; slots fall back to an unspoken weekday 8am-5pm default.
- **Fixtures:** Dana Brennan 303-555-0131 (order 4420, ready, 412 dollars), Luis Alvarez 303-555-0117 (4417, waiting for a part), Ada Okafor 720-555-0123 (4423, estimate), 201-555-0199 (no account).

## Defaults to confirm

These are template defaults, not the shop's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                         | Default | Controls                                                        |
| --------------------------------- | ------- | --------------------------------------------------------------- |
| `policy_min_booking_notice_hours` | 2       | How far ahead a slot today must start (blank: 2; 0: any later)  |
| `policy_booking_horizon_days`     | 14      | How many days ahead services are booked (blank: 14)             |
| `policy_emergency_number`         | (blank) | Number in the safety line (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)        |

Also TEMPLATE values in code, for the shop to confirm: the services and which can be waited for or get a loaner (the agent offers no shuttle or other ride) and the mock slot calendar (`functions/service.py`), and the do-not-drive list.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes. The `starter` cases in `test_suite/` mirror them.

## Reference

- `README.md`: what each flow does, how it is built, the tests.
- `functions/service.py`: services, slots, the do-not-drive signs, the question.
- `functions/api_client.py`: the only place that talks to the shop management system, calendar and inbox.
