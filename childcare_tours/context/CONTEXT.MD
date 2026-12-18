# Childcare tours template

For a daycare, nursery or preschool: checks whether there's a place for a child, adds families to the waitlist, books tours, takes messages for the director, sends child-safety concerns straight to the team, and answers questions about the center from the website.

- **Shape (flat):** one flow per task (`place_inquiry`, `book_tour`, `take_message`), each one advanced step with a short numbered prompt, entered by a global `start_*` tool. Rules live in tool code (`functions/center.py`, `functions/places.py`, `functions/tours.py`, `functions/hours.py`); tools give the question to ask next and end with a CALL STATE block.
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with `ready_with` (`calcom` for tours, in pre-release and live), `suggest` (`googleCalendar` for tours, `slack` for messages; places and the waitlist need a custom integration), a `custom_integration` for the center's management system (Brightwheel, Procare), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the start tool transfers to the front desk; with places off, a tour is booked without the place check. Wiring any other system in means replacing the helpers in `functions/api_client.py` and testing the flow.
- **Cal.com (pre-release and live only):** with it attached, only tour times with a free Cal.com slot starting then are offered, and the tour is booked there. Event type: `calcom_event_type_id`, else the account's only visible one, else the caller picks one before times are offered (three unclear tries transfer, `TOUR_TYPE_NOT_CAPTURED`). With Cal.com only, the caller's email is asked last (the model spells it; code checks the format) and read back in the booking question; no email, or three unclear tries, books nothing and transfers (`TOUR_EMAIL_NOT_CAPTURED`). Any Cal.com failure transfers, never a claimed booking. `functions/connectors_calendar.py` is shared: change it in the Home Repair template (AGENT-071QY30D) and copy it here; the `calcom_event_type_id` attribute is blank by default.
- **ID&V:** none. The agent never reads or changes an enrolled child's record and never confirms anything about a child, so no task needs one. `functions/idnv.py` is the shared module, kept byte-identical; nothing here calls its verification.
- **Consent:** each write (waitlist, tour, message) is one question (25 words or fewer, never "yes or no?"); a yes or an acknowledgement ("okay", "sure") writes; a hedge, a question back speaks the question again and writes nothing.
- **Safety:** a child hurt, missing or in danger now gets "hang up and call `policy_emergency_number` now" first (`report_emergency`). Whereabouts, pickup changes or any worry about a child's safety (`flag_child_safety`) get one line, a flag for the director, and a transfer to the team straight away, out of hours too. Callers under 13 are asked for a grown-up. No developmental advice.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Company copy:** only fields code, rules or the greeting read are attributes. Address, phone and website ship blank and are never spoken blank; the connected website answers rooms, fees, meals, allergies, pickup, holidays and tours. Blank hours are never "closed".
- **Mock data:** rooms by age, weekly fees, part-time days and tour times are the mock system's (`functions/center.py`); openings per room in `functions/api_client.py`; every tour time free until booked. Any caller with any number can book or join the waitlist.

## Defaults to confirm

These are template defaults, not the center's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                 | Default | Controls                                   |
| ------------------------- | ------- | ------------------------------------------ |
| `policy_emergency_number` | blank   | Number in the emergency line (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

Nothing in this template texts. SMS is off by default; no text is offered or claimed.
