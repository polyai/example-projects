# PolyAI ADK Example Projects

Working example voice agent projects for the [PolyAI Agent Development Kit (ADK)](https://pypi.org/project/polyai-adk/), one folder per template in the `poly template` catalogue. Each folder is a complete Agent Studio project you can read, run, and edit locally with the `poly` CLI — no live account needed, since every template runs against a mock backend API by default.

## Templates

The folders are refreshed every day from the catalogue.

<!-- templates:start -->
| Folder | Template | What it does |
|---|---|---|
| [`accounting_reception`](accounting_reception) | Accounting Reception | Accounting and tax firms: clients book a meeting, ask for a checklist or leave a message. |
| [`auto_sales`](auto_sales) | Auto Sales | Car dealerships: buyers ask about cars on the lot, book a test drive or a trade-in. |
| [`auto_service`](auto_service) | Auto Service | Auto repair shops: drivers book a service or a tow-in, or ask about a car in the shop. |
| [`childcare_tours`](childcare_tours) | Childcare Tours | Daycares and preschools: parents ask about places, join the waitlist or book a tour. |
| [`cleaning_quotes`](cleaning_quotes) | Cleaning Quotes | House cleaning companies: callers get a price and book a clean, or report a problem. |
| [`contractor_estimates`](contractor_estimates) | Contractor Estimates | Remodeling contractors: homeowners book an estimate visit or report a job-site problem. |
| [`dental`](dental) | Dental | Dental practices: patients book, move or cancel appointments, or call with an emergency. |
| [`education_and_training`](education_and_training) | Education and Training | Schools and colleges: callers ask about courses, book a tour or report an absence. |
| [`events_venue`](events_venue) | Events Venue | Event and wedding venues: callers check dates, hold a date or book a venue tour. |
| [`field_service`](field_service) | Field Service | Home services companies: customers book, move or cancel a technician visit. |
| [`financial_services`](financial_services) | Financial Services | Lenders and billers: customers check a balance, make a payment or ask about an account. |
| [`fintech_card_services`](fintech_card_services) | Fintech Card Services | Card issuers: cardholders activate, freeze or block a card, or dispute a charge. |
| [`fitness_membership`](fitness_membership) | Fitness Membership | Gyms and fitness clubs: members book classes, and visitors join or try a free class. |
| [`general_receptionist`](general_receptionist) | General Receptionist | Any small business: callers leave a message, ask a question or ask for a person. |
| [`healthcare`](healthcare) | Healthcare | Medical, eye care, physio and chiro clinics: patients book, move or cancel appointments. |
| [`home_repair`](home_repair) | Home Repair | HVAC, plumbing and electrical companies: customers book a repair visit or an estimate. |
| [`hotel_front_desk`](hotel_front_desk) | Hotel Front Desk | Independent hotels: guests ask about a stay, check or cancel a booking, or ask for help. |
| [`insurance_agency`](insurance_agency) | Insurance Agency | Insurance agencies: clients report a claim, and new callers ask for a quote. |
| [`legal_receptionist`](legal_receptionist) | Legal Receptionist | Law firms: new clients book a consultation, and callers leave a message for the firm. |
| [`med_spa`](med_spa) | Med Spa | Med spas: clients book, move or cancel a consultation or report a treatment reaction. |
| [`moving_quotes`](moving_quotes) | Moving Quotes | Moving companies: callers get a price range, book a survey or report a move-day problem. |
| [`property_management`](property_management) | Property Management | Property managers: renters ask about homes or tours, and residents report repairs. |
| [`real_estate_leads`](real_estate_leads) | Real Estate Leads | Real estate brokerages: buyers book a showing, and sellers book a valuation. |
| [`restaurant`](restaurant) | Restaurant | Restaurants: diners book a table, order food for pickup or ask about the menu. |
| [`retail_store`](retail_store) | Retail Store | Local shops: shoppers check what's in stock, hold an item for pickup or ask a question. |
| [`retail_wismo`](retail_wismo) | Retail WISMO | Online stores: shoppers track an order, or change or cancel one that hasn't shipped. |
| [`salon`](salon) | Salon | Hair and beauty salons: clients book, move or cancel an appointment. |
| [`tech_startup`](tech_startup) | Tech Startup | Software and tech startups: callers book a demo, log a support ticket or leave a message. |
| [`towing_dispatch`](towing_dispatch) | Towing Dispatch | Towing and roadside companies: drivers get a tow, jump start, lockout or tire change. |
| [`utilities_and_telecoms`](utilities_and_telecoms) | Utilities and Telecoms | Utility and telecoms providers: customers pay a bill, report a fault or move home. |
| [`vet_reception`](vet_reception) | Vet Reception | Vet clinics: pet owners book, move or cancel a visit, or call about an emergency. |
<!-- templates:end -->

## Prerequisites

Install the ADK — see [polyai.github.io/adk](https://polyai.github.io/adk/) for instructions — which provides the `poly` CLI.

Then sign in to your own Agent Studio account — `poly start` for self-serve, or `poly login --region <your-region>` for an enterprise workspace. You don't need access to the account these folders were pulled from; `poly template load` (below) copies a template into a project you already own.

## Quick start

Each folder's `project.yaml` points at the template's own project, which you can't pull or push. Instead, load a template into your own project:

```bash
poly init                              # or `poly start`, if you don't have a project yet
poly template load                     # interactive picker — search by name, e.g. "healthcare"
poly chat
```

`poly template load` copies the template's resources into your current project without needing any permissions on the original. Run `poly push` afterwards if you want to save it to your own Agent Studio project.

## Project structure

Every template folder contains:

```
├── project.yaml        # Agent Studio project_id, account_id, region
├── agent_settings/      # Personality, role, rules
├── config/              # Entities, handoffs, SMS templates
├── flows/               # Conversational flows
├── functions/           # Python logic, incl. the mock API
├── topics/              # FAQ topics
├── voice/               # Voice config, pronunciations
└── tests/               # Automated conversation tests
```

`project.yaml` is what makes a folder a distinct Agent Studio project — it's how [`poly pull`](https://polyai.github.io/adk/reference/cli/#poly-pull) knows what to sync.
