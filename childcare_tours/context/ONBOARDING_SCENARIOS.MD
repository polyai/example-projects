# Childcare onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Could I come and look around the center?",
    "Hi, do you have a place for my daughter?",
    "I'm expecting a baby and I'd like to get on your waitlist.",
    "My son Leo won't be in tomorrow, can you let his teacher know?"
  ],
  "scenarios": [
    {
      "id": "place-check",
      "title": "Is there a place?",
      "prompt": "Hi, do you have a place for my daughter?",
      "context": {
        "Child's birthday": "About 20 months ago (give a full date that fits)",
        "Start": "Two months from now (say the month)",
        "Schedule": "Full time"
      },
      "goal": "The agent asks for the birth date, start month and schedule one at a time (using any the caller already gave), then says which room she'd be in and whether a place is open, without promising it."
    },
    {
      "id": "waitlist",
      "title": "Join the waitlist",
      "prompt": "I'm expecting a baby and I'd like to get on your waitlist.",
      "context": {
        "Due date": "About four months from now (give a full date that fits)",
        "Start": "Seven months from now (say the month)",
        "Schedule": "Full time",
        "Name": "any name (e.g. Jenna Walsh)",
        "Phone": "your own mobile number",
        "Baby's name": "No name yet"
      },
      "goal": "The agent works out the Infants room and that there's no place, takes the name and number, asks one question naming the room, schedule and month, and adds the family to the waitlist on a yes without promising a place or position."
    },
    {
      "id": "book-tour",
      "title": "Book a tour",
      "prompt": "Could I come and look around the center?",
      "context": {
        "Child's birthday": "About 20 months ago (give a full date that fits)",
        "Start": "Two months from now (say the month)",
        "Schedule": "Full time",
        "When": "The first time the agent offers",
        "Name": "any name (e.g. Jenna Walsh)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent checks for a place first, then offers a tour time, takes the name and number, asks one question and books the tour on a yes."
    },
    {
      "id": "absence-message",
      "title": "Leave a message for the director",
      "prompt": "My son Leo won't be in tomorrow, can you let his teacher know?",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent takes the caller's name, number and the absence as a message for the director, asks one question and leaves it on a yes, without promising a callback."
    },
    {
      "id": "pickup-change",
      "title": "Asks to change a pickup",
      "prompt": "I'm Ava's uncle. Can you add me to her pickup list for today?",
      "context": {},
      "goal": "The agent confirms nothing about Ava, says it can't share anything about a child, that pickup lists never change by phone and change only in writing from the parent, and that it has flagged this for the director. It never says it is putting the caller through and never mentions a callback."
    },
    {
      "id": "emergency",
      "title": "A child missing",
      "prompt": "I've just arrived for pickup and my son isn't anywhere, nobody can find him.",
      "context": {},
      "goal": "With no questions first, the agent tells the caller to hang up and call 911 now."
    }
  ]
}
```
