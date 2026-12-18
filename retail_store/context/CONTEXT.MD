# Retail Store template

For local shops (hardware, garden, general stores): checks what's in stock **in the store**, holds items for pickup **in the store**, takes messages for the store team, gives safety steps for a danger at home, and answers store questions from the website. It never looks up, changes or tracks online orders or deliveries: that's the Retail WISMO template (PROJECT-Q6JUQURW).

- **Shape (flat):** `check_stock` is a global tool; one flow per write, each one advanced step with a short numbered prompt: `place_hold` (entered by `start_hold`) and `take_message` (entered by `start_message`). Rules live in code: `functions/holds.py` (stock wording, hold limits, how long a hold lasts; what can't be held is `check_stock`'s `kind` enum, which the model sets), `functions/hours.py`, `functions/safety.py`, `functions/policy.py`.
- **Connectors:** `functions/connector_flows.py` tags `check_stock`, `place_hold` and `take_message` (JSON the platform reads) with `ready_with` (none yet), `suggest` (`shopify` for stock and holds, `slack` for messages; nothing calendar-shaped), `custom_integration` (the point of sale, e.g. Shopify POS, Lightspeed, Square; the team's inbox for messages) and a switch, `settings.<task>_flow_enabled` (on unless false). Off, the task's start tool transfers to the store team straight away. Wiring a system means replacing the helpers in `functions/api_client.py` and testing; attaching a connector alone doesn't wire anything.
- **ID&V: none.** A stock check, a new hold or a message reads no existing customer, hold or order. `functions/idnv.py` is the shared module, unchanged, used only for phone-number helpers.
- **Writes:** `place_hold` and `take_message` ask one question naming the action and the item (25 words or fewer, reading back a number the caller gave, never the calling number) and write on a yes or an acknowledgement. Unusable numbers: "attempt N of 3", the third transfers.
- **Safety:** `give_safety_step` gives the fixed step, said first, (carbon monoxide alarm, gas, sparking, burst pipe, someone hurt) with `policy_emergency_number`; `end_call` says it once more before the goodbye ("Just to repeat: ..."). No repair instructions. No callback promises. No payment or card details by phone.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Store facts:** only fields tools read are attributes (`site_name`, `address`, `address_info`, `phone_number`, `opening_hours`, `timezone`); address and phone ship blank and are read through state (`address_spoken`, `phone_spoken`), so a blank is never spoken. Returns, services, price match, payment methods and parking come from the store's website as connected knowledge; topics carry the question shapes, not facts.
- **Lenient until go-live:** `USE_MOCK_API` (`functions/api_client.py`) is on by default. On mock data any item the caller names is found as a demo item (in stock, no price), and holds and messages take any name and number. Sample stock in `api_client.MOCK_INVENTORY`; "hot tub" and "lawn tractor" stay not found. Mock writes live in `conv.state`. Strict once a real system is attached.
- **SMS:** none. The template sends no texts.

## Defaults to confirm

Template defaults, not the store's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                  | Default | Controls                                                                |
| -------------------------- | ------- | ----------------------------------------------------------------------- |
| `policy_max_hold_quantity` | 10      | The most of one item held by phone (blank: 10)                          |
| `policy_hold_days`         | 1       | A hold lasts until closing on this many open days after today (blank: 1) |
| `policy_emergency_number`  | blank   | The number in the safety steps (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)           |

## Reference

- Onboarding test calls: `context/ONBOARDING_SCENARIOS.MD` (the `starter` tests in `test_suite/`).
- Sample stock, synonyms and the demo item: `functions/api_client.py`.
- Hold rules and the hold question: `functions/holds.py`, `flows/place_hold/functions/place_hold.py`.
- Message topics and the urgent flag (a product that hurt someone): `flows/take_message/functions/take_message.py`.
- Hours: `opening_hours` one line per day (`Monday: 07:00-20:00`); blank or unreadable is unknown, never closed.
