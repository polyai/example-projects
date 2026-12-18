# Home Repair template

For home repair companies (heating and cooling, plumbing, electrical) taking calls from new customers: books one-off repair visits and estimates, gets callers with danger at home to safety and flags it as urgent, takes messages for the office, and answers questions from the website. Recurring visits for existing customers are the Field Service template's job, not this one.

- **Shape (flat):** three flows, each one advanced step with a short numbered prompt: `book_visit` (entered by `start_booking`), `urgent_report` (`start_emergency`, or `update_visit_request` when no heat or no cooling is an emergency), `take_message` (`start_message`). Rules live in tool code (`functions/visits.py`, `functions/trades.py`, `functions/urgent.py`, `functions/dates.py`, `functions/hours.py`); tools say what to ask next and end with a CALL STATE block.
- **Trades:** `services_offered` (scraped from the website) says which of heating and cooling, plumbing and electrical the company does. Code checks it at booking; a trade not named there, or any other kind of work, books nothing and is offered a message. Blank: all three book.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads) with `ready_with` (`calcom` for `book_visit`), `suggest` (`googleCalendar` for visits; `slack` for urgent reports and messages), `custom_integration` (a field-service system such as ServiceTitan, Housecall Pro or Jobber) and its switch, `settings.<flow>_flow_enabled` in real-time config (on unless false). Off, the start tool transfers to the office; the urgent report still says the safety step first and transfers instead of flagging. Other systems are wired by replacing the helpers in `functions/api_client.py`.
- **Cal.com (pre-release and live only):** with it attached, only windows with a free Cal.com slot starting on the window start are offered, and the visit is booked there (a rebooking moves it). Event type: `calcom_event_type_id`, else the account's only visible one, else the caller picks one after the email (Cal.com's titles and lengths; three unclear tries transfer, `BOOKING_VISIT_TYPE_NOT_CAPTURED`). With Cal.com only, the caller's email is asked after their number (the model spells it; code checks the format) and read back in the booking question; no email, or three unclear tries, books nothing and transfers to the office (`BOOKING_EMAIL_NOT_CAPTURED`). The business may still make email optional in the event type. Any Cal.com failure transfers to the office, never a claimed booking. `functions/connectors_calendar.py` is shared; edit it here and copy it to every template that has it.
- **Changing a booked visit:** another day, time or window, even later the same day, goes through `start_booking` then `find_visit_window` (`start_from`: the nearest free window at or after the time named), never a refusal.
- **ID&V: none.** Every caller is new; nothing reads an existing customer or booking. `functions/idnv.py` is the shared module, unchanged, used for its phone helpers only.
- **Safety:** gas smell or CO alarm: the get-out step first (said by the tool), nothing asked until they're outside, then the flag. Sparks, burning smell, hot panel, exposed wire: keep clear, the emergency number if smoke or fire. Burst pipe or flooding: shut off the main water valve if safe. Sewage: stop using water. No heat below 55F or no cooling above 90F with a baby, someone 65+ or someone unwell (or an unknown temperature): the safety step, the flag, then the earliest window (today allowed). Lines are fixed in `functions/urgent.py`. Paging isn't connected (`urgent.PAGING_CONNECTED`): nobody is promised a call.
- **Writes:** a booking or message needs the caller to agree to the tool's question (a yes or an acknowledgement such as "okay" agrees; "hmm" or a question back doesn't). Urgent reports have no question.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always mock); mock writes live in `conv.state`. Any name, number, ZIP code and trade books while `services_offered` and `policy_service_area` are blank.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code (on a system error or a number they can't take), with its opening-hours and no-number checks.
- **Hours:** from the variant. Blank hours are never "closed" and never spoken. The phone line answers at any hour; visits book whatever the office hours.
- **Company copy:** only fields a tool, flow, rule or the greeting reads are attributes. Topics carry question shapes; the connected website answers the facts, and nothing retrieved means "I don't have that" and a message offer.

## Defaults to confirm

Template defaults, not the business's policies: confirm each with the business and set it in Studio (the scrape never fills `policy_*`). Blank means no such rule, and nothing is said.

| Attribute | Default | Controls |
| --- | --- | --- |
| `services_offered` | (blank, scraped) | Trades booked (blank: heating and cooling, plumbing and electrical) |
| `calcom_event_type_id` | (blank) | Cal.com event type visits book (blank: the only visible one) |
| `policy_service_area` | (blank) | ZIP codes or prefixes checked at booking (blank: any ZIP) |
| `policy_callout_fee` | (blank) | Fee stated when a repair visit is booked (suggest e.g. $89) |
| `policy_estimate_fee` | (blank) | Fee stated when an estimate is booked (`$0` or `free` says "The estimate is free.") |
| `policy_emergency_number` | (blank) | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

Arrival windows (8, 10, 12 and 2 on weekdays, 8 and 10 Saturdays, none Sundays, an hour's notice, two weeks ahead, today only for priority or emergency) are the mock diary in `functions/visits.py`; with Cal.com attached its free slots narrow them, and a dispatch system replaces them.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Reference

- `README.md`: what each flow does, the tools and the files.
- `tests/`: offline contracts (`pytest`); `test_suite/`: conversation cases, the `starter` ones copied into new projects.
