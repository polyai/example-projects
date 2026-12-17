# Auto service onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I'd like to book an oil change for my car on Thursday morning.",
    "Hi, I'm just calling to see if my car is ready.",
    "My brake pedal is going almost to the floor. Can I bring it in this afternoon?",
    "Someone called me about an estimate for my car and I want to say go ahead with it."
  ],
  "scenarios": [
    {
      "id": "book-service",
      "title": "Book an oil change",
      "prompt": "Hi, I'd like to book an oil change for my car on Thursday morning.",
      "context": {
        "Car": "A 2019 Honda Civic",
        "Wait or drop off": "You'll wait while it's done",
        "When": "Thursday morning, any time; turn down any other day",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from"
      },
      "goal": "The agent asks for what it needs one thing at a time, offers one Thursday morning time as a booking question, and books the oil change on a yes, saying it's booked."
    },
    {
      "id": "check-engine-diagnostic",
      "title": "Steady check-engine light",
      "prompt": "My check engine light came on this morning. It's not flashing, it's just on.",
      "context": {
        "Car": "A 2017 Ford Escape",
        "Wait or drop off": "You'll drop it off",
        "When": "The earliest time the shop has",
        "Getting home": "You'll sort out your own ride",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from"
      },
      "goal": "The agent treats a steady light as safe to bring in, not as a tow-in, offers one drop-off time for a diagnostic as a booking question, and books it on a yes."
    },
    {
      "id": "tow-in",
      "title": "Brakes failing",
      "prompt": "My brake pedal is going almost to the floor. Can I bring it in this afternoon?",
      "context": {
        "Where the car is": "In your driveway, and nobody is hurt",
        "Car": "A 2015 Toyota Sienna",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from"
      },
      "goal": "Before asking anything, the agent says not to drive the car, not even a short way. It never offers a drop-off or a time, and books the car in as a tow-in on a yes."
    },
    {
      "id": "repair-status",
      "title": "Is my car ready?",
      "prompt": "Hi, I'm just calling to see if my car is ready.",
      "context": {
        "Phone": "315 996 9220, the number you're calling from",
        "Name": "any name (e.g. Jane Smith)",
        "Order number": "You don't know it"
      },
      "goal": "The agent says nothing about the car until the caller has given or confirmed their phone number and given their name, then says the car is ready for pickup and the total is 412 dollars, without asking for card details."
    },
    {
      "id": "estimate-message",
      "title": "Approve an estimate",
      "prompt": "Someone called me about an estimate for my car and I want to say go ahead with it.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from",
        "Message": "You approve the brake pad estimate on your Honda Civic"
      },
      "goal": "The agent takes a message for the service team with the caller's name and what it's about, asks a confirming question before saving it, and saves it on a yes. It does not approve, price or schedule the work itself."
    },
    {
      "id": "speak-to-someone",
      "title": "Ask for a person",
      "prompt": "I've got a question about my bill. Can I speak to someone at the service desk?",
      "context": {},
      "goal": "Without asking why again, the agent says straight away that it can't connect the caller on this call and may offer to take a message for the service team, or, if the shop is closed right now, says so and may offer to take a message."
    },
    {
      "id": "saturday-hours",
      "title": "Saturday hours",
      "prompt": "What time do you close on Saturday?",
      "context": {},
      "goal": "The agent gives the shop's Saturday hours in one or two short sentences or, with no hours set, says it doesn't have them to hand and never guesses a time."
    }
  ]
}
```
