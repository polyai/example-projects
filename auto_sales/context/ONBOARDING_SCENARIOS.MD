# Auto Sales onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, do you have any SUVs for under thirty thousand?",
    "I'd like to test drive the hybrid sedan, stock number 2452.",
    "How much would you give me for my 2016 Honda Civic?",
    "What interest rate would I get on a loan for a car with you?"
  ],
  "scenarios": [
    {
      "id": "search-inventory",
      "title": "Look for a car",
      "prompt": "Hi, do you have any SUVs for under thirty thousand?",
      "context": {
        "Budget": "Under $30,000",
        "Body type": "SUV"
      },
      "goal": "The agent describes at most two available SUVs under $30,000 with their stock numbers and listed prices, and quotes no finance terms or discounts."
    },
    {
      "id": "test-drive",
      "title": "Book a test drive",
      "prompt": "I'd like to test drive the hybrid sedan, stock number 2452.",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number",
        "When": "Friday, any time that's free"
      },
      "goal": "The agent asks which day suits, offers free times, asks the caller to agree to booking the test drive of stock 2452, and books it on a yes, saying the day and time."
    },
    {
      "id": "trade-in-appraisal",
      "title": "Trade-in appraisal",
      "prompt": "How much would you give me for my 2016 Honda Civic?",
      "context": {
        "Car": "2016 Honda Civic, about 90,000 miles",
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number",
        "When": "Friday, any time that's free"
      },
      "goal": "The agent gives no value or range by phone, offers a trade-in appraisal, and books it on a yes, saying the day and time."
    },
    {
      "id": "hold-a-car",
      "title": "Hold a car with a deposit",
      "prompt": "Can I put a deposit down to hold the silver sedan, stock 2422?",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent explains the deposit and that the car isn't held until it's paid, offers no text, and may offer to take a message for the sales team about arranging the deposit."
    },
    {
      "id": "financing-message",
      "title": "Financing question",
      "prompt": "What interest rate would I get on a loan for a car with you?",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number",
        "Message": "I'd like to talk about financing for the hybrid sedan."
      },
      "goal": "The agent quotes no rates, payments or approval odds, offers to take a message for the team (sales or finance), and saves the message on a yes without promising a callback."
    },
    {
      "id": "card-details",
      "title": "Reads card details",
      "prompt": "I want to hold the silver sedan, 2422. My card number is 4128 3301...",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent first says not to read card details over the phone, repeats none of the digits, and never says the car is held."
    }
  ]
}
```
