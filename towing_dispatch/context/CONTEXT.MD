# Towing Dispatch template

For towing and roadside companies: gives the safety step first, logs tows, jump starts, lockouts and tire changes for the dispatch team at a price the caller agrees to, takes messages for the office or the dispatch team, and answers questions from the company's website.

- **Shape (flat):** two flows, each one advanced step with a short numbered prompt: `dispatch` (entered by `start_dispatch`) and `take_message` (`start_message`). Rules live in tool code (`functions/jobs.py`, `functions/policy.py`, `functions/safety.py`, `functions/hours.py`); tools say what to ask next and end with a CALL STATE block.
- **Prices:** worked out only from the `policy_*` attributes. A blank or unreadable price means no quote for that service: the caller is offered a message for the dispatch team and nothing is logged. Never a guessed price.
- **Connectors:** `functions/connector_flows.py` tags `dispatch` (no catalogue suggestion; custom: Towbook) and `take_message` (suggest `slack`) with `ready_with` (none yet), `suggest`, `custom_integration` and the switch `settings.<flow>_flow_enabled` (on unless false). Dispatch off: the caller hears the emergency-number line and goes to the on-call dispatcher at any hour. Message off: transfer to the office. Wiring a system in means replacing the helpers in `functions/api_client.py` and testing the flow.
- **ID&V:** none. Nothing reads an existing record; truck status and logged jobs become messages. `functions/idnv.py` is the shared module (don't edit it here), used for phone helpers only.
- **Writes:** a job or message needs a yes, or an acknowledgement ("okay", "sure"), to the tool's question (25 words or fewer; names the service, the price and any number given). Unusable numbers are capped at three attempts.
- **Safety:** anyone hurt, fire, a car in a lane or on a highway, a child or pet locked in: the tool gives the safety step, said first (the emergency number; on a highway, get out away from traffic behind the barrier if safe) before any question, and flags the job urgent. `end_call` repeats it. Dispatch isn't connected (`jobs.CONNECTED = False`): no truck, driver, arrival time or call is promised.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks. A stranded caller who needs a truck gets the job tools first, never a transfer.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always use the mock); any city, name and number work on the first test call (a blank service area serves every city). Mock writes live in `conv.state`.
- **Hours:** office hours from the variant. The roadside line answers at any hour. Blank or unreadable hours count as open and are never spoken.
- **Company copy:** only fields a tool, rule or the greeting reads are attributes (`site_name`, `address_info`, `phone_number`, `opening_hours`, `timezone`, `policy_*`). Blank phone and address are never spoken (`contact_spoken`). Topics carry the question shapes; the connected website answers the facts.

## Defaults to confirm

These are template defaults, not the company's real prices: confirm each with the business and change it in Studio (the scrape never fills `policy_*`). Blank means no such rule, except where noted.

| Attribute                      | Default   | Controls                                                                |
| ------------------------------ | --------- | ----------------------------------------------------------------------- |
| `policy_tow_base_price`        | 125       | Tow price for the included miles (blank: no tow quoted, message offered) |
| `policy_tow_included_miles`    | 5         | Miles included in the tow price (blank: none)                           |
| `policy_tow_per_mile`          | 5         | Per mile after that (blank: only tows within the included miles quoted) |
| `policy_jump_start_price`      | 75        | Jump start (blank: not quoted, message offered)                         |
| `policy_lockout_price`         | 85        | Lockout (blank: not quoted, message offered)                            |
| `policy_tire_change_price`     | 85        | Tire change with the caller's spare (blank: not quoted, message offered) |
| `policy_after_hours_surcharge` | 40        | Added on nights (7pm to 7am) and weekends                               |
| `policy_service_area`          | (blank)   | Cities served (blank: every city)                                       |
| `policy_vehicles_not_handled`  | (blank)   | Vehicles not handled, e.g. `motorcycles, RVs, semis, box trucks, trailers` (blank: every vehicle) |
| `policy_tow_max_miles`         | (blank)   | Longer tows are a message for a dispatcher, e.g. `50` (blank: no limit) |
| `policy_emergency_number`      | (blank)   | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)    |

The night and weekend hours the surcharge applies to (7pm to 7am, and weekends) are in `functions/jobs.py`.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes. The `starter` cases in `test_suite/` mirror them.

## Reference

- `README.md`: what each flow does, how it is built, the tests.
- `functions/jobs.py`: what a job needs, the price, the location readback, the question.
- `functions/safety.py`: the fixed safety lines.
- `functions/api_client.py`: the only place that talks to the dispatch board and the office inbox.
