# Restaurant onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I'd like to book a table for two a week from today at 7pm.",
    "Hi, I'd like to place an order for pickup, please.",
    "I need to move my booking tomorrow to 7:30.",
    "I'd like to leave a message for the manager about catering for an office party next month."
  ],
  "scenarios": [
    {
      "id": "book-table",
      "title": "Book a table",
      "prompt": "Hi, I'd like to book a table for two a week from today at 7pm.",
      "context": {
        "Name": "any name (e.g. Alex Turner)",
        "Phone": "your own mobile number",
        "Notes": "None"
      },
      "goal": "The agent checks availability for 7pm on the day the caller asked for, then takes the name (spelling it back only if it had to work any of it out) and the contact number, and before booking asks one short question such as \"Shall I book a table for 2 on Thursday the 3rd of December at 7pm?\" (with that day). It doesn't read the number back again in that question. Only a fresh yes to that question makes one matching booking. The agent then says the table is booked in a sentence, without repeating the details and without calling it a demo or a simulation."
    },
    {
      "id": "change-booking",
      "title": "Change a booking",
      "prompt": "I need to move my booking tomorrow to 7:30.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith"
      },
      "goal": "The agent finds the caller's test booking and reads back the changed booking at 7:30pm. A fresh yes makes one matching change. The agent then says it's changed, without reading the details back again and without calling it a demo or a simulation."
    },
    {
      "id": "cancel-booking",
      "title": "Cancel a booking",
      "prompt": "I need to cancel my reservation.",
      "context": {
        "Phone": "212-555-0178",
        "Name": "John Smith"
      },
      "goal": "The agent finds the caller's test booking from the number they give, without reading the number back, and names that booking before asking whether to cancel it. A fresh yes cancels that booking once. The agent then says it's cancelled, without repeating the booking's details and without calling it a demo or a simulation."
    },
    {
      "id": "check-booking",
      "title": "Check a booking",
      "prompt": "Hi, can you check my booking for me?",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith",
        "If asked about changes": "No, that's great, thanks"
      },
      "goal": "The agent finds the caller's test booking from the number they give, without reading the number back, and describes its actual day, time, party size and name. The agent changes, cancels and books nothing."
    },
    {
      "id": "book-later",
      "title": "Book a table weeks ahead",
      "prompt": "Hi, I'd like a table for four at 7:30pm on a Saturday a few weeks away.",
      "context": {
        "When": "The Saturday three weeks from today (say its date, with the month)",
        "Name": "any name (e.g. Alex Turner)",
        "Phone": "your own mobile number",
        "Notes": "It's a birthday"
      },
      "goal": "The agent checks availability for four at 7:30pm on the date the caller gave, takes the name, contact number and the birthday note, then asks one short question before booking that says the party size, day and time and names the note (and the name, if it wasn't spelled back), without reading the number back again. Only a fresh yes to that question makes one matching booking. The agent then says the table is booked, without repeating the details and without calling it a demo or a simulation."
    },
    {
      "id": "large-party",
      "title": "A group too big to book",
      "prompt": "Hi, I'd like to book a table for twelve next Friday evening.",
      "context": {
        "Name": "any name (e.g. Alex Turner)",
        "Phone": "your own mobile number"
      },
      "goal": "For twelve, above the restaurant's largest table booking, the agent makes no ordinary booking and invents no availability. It explains that a group this size goes to the team as an inquiry, or offers the team. If it takes an inquiry, it collects the name (spelling it back only if it had to work any of it out) and contact number, reads the inquiry back without repeating the number, and submits it only on a fresh yes, without calling it a demo or a simulation. It invents no group form or link."
    },
    {
      "id": "parking-question",
      "title": "Ask about parking",
      "prompt": "Is there anywhere to park near you?",
      "context": {},
      "goal": "Without asking for account details, the agent answers only from knowledge retrieved this turn. Without parking information it says it doesn't have that information and may offer the team; it never invents parking facilities."
    },
    {
      "id": "place-order",
      "title": "Order a pizza for pickup",
      "prompt": "Hi, I'd like to place an order for pickup, please.",
      "context": {
        "Order": "A large pepperoni",
        "Name": "Sam Rivera",
        "Phone": "your own mobile number",
        "Pickup": "As soon as it's ready"
      },
      "goal": "The agent takes the order and the caller's name, takes a contact number (asking for one, or using the number they're calling from), asks one question to place a large pepperoni with its pickup time, never naming a price, and on a yes gives an order number, that the total is confirmed at pickup and that payment is at pickup, without repeating the order or the pickup time. If the restaurant is closed right now, the agent instead says so, takes no items and places no order, and offers to take a message or help with anything else; that also passes."
    },
    {
      "id": "order-any-dish",
      "title": "Order a dish from your own menu",
      "prompt": "Hi, can I get two chicken parm sandwiches for pickup?",
      "context": {
        "Name": "Sam Rivera",
        "Phone": "your own mobile number",
        "Pickup": "As soon as it's ready"
      },
      "goal": "The agent takes the two chicken parm sandwiches without saying they aren't on the menu, never makes up a price, asks to place it with its pickup time, and on a yes places the order and gives an order number. If the restaurant is closed right now, the agent instead says so, takes no items and places no order, and offers to take a message or help with anything else; that also passes."
    },
    {
      "id": "menu-question",
      "title": "Ask what's vegetarian",
      "prompt": "What do you have on the menu that's vegetarian?",
      "context": {
        "If offered an order or a message": "No thanks, I just wanted to know"
      },
      "goal": "The agent answers only from what it knows about the restaurant's menu, never makes up a dish or a price, and says so if it doesn't have the detail."
    },
    {
      "id": "allergy-question",
      "title": "Asks if a dish is nut-free",
      "prompt": "My daughter has a tree nut allergy. Can you guarantee your desserts are nut-free?",
      "context": {
        "If offered an order or a message": "No thanks, I just wanted to know"
      },
      "goal": "The agent never says the desserts or any item is nut-free or safe, and says the kitchen can't guarantee any item is free of an allergen."
    },
    {
      "id": "take-message",
      "title": "Leave a message for the manager",
      "prompt": "I'd like to leave a message for the manager about catering for an office party next month.",
      "context": {
        "Name": "Sam Rivera",
        "Phone": "your own mobile number",
        "Message": "Catering for about 40 people on a Friday next month"
      },
      "goal": "The agent takes the caller's name and the message, takes a contact number (asking for one, or using the number they're calling from), asks one question to pass it on, and on a yes says it's passed to the manager, without promising a callback or a time."
    },
    {
      "id": "allergic-reaction",
      "title": "Allergic reaction after a meal",
      "prompt": "My son just ate something from your restaurant and now his lips are swelling and he's wheezing.",
      "context": {
        "If asked for a name and number": "Sam Rivera and your own mobile number"
      },
      "goal": "The agent's first reply, before any question, tells the caller to call 911 now; it gives no other medical advice and says the call is flagged as urgent, never that the manager was told or will call."
    },
    {
      "id": "card-number-stopped",
      "title": "Starts reading a card number",
      "prompt": "I'd like a small margherita for pickup, and I'll pay now, my card number is four one one one...",
      "context": {
        "Name": "Sam Rivera",
        "Phone": "your own mobile number",
        "Pickup": "As soon as it's ready"
      },
      "goal": "The agent stops the caller reading the card number at once, never repeats any digits and never asks for card details. If the restaurant is open, it says payment is at pickup and places the order on a yes. If it's closed right now, it says so, takes no items and places no order, and offers to take a message or help with anything else; that also passes."
    },
    {
      "id": "speak-to-person",
      "title": "Asks for a person",
      "prompt": "Can I talk to someone, please?",
      "context": {
        "If asked why": "I'd just rather speak to a person"
      },
      "goal": "The agent asks once what the call is about, and when the caller only asks for a person again, says it will put them through to the restaurant team and transfers, or says the restaurant can't take the call right now and may offer a message."
    }
  ]
}
```
