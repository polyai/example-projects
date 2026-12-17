# Healthcare template

Books, checks, moves and cancels clinic appointments for verified patients, answers clinic questions, texts the address, gets callers with urgent symptoms to the right help, and puts callers through to the clinic's teams.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. Task flows start with an entry function step that checks ID&V and picks the appointment. Rules live in tool code (`functions/appointments.py`, `functions/idnv.py`).
- **Timing:** the model passes a `YYYY-MM-DD` day (from the date guide) or `earliest` with an optional `date_from`, an `HH:MM` time, a period (`any`/`morning`/`afternoon`/`evening`) and, for a move, `relative_week` (`none`/`week_before`/`week_after` the appointment, or `week_of_date` for the week holding `preferred_date`). Code checks each value, refuses past dates and reads the day back with its weekday; it never parses what the caller said.
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`), what a custom API integration would have to do (`custom_integration`), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's gate transfers before ID&V; the flow stays in the project. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow; only then does the switch go back on. Attaching a connector alone doesn't wire anything.
- **Availability:** the booking and move tools return every free time in the EHR's window (a day, a week, or the first two days with any for the earliest), the nearest day before and after a full day, and refuse past days, closed days (hours known), holiday closures, today unless `policy_same_day_appointments` allows it, and days past `policy_booking_horizon_days`. The model offers two at most, chosen from what the caller said.
- **Consent:** availability is a candidate search only, and each new search withdraws any pending proposal. A write tool first returns a full exact proposal question to say. The step prompt reads it back and only a clear yes confirms it. The tool writes only when called again with `caller_confirmed` true (the model's reading of the caller's answer), with the patient, provider, appointment, candidate and search unchanged. One write uses the proposal up, so one yes can't make two writes. Only `caller_confirmed` 'no' withdraws it; anything else, a repeated call included, gets the same question again, and starting a task drops it; book and move recheck the slot. Code never reads the transcript or counts caller turns.
- **ID&V (strict):** phone number on the record + date of birth + member ID. No number is ever read back; a miss re-asks all three and never says which failed. `functions/idnv.py` is shared; don't edit it here.
- **Safety:** emergency, mental health and danger lines are said by the agent before it hands the call off. Advice and medication questions go to the nurse (`SAME_DAY_TRIAGE`). Clinical and emergency transfers go through out of hours.
- **Human help:** the agent hands off through the platform's handoff reasons, so every handoff goes to the default destination; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` (routing by team, opening-hours and no-number checks) is not referenced by the prompts: task tools still transfer through it in code.
- **Hours:** from the variant. Blank hours are never "closed" and never spoken. Hours parse with any dash.
- **Company copy:** only fields a tool, flow, rule or the greeting reads are attributes; the clinic's connected website answers everything else, and nothing retrieved means "I don't have that information" and the team. Address, phone, website and providers are blank by default; walk-ins and what to do after hours come from the website; topics read them through state variables the start function sets, so a blank is never spoken (blank providers are "your provider").
- **Fixtures:** Jane Smith 201-555-0123, born 1985-03-15, HC48213 (a follow-up with your provider); John Doe 212-555-0178, born 1990-07-22, HC77306 (a follow-up and a sick visit); 201-555-0199 (no record). Other patients hold the first provider's Wednesday 9am and every Friday.
- **Test callers:** on mock data any phone number verifies with whatever date of birth and member ID the caller gives (it finds Jane Smith's appointment); the listed numbers are strict test records for the fail paths.

## Defaults to confirm

These are template defaults, not the clinic's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`). Blank means no such rule, except where noted.

The UK and EUW copies ship `policy_cancellation_fee` as £25 and €25 (their `variant_attributes` in `sync-config.yaml`); the table lists the Studio and US values.

| Attribute                       | Default                                                                                    | Controls                                                                                                |
| ------------------------------- | ------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------- |
| `policy_booking_horizon_days`   | 21                                                                                         | How far ahead booking and moves go (blank: 21)                                                          |
| `policy_same_day_appointments`  | (blank)                                                                                    | Same-day booking by phone (blank: allowed; suggest `no` to book from tomorrow)                          |
| `policy_appointment_types`      | (blank)                                                                                    | Types booked by phone (blank: any type the caller names; suggest Sick visit, Follow-up, Wellness check) |
| `policy_new_customers_accepted` | Yes, we're taking new patients.                                                            | New-patients answer                                                                                     |
| `policy_documents_to_bring`     | a photo ID; your insurance card; a list of any medicines you take                          | What to bring, when asked                                                                               |
| `policy_arrive_early`           | 15 minutes                                                                                 | How early to arrive, when asked                                                                         |
| `policy_adult_present_required` | a parent or guardian                                                                       | Who comes with an under-18, in the booked line                                                          |
| `policy_cancellation_notice`    | 24 hours                                                                                   | Late-cancel window for cancels and moves                                                                |
| `policy_cancellation_fee`       | $25                                                                                        | Fee said inside that window                                                                             |
| `policy_late_arrival_grace`     | 15 minutes                                                                                 | Hold time in the running-late transfer line                                                             |
| `policy_emergency_number`       | (blank)                                                                                    | Number in the safety lines (blank or no digits: the clinic's timezone decides, 999 in the UK, 911 in the US and Canada, 112 elsewhere) |
| `policy_crisis_number`          | 988                                                                                        | Crisis line in the mental-health line (blank: no crisis line is given)                                  |
| `policy_telehealth_offered`     | (blank)                                                                                    | Video-visit answer and booking (blank: not to hand, no claim made)                                      |
| `policy_insurance_accepted`     | (blank)                                                                                    | Insurance answer (blank: not to hand, no claim made)                                                    |
| `policy_results_policy`         | (blank)                                                                                    | Lab-results answer (blank: not to hand, no claim made)                                                  |
| `policy_holiday_closures`       | New Year's Day; Memorial Day; Independence Day; Labor Day; Thanksgiving Day; Christmas Day | No booking, and out of hours, on these days                                                             |

The UK and EUW copies ship a blank `policy_crisis_number` and New Year's Day and Christmas Day as `policy_holiday_closures` (their `variant_attributes` in `sync-config.yaml`); the table lists the Studio and US values.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

SMS is off by default, including mock conversations. No proactive text offer, texting-number collection or success claim is allowed while it is off. An explicit request receives: "I'm afraid I can't send texts, but I can walk you through the steps over the phone now." Phone guidance uses only known tool/topic facts or current retrieved knowledge; no placeholder SMS body or URL is evidence.

Texting is on once the project has an SMS number set up (the template's sender in `config/sms_templates.yaml`; the platform sends from its live number). Without one, texting stays off and nothing is sent. A text counts as sent only when the provider returns a message ID; otherwise the agent goes back to guiding the caller over the phone. There's no self-service setup screen for this yet.

## Service availability

Questions about whether a named treatment or service is offered require specific topic facts or website knowledge retrieved that turn. Generic appointment, same-day and walk-in policies do not establish service availability. Unknown details receive the team offer without an implied booking option; a source saying the service is not offered is answered directly. Explicit general appointment requests still enter booking, and emergency/advice routing takes priority.
