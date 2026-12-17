# Utilities and Telecoms template (energy, water, broadband and mobile accounts)

Confirms who the caller is, tells them their balance and due date, takes a payment with a card or bank account on file, checks for a known outage before taking a fault report, sets up a home move, takes a message, answers account questions in a sentence or two, and puts callers through to the right team. Danger (a gas smell, exposed cables, sparking) is never a ticket: the caller is told to get clear and call the emergency line.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt, and an entry function step. Rules live in tool code (`functions/billing.py`, `functions/payments.py`, `functions/outages.py`, `functions/moves.py`, `functions/tickets.py`, `functions/idnv.py`, `functions/handoff.py`); tools say what to ask, offer or read back. Done lines come back as data with a `Say:` line; the safety line (said by `report_hazard` as it hangs up) and transfer lines are tool utterances.
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`: Zapier for the outage, moving and message tasks), what a custom integration with the billing and CRM system (e.g. SAP IS-U, Oracle Utilities, Salesforce) would have to do (`custom_integration`), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's gate transfers before ID&V. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow.
- **ID&V (strict) for account tasks:** the account number (or the phone number on the account), the account holder's full name and the ZIP code of the supply address, all on one record. With a usable caller ID: "Is your account under the number you're calling from?" (it's never said). Nothing given for the check is read back. A mismatch says only "those details don't match" and asks again; two mismatches transfer. Balance, payment and moving home need it; outage reports and messages don't.
- **Payments:** more than $0, no more than the balance (checked first), no more than the phone cap, a method on file the business takes by phone, today or up to the payment horizon. Card details are never spoken to the agent. Readback: "So that's $50 from your Visa ending four two four two, going out today. Shall I make that payment?"
- **Outages and faults:** `check_outage` looks up the ZIP code first. A known outage gets its restore time and no report. Otherwise the agent takes a fault report (what's happening, street address, full name, callback number), reads it back, logs it on a yes and gives a reference.
- **Moving home:** move-out date (up to 30 days back, up to the move horizon ahead), the new address and ZIP code, and whether we supply the new address; readback, then sent on a yes with a reference.
- **Messages:** name, callback number and message; readback, then sent on a yes.
- **Safety:** `report_hazard` says the safety line and ends the call: gas uses `emergency_gas_phone_number`, cables or sparking `emergency_power_phone_number`, and a blank number gives `policy_emergency_number`. Someone relying on medical equipment that needs power is flagged for priority support and put through to the priority team (`MEDICAL_EQUIPMENT`), even out of hours. A threatened cut-off unless they pay now is `PAYMENT_SCAM`: nothing is taken.
- **Company facts:** topics carry question shapes only and answer from facts code builds from the variant (`functions/policy.py`, `functions/company.py`, set as state in `start_function`) or from the business's website (a connected knowledge source). Address, phone, emergency numbers and website are blank by default and never rendered raw.
- **Values from the model:** the model turns what the caller said into the values tools take, and code only checks them: dates as YYYY-MM-DD (from the date guide in rules.txt, which also lists the last 7 days for move-out dates), amounts as a number like 120.50 or 'all', a payment method exactly as the call state lists it or 'new', phone numbers and ZIP codes in digits (phones go through `idnv.read_phone`), 'calling number' for the caller ID, the outage service and hazard as listed values, and `someone_elses_account` on the account task tools for a relative's or partner's account. Anything else comes back with what to pass; no code reads the transcript.
- **Data:** `functions/api_client.py`, mocked outside live until its `USE_MOCK_API` is set to False.
- **Fixtures:** (account number, phone, name, ZIP) John Smith 1234567890, 201-555-0123, 07030 ($150, Visa ending 4242, $50 scheduled); Jane Doe 0987654321, 212-555-0178, 10001 ($275.50, checking ending 6789); Alex Rivera 2468013579, 201-555-0144, 07302 ($8,400, two methods); Sam Lee 1357924680, 201-555-0166, 07030 (overdue); Robin Park 1122334455, 201-555-0177, 07102 (the payment API errors). Account 9999999999 and phones 201-555-0199 and 201-555-0122 have no account; 201-555-0150 is flagged vulnerable. Known outages: 07302 (power, back by 6pm today) and 10001 (broadband, back by tomorrow morning).
- **Any details on mock:** on mock data any other account number or phone verifies under the name and ZIP code the caller gives (a copy of John Smith's account). The listed records stay strict for the fail paths.

## Defaults to confirm

These are template defaults, so confirm each with the business and change it in Studio (variant attributes; `functions/policy.py` reads them, blank means "no such rule" as noted in `config/variant_attributes.yaml`).

The UK and EUW copies ship `policy_late_payment_fee` and `policy_returned_payment_fee` as £25 and €25 (their `variant_attributes` in `sync-config.yaml`), and a fee is said in the currency it is typed in ($ when it names none); the table lists the Studio and US values.

| Attribute                      | Default                                       | Controls                                   |
| ------------------------------ | --------------------------------------------- | ------------------------------------------ |
| `policy_phone_payment_cap`     | $2,500                                        | Largest payment taken by phone             |
| `policy_payment_horizon_days`  | 30                                            | How far ahead a payment can be scheduled   |
| `policy_phone_payment_methods` | card; bank account                            | Methods on file usable by phone            |
| `policy_late_payment_fee`      | $25                                           | Late fee quoted, and the late-payment note |
| `policy_returned_payment_fee`  | $25                                           | Returned payment fee quoted                |
| `policy_payment_cutoff_time`   | 8 PM                                          | Same-day posting cut-off                   |
| `policy_payment_plan_info`     | It's a plan to spread what you owe over time. | Payment arrangement fact                   |
| `policy_move_horizon_days`     | 60                                            | How far ahead a home move can be set up    |
| `policy_third_party_access`    | account holder only                           | Who else may use an account                |
| `policy_emergency_number`      |                                               | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |

Also confirm `emergency_gas_phone_number`, `emergency_power_phone_number` and `postcode_label` ("ZIP code", or "postcode" for UK).

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

SMS is off until the project has an SMS number set up, including on mock data. While it is off, the agent never offers a text, collects a number for one or claims one was sent; an explicit request gets: "I'm afraid I can't send texts, but I'm happy to help with it over the phone." The templates are a pay-online link and a payment confirmation.

## Reference

- `README.md`: the full behaviour, flows and tools, and test data.
- `config/variant_attributes.yaml`: every attribute and what blank means.
- `tests/`: offline contracts; `test_suite/`: Studio cases (`starter` tag for the onboarding calls).
