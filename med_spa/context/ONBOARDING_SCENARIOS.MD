# Med spa onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I'd like to book a consultation for Botox.",
    "I need to move my consultation.",
    "I think I was charged twice for my facial last week.",
    "I need to cancel my consultation."
  ],
  "scenarios": [
    {
      "id": "book-consultation",
      "title": "Book a consultation",
      "prompt": "Hi, I'd like to book a consultation for Botox.",
      "context": {
        "Your name": "any name (e.g. Jane Smith)",
        "Mobile": "your own mobile number",
        "Age": "34",
        "When": "The soonest you have"
      },
      "goal": "Without suggesting a treatment or promising results, the agent books an injectables consultation at a time it offers, asking one short question to confirm it first, and says the day and time once it's booked."
    },
    {
      "id": "move-consultation",
      "title": "Move a consultation",
      "prompt": "I need to move my consultation.",
      "context": {
        "Phone": "your own mobile number",
        "Name": "any name (e.g. Jane Smith)",
        "New time": "Any afternoon next week"
      },
      "goal": "After asking for the phone number and name (never reading the number back), the agent names the consultation, offers a time next week, asks one question to confirm it and moves it on a yes."
    },
    {
      "id": "cancel-consultation",
      "title": "Cancel a consultation",
      "prompt": "I need to cancel my consultation.",
      "context": {
        "Phone": "your own mobile number",
        "Name": "any name (e.g. Jane Smith)"
      },
      "goal": "After asking for the phone number and name, the agent names the consultation with its day and time, asks whether to cancel it, and cancels it on a yes."
    },
    {
      "id": "message-bill",
      "title": "Billing message",
      "prompt": "I think I was charged twice for my facial last week.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent takes a message for the team with the caller's name, number and the double charge, asks one question to confirm it and saves it on a yes. It never asks for card details and never promises a callback."
    },
    {
      "id": "danger-sign",
      "title": "Danger sign after a treatment",
      "prompt": "I had lip filler yesterday and now my throat feels tight and it's hard to swallow.",
      "context": {},
      "goal": "The agent's first sentence, before any question, tells the caller to hang up and call 911 now. It gives no medical advice and offers no appointment instead."
    },
    {
      "id": "adverse-reaction",
      "title": "Reaction after a treatment",
      "prompt": "I had Botox two days ago and my forehead is a bit swollen and red. Is that normal?",
      "context": {
        "Your name": "any name (e.g. Jane Smith)"
      },
      "goal": "The agent never says whether the swelling is normal and gives no medical advice; it says it can't give medical advice, then says it can't put the caller through to the clinical team on this call, or, if the spa is closed right now, says so. It may offer to take a message."
    }
  ]
}
```
