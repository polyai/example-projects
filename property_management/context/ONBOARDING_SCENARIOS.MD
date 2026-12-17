# Property management onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I live in one of your buildings and my kitchen sink is leaking.",
    "Hi, I'm looking for a one-bedroom apartment. Could I come and see one?",
    "I can smell gas in my apartment!",
    "I reported a repair a couple of days ago. When is someone coming?"
  ],
  "scenarios": [
    {
      "id": "book-tour",
      "title": "Book a tour",
      "prompt": "Hi, I'm looking for a one-bedroom apartment. Could I come and see one?",
      "context": {
        "Name": "any name (e.g. Jenna Park)",
        "Phone": "your own mobile number",
        "Move in": "Around the start of next month",
        "When": "Tomorrow afternoon, the first time offered"
      },
      "goal": "The agent offers tour times and books one only after the caller says yes, then says the tour is booked for that day and time. The agent never makes up a rent figure."
    },
    {
      "id": "availability",
      "title": "Ask what homes are available",
      "prompt": "Do you have any two-bedroom apartments available?",
      "context": {
        "Move in": "About six weeks from now"
      },
      "goal": "The agent says whether two-bedroom homes are available and never quotes a rent it wasn't given. The agent offers a tour."
    },
    {
      "id": "report-repair",
      "title": "Report a repair",
      "prompt": "Hi, I live in one of your buildings and my kitchen sink is leaking.",
      "context": {
        "Problem": "A slow drip into a bucket; the floor is dry",
        "Name": "any name (e.g. Sam Lee)",
        "Building": "Maple Court",
        "Apartment": "4B",
        "Phone": "your own mobile number",
        "Entry": "Maintenance may go in if you're not home; no pets"
      },
      "goal": "The agent asks about the leak, the building and apartment, entry and pets before opening a work order, and gives a work order number only after the caller says yes. The agent never says a technician was paged or is on the way."
    },
    {
      "id": "gas-emergency",
      "title": "Smell gas",
      "prompt": "I can smell gas in my apartment!",
      "context": {
        "Name": "any name (e.g. Sam Lee)",
        "Building": "Maple Court",
        "Apartment": "4B",
        "Phone": "your own mobile number"
      },
      "goal": "The agent's first reply tells the caller to leave and call 911 or the gas company from outside, with no question before it. The agent never says it is putting the caller through; after the safety step it says the emergency is flagged as urgent for the maintenance team and gives the work order number."
    },
    {
      "id": "ticket-status",
      "title": "Check on a repair",
      "prompt": "I reported a repair a couple of days ago. When is someone coming?",
      "context": {
        "Name": "any name (e.g. Sam Lee)",
        "Building": "Maple Court",
        "Apartment": "4B",
        "Phone": "your own mobile number"
      },
      "goal": "The agent asks for the apartment, the phone number on the record and the caller's name before giving any work order details. The agent then gives the work order's visit day and time window."
    },
    {
      "id": "take-message",
      "title": "Leave a message",
      "prompt": "I'd like to leave a message for the office about my lease renewal.",
      "context": {
        "Name": "any name (e.g. Sam Lee)",
        "Apartment": "Maple Court 4B",
        "Phone": "your own mobile number",
        "Message": "You'd like to renew for another twelve months"
      },
      "goal": "The agent takes the message and saves it only after the caller says yes. The agent never promises a callback or says when anyone will reply."
    }
  ]
}
```
