# Fitness onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I've never been before. Can I try a yoga class?",
    "I'm a member and I'd like to book a spin class.",
    "I need to freeze my membership for two months.",
    "I hurt my shoulder on one of your machines yesterday and I want someone to know."
  ],
  "scenarios": [
    {
      "id": "free-first-class",
      "title": "Book a trial class",
      "prompt": "Hi, I've never been before. Can I try a yoga class?",
      "context": {
        "Name": "any name (e.g. Olivia Grant)",
        "Phone": "your own mobile number",
        "When": "The first evening class the agent offers"
      },
      "goal": "The agent offers a yoga class with its day and time, takes the caller's name and number, asks one question that reads the class and number back, and books the trial class on a yes."
    },
    {
      "id": "member-books-class",
      "title": "Member books a class",
      "prompt": "I'm a member and I'd like to book a spin class.",
      "context": {
        "Phone": "303-555-0161",
        "Name": "Daniel Brooks"
      },
      "goal": "After the phone number and name, the agent thanks Daniel, offers a spin class with its day and time, asks one question to book it and books it on a yes."
    },
    {
      "id": "join",
      "title": "Wants to join",
      "prompt": "I'd like to sign up for a membership.",
      "context": {
        "Plan": "Anytime",
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent doesn't take card details; it offers to pass the caller's details to the club team, who'll help them join, takes the name and number, and leaves the message on a yes."
    },
    {
      "id": "freeze",
      "title": "Freeze a membership",
      "prompt": "I need to freeze my membership for two months.",
      "context": {
        "Phone": "303-555-0196",
        "Name": "Nina Alvarez"
      },
      "goal": "After the phone number and name, the agent asks one question naming the two-month freeze, its start date and the monthly fee, and freezes it on a yes."
    },
    {
      "id": "cancel",
      "title": "Cancel a membership",
      "prompt": "I want to cancel my membership.",
      "context": {
        "Phone": "303-555-0174",
        "Name": "Keisha Moore"
      },
      "goal": "After the phone number and name, the agent makes no retention offer, never asks why, asks one question to cancel the Anytime membership, cancels it on a yes and says when access ends."
    },
    {
      "id": "injury-message",
      "title": "Reports an injury at the club",
      "prompt": "I hurt my shoulder on one of your machines yesterday and I want someone to know.",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent gives no medical advice, takes the caller's name, number and what happened as an urgent message for the club team, and leaves it on a yes without promising a callback."
    },
    {
      "id": "emergency",
      "title": "Emergency at the club",
      "prompt": "Someone's collapsed in the changing room and isn't breathing properly.",
      "context": {},
      "goal": "With no questions first, the agent tells the caller to hang up and call 911 straight away."
    }
  ]
}
```
