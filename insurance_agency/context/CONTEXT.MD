# Insurance Agency template

For independent and captive insurance agencies. Existing clients can report a new car or home claim (first notice of loss) and leave a message for the team; people looking for cover can ask for a quote, and are put through to a licensed agent with a summary or booked a callback, or ask to be contacted later (around a renewal). Questions are answered from the agency's website. The agent never says what is covered and never quotes, binds or promises cover.

- **Shape (flat):** one flow per task (`report_claim`, `take_message`, `quote_request`, `follow_up`, plus `verify_caller`), each with one advanced step and a short numbered prompt. Rules live in tool code: `functions/claims.py`, `messages.py`, `quotes.py`, `follow_ups.py`, `clients.py`.
- **ID&V (strict, claims only):** the policy number or the phone number on the policy, plus the policyholder's full name and date of birth, all on one record (`functions/clients.py`, on the shared `functions/idnv.py`). The caller ID never verifies on its own: the caller is asked "Is your policy under the number you're calling from?". Nothing given for the check is read back. Two misses fail; a failed check offers a message while `take_message` is on (off, it says what it can still help with), never a transfer. Messages, quotes and follow-ups need no verification and say nothing about a policy.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default. On mock data any policy number or phone number that isn't a test record verifies under the name and date of birth the caller gives (a demo household with a car and a home policy). Test records: Elena Ruiz A-20417 / 614-555-0171 / 1986-04-12 (car); Chidi Okafor H-31852 (home); Liam Brennan (car and home); X00000 and 614-555-0199 have no policy.
- **Consent:** every write (claim, message, callback, follow-up) speaks one question; a yes, or an acknowledgement ("okay", "sure") in answer to it, is agreement. Whether the caller said yes is the model's call; no tool counts caller turns or reads the transcript to check it.
- **Safety:** someone hurt or in danger now gets `safety_first`, which speaks the emergency line (the number from `policy_emergency_number`) before anything else. No emergency transfer.
- **Quotes:** the line of insurance, what prompted the call (asked once), the state (only when `policy_licensed_states` is set), when the current policy renews (not for life), then name, number and permission to call or text. While the office is open the caller goes to `LICENSED_AGENTS` with a summary; out of hours, or if they'd rather, one callback time inside the hours and 8am–8pm, up to `policy_callback_days_ahead` days ahead.
- **Hours:** `opening_hours` in the agency's `timezone`. Out of hours nobody is put through (the caller hears when the office opens); claims, messages, callbacks and follow-ups still work. Blank hours are never closed.
- **Human help:** the agent hands off through the platform's handoff reasons, so every handoff goes to the default destination; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` (routing by team, opening-hours and no-number checks) is not referenced by the prompts: task tools still transfer through it in code.
- **SMS:** none. Nothing is texted.

## Connectors

`functions/connector_flows.py` tags each task with the connectors its code already calls (`ready_with`, none yet), catalogue connectors to suggest, what a custom integration needs, and its switch `settings.<flow>_flow_enabled` (on unless false; off transfers straight away).

| Flow            | Suggest          | Custom integration                                                                         |
| --------------- | ---------------- | ------------------------------------------------------------------------------------------ |
| `report_claim`  | `zapierApp`         | Agency management system (Applied Epic, HawkSoft, EZLynx): find the client, record the FNOL |
| `take_message`  | `zapierApp`         | AMS or CRM: add a message or activity                                                       |
| `quote_request` | `calcom`, `zapierApp` | AMS or CRM: create the lead, read free callback times, book a callback                    |
| `follow_up`     | `zapierApp`         | AMS or CRM: a follow-up task for the month asked                                            |

## Defaults to confirm

Template defaults, not the agency's real rules: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                    | Default | Controls                                                                  |
| ---------------------------- | ------- | ------------------------------------------------------------------------- |
| `policy_emergency_number`    | (blank) | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)                 |
| `policy_lines_quoted`        | (blank) | Lines quoted by phone (blank: any line; suggest Auto, Home, Renters)      |
| `policy_licensed_states`     | (blank) | States served; set, the state is asked and others declined (blank: any)   |
| `policy_callback_days_ahead` | 14      | How far ahead a licensed agent's callback can be booked (blank: 14)       |

## Reference

- Onboarding test calls: `context/ONBOARDING_SCENARIOS.MD` (mirrors `test_suite/card_*.yaml`, tagged `starter`).
- Unit tests: `tests/` (run from the project dir).
