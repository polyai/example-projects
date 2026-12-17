# Contractor Estimates template

For home improvement contractors: qualifies new projects (kitchens, bathrooms, basement finishing, decks) and books estimator site visits, flags problems at active job sites as urgent after the safety step, takes messages for the office or the project manager, and answers questions from the website.

- **Shape (flat):** one flow per task (`book_site_visit`, `job_site_issue`, `take_message`), each with one advanced step and a short numbered prompt, entered by a global `start_*` tool. Rules live in tool code (`functions/visits.py`, `functions/job_site.py`, `functions/dates.py`, `functions/hours.py`); tools say what to ask next and end with a CALL STATE block.
- **Fit:** checked in code by `update_project` as each detail arrives: the project type against `services_offered` (blank: all four), the ZIP code against `policy_service_area`, ownership against `policy_homeowners_only`, and the budget against `policy_minimum_budgets`. The not-a-fit line comes from the tool and nothing is booked. All ship blank, so any project books on the template.
- **Connectors:** `functions/connector_flows.py` tags each flow (JSON the platform reads) with `ready_with` (none yet), `suggest` (`calcom` and `zapierApp` for site visits and leads, `zapierApp` for job-site issues and messages), `custom_integration` (a CRM or project-management system such as JobNimbus or Buildertrend) and its switch, `settings.<flow>_flow_enabled` in real-time config (on unless false). Off, the start tool transfers to the office; the job-site issue still says the safety step first and transfers instead of flagging. Wiring a system means replacing the helpers in `functions/api_client.py` and testing the flow; attaching a connector alone wires nothing.
- **ID&V: none.** Nothing reads or changes an existing record. `functions/idnv.py` is the shared module, unchanged, used for its phone helpers only.
- **Safety:** every safety step that applies is the first reply, given by `start_job_site_issue`; the report is flagged with no yes-or-no question; nothing is booked on that call; nobody is promised a call or a visit (`job_site.PAGING_CONNECTED = False`). `end_call` repeats the safety line on a job-site call.
- **Writes:** a booking or message needs the caller to agree to the tool's question (a yes or an acknowledgement such as "okay" agrees; "hmm" or a question back doesn't).
- **Timing:** `answer_timing_question` reads `project_timeline_info` (scraped; blank: the estimator talks timing through at the visit). No start or finish date is ever promised.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always mock); mock writes live in `conv.state`.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **Hours:** from the variant. Blank hours are never "closed" and never spoken. The phone line answers at any hour; site visits book whatever the office hours.
- **Company copy:** only fields a tool, flow, rule or the greeting reads are attributes. Topics carry question shapes; the connected website answers the facts (price ranges included), and nothing retrieved means "I don't have that" and a message offer.

## Defaults to confirm

Template defaults, not the business's policies: confirm each with the business and set it in Studio (the scrape never fills `policy_*`). Blank means no such rule, and nothing is said. The suggested values are the ones the unit tests use.

| Attribute | Default | Suggested | Controls |
| --- | --- | --- | --- |
| `services_offered` | (blank, scraped) | We remodel kitchens and bathrooms, finish basements and build decks. | Project types that book (blank: all four) |
| `project_timeline_info` | (blank, scraped) | Projects usually start about ten weeks after a signed contract... | Timing answers |
| `policy_service_area` | (blank) | 430, 431, 432 | ZIP codes or prefixes covered (blank: any ZIP) |
| `policy_minimum_budgets` | (blank) | kitchen $35,000, bathroom $15,000, basement $30,000, deck $12,000 | Budget each project type starts at (blank: no minimum) |
| `policy_homeowners_only` | (blank) | yes | Renters aren't a fit (blank: renters book) |
| `policy_site_visit_fee` | (blank) | free | Fee said when a visit is booked (blank: nothing said) |
| `policy_emergency_number` | (blank) | 999 | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

Visit slots (9, 11, 1 and 3 on weekdays, 9 and 11 on Saturdays, from tomorrow up to three weeks ahead) are the mock estimators' calendar in `functions/visits.py`; the scheduling system replaces them.

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Reference

- `README.md`: what each flow does, the tools and the files.
- `tests/`: offline contracts (`pytest`); `test_suite/`: conversation cases, the `starter` ones copied into new projects.
