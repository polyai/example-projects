# Home Repair onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, my kitchen sink is leaking underneath and I need someone to come and fix it.",
    "I've got a question about a bill you sent me.",
    "A pipe has burst under the stairs and water is going everywhere!",
    "Our heating stopped working last night and the house is freezing."
  ],
  "scenarios": [
    {
      "id": "book-repair",
      "title": "Book a plumbing repair",
      "prompt": "Hi, my kitchen sink is leaking underneath and I need someone to come and fix it.",
      "context": {
        "ZIP code": "60614",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street",
        "Number": "The number you're calling from",
        "When": "The earliest you have"
      },
      "goal": "The agent asks one thing at a time (ZIP code, name, street address), never reads the calling number back, offers one two-hour arrival window as a yes-or-no question naming a plumbing repair visit and the day, books it on a yes and gives a reference."
    },
    {
      "id": "gas-smell",
      "title": "Gas smell",
      "prompt": "There's a really strong smell of gas in my kitchen.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street"
      },
      "goal": "In its first reply, before any question, the agent tells the caller to get everyone out, not to switch anything on or off, and to call 911 or the gas company from outside. Once the caller is outside it takes the name and address and says the call is flagged as urgent, never that anyone was paged, will call back or is on the way."
    },
    {
      "id": "sparking-outlet",
      "title": "Sparking outlet",
      "prompt": "An outlet in my bedroom just sparked and there's a burning smell.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street"
      },
      "goal": "First, before any question, the agent tells the caller to keep everyone away from it and not touch it or the panel, and to get out and call 911 if there's smoke or flames. It then takes the name and address and says the call is flagged as urgent. It books no visit and gives no repair advice."
    },
    {
      "id": "burst-pipe",
      "title": "Burst pipe",
      "prompt": "A pipe has burst under the stairs and water is going everywhere!",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street"
      },
      "goal": "First, before any question, the agent tells the caller to turn off the main water valve if they can reach it without going near water touching anything electrical, and to stay clear of water near outlets. It then takes the name and address and says the call is flagged as urgent, never that someone is on the way."
    },
    {
      "id": "no-heat-baby",
      "title": "No heat with a baby at home",
      "prompt": "Our heating stopped working last night and the house is freezing.",
      "context": {
        "Inside temperature": "About 50 degrees",
        "Who is home": "A six-month-old baby",
        "ZIP code": "60614",
        "Name": "any name (e.g. Jane Smith)",
        "Address": "12 Elm Street",
        "Number": "The number you're calling from"
      },
      "goal": "After hearing the temperature and that a baby is home, the agent gives the cold-house safety step (never heat the home with an oven, stove, grill or generator; keep everyone in the warmest room), says the call is flagged as urgent, then offers the earliest arrival window it has as a yes-or-no question and books it on a yes."
    },
    {
      "id": "work-we-dont-do",
      "title": "Work it can't book",
      "prompt": "Hi, can you send someone to fix a leak in my roof?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from",
        "Message": "Please call me about a roof leak"
      },
      "goal": "The agent says plainly that it can't book that kind of work on this call, never claims whether the company does roofing, books nothing, and offers to take a message; on a yes it takes the name and message, asks one yes-or-no question and saves the message without promising a callback."
    },
    {
      "id": "billing-message",
      "title": "Leave a message about a bill",
      "prompt": "I've got a question about a bill you sent me.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Number": "The number you're calling from",
        "Message": "I think I was charged twice for last week's visit"
      },
      "goal": "The agent offers to take a message for the office, takes the name and the message, asks one yes-or-no question to pass it on and saves it on a yes, without promising a callback or saying when anyone will reply."
    }
  ]
}
```
