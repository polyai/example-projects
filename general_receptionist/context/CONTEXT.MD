# General Receptionist template

For any small business that mainly needs its phone answered and messages taken: the catch-all receptionist. Takes messages for the owner or the team, flags urgent problems for the owner, declines price pushes and sales calls, and answers questions from the business's website. Converted from Wren's flat General Receptionist rebuild.

- **Shape (flat):** two flows, `take_message` and `urgent`, each one advanced step with a short numbered prompt, entered by `start_message` and `start_urgent`. No function steps. Rules live in code (`functions/messages.py`, `functions/urgent.py`, `functions/hours.py`); tools say what to ask next and end with a CALL STATE block.
- **Writes:** `take_message` and `flag_urgent` (anything but danger) ask one question naming the action, the person and any number the caller gave (never "yes or no?"). A yes or an acknowledgement ("okay", "sure") to it writes; a hedge or a question back re-asks. Danger at the premises gets the safety line first (given by the tool), is flagged with no question, and the call ends.
- **Connectors:** `functions/connector_flows.py` tags `take_message` and `urgent` (JSON the platform reads): `ready_with` `slack`, `suggest` `slack` and `zapierApp`, the custom integration needed, and the switch `settings.<flow>_flow_enabled` (on unless false). Onboarding switches both off until Slack is attached, and switches them back on when it is. In pre-release and live the code also keeps them off until a message can be delivered (Slack attached and `message_channel` set); branch, draft and sandbox keep messages on the call, so test calls work with nothing connected. Off, the start tool tells the caller how to reach us (or puts them through when `office` has a number); danger still gets the safety line.
- **Message delivery:** `functions/connectors_message.py` (shared: every template that takes messages has it byte for byte, checked by `scripts/check_onboarding_templates.py`) posts each message, urgent flag and note to the variant's `message_channel` through `conv.connectors.slack`, in pre-release and live only (never branch, draft or sandbox, so test runs never post). Caller text is escaped so it can't ping the channel or hide a link. Every write is also kept on the call. A failed post is logged by type and counted (`MESSAGE_DELIVERY_FAILED`), and the caller is never told it was passed on: a message ends in "please call us" (or a transfer), an urgent flag likewise, and danger still gets the safety line, then "I couldn't flag this for the owner just now". Gmail and Outlook can't send through the connector catalogue yet.
- **No ID&V:** nothing reads or changes an existing record, and the agent never says whether a named customer has an order. `functions/idnv.py` is the shared module, unchanged, used for phone numbers only.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default (branch, draft and sandbox always mock); any name and any usable number (US, UK or international) leaves a message. With the mock off and no system wired, a write says "please call us" instead of claiming success.
- **Human help:** the agent hands off through the platform's handoff reasons; `rules.txt` `## Human help` says when, without naming a tool. `functions/handoff.py` is not referenced by the prompts: task tools still transfer through it in code, with its opening-hours and no-number checks.
- **No promises:** even with Slack connected nobody is bound to act, so no callback, reply time, refund or fix is promised.
- **Company copy:** only `site_name`, `address`, `address_info`, `phone_number`, `opening_hours`, `timezone`, `policy_sales_calls` and `policy_emergency_number`. Address and phone ship blank and are never spoken blank (`contact_details` state from the start function). Services, prices, team and payment facts come from the connected website; topics hold question shapes only. Blank or unreadable hours count as open and are never spoken.
- **SMS:** none. The template sends nothing.

## Defaults to confirm

Template defaults, not the business's real policies: confirm each with the business and change it in Studio (the scrape never fills `policy_*`).

| Attribute | Default | Controls |
| --- | --- | --- |
| `policy_sales_calls` | decline | `decline` ends a sales call politely; `message` takes it as a message for the owner |
| `policy_emergency_number` | (blank) | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

Also kept in code, because the tools act on them: who messages go to (`messages.RECIPIENTS`: the owner, the team), the urgent situations and the emergency safety lines (`functions/urgent.py`).

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes (`test_suite/card_*.yaml`, tagged `starter`).

## Reference

- `README.md`: what each task does, the flows and tools.
- `functions/connector_flows.py`: connector suggestions and switches.
- `functions/handoff.py`: transfers and the "please call us" fallback.
- `tests/`: offline contracts; `test_suite/`: conversation cases.
