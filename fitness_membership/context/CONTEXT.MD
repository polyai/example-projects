# Fitness membership template

For a gym or fitness club: books classes for members and trial classes for visitors, helps callers join, freezes and cancels memberships, takes messages for the club team, and answers gym questions from the website.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. `freeze_membership` and `cancel_membership` start with an entry function step that checks ID&V. Rules live in tool code (`functions/gym.py`, `functions/membership.py`, `functions/policy.py`, `functions/idnv.py`); tools say what to ask next and end with a CALL STATE block.
- **Values from the model:** dates as `YYYY-MM-DD` (from the date guide; a span is `date_from`/`date_to`), times as `HH:MM` or a time of day, class type and plan as exact enum values. `functions/dates.py` (the shared module) checks them; code never parses the caller's words and returns an error naming the allowed values.
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`: `googleCalendar` for classes, `slack` for messages; joining needs a custom integration), what a custom integration with the gym's system (Mindbody, Glofox, ABC Fitness) would have to do, and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's start tool transfers to the front desk before ID&V. Wiring a system in means replacing the helpers in `functions/api_client.py` and testing the flow.
- **ID&V (lax):** to book as a member, freeze or cancel: a caller ID with one membership, or the phone number on the membership plus the member's name (`flows/verify_caller`). No number is read back. A trial class, joining or a message needs none. `functions/idnv.py` is shared; don't edit it here.
- **Consent:** each write is one question naming the action (25 words or fewer, never "yes or no?"); `caller_confirmed` is 'true' for a yes or an acknowledgement ("okay", "sure"); a hedge or a question back re-asks.
- **Cancel and freeze:** a cancel never asks why. A retention offer (a freeze while months are left, else Off-Peak for an Anytime member) is made once, only when `policy_retention_offer` is `yes`. Freezes run 1 to 3 months from the next billing date, within `policy_freeze_months_per_year`, at `policy_freeze_fee` a month.
- **Joining:** with texting off (the default) or no `join_url`, the agent takes the caller's details as a "join" message for the club team and says the join link if the gym has one. With texting set up and a `join_url`, it texts the join link. Card details are never taken.
- **Safety:** an emergency now gets "hang up and call `policy_emergency_number`"; an earlier injury at the club is an urgent message; no medical, exercise or diet advice.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Company copy:** only fields code, rules or the greeting read are attributes. Address, phone, website and join link ship blank and are never spoken blank; the connected website answers plans, prices, classes and amenities. Blank hours are never "closed".
- **Fixtures:** Daniel Brooks 303-555-0161, Keisha Moore 303-555-0174, Tomas Herrera 303-555-0183 (Off-Peak, freezes used), Nina Alvarez 303-555-0196 (1 freeze month used), Priya Shah 303-555-0157 (freezes used), 201-555-0199 (no member). The mock timetable (spin and yoga) and plans (Off-Peak, Anytime) are mock system data.
- **Test callers:** on mock data any other phone number verifies under whatever name the caller gives (a copy of Daniel's Anytime membership); the listed numbers are strict test records for the fail paths.

## Defaults to confirm

These are template defaults, not the gym's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`). Blank means no such rule, except where noted.

| Attribute                       | Default                                             | Controls                                                       |
| ------------------------------- | --------------------------------------------------- | -------------------------------------------------------------- |
| `policy_retention_offer`        | (blank)                                             | One offer before a cancel (`yes`: offer; blank: none)          |
| `policy_freeze_fee`             | 10                                                  | Monthly fee while frozen, in dollars (blank: no fee)           |
| `policy_freeze_months_per_year` | 3                                                   | Freeze months allowed in a calendar year (blank: 3)            |
| `policy_first_visit`            | Please bring photo ID and arrive 10 minutes early.  | Said after a trial class is booked (blank: nothing)       |
| `policy_emergency_number`       | (blank)                                             | Number in the emergency line (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)    |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

SMS is off until the project has an SMS number set up, including on mock data. No text is offered or claimed while it is off. Texting is on once the `join_link` template has a sender number (the platform sends from its live number). A text counts as sent only when the provider returns a message ID; otherwise the caller is put through to the front desk.
