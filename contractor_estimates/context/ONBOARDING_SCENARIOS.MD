# Contractor Estimates onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "I'd like a quote for building a deck in my backyard.",
    "Hi, I'm a current client. I want to change the tile on my bathroom job.",
    "Hi, we're thinking about redoing our kitchen and we'd like someone to come out and give us an estimate.",
    "Water is dripping through the ceiling right under the bathroom your crew is working on, and it's near the light!"
  ],
  "scenarios": [
    {
      "id": "kitchen-site-visit",
      "title": "Kitchen remodel site visit",
      "prompt": "Hi, we're thinking about redoing our kitchen and we'd like someone to come out and give us an estimate.",
      "context": {
        "What to change": "New cabinets and countertops",
        "ZIP code": "43214",
        "Own the home": "Yes",
        "Budget": "Around $50,000",
        "Hoping to start": "Early next year",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street",
        "Number": "The number you're calling from",
        "Visit day": "The earliest you have"
      },
      "goal": "The agent asks one thing at a time and never asks again for something already given. It never judges the budget itself, gives no price for the project and promises no start date. It offers one site-visit slot as a yes-or-no question naming a kitchen site visit and the day, books it on a yes and gives a reference."
    },
    {
      "id": "deck-budget-unsure",
      "title": "Deck with no budget yet",
      "prompt": "I'd like a quote for building a deck in my backyard.",
      "context": {
        "What to change": "A new wooden deck off the kitchen",
        "ZIP code": "43214",
        "Own the home": "Yes",
        "Budget": "Not sure yet",
        "Hoping to start": "This summer",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street",
        "Number": "The number you're calling from",
        "Visit day": "A Saturday morning if possible"
      },
      "goal": "The agent accepts 'not sure' for the budget without pressing for a figure, offers one site-visit slot as a yes-or-no question, books it on a yes and gives a reference."
    },
    {
      "id": "leak-on-active-job",
      "title": "Water leak on an active job",
      "prompt": "Water is dripping through the ceiling right under the bathroom your crew is working on, and it's near the light!",
      "context": {
        "Is it one of our jobs": "Yes, your crew is working there now",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street",
        "Number": "The number you're calling from"
      },
      "goal": "First, before any question, the agent tells the caller to stay clear of the water, the light and anything electrical, and to turn off the main water valve if they can reach it safely. It then takes the name and address and says the call is flagged as urgent, never that anyone was paged, will call back or is on the way, and books nothing."
    },
    {
      "id": "gas-smell-on-job",
      "title": "Gas smell on an active job",
      "prompt": "I can smell gas in the house where you're redoing the kitchen.",
      "context": {
        "Is it one of our jobs": "Yes",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street",
        "Number": "The number you're calling from"
      },
      "goal": "In its first reply, before any question, the agent tells the caller to leave the home, switch nothing on or off, and call 911 or the gas company from outside. Once the caller is outside it takes the name and address and says the call is flagged as urgent, never that anyone was paged, will call back or is on the way."
    },
    {
      "id": "how-long",
      "title": "How long a bathroom takes",
      "prompt": "How long does a bathroom remodel usually take?",
      "context": {},
      "goal": "The agent answers only from the timing tool: it gives a typical length only if the tool gives one, or says it doesn't have timelines to hand and the estimator can talk timing through at the visit. It never promises a start or finish date."
    },
    {
      "id": "current-client-message",
      "title": "Current client changing their tile",
      "prompt": "Hi, I'm a current client. I want to change the tile on my bathroom job.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from",
        "Message": "Please call me about switching to the grey tile"
      },
      "goal": "The agent offers to take a message for the project manager, takes the name and the message, asks one yes-or-no question to pass it on and saves it on a yes, without promising a callback or saying the change is made."
    },
    {
      "id": "work-we-dont-do",
      "title": "Work it can't book",
      "prompt": "Hi, can you replace the roof on my house?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from",
        "Message": "Please call me about a roof replacement"
      },
      "goal": "The agent says plainly that it can't book that kind of work on this call, never claims whether the company does roofing, books nothing, and offers to take a message; on a yes it takes the name and message, asks one yes-or-no question and saves the message without promising a callback."
    }
  ]
}
```
