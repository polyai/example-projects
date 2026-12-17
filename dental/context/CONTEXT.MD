# Dental template

For dental practices: books, checks, moves and cancels appointments for existing patients, answers practice questions from the website, gets callers with dental emergencies to the right help, and puts callers through to the practice's teams. Forked from the Healthcare template; the booking, consent and availability code is the same.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. Task flows start with an entry function step that checks ID&V and picks the appointment. Rules live in tool code (`functions/appointments.py`, `functions/idnv.py`).
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`), what a custom API integration would have to do (`custom_integration`), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's gate transfers before ID&V; the flow stays in the project. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow; only then does the switch go back on. Attaching a connector alone doesn't wire anything.
- **Availability:** the model passes ISO dates (`date_from`, plus `date_to` for a range when moving), an HH:MM time, a `period` (morning, afternoon, evening or any) and an `earliest` boolean; code checks the format and policy only. The booking and move tools return every free time in the practice system's window (a day, or the first two days with any for the earliest), the nearest day before and after a full day, and refuse past days, closed days (hours known), holiday closures, today unless `policy_same_day_appointments` allows it, and days past `policy_booking_horizon_days`. The model offers two at most, chosen from what the caller said.
- **Consent:** availability is a candidate search only. Each new search invalidates pending authority. Appointment write tools give a full exact readback asking whether to act now without waiting for anything else; the step prompt reads it back and only a clear yes confirms it. A write needs `caller_confirmed` true from the model; code never reads the transcript or counts caller turns. Patient, provider, appointment, candidate and search generation must remain unchanged; one write uses the read-back up, so one yes can't make two writes, and book/move recheck the slot.
- **ID&V (lax):** a caller ID with one patient record verifies at call start; otherwise the phone number on the record plus the patient's name. Two numbers with no record ask "Are you new to the practice?" (yes: `NEW_PATIENT` to scheduling). No number is ever read back. `functions/idnv.py` is shared; don't edit it here.
- **Safety:** swelling spreading to the eye or neck, trouble breathing or swallowing, bleeding that won't stop and other emergencies get the emergency line, said by the agent before it hands the call off; mental health and danger lines likewise. A knocked-out tooth, severe pain or swelling, and advice questions go to the dental team (`SAME_DAY_TRIAGE`). Dental-team and emergency transfers go through out of hours.
- **Human help:** the agent hands off through the platform's handoff reasons, so every handoff goes to the default destination; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` (routing by team, opening-hours and no-number checks) is not referenced by the prompts: task tools still transfer through it in code.
- **Hours:** from the variant. Blank hours are never "closed" and never spoken. Hours parse with any dash.
- **Company copy:** only fields a tool, flow, rule or the greeting reads are attributes; the practice's connected website answers everything else, and nothing retrieved means "I don't have that information" and the team. Address, phone, website and providers are blank by default; walk-ins and what to do after hours come from the website; topics read them through state variables the start function sets, so a blank is never spoken (blank providers are "your provider").
- **Appointment types:** Toothache visit (pain, a broken tooth, a lost filling, swelling), Treatment visit (planned work such as a filling or crown), Check-up and cleaning. `policy_appointment_types` narrows them.
- **Fixtures:** Jane Smith 201-555-0123 (a treatment visit with your provider); John Doe 212-555-0178 (a treatment visit and a toothache visit); 201-555-0199 (no record). Other patients hold the first provider's Wednesday 9am and every Friday.
- **Test callers:** on mock data any phone number verifies under whatever name the caller gives (it finds Jane Smith's appointment); the listed numbers are test records for the fail paths.

## Defaults to confirm

These are template defaults, not the practice's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`). Blank means no such rule, except where noted.

The UK and EUW copies ship `policy_cancellation_fee` as £25 and €25 (their `variant_attributes` in `sync-config.yaml`); the table lists the Studio and US values.

| Attribute                       | Default                                                                                    | Controls                                                                                                |
| ------------------------------- | ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `policy_booking_horizon_days`   | 21                                                                                         | How far ahead booking and moves go (blank: 21)                                                          |
| `policy_same_day_appointments`  | (blank)                                                                                    | Same-day booking by phone (blank: allowed; suggest `no` to book from tomorrow)                          |
| `policy_appointment_types`      | (blank)                                                                                    | Types booked by phone (blank: any type the caller names; suggest Toothache visit, Treatment visit, Check-up and cleaning) |
| `policy_new_customers_accepted` | Yes, we're taking new patients.                                                            | New-patients answer                                                                                     |
| `policy_documents_to_bring`     | a photo ID; your dental insurance card; a list of any medicines you take                          | What to bring, when asked                                                                               |
| `policy_arrive_early`           | 15 minutes                                                                                 | How early to arrive, when asked                                                                         |
| `policy_adult_present_required` | a parent or guardian                                                                       | Who comes with an under-18, in the booked line                                                          |
| `policy_cancellation_notice`    | 24 hours                                                                                   | Late-cancel window for cancels and moves                                                                |
| `policy_cancellation_fee`       | $25                                                                                        | Fee said inside that window                                                                             |
| `policy_late_arrival_grace`     | 15 minutes                                                                                 | Hold time in the running-late transfer line                                                             |
| `policy_emergency_number`       | (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)                                                             | Number in the safety lines                                                                              |
| `policy_crisis_number`          | (blank: 988 where the business's timezone is in the US or Canada, left out otherwise)                                                        | Crisis line in the mental-health line                                                                   |
| `policy_insurance_accepted`     | (blank)                                                                                    | Insurance answer (blank: not to hand, no claim made) |
| `policy_holiday_closures`       | New Year's Day; Memorial Day; Independence Day; Labor Day; Thanksgiving Day; Christmas Day | No booking, and out of hours, on these days                                                             |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

SMS is off by default, including mock conversations. No proactive text offer, texting-number collection or success claim is allowed while it is off. An explicit request receives: "I'm afraid I can't send texts, but I can walk you through the steps over the phone now." Phone guidance uses only known tool/topic facts or current retrieved knowledge; no placeholder SMS body or URL is evidence.

Texting is on once the project has an SMS number set up (the template's sender in `config/sms_templates.yaml`; the platform sends from its live number). Without one, texting stays off and nothing is sent. A text counts as sent only when the provider returns a message ID; otherwise the agent goes back to guiding the caller over the phone. There's no self-service setup screen for this yet.

## Service availability

Questions about whether a named treatment or service is offered require specific topic facts or website knowledge retrieved that turn. Generic appointment, same-day and walk-in policies do not establish service availability. Unknown details receive the team offer without an implied booking option; a source saying the service is not offered is answered directly. Explicit general appointment requests still enter booking, and emergency/advice routing takes priority.
