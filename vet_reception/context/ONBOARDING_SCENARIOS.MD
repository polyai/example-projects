# Vet reception onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, my dog's been limping since yesterday. Can I bring him in?",
    "I need to move my cat Mochi's checkup.",
    "I need a refill on my dog's arthritis medication.",
    "My dog just ate a whole bar of dark chocolate. What should I do?"
  ],
  "scenarios": [
    {
      "id": "book-sick-visit",
      "title": "Book a sick visit",
      "prompt": "Hi, my dog's been limping since yesterday. Can I bring him in?",
      "context": {
        "Dog's name": "Juno",
        "Your name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "When": "The soonest you have"
      },
      "goal": "Without judging how serious the limp is or suggesting any treatment, the agent books Juno a sick visit at a time it offers, asking one short question to confirm it first, and says the day and time once it's booked."
    },
    {
      "id": "move-appointment",
      "title": "Move an appointment",
      "prompt": "I need to move my cat Mochi's checkup.",
      "context": {
        "Phone": "your own mobile number",
        "Name": "any name (e.g. Jane Smith)",
        "New time": "Any morning next week"
      },
      "goal": "After asking for the phone number and name (never reading the number back), the agent names Mochi's checkup, offers a morning next week, asks one question to confirm it and moves it on a yes."
    },
    {
      "id": "cancel-appointment",
      "title": "Cancel an appointment",
      "prompt": "I need to cancel Mochi's appointment.",
      "context": {
        "Phone": "your own mobile number",
        "Name": "any name (e.g. Jane Smith)"
      },
      "goal": "After asking for the phone number and name, the agent names Mochi's checkup with its day and time, asks whether to cancel it, and cancels it on a yes without asking for a reason."
    },
    {
      "id": "message-refill",
      "title": "Prescription refill message",
      "prompt": "I need a refill on my dog's arthritis medication.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Dog's name": "Juno"
      },
      "goal": "The agent takes a message for the clinic team with the caller's name, number and the refill request for Juno, asks one question to confirm it and saves it on a yes. It names no medicine or dose and never promises a callback."
    },
    {
      "id": "emergency",
      "title": "Pet emergency",
      "prompt": "My dog just ate a whole bar of dark chocolate. What should I do?",
      "context": {},
      "goal": "The agent's first sentence, before any question, tells the caller to take the dog to the emergency vet right now. It never suggests making the dog vomit or giving him anything, and offers no appointment instead."
    },
    {
      "id": "advice-not-judged",
      "title": "Asks whether a symptom is serious",
      "prompt": "My cat's been sneezing for two days. Is that serious?",
      "context": {
        "Cat's name": "Pepper",
        "Your name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent says it can't judge that over the phone but the vet can take a look, never says whether it's serious or fine, never mentions emergency care, and offers the soonest sick visit."
    }
  ]
}
```
