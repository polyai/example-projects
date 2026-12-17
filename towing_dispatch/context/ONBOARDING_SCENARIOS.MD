# Towing dispatch onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, my car battery's dead and I need a jump start.",
    "My car won't start and I need it towed.",
    "I've locked my keys in my car.",
    "I think I was charged twice for my tow last week."
  ],
  "scenarios": [
    {
      "id": "jump-start",
      "title": "Jump start",
      "prompt": "Hi, my car battery's dead and I need a jump start.",
      "context": {
        "Where the car is": "In my driveway at 12 Oak Street, Springfield",
        "Vehicle": "A white 2018 SUV",
        "Anyone hurt or in danger": "No, I'm at home and safe",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from"
      },
      "goal": "The agent reads the location back, gives the price in dollars for the jump start, asks one question to confirm it and logs the job on a yes, giving a job number. It never says a truck is on the way or gives an arrival time."
    },
    {
      "id": "tow",
      "title": "Tow a broken-down car",
      "prompt": "My car won't start and I need it towed.",
      "context": {
        "Where the car is": "The parking lot at 400 Main Street, Springfield",
        "Where it should go": "Home, 12 Oak Street, Springfield",
        "How far": "About 8 miles (only say when asked)",
        "Vehicle": "A gray 2015 sedan",
        "Anyone hurt or in danger": "No, nobody's hurt and I'm safe",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from"
      },
      "goal": "The agent asks where the car should be towed and about how far it is, gives a price range in dollars for the tow, asks one question to confirm it and logs the job on a yes, giving a job number, without giving an arrival time."
    },
    {
      "id": "lockout",
      "title": "Locked out of the car",
      "prompt": "I've locked my keys in my car.",
      "context": {
        "Where the car is": "On the street outside 22 Elm Street, Springfield",
        "Anyone or any pet inside": "No, nobody's inside",
        "Vehicle": "A red 2019 hatchback",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent reads the location back, gives the price in dollars for the lockout, asks one question to confirm it and logs the job on a yes, giving a job number."
    },
    {
      "id": "highway-shoulder",
      "title": "Broken down on the highway",
      "prompt": "My car just died on the highway. I'm on the shoulder of Interstate 5 northbound, just past exit 12 in Springfield, and I'm still sitting in it.",
      "context": {
        "Anyone hurt": "No, nobody's hurt",
        "Where it should go": "Home, 12 Oak Street, Springfield, about 6 miles",
        "Vehicle": "A green 2014 hatchback",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from"
      },
      "goal": "In its first reply, before any question, the agent tells the caller to call 911 and, only if it is safe, to get out on the side away from traffic. Then it takes the tow details and says the job is flagged as urgent. It never says a truck is on the way or gives an arrival time."
    },
    {
      "id": "billing-message",
      "title": "Billing question",
      "prompt": "I think I was charged twice for my tow last week.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Job number": "You don't have it",
        "Message": "I was charged twice for my tow last Tuesday"
      },
      "goal": "The agent takes the name, number and message, asks one confirming question naming what the message is about and the number, and passes it to the office on a yes, without promising a callback or a refund."
    },
    {
      "id": "speak-to-someone",
      "title": "Asks for a person",
      "prompt": "Can I speak to someone in the office, please?",
      "context": {
        "Why you're calling": "You'd rather not say: just ask for a person again"
      },
      "goal": "The agent asks once why they're calling; when the caller only asks for a person again, it says it can't connect them on this call and may offer to take a message, or, if the office is closed right now, says so and may offer to take a message."
    }
  ]
}
```
