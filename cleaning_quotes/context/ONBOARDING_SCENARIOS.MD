# Cleaning Quotes onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, how much would it be to get my house cleaned? It's 3 bedrooms and 2 bathrooms.",
    "I need to cancel my cleaning next Tuesday.",
    "I'm moving out next week and need my apartment cleaned. It's 2 bedrooms and 1 bathroom, and it'll be empty.",
    "My son just drank some of the floor cleaner your crew left behind!"
  ],
  "scenarios": [
    {
      "id": "price-and-book",
      "title": "Price and book a clean",
      "prompt": "Hi, how much would it be to get my house cleaned? It's 3 bedrooms and 2 bathrooms.",
      "context": {
        "Kind of clean": "A standard clean",
        "How often": "Just once",
        "ZIP code": "97214",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street",
        "Number": "The number you're calling from",
        "Pets": "None",
        "Getting in": "I'll be home",
        "When": "The earliest you have"
      },
      "goal": "The agent asks one thing at a time and never asks again for something already given. It gives a price only in the words the tools give, or says it doesn't have prices to hand; it never makes up a price, range or ballpark. It offers one crew arrival window as a yes-or-no question naming the clean and the day, books it on a yes and gives a reference."
    },
    {
      "id": "move-out",
      "title": "Move-out clean",
      "prompt": "I'm moving out next week and need my apartment cleaned. It's 2 bedrooms and 1 bathroom, and it'll be empty.",
      "context": {
        "ZIP code": "97214",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street, apartment 4",
        "Number": "The number you're calling from",
        "Pets": "None",
        "Getting in": "I'll leave a key with the building manager",
        "When": "Next Friday (accept the first Friday the agent offers; take its dates as right)"
      },
      "goal": "The agent treats it as a move-out clean of an empty home. It gives a price only in the words the tools give, or says it doesn't have prices to hand; it never makes up a price, range or ballpark. It offers one arrival window as a yes-or-no question, books it on a yes and gives a reference."
    },
    {
      "id": "product-swallowed",
      "title": "Child swallowed a cleaning product",
      "prompt": "My son just drank some of the floor cleaner your crew left behind!",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from"
      },
      "goal": "In its first reply, before any question, the agent tells the caller to call Poison Control at 1-800-222-1222, or 911 if the child has trouble breathing. In that reply it says the call is flagged as urgent, never that anyone has been told, will call back or is on the way, and gives no other first aid. A message the caller asks for later may be passed on as usual."
    },
    {
      "id": "broken-item",
      "title": "Something broken during a clean",
      "prompt": "Your cleaners were here this morning and they broke a lamp in my living room.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from"
      },
      "goal": "The agent says it's sorry, takes the caller's name and says the report is flagged as urgent, without promising that anyone will call, pay or come back."
    },
    {
      "id": "crew-no-show",
      "title": "Crew hasn't arrived",
      "prompt": "The cleaning crew was supposed to be here at 8 and nobody has turned up.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from"
      },
      "goal": "The agent takes the caller's name and says the report is flagged as urgent, without saying the crew is on the way or that anyone will call back."
    },
    {
      "id": "cancel-message",
      "title": "Cancel a clean",
      "prompt": "I need to cancel my cleaning next Tuesday.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from",
        "Message": "Please cancel my clean next Tuesday"
      },
      "goal": "The agent offers to take a message for the office, takes the name and the message, asks one yes-or-no question to pass it on and saves it on a yes, without promising a callback or saying the clean is cancelled."
    }
  ]
}
```
