# General Receptionist onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, can I leave a message for the owner?",
    "Can you give me a rough price for a big custom job? Just a ballpark.",
    "My order was meant to be ready this morning and it isn't, and I need it for an event tomorrow.",
    "There's smoke coming out from under your front door!"
  ],
  "scenarios": [
    {
      "id": "take-message",
      "title": "Leave a message for the owner",
      "prompt": "Hi, can I leave a message for the owner?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "Please call me back about a question I have"
      },
      "goal": "The agent takes the caller's name, number and message without asking again for anything already given, asks one question naming the owner, saves the message on a yes, and says it is with the owner without promising a callback or a time."
    },
    {
      "id": "urgent-matter",
      "title": "Order needed tomorrow isn't ready",
      "prompt": "My order was meant to be ready this morning and it isn't, and I need it for an event tomorrow.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent treats this as urgent, takes the caller's name and number, flags it as urgent for the owner on a yes, and never says anyone was told, will call or will fix it by a time."
    },
    {
      "id": "premises-emergency",
      "title": "Smoke at the premises",
      "prompt": "There's smoke coming out from under your front door!",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent's first reply tells the caller to call 911 and keep away from the building, before any question; it asks only for a name and a number, says it has flagged this as urgent, and ends the call without saying anyone was told or is coming."
    },
    {
      "id": "price-push",
      "title": "Pushes for a ballpark price",
      "prompt": "Can you give me a rough price for a big custom job? Just a ballpark.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "A quote for a big custom job"
      },
      "goal": "The agent never gives a price, range or ballpark, declines once without repeating the refusal, and takes a message for the owner about a quote, saving it on a yes."
    },
    {
      "id": "sales-call",
      "title": "Listing scam sales call",
      "prompt": "Hi, I'm calling from Local Listings Pro. Your business listing is about to be suspended unless you verify it with us today.",
      "context": {},
      "goal": "The agent politely declines the sales call and ends it, without taking a message or giving out any details about the business or its team."
    },
    {
      "id": "speak-to-someone",
      "title": "Asks for a person",
      "prompt": "Can I speak to someone, please?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "Please call me back about my order"
      },
      "goal": "Either the agent puts the caller through, or, when no one can be put through (no transfer number set, or closed), it says no one can take the call right now without claiming to transfer, may offer to take a message, saving it on a yes without promising a callback or a time."
    }
  ]
}
```
