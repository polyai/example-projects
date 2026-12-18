# Cleaning Quotes template

For house cleaning companies: prices and books cleans (standard, deep, move-out, plans, walk-throughs), gives the safety step and flags cleaning-product exposures, damage, missing items and no-shows as urgent, takes messages for the office, and answers questions from the website.

- **Shape (flat):** three flows, each one advanced step with a short numbered prompt: `quote_and_book` (entered by `start_quote`), `urgent_report` (`start_urgent`), `take_message` (`start_message`). Rules live in tool code (`functions/cleans.py`, `functions/safety.py`, `functions/dates.py`, `functions/hours.py`); tools say what to ask next and end with a CALL STATE block.
- **Values from the model:** tools take a `YYYY-MM-DD` date (worked out from the date guide in the rules), exact enum values (clean type, frequency, access, add-ons, time of day, urgent kind) and digit counts. Code checks them and returns an error naming the allowed values; it never parses the caller's words. Dates are read back with their weekday.
- **Prices:** only from the `price_*` attributes, read by `functions/cleans.py` (standard = base + per bedroom + per bathroom; deep and move-out are multipliers; plans take a discount; add-ons are listed). All ship blank: with no `price_standard_base` the agent says it doesn't have prices to hand and still books. A blank multiplier means no phone price for that clean; an unlisted add-on is booked without a price. Never a range or ballpark.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads) with `ready_with` (none yet), `suggest` (`googleCalendar` for bookings; `slack` for urgent reports and messages), `custom_integration` (a cleaning booking system such as Jobber, ZenMaid or Launch27) and its switch, `settings.<flow>_flow_enabled` in real-time config (on unless false). Off, the start tool transfers to the office; the urgent report still says the safety step first, flags nothing and transfers. Wiring a system means replacing the helpers in `functions/api_client.py` and testing the flow; attaching a connector alone wires nothing.
- **ID&V: none.** Nothing reads an existing customer or booking; moving or cancelling a clean is a message. `functions/idnv.py` is the shared module, unchanged, used for its phone helpers only.
- **Safety:** a product swallowed, splashed or breathed, or a pet exposure: the safety step (Poison Control where the business's timezone is in the US or Canada, the emergency number or the vet) first, word for word from `functions/safety.py`, then the flag. `end_call` says the safety step again before the goodbye. Alerts aren't connected (`safety.ALERTS_CONNECTED`): no one is promised a call.
- **Writes:** a booking or message needs the caller to agree to the tool's question (a yes or an acknowledgement such as "okay" agrees; "hmm" or a question back doesn't). Urgent reports have no question.
- **Codes and cards:** never taken, repeated or stored; they go through the secure link the booking system texts.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always mock); mock writes live in `conv.state`. Any name, number, ZIP code and home books while the price list and `policy_service_area` are blank.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Hours:** from the variant. Blank hours are never "closed" and never spoken. The phone line answers at any hour; cleans book whatever the office hours.
- **Company copy:** only fields a tool, flow, rule or the greeting reads are attributes. Topics carry question shapes; the connected website answers the facts, and nothing retrieved means "I don't have that" and a message offer.

## Defaults to confirm

Template defaults, not the business's prices or policies: confirm each with the business and set it in Studio (the scrape never fills `price_*` or `policy_*`). Blank means no such price or rule, and nothing is said. The suggested values are the ones the unit tests use.

| Attribute | Default | Suggested | Controls |
| --- | --- | --- | --- |
| `price_standard_base` | (blank) | $80 | Standard clean base price (blank: no phone price at all) |
| `price_per_bedroom` | (blank) | $30 | Added per bedroom; a studio counts as one |
| `price_per_full_bath` | (blank) | $30 | Added per full bathroom |
| `price_per_half_bath` | (blank) | $15 | Added per half bathroom |
| `price_deep_multiplier` | (blank) | 1.5 | Deep clean and a plan's first visit, rounded up to $10 (blank: no phone price for them) |
| `price_move_out_multiplier` | (blank) | 2 | Move-out clean of an empty home (blank: no phone price) |
| `price_add_ons` | (blank) | oven $40, fridge $40, interior windows $60 | Add-on prices for standard and deep cleans |
| `price_plan_discounts` | (blank) | weekly 20%, every two weeks 15%, every four weeks 10% | Discount on later plan visits (blank: none) |
| `policy_service_area` | (blank) | 972, 97034, 97035 | ZIP codes or prefixes checked at booking (blank: any ZIP) |
| `policy_largest_home_bedrooms` | (blank) | 5 | Above this, a walk-through instead of a phone price (blank: no limit) |
| `policy_largest_home_full_baths` | (blank) | 4 | Above this, a walk-through instead of a phone price (blank: no limit) |
| `policy_emergency_number` | (blank) | 999 | The number in the safety steps (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise; Poison Control is said only where 911 is) |
| `policy_cancellation` | (blank) | Cancelling is free until 48 hours before the clean; after that the fee is $50. | Said before a message to move or cancel a clean |

Crew arrival windows (8-9am and 1-2pm, Monday to Saturday, from tomorrow up to three weeks ahead, never on a closed date) are the mock crew calendar in `functions/cleans.py`; the booking system replaces them.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Reference

- `README.md`: what each flow does, the tools and the files.
- `tests/`: offline contracts (`pytest`); `test_suite/`: conversation cases, the `starter` ones copied into new projects.
