# Real Estate Leads template

For residential real estate brokerages: answers buyers about the brokerage's listings and books showings or calls with a buyer's agent, books valuation visits for sellers, gives the safety step for wire fraud or danger at a home and flags it for the team, takes messages for the office, and answers questions from the website. Converted from Wren's flat rebuild.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt, entered by a global `start_*` tool: `buyer_appointment` (`start_buyer`), `seller_valuation` (`start_seller`), `urgent_report` (`start_urgent`), `take_message` (`start_message`). Rules live in tool code (`functions/leads.py`, `functions/safety.py`, `functions/dates.py`, `functions/hours.py`, `functions/policy.py`); tools say what to ask next and end with a CALL STATE block.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`: `googleCalendar` for showings and valuations, `slack` for messages and urgent flags; leads need a custom integration), what a custom API integration would have to do (`custom_integration`: an MLS or IDX feed, Follow Up Boss, kvCORE), and its switch, `settings.<flow>_flow_enabled` in real-time config (on unless false). Off, the flow's start tool transfers to the office straight away; the urgent report still says its safety step first. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow.
- **ID&V:** none. Callers are new leads; listings are public facts; nothing reads an existing client or deal (clients get a message). `functions/idnv.py` is shared and used for phone helpers only; don't edit it here.
- **Consent:** every booking and message ends with one yes-or-no question naming the action, the home and the slot, reading back a number the caller gave; a yes or an acknowledgement ("okay", "sure") writes, "hmm" or a question back doesn't.
- **Safety:** new or changed wiring instructions, money already wired, or danger at a home: `start_urgent` says the fixed safety step first (`functions/safety.py`; never confirm, change or read out wiring instructions), flags it for the team, then offers to put them through (`handoff` reason `URGENT`, at any hour). `end_call` repeats the step before the goodbye. Alerts aren't connected: nobody is promised a call. Fair housing answers are fixed.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Company copy:** only fields a tool, flow, rule or the greeting reads are attributes; the brokerage's connected website answers everything else, and nothing retrieved means "I don't have that detail" and a message. Address, phone and `areas_served` ship blank; topics read them through state variables the start function sets, so a blank is never spoken. Blank `areas_served` means no area check. Hours: blank or unreadable hours are never "closed" and never spoken.
- **Mock data:** six fixture listings (`functions/api_client.py`), e.g. 2417 Tamsen Street, Denver (active, 2 hours' notice), 815 Wexley Avenue, Lakewood (24 hours), 1290 Bellcroft Drive (under contract). Appointment windows: showings 9am-5pm Monday to Saturday and 11am-4pm Sunday; buyer calls 9am-5pm Monday to Saturday, 2 hours' notice; valuations 10am-4pm Monday to Saturday, 24 hours' notice. Writes live in `conv.state`. `USE_MOCK_API` in `functions/api_client.py` is on by default; with it off, nothing is made up.
- **Test callers:** any name, any valid number and, with `areas_served` blank, any city work on mock data. A home that isn't a fixture listing gets the buyer's-agent call.

## Defaults to confirm

These are template defaults, not the brokerage's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                     | Default | Controls                                                                         |
| ----------------------------- | ------- | -------------------------------------------------------------------------------- |
| `policy_booking_horizon_days` | 14      | How far ahead showings, buyer calls and valuation visits are booked (blank: 14)  |
| `policy_valuation_visit_free` | yes     | Whether the valuation visit is called "free" (blank or no: "a valuation visit")  |
| `policy_emergency_number`     | blank   | Number in the danger-at-a-home safety step (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

The template sends no texts.

## Reference

- `README.md`: what each flow does and how it's built.
- `tests/test_connector_flows.py`, `tests/test_human_help.py`, `tests/test_lenient.py`, `tests/test_public_policy_ownership.py`: the launch-pattern contracts.
- `test_suite/card_*.yaml`: the starter cases copied into new projects.
