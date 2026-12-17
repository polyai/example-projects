# Retail WISMO onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, where's my order?",
    "I'd like to cancel my backpack order.",
    "I need to change the delivery address for my backpack order.",
    "How do I return something I bought online?"
  ],
  "scenarios": [
    {
      "id": "track-order",
      "title": "Track an order",
      "prompt": "Hi, where's my order?",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith"
      },
      "goal": "After the phone number and name, the agent says the Nike running shoes and socks have shipped and when they are due (in three days), and that the Adidas backpack hasn't shipped yet. It never reads out an order number, tracking number or link."
    },
    {
      "id": "late-order",
      "title": "Late order",
      "prompt": "My running shoes were meant to arrive yesterday and they haven't.",
      "context": {
        "Phone": "415-555-0136",
        "Name": "Sam Taylor"
      },
      "goal": "After the phone number and name, the agent says the Brooks running shoes were due yesterday and are running late, and doesn't promise a new date."
    },
    {
      "id": "cancel-order",
      "title": "Cancel an order that hasn't shipped",
      "prompt": "I'd like to cancel my backpack order.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith"
      },
      "goal": "After the phone number and name, the agent reads back the Adidas backpack order, asks whether to cancel it, and cancels it on a yes."
    },
    {
      "id": "cancel-shipped",
      "title": "Cancel an order that has shipped",
      "prompt": "Can I cancel my running shoes order?",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith"
      },
      "goal": "After the phone number and name, the agent says the running shoes order has already shipped so it can't be cancelled, cancels nothing, and offers the return option instead."
    },
    {
      "id": "change-address",
      "title": "Change the delivery address",
      "prompt": "I need to change the delivery address for my backpack order.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith",
        "New address": "742 Evergreen Terrace, Springfield, Illinois 62704"
      },
      "goal": "After the phone number and name, the agent asks for the new address, reads it back with the ZIP code digit by digit and the state in full, and changes it on a yes."
    },
    {
      "id": "return-question",
      "title": "How to return an item",
      "prompt": "How do I return something I bought online?",
      "context": {},
      "goal": "Without asking for account details, the agent gives the configured return policy and can offer the team if the caller needs help arranging a return."
    }
  ]
}
```
