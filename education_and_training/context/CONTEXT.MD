# Education and training template

For a school, college or training provider: takes course and admissions enquiries, books campus tours and open-day places, records student absences, takes messages for the office team, sends safeguarding worries straight to the team, and answers questions about the school from the website.

- **Shape (flat):** one flow per task (`course_enquiry`, `book_tour`, `report_absence`, `take_message`), plus `verify_caller`, each one advanced step with a short numbered prompt, entered by a global `start_*` tool. Rules live in tool code (`functions/enquiries.py`, `functions/school.py`, `functions/tours.py`, `functions/absences.py`, `functions/hours.py`); tools give the question to ask next and end with a CALL STATE block.
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with `ready_with` (`calcom` for campus tours, in pre-release and live), `suggest` (`googleCalendar` for tours and open days, `slack` for messages; enquiries and absences need a custom integration), a `custom_integration` for the school's student information system or CRM (PowerSchool, Ellucian, Salesforce Education Cloud), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the start tool transfers to the office before any identity check. Wiring any other system in means replacing the helpers in `functions/api_client.py` and testing the flow.
- **Cal.com (pre-release and live only, campus tours):** with it attached, only tour times with a free Cal.com slot starting then are offered, and the tour is booked there. Open days, group events, stay on the visit calendar. Event type: `calcom_event_type_id`, else the account's only visible one, else the caller picks one before times are offered (three unclear tries transfer, `TOUR_TYPE_NOT_CAPTURED`). With Cal.com only, the caller's email is asked last (the model spells it; code checks the format) and read back in the booking question; no email, or three unclear tries, books nothing and transfers (`TOUR_EMAIL_NOT_CAPTURED`). Any Cal.com failure transfers, never a claimed booking. `functions/connectors_calendar.py` is shared: change it in the Home Repair template (AGENT-071QY30D) and copy it here; `calcom_event_type_id` is blank by default.
- **ID&V:** only reporting an absence needs it: lax, the contact phone number on the student's record (caller ID first) plus the student's name, through the shared `functions/idnv.py` (byte-identical; never edit). No record: a message or the office. Enquiries, visits and messages need none.
- **Absences:** the days (up to two weeks back, two months ahead; the date guide lists past days for "yesterday" or "last Monday") and a reason category only: illness, an appointment, a family matter or other. Symptoms and medical detail are never asked for, repeated or saved.
- **Consent:** each write (enquiry, visit, absence, message) is one question (25 words or fewer). A yes, or an acknowledgement ("okay", "sure"), to it is a yes; a hedge or a question back gets the question again.
- **Safety:** someone hurt, missing or in danger now gets "hang up and call `policy_emergency_number` now" first (`report_emergency`). Any worry about a student's safety or wellbeing, whereabouts or a collection change (`flag_safeguarding`) gets one line, a flag for the safeguarding lead and a transfer straight away, out of hours too. No medical, legal or counselling advice.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Company copy:** only fields code, rules or the greeting read are attributes. Address, phone and website ship blank and are never spoken blank; the connected website answers courses, fees, entry requirements, term dates and open days, never invented. Blank hours are never "closed".
- **Mock data:** students Maya Patel (201-555-0123) and Leo Brooks (212-555-0178); 201-555-0199 has none. Any other number verifies on the mock under the student name given (a copy of Maya's record). Tours Tuesday to Thursday at 10am and 2pm, open days Saturdays at 10am (`functions/school.py`), every time free until booked.

## Defaults to confirm

These are template defaults, not the school's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute                 | Default | Controls                                                                  |
| ------------------------- | ------- | ------------------------------------------------------------------------- |
| `policy_emergency_number` | blank   | Number in the emergency and safeguarding lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

Nothing in this template texts. SMS is off by default; no text is offered or claimed.
