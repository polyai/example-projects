# Financial Services template (card and loan accounts)

Confirms who the caller is, tells them their balance and due date, takes a payment with a card or bank account on file (today or a later day), answers questions about payments, cards and the app in a sentence or two, texts help steps, and puts callers through to the right team, with fraud and vulnerable customers first.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. `account_balance` and `make_payment` start with an entry function step that checks strict ID&V. Rules live in tool code (`functions/billing.py`, `functions/payments.py`, `functions/idnv.py`, `functions/handoff.py`); tools say what to ask, offer or read back. Done lines come back as data for the agent to say; only transfer lines and the goodbye are tool utterances.
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`), what a custom API integration would have to do (`custom_integration`), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's gate transfers before ID&V; the flow stays in the project. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow; only then does the switch go back on. Attaching a connector alone doesn't wire anything.
- **ID&V (strict):** the phone number on the account, date of birth and account number, all on one record. With a usable caller ID: "Is your account under the number you're calling from?" (a yes or an "okay" uses it; it's never said). Nothing given for the check is read back. A mismatch says only "those details don't match" and asks for all three again; two mismatches transfer.
- **Payments:** more than $0, no more than the balance (checked first), no more than the phone cap, a method on file the business takes by phone, today or up to the payment horizon (see Defaults to confirm). Readback: "So that's $50 from your Visa ending four two four two, going out today. Shall I make that payment?" After a change, only the change. An acknowledgement to that question is a yes; an "okay" to information is not.
- **Texts:** help steps to the calling number or a number read back first; a payment confirmation only to the calling number or the account's number.
- **Safety:** fraud, scams and lost cards go to the fraud or cards team with no ID&V first; danger to life transfers straight away with the emergency-number line (911 in the US and Canada, 999 in the UK, 112 elsewhere, by the variant's timezone); other vulnerability signs get one offer of the support team.
- **Company facts:** topics answer from their configured content and from facts code builds from the variant (`functions/policy.py`, `functions/company.py`, set as state in `start_function`): fees, posting cut-off, pending clearing, card limits, payment arrangements, address and phone. The facts are plain, for the agent to word itself; when the agent can't help, it offers a colleague (the human help rules in `rules.txt`). Anything else comes from the business's website (a connected knowledge source); nothing retrieved means it's unknown. Address, phone, fraud line and website are blank by default and never rendered raw.
- **Data:** `functions/api_client.py`, mocked outside live until its `USE_MOCK_API` is set to False.
- **Fixtures:** John Smith 201-555-0123, 1985-03-15, 1234567890 ($150, Visa ending 4242, $50 scheduled); Jane Doe 212-555-0178, 1990-07-22, 0987654321 ($275.50, checking ending 6789); Alex Rivera 201-555-0144, 1978-11-02, 2468013579 ($8,400, two methods); Sam Lee 201-555-0166, 1982-06-30, 1357924680 ($150 overdue); Robin Park 201-555-0177, 1975-01-09, 1122334455 (the payment API errors); 201-555-0199 has no account.
- **Any number on mock:** on mock data any phone number verifies with whatever date of birth and account number the caller gives (a copy of John Smith's account, with no name); the listed numbers, and 201-555-0122 (an explicit no-account fixture), are strict test records for the fail paths. Payment and card rules apply to it as usual.

## Defaults to confirm

These are template defaults, so confirm each with the business and change it in Studio (variant attributes; `functions/policy.py` reads them, blank means "no such rule" as noted in `config/variant_attributes.yaml`).

The UK and EUW copies ship `policy_late_payment_fee` and `policy_returned_payment_fee` as £25 and €25 (their `variant_attributes` in `sync-config.yaml`), and a fee is said in the currency it is typed in ($ when it names none); the table lists the Studio and US values.

| Attribute                      | Default                                                                                         | Controls                                   |
| ------------------------------ | ----------------------------------------------------------------------------------------------- | ------------------------------------------ |
| `policy_phone_payment_cap`     | $2,500                                                                                          | Largest payment taken by phone             |
| `policy_payment_horizon_days`  | 30                                                                                              | How far ahead a payment can be scheduled   |
| `policy_phone_payment_methods` | card; bank account                                                                              | Methods on file usable by phone            |
| `policy_late_payment_fee`      | $25                                                                                             | Late fee quoted, and the late-payment note |
| `policy_returned_payment_fee`  | $25                                                                                             | Returned payment fee quoted                |
| `policy_payment_cutoff_time`   | 8 PM                                                                                            | Same-day posting cut-off                   |
| `policy_pending_clear_days`    | 3                                                                                               | Business days pending items take to clear  |
| `policy_payment_plan_info`     | It's a plan to spread what you owe over time.                                                   | Payment arrangement fact                   |
| `policy_card_limits_info`      | You can take out up to $500 a day at a cash machine, and spend up to $2,500 a day on your card. | Card limits answer                         |
| `policy_fraud_line_hours`      | 24 hours a day                                                                                  | Fraud line hours said                      |
| `policy_third_party_access`    | account holder only                                                                             | Who else may use an account                |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

SMS is off by default, including mock conversations. No proactive text offer, texting-number collection or success claim is allowed while it is off. An explicit request receives: "I'm afraid I can't send texts, but I'm happy to help with it over the phone." Phone guidance uses only known tool/topic facts or current retrieved knowledge; no placeholder SMS body or URL is evidence.

Texting is on once the project has an SMS number set up (the template's sender in `config/sms_templates.yaml`; the platform sends from its live number). Without one, texting stays off and nothing is sent. A text counts as sent only when the provider returns a message ID; otherwise the agent goes back to guiding the caller over the phone. There's no self-service setup screen for this yet.
