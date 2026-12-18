# Property Management template

One line for a residential property manager: people looking for a home (availability, tours, the interest list) and residents (repairs, emergencies, work order status), plus messages for the office or leasing team. The line answers at any hour.

- **Routing:** one question, "Are you a current resident, or are you looking for a new home?", only when the caller hasn't made it clear (`agent_settings/rules.txt`).
- **Shape (flat):** one flow per task, one advanced step each, entered by a global tool: `check_availability` (no flow), `start_tour` → `book_tour`, `start_repair` → `report_repair`, `start_emergency` → `emergency`, `start_ticket_status` → `ticket_status` (entry `status_entry`), `start_message` → `take_message`, and `verify_caller`.
- **Rules in code:** `functions/repairs.py` (categories, priority, response times, the yes-or-no question), `functions/emergency.py` (safety lines), `functions/tours.py` and `functions/hours.py` (tour times from the office hours), `functions/policy.py` (every `policy_*` attribute).
- **Emergencies:** gas, CO alarm, fire or smoke, sparking, flooding, sewage, no heat in freezing weather, a break-in, a door that won't lock, someone trapped. The tool gives the safety step, said first (gas or fire: leave, call the emergency number), then takes the building, apartment and number, opens an emergency work order and transfers to `ON_CALL`, out of hours too. No heat in the heating season below the policy temperature is emergency priority and also goes to `ON_CALL`.
- **Transfers (`functions/handoff.py`):** `ON_CALL` for emergencies, `LEASING` for prospects, `OFFICE` for everything else. Out of hours (except emergencies and system errors) the caller is offered a message.
- **Model values:** tools take dates as YYYY-MM-DD, times as HH:MM, floor plans, categories, hazards and priorities as exact enum values, phones as digits and tickets as LR- plus five digits; a bad value returns an error saying what to pass. Code never reads caller words.
- **ID&V (lax):** apartment, phone number on the tenant record, and name; Dental's `functions/idnv.py` byte for byte (`verify_lax`, `match_ani` at call start). Only `ticket_status` reads a record, so only it is gated.
- **Lenient until go-live:** `USE_MOCK_API` in `functions/api_client.py` is on by default. On the mock any number, name and apartment verify as a demo resident with work order LR-20500; a building off the demo roster is taken as said. The mock has no rents: rents come only from the website or a connected system.
- **Connector flows (`functions/connector_flows.py`):** each task has a `<flow>_flow_enabled` switch; off, its entry transfers straight away. Suggested: `googleCalendar` for tours, `slack` for messages (repairs need a custom integration); custom integrations name AppFolio, Buildium, Yardi or Entrata. Emergencies are never switched off.
- **SMS:** the work order text is off by default; it needs a sender number in `config/sms_templates.yaml` (`functions/sms_capability.py`).
- **Attributes:** core six (`site_name`, `address`, `address_info`, `phone_number`, `opening_hours`, `timezone`); blanks are never made up. Topics read `{{vrbl:address_spoken}}`, `{{vrbl:phone_spoken}}`, `{{vrbl:emergency_number}}`.

## Defaults to confirm

Template defaults, not the business's real policies: confirm each and change it in Studio (onboarding never fills `policy_*`).

| Attribute | Default | Controls |
| --- | --- | --- |
| `policy_emergency_number` | blank | Number in the safety lines (blank: 911 where the business's timezone is in the US or Canada, 999 where it is in the UK, 112 otherwise) |
| `policy_response_times` | high: 24 hours; medium: 3 business days; low: 7 days | Time said when a work order opens (a missing priority promises no time) |
| `policy_heating_season` | September 15 to June 1 | When no heat can be an emergency (blank: never) |
| `policy_no_heat_emergency_below_f` | 64 | Indoor temperature below which no heat in season is an emergency |
| `policy_move_in_hold_days` | 60 | How far ahead a home can be held for a move-in |
| `policy_tour_horizon_days` | 14 | How far ahead tours are booked by phone |

Also to confirm: the three numbers in `config/handoffs.yaml` (TEMPLATE placeholders).

## Reference

- Mock fixtures (`functions/api_client.py`): Maria Chen 312-555-0104, Juniper House 204 (LR-20417); Priya Shah 312-555-0112, The Marlowe 3C (LR-20388); Leo Brandt 312-555-0119, Calloway Lofts 305 (LR-20431, LR-20452); 201-555-0199 has no tenant. Homes free: 2 studios, 3 one-bedrooms, 2 two-bedrooms, no three-bedrooms.
- Starter cards: `test_suite/card_*.yaml`, mirrored in `context/ONBOARDING_SCENARIOS.MD`.
