# Tech Startup template

For tech companies and startups, typically B2B software or SaaS: takes sales enquiries (a lead for the sales team, or a demo booked on the spot), logs support tickets for existing customers, takes billing and account questions as messages, routes partnerships, press and job applicants as messages, and politely declines vendor and recruiter pitches. Built on the General Receptionist's flat shape.

- **Shape (flat):** three flows, `sales_enquiry`, `support_ticket` and `take_message`, each one advanced step with a short numbered prompt, entered by `start_sales_enquiry`, `start_support_ticket` and `start_message`. No function steps. Rules live in code (`functions/leads.py`, `functions/tickets.py`, `functions/messages.py`, `functions/hours.py`); tools say what to ask next and end with a CALL STATE block.
- **Writes:** `save_lead`, `log_ticket` and `take_message` ask one question naming the action, the person and the contact (and the demo slot). A yes or an acknowledgement ("okay", "sure") writes; a hedge or a question back re-asks.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads): nothing `ready_with`; `sales_enquiry` suggests `googleCalendar` and `salesforce` (demo calendar and CRM lead), `support_ticket` suggests `zendesk` and `freshdesk`, `take_message` suggests `slack`; `custom_integration` describes the CRM and calendar, the helpdesk (Zendesk, Freshdesk and similar) and the inbox. Switch: `settings.<flow>_flow_enabled` (on unless false); off, the start tool transfers to sales or support, or says how to reach us. Wiring a system means replacing the helpers in `functions/api_client.py`.
- **No ID&V:** nothing reads an existing account; the agent never says whether an account exists. `functions/idnv.py` is the shared module, unchanged, used for phone numbers only.
- **Safety:** no technical advice or troubleshooting; never asks for or accepts a password, verification code or card details; no price, discount or contract term that isn't in the knowledge base; billing is never handled live.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always mock); mock writes live in `conv.state`. Demo slots are a mock calendar in `functions/leads.py` (weekdays, from tomorrow, two weeks ahead).
- **Human help:** the agent hands off through the platform's handoff reasons, so every handoff goes to the default destination; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` (routing by team, opening-hours and no-number checks) is not referenced by the prompts: task tools still transfer through it in code.
- **No promises:** no callback, reply time, fix, refund or credit is promised.
- **Company copy:** only `site_name`, `address`, `address_info`, `phone_number`, `opening_hours`, `timezone` and `policy_pitch_calls`. Address and phone ship blank and are never spoken blank. Product, pricing, integrations and team facts come from the connected website; topics only route to flows, tools and handoffs, or hold safety rules.

## Defaults to confirm

| Attribute | Default | Controls |
| --- | --- | --- |
| `policy_pitch_calls` | decline | `decline` ends a vendor or recruiter pitch politely; `message` takes it as a message for the team |

Also in code, because the tools act on them: message recipients (`messages.RECIPIENTS`), ticket urgency (`tickets.URGENCY`) and the mock demo calendar (`leads.DEMO_TIMES`).

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes (`test_suite/card_*.yaml`, tagged `starter`).

## Reference

- `README.md`: what each task does, the flows and tools.
- `functions/connector_flows.py`: connector suggestions and switches.
- `functions/handoff.py`: transfers and the "please call us" fallback.
- `tests/`: offline contracts; `test_suite/`: conversation cases.
