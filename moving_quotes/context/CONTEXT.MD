# Moving Quotes template

For moving companies: gives a non-binding phone price range for a move and books a survey (in-home or video), gives the safety step and flags move-day problems (a gas smell, an injury, a crash, a late crew) as urgent, takes messages for the office (a change to a booked move, a damage claim, a bill), and answers questions from the company's website.

- **Shape (flat):** three flows, each one advanced step with a short numbered prompt: `quote_and_survey` (entered by `start_quote`), `urgent_report` (`start_urgent`), `take_message` (`start_message`). Rules live in tool code (`functions/moves.py`, `functions/policy.py`, `functions/safety.py`, `functions/dates.py`, `functions/hours.py`); tools say what to ask next and end with a CALL STATE block.
- **Ranges:** worked out only from the `policy_*` price attributes (hourly rates for two and three movers, travel fee, stair fee, piano, safe and pool-table fees) and the crew-size and hours table in `functions/moves.py`. A blank or unreadable rate means no phone range: the caller is offered a survey. Long distance (outside `policy_local_area`), four bedrooms or more, a grand piano, a hot tub or anything unusual get a survey, never a range.
- **Connectors:** `functions/connector_flows.py` tags `quote_and_survey` (suggest `googleCalendar`; custom: SmartMoving, Supermove) and `take_message` (suggest `slack`) with `ready_with` (none yet), `suggest`, `custom_integration` and the switch `settings.<flow>_flow_enabled` (on unless false). Off, the start tool transfers to the office straight away; the flow stays in the project. Wiring a system in means replacing the helpers in `functions/api_client.py` and testing the flow. The urgent report is not tagged: its safety step is always said.
- **Message delivery:** attach Slack and set the variant's `message_channel`, and in pre-release and live each message is also posted there (`functions/connectors_message.py`, byte for byte the General Receptionist's). A failed send transfers with the existing "couldn't save that" line, never a claim the message was passed on. In pre-release and live, `take_message` runs only while it can deliver (`connector_flows.DELIVERY_FLOWS`); otherwise its start tool transfers. Urgent flags are posted the same way; a failed send is counted, never raised, so the safety step is still said, and no one is promised a call.
- **ID&V:** none. Nothing reads an existing customer or move; a change to a booked move is a message. `functions/idnv.py` is the shared module (don't edit it here), used for phone helpers only.
- **Writes:** a survey booking or message needs the caller to agree to the tool's question (names the action and slot, reads back a number the caller gave; a yes or an acknowledgement such as "okay" agrees; "hmm" or a question back doesn't). The urgent report has no question.
- **Safety:** a gas smell, an injury or a crash: the safety step first, word for word from `functions/safety.py`, flagged in the same reply. `end_call` says the safety step again before the goodbye. Alerts aren't connected (`safety.ALERTS_CONNECTED`): no one is promised a call. Hazardous materials are never moved; gas appliances are never explained.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always use the mock); any towns, name and number work on the first test call (a blank local area counts every move as local). Mock writes live in `conv.state`.
- **Hours:** from the variant. Blank or unreadable hours count as open and are never spoken; the agent says it doesn't have the hours to hand.
- **Company copy:** only fields a tool, rule or the greeting reads are attributes (`site_name`, `address_info`, `phone_number`, `opening_hours`, `timezone`, `policy_*`). Blank phone and address are never spoken (`contact_spoken`). Topics carry the question shapes; the connected website answers the facts.

## Defaults to confirm

These are template defaults, not the company's real prices: confirm each with the business and change it in Studio (the scrape never fills `policy_*`). Blank means no such rule, except where noted.

| Attribute                 | Default                                                           | Controls                                                                  |
| ------------------------- | ----------------------------------------------------------------- | ------------------------------------------------------------------------- |
| `policy_rate_2_movers`    | 140                                                               | Hourly rate for studios and one-bedroom homes (blank: survey, no range)   |
| `policy_rate_3_movers`    | 190                                                               | Hourly rate for two and three-bedroom homes (blank: survey, no range)     |
| `policy_travel_fee`       | 100                                                               | Added to every local range                                                |
| `policy_stair_fee`        | 50                                                                | Per flight without an elevator, at either end                             |
| `policy_piano_fee`        | 250                                                               | Upright piano (blank: priced at a survey)                                 |
| `policy_safe_fee`         | 200                                                               | Safe (blank: priced at a survey)                                          |
| `policy_pool_table_fee`   | 300                                                               | Pool table (blank: priced at a survey)                                    |
| `policy_local_area`       | (blank)                                                           | Towns priced by phone; others are long distance (blank: every move local) |
| `policy_move_days`        | (blank)                                                           | Days moves run, e.g. `Monday to Saturday` (blank: any day)                |
| `policy_damage_claims`    | Damage claims must be made in writing within 30 days of the move. | Said before a damage-claim message                                        |
| `policy_emergency_number` | (blank)                                                           | Number in the safety steps (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise)                 |

Survey days, start hours, notice and how far ahead surveys go are mock-calendar rules in `functions/moves.py`; the real calendar replaces them when it's wired in.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes. The `starter` cases in `test_suite/` mirror them.

## Reference

- `README.md`: what each flow does, how it is built, the tests.
- `functions/moves.py`: what a range needs, the crew-size and hours table, survey slots, the yes-or-no question.
- `functions/safety.py`: the fixed safety steps.
- `functions/api_client.py`: the only place that talks to the moving software, calendar, alerts and inbox.
