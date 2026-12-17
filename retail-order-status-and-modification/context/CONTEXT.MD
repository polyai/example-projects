# Retail WISMO template

Phone agent for one retail store: where is my order, cancel or re-address an order that hasn't shipped, text tracking and store links, answer store questions, and put callers through to the team. Built to the signed-off Retail WISMO conversation design.

- **Shape:** flat. One flow per task (`track_order`, `cancel_order`, `change_address`, `verify_caller`, `sms_flow`), one advanced step each. Task flows start with an entry function step (ID&V gate, picking the order). Rules live in code: `functions/orders.py`, `functions/address.py`, `functions/sms.py`, `functions/idnv.py` (shared, unchanged).
- **Connectors:** `functions/connector_flows.py` tags each task (JSON the platform reads) with the connectors its code already calls (`ready_with`, none yet), catalogue connectors worth suggesting (`suggest`), what a custom API integration would have to do (`custom_integration`), and its switch, `settings.<task>_flow_enabled` in real-time config (on unless false). Off, the task's gate transfers before ID&V; the flow stays in the project. Wiring a system in means replacing the matching helpers in `functions/api_client.py` and testing the flow; only then does the switch go back on. Attaching a connector alone doesn't wire anything.
- **Greeting:** "Thanks for calling {site}! Are you looking to check on an order?" A yes starts tracking.
- **ID&V (lax):** caller ID matching one account, or the phone number on the account plus the holder's name. The number is never read back; a miss re-asks and is counted (2 names, 2 numbers with no account, 3 partial numbers). Nothing about an order is said before verification.
- **Orders:** named by item, newest first, three at most; never order numbers, tracking numbers or links. Digits the caller gives are confirmed by content. Tracking two orders: one sentence each. Late orders say so; past the grace period (`policy_late_order_grace_days`) offers the team.
- **Writes:** cancel, address change and texts read back first, then write on a yes or an acknowledgement. Whether the caller said yes is the model's call; no tool counts caller turns or reads the transcript to check it.
- **Addresses:** need a ZIP code; readback built in code (digits, state in full); a correction reads back only what changed.
- **Texts:** with caller ID, one question naming "the number you're calling from"; without, a mobile number, read back.
- **Store facts:** only fields tools read (address, phone, email, links, pickup info, hours); they ship blank (hours too) and blank means "I don't have that to hand". Topics carry configured content (ordering, stock, discount codes, returns). Other questions are answered from the store's website as connected knowledge.
- **Policies:** `policy_*` attributes, read in code through `functions/policy.py` (cancel, address change, tracking, `get_store_policies`). They ship with template defaults; blank means the store has no such rule.
- **Hours:** from the variant. Blank or unreadable hours are unknown, never closed; a day missing from a filled-in list is closed. Out of hours, the caller hears when the team is back and the call goes on.
- **Safety:** emergencies get "Please hang up and call 911." (911 in the US and Canada, 999 in the UK, 112 elsewhere, by the variant's timezone), kept by `hangup` if the call ends that turn.
- **Fixtures:** John Smith 201-555-0123 (shoes and socks shipped, backpack not shipped), Jane Doe 212-555-0178 (sneakers delivered), Maria Garcia 310-555-0142 (split, pickup and held orders), Sam Taylor 415-555-0136 (late shoes), Chris Lee 646-555-0187 (no orders), 201-555-0199 and 201-555-0122 (no account).
- **Test callers:** on mock data any phone number verifies with whatever name the caller gives (it finds John Smith's orders); the listed numbers are strict test records for the fail paths.

## Defaults to confirm

These are template defaults: confirm each with the business and change it in Studio.

| Attribute                             | Default                                      | Controls                                             |
| ------------------------------------- | -------------------------------------------- | ---------------------------------------------------- |
| `policy_order_change_cutoff`          | until shipped                                | when an order can still be cancelled or re-addressed |
| `policy_partial_cancellation`         | no                                           | whether the team cancels single items                |
| `policy_instore_returns`              | yes                                          | whether online orders can be returned in store       |
| `policy_return_window_days`           | 30                                           | days to return an item                               |
| `policy_pending_charge_release_days`  | 5 to 7 business days                         | when a cancelled order's charge drops off            |
| `policy_late_order_grace_days`        | 3                                            | business days late before the team is offered        |
| `policy_missing_parcel_wait_days`     | 2                                            | days to wait for a parcel marked delivered           |
| `policy_pickup_hold_days`             | 7                                            | days a pickup order is held                          |
| `policy_id_required`                  | a photo ID and your order confirmation email | what to bring to collect a pickup                    |
| `policy_uncollected_pickup_cancelled` | yes                                          | whether an uncollected pickup is cancelled           |

## Text messaging

SMS is off by default, including mock conversations. No proactive text offer, texting-number collection or success claim is allowed while it is off. An explicit request receives: "I'm afraid I can't send texts, but I can walk you through the steps over the phone now." Phone guidance uses only known tool/topic facts or current retrieved knowledge; no placeholder SMS body or URL is evidence.

Texting is on once the project has an SMS number set up (the template's sender in `config/sms_templates.yaml`; the platform sends from its live number). Without one, texting stays off and nothing is sent. A text counts as sent only when the provider returns a message ID; otherwise the agent goes back to guiding the caller over the phone. There's no self-service setup screen for this yet.
