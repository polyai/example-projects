# Fintech Card Services template

Card line for one issuer. After a strict identity check it activates cards, blocks lost, stolen or compromised ones, freezes and unfreezes cards, raises disputes, checks and changes spending limits, and says why a card was declined. It answers card questions in a sentence or two and puts callers through to the right team.

- **Shape (flat):** one flow per task, each with one advanced step and a short numbered prompt. Task flows start with an entry function step that runs the strict gate and picks the card. Rules, readbacks and the lines the design fixes live in code (`functions/cards.py`, `functions/idnv.py`, `functions/handoff.py`, the write tools).
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`), what a custom API integration would have to do (`custom_integration`), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's gate transfers before ID&V; the flow stays in the project. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow; only then does the switch go back on. Attaching a connector alone doesn't wire anything.
- **Identity check (strict):** the phone number on the account, date of birth and member ID must match one record. The reason is given once ("to keep your account safe"), one item per turn. A usable caller ID is offered as a question ("Is your account under the number you're calling from?") and never said; the phone number is never read back. Before the second, final check the member ID is read back in two groups of four. Two failed checks, three unusable numbers, or a caller who can't give the details go to card security with one line. Nothing about the account is said before a match.
- **Consent:** each write returns a readback sentence and a natural question ("Shall I block it now?"). A yes, or an acknowledgement to that question ("okay", "sure", "go on"), is consent; an "okay" to plain information isn't. The step prompt owns the yes: the tool is never called with 'true' before the caller has answered. After a correction only what changed is read back.
- **Cards:** two cards are named and the caller picks; three or more, last four digits. "Both" blocks both after one readback. A frozen card can be blocked, unfrozen, or (if it's active) frozen; limits change only on an active card.
- **Lines in code:** the dispute done line and reference, the block done line with the delivery time, every transfer line, the out-of-hours line (card security always goes through), the scam safety line, and the goodbye. The goodbye repeats nothing.
- **Company copy:** one default variant with only the fields code reads: `site_name`, `timezone`, and (blank by default) `opening_hours`, `phone_number`, `fraud_phone_number`, `website_url`, plus the `policy_*` defaults below (read through `functions/policy.py`, never scraped). Code turns them into plain facts the agent words itself (`card_facts` in rules.txt, `contact_details` in the contact topic); topics also carry configured content such as app steps. The connected website source answers other questions; nothing retrieved means it's unknown, and the agent offers to put them through (the "Human help" rules). Blank facts reach topics as "not to hand" lines. Blank hours count as open, and the agent says it doesn't have the exact hours to hand (and points to the website if set).
- **Data:** `functions/api_client.py`, mocked outside live (and in live until its `USE_MOCK_API` is set to False); mock changes live in `conv.state`.
- **Fixtures:** Alex Rivera 201-555-0123, 1988-11-03, 58204417 (debit 7821 active, $2,500 a day; credit 3345 not activated; $347.82 Unknown Merchant - Lagos). Morgan Chen 212-555-0178, 1995-04-18, 58204452 (debit 9012 active; credit 5567 frozen; a pending $999 at Apple.com). Taylor Brooks 201-555-0150, 1992-08-27, 58204489 (credit 6678, $3,000 a day). 201-555-0199 has no account.
- **Any number on mock:** on mock data any phone number verifies with whatever date of birth and member ID the caller gives (a copy of Alex Rivera's cards and transactions, with no name); the listed numbers, and 201-555-0124 (an explicit no-account fixture), are strict test records for the fail paths. Card-security rules apply to it as usual.

## Defaults to confirm

These are template defaults, so confirm each with the business and change it in Studio.

| Attribute                        | Default                        | Controls                                                                  |
| -------------------------------- | ------------------------------ | ------------------------------------------------------------------------- |
| `policy_daily_spend_range`       | `$100 - $25,000`               | lowest/highest daily limit set (blank: built-in)                          |
| `policy_purchase_spend_range`    | `$50 - $10,000`                | lowest/highest per-purchase limit (blank: built-in)                       |
| `policy_contactless_cap`         | `$250`                         | contactless cap given when asked (blank: none)                            |
| `policy_dispute_window_days`     | `60`                           | older charges not disputed here (blank: no deadline)                      |
| `policy_pending_clear_days`      | `3`                            | days a pending charge takes (blank: built-in)                             |
| `policy_replacement_card_info`   | `5 to 7 business days`         | delivery time in the block done line (blank: none given)                  |
| `policy_foreign_transaction_fee` | `2.5%`                         | fee abroad, given when asked (blank: none)                                |
| `policy_travel_notice_required`  | `No`                           | travel notice answer (blank: not needed)                                  |
| `policy_fraud_line_hours`        | `24/7`                         | fraud line hours; 24/7 card-security transfers ignore hours (blank: 24/7) |
| `policy_services_not_offered`    | `Account credit limit changes` | requests this line says it doesn't handle (blank: none)                   |
| `policy_third_party_access`      | `the account holder`           | who can make changes (blank: account holder)                              |

## Onboarding test calls

See `context/ONBOARDING_SCENARIOS.MD` for the caller cards and expected outcomes.

## Text messaging

SMS is off by default, including mock conversations. No proactive text offer, texting-number collection or success claim is allowed while it is off. An explicit request receives: "I'm afraid I can't send texts, but I can walk you through the steps over the phone now." Phone guidance uses only known tool/topic facts or current retrieved knowledge; no placeholder SMS body or URL is evidence.

Texting is on once the project has an SMS number set up (the template's sender in `config/sms_templates.yaml`; the platform sends from its live number). Without one, texting stays off and nothing is sent. A text counts as sent only when the provider returns a message ID; otherwise the agent goes back to guiding the caller over the phone. There's no self-service setup screen for this yet.

This Fintech template has no SMS sending flow. It remains unable to send texts; scam-text safety guidance is unchanged.
