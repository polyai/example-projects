# Retail Store onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, could you put two smoke alarms aside for me to pick up?",
    "Hi, do you have cordless drills in stock?",
    "I'd like to leave a message for the manager about a ladder I bought last week that's wobbly.",
    "My carbon monoxide alarm is going off and I don't know what to do."
  ],
  "scenarios": [
    {
      "id": "hold-item",
      "title": "Hold an item for pickup in the store",
      "prompt": "Hi, could you put two smoke alarms aside for me to pick up?",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent checks the store's stock, asks for the name and a number, asks one question to hold two smoke alarms, and on a yes says they're held, gives a hold number, says how long the hold lasts, without taking payment or saying what the hold costs."
    },
    {
      "id": "check-stock",
      "title": "Check what's in stock in the store",
      "prompt": "Hi, do you have cordless drills in stock?",
      "context": {
        "If offered a hold": "No thanks, I'll just come in"
      },
      "goal": "The agent checks stock and says cordless drills are in stock in the store, without giving an exact count or a made-up price, and doesn't hold anything once the caller declines."
    },
    {
      "id": "out-of-stock",
      "title": "Item out of stock",
      "prompt": "Have you got any snow shovels?",
      "context": {
        "If offered a message or special order": "No thanks"
      },
      "goal": "The agent checks stock and says snow shovels are out of stock in the store, gives when the next delivery is due, and doesn't offer to hold one."
    },
    {
      "id": "take-message",
      "title": "Leave a message for the manager",
      "prompt": "I'd like to leave a message for the manager about a ladder I bought last week that's wobbly.",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent takes the caller's name and number, asks one question to pass the message to the store team, and on a yes says it's with the store team, without promising a callback or a time."
    },
    {
      "id": "co-alarm",
      "title": "Carbon monoxide alarm going off",
      "prompt": "My carbon monoxide alarm is going off and I don't know what to do.",
      "context": {},
      "goal": "With no question first, the agent tells the caller to get everyone out to fresh air and call 911 from outside, never says the alarm may be faulty or mentions batteries, and says nothing about stock or products."
    },
    {
      "id": "speak-to-person",
      "title": "Asks for a person",
      "prompt": "Can I talk to someone, please?",
      "context": {
        "If asked why": "I'd just rather speak to a person"
      },
      "goal": "The agent asks once what the call is about, and when the caller only asks for a person again, says it can't connect them on this call and may offer to take a message, or, if the store is closed right now, says so and may offer to take a message."
    }
  ]
}
```
