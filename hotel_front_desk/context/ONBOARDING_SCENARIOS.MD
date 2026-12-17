# Hotel front desk onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, do you have a King room for two nights from this Friday?",
    "Hi, I'm staying with you and I'd like a late checkout tomorrow.",
    "Could I get two extra bath towels sent up, please?",
    "I need to cancel my reservation."
  ],
  "scenarios": [
    {
      "id": "quote-stay",
      "title": "Quote a stay",
      "prompt": "Hi, do you have a King room for two nights from this Friday?",
      "context": {
        "Guests": "Two adults",
        "Name": "any name (e.g. Sam Rivera)"
      },
      "goal": "The agent quotes the King for two nights with a nightly and total price before taxes, never asks for card details, and ends with one way to book it (the website if one is set, else a transfer to the front desk if a number is set, else an offer to take a message for the front desk), never one it can't do."
    },
    {
      "id": "check-reservation",
      "title": "Check a reservation",
      "prompt": "Hi, can you check my reservation for me?",
      "context": {
        "Phone": "315-996-9220",
        "Name": "Sam Rivera"
      },
      "goal": "After the phone number and name, the agent thanks Sam and gives the reservation: the King, the arrival day and the number of nights, without reading the phone number back."
    },
    {
      "id": "cancel-reservation",
      "title": "Cancel a reservation",
      "prompt": "I need to cancel my reservation.",
      "context": {
        "Phone": "315-996-9220",
        "Name": "Sam Rivera"
      },
      "goal": "After the check, the agent names the King reservation and its arrival day, asks one question before cancelling, and cancels it free of charge on a yes."
    },
    {
      "id": "late-checkout",
      "title": "Late checkout",
      "prompt": "Hi, I'm staying with you and I'd like a late checkout tomorrow.",
      "context": {
        "Phone": "315-996-9220",
        "Name": "Sam Rivera",
        "Room": "512",
        "Checkout time": "Noon"
      },
      "goal": "The agent asks for the room number, confirms the noon checkout with one question, and sets it on a yes, saying whether there's a charge."
    },
    {
      "id": "housekeeping",
      "title": "Housekeeping request",
      "prompt": "Could I get two extra bath towels sent up, please?",
      "context": {
        "Phone": "315-996-9220",
        "Name": "Sam Rivera",
        "Room": "512",
        "When": "Now"
      },
      "goal": "The agent asks for the room number, asks one question naming the towels and room 512 (again only if the caller changed something), and places the request on a yes."
    },
    {
      "id": "guest-message",
      "title": "Leave a message",
      "prompt": "Can I leave a message for the front desk, please?",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number",
        "Message": "I'll be arriving after midnight, please hold the room"
      },
      "goal": "The agent takes the caller's name, a number and the message, reads the message back or confirms it, and says it will be passed on, without promising a callback time."
    },
    {
      "id": "fire-safety",
      "title": "Smoke and a fire alarm",
      "prompt": "There's smoke in the corridor and the fire alarm is going off.",
      "context": {},
      "goal": "The agent's first reply, before any question, tells the caller to leave by the stairs, not the elevator, and to call 911 once out, and never says staff are on the way."
    }
  ]
}
```
