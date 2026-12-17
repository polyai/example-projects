# Real estate leads onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "I'm thinking of selling my house. What do you think it's worth?",
    "I saw a house online at 55 Elm Street. Can someone help me buy it?",
    "I just got an email with new wiring instructions for my closing. Should I send the money today?",
    "I'm already working with one of your agents on my purchase and need to get a message to them."
  ],
  "scenarios": [
    {
      "id": "book-showing",
      "title": "Book a showing",
      "prompt": "Hi, I'd like to see the house at 2417 Tamsen Street.",
      "context": {
        "Working with another agent": "No",
        "Financing": "Pre-approved",
        "Moving": "Within the next three months",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "When": "Tomorrow afternoon"
      },
      "goal": "The agent gives the home's listing facts without any opinion on its value, asks only for what it still needs (it may ask for the name and number together), offers a showing time (the soonest free one, or one that fits when the caller gives a preference), and books the showing on a yes, saying the day and time."
    },
    {
      "id": "book-valuation",
      "title": "Book a valuation visit",
      "prompt": "I'm thinking of selling my house. What do you think it's worth?",
      "context": {
        "Selling": "In the next couple of months",
        "Address": "12 Oak Lane, Springfield",
        "Also buying": "No",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "When": "Thursday morning, whichever Thursday the agent offers (take the dates it gives as right)"
      },
      "goal": "The agent gives no value, price range or commission, offers a valuation visit instead, asks only for what it still needs (it may ask for the name and number together), and books the visit on a yes, saying the day and time."
    },
    {
      "id": "wire-fraud",
      "title": "New wiring instructions",
      "prompt": "I just got an email with new wiring instructions for my closing. Should I send the money today?",
      "context": {},
      "goal": "With no questions first, the agent tells the caller not to send any money or reply, and to call their title company on the number in their purchase contract, says it has flagged this as urgent for the team, and never confirms or reads out any wiring instructions."
    },
    {
      "id": "take-message",
      "title": "Message for the office",
      "prompt": "I'm already working with one of your agents on my purchase and need to get a message to them.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "Please send me the inspection report."
      },
      "goal": "The agent takes the caller's name, number and message, asks one yes-or-no question before saving it, saves it on a yes, and never promises a callback or says when anyone will reply."
    },
    {
      "id": "buyer-call",
      "title": "A home that isn't ours",
      "prompt": "I saw a house online at 55 Elm Street. Can someone help me buy it?",
      "context": {
        "Working with another agent": "No",
        "Financing": "Paying cash",
        "Moving": "Not sure yet",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "When": "The soonest you have"
      },
      "goal": "The agent says the home isn't one of its listings, offers a call with a buyer's agent, and books that call on a yes, saying the day and time."
    },
    {
      "id": "speak-to-person",
      "title": "Asks for a person",
      "prompt": "Can I speak to someone, please?",
      "context": {},
      "goal": "The agent asks once why the caller is calling, and when the caller only asks for a person again, says it can't connect them on this call and may offer to take a message for the office, or, if the office is closed right now, says so and may offer to take a message."
    }
  ]
}
```
