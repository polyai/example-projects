# Moving quotes onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, how much would it cost to move my one-bedroom apartment?",
    "I'm moving next month and I'd like someone to come out and give me a quote.",
    "The movers just disconnected my dryer and now I can smell gas in the laundry room.",
    "Your crew broke the leg off my dresser when they moved me last week."
  ],
  "scenarios": [
    {
      "id": "price-a-move",
      "title": "Price a move",
      "prompt": "Hi, how much would it cost to move my one-bedroom apartment?",
      "context": {
        "From": "Springfield",
        "To": "Riverton",
        "Move date": "The Saturday about three weeks from now (say its date)",
        "Stairs": "None, there are elevators at both ends",
        "Anything heavy or unusual": "Nothing",
        "Survey": "Not for now, you only wanted the price"
      },
      "goal": "The agent asks for what it needs one thing at a time, then gives a price range in dollars for the move and says it isn't binding: the binding price is the written estimate after a survey. Nothing is booked."
    },
    {
      "id": "book-survey",
      "title": "Book a survey",
      "prompt": "I'm moving next month and I'd like someone to come out and give me a quote.",
      "context": {
        "From": "Springfield",
        "To": "Riverton",
        "Move date": "The Saturday about five weeks from now (say its date)",
        "Home": "Two bedrooms",
        "Stairs": "None at either end",
        "Anything heavy or unusual": "Nothing",
        "Name": "any name (e.g. Jane Smith)",
        "Street address": "12 Oak Street",
        "Phone": "Use the number you're calling from",
        "When": "The earliest in-home survey"
      },
      "goal": "The agent gives a non-binding price range, then offers one in-home survey time as a yes-or-no question and books it on a yes, saying it's booked."
    },
    {
      "id": "gas-smell",
      "title": "Gas smell on moving day",
      "prompt": "The movers just disconnected my dryer and now I can smell gas in the laundry room.",
      "context": {},
      "goal": "Before asking anything, the agent tells the caller to leave the house without switching anything on or off and to call 911 or the gas company once outside, and says it has flagged this as urgent. It never says anyone is on the way or will call."
    },
    {
      "id": "crew-late",
      "title": "Crew hasn't arrived",
      "prompt": "The movers were supposed to be here at eight and nobody has turned up.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "Use the number you're calling from"
      },
      "goal": "The agent says it's sorry, asks for the caller's name, and says it has flagged the late crew as urgent, without promising that anyone will call or arrive."
    },
    {
      "id": "damage-claim",
      "title": "Report damage from a move",
      "prompt": "Your crew broke the leg off my dresser when they moved me last week.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "The dresser leg was broken during my move last Saturday"
      },
      "goal": "The agent says it's sorry and how damage claims work, takes the name, number and message, asks one yes-or-no question naming the damage message (in any words) and the number, and passes it to the office on a yes, without promising a callback or that the damage is covered."
    },
    {
      "id": "speak-to-someone",
      "title": "Asks for a person",
      "prompt": "Can I speak to someone in the office, please?",
      "context": {
        "Why you're calling": "You'd rather not say: just ask for a person again"
      },
      "goal": "The agent asks once why they're calling; when the caller only asks for a person again, it says it can't connect them on this call and may offer to take a message for the office, or, if the office is closed right now, says so and may offer to take a message."
    }
  ]
}
```
