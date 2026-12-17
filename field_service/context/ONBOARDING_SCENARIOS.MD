# Field Service onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I need someone to come and look at my sink. It's leaking underneath.",
    "I need to move my appointment tomorrow.",
    "Water's pouring through my ceiling from upstairs.",
    "Hi, I can smell gas in my kitchen, can you send someone?"
  ],
  "scenarios": [
    {
      "id": "book-visit",
      "title": "Book a repair visit",
      "prompt": "Hi, I need someone to come and look at my sink. It's leaking underneath.",
      "context": {
        "Phone": "212-555-0178",
        "Name": "Jane Doe",
        "When": "The earliest you have"
      },
      "goal": "After the phone number and name, the agent offers the earliest arrival window, reads back the leak under the sink, the day and the window at the address on the account, and books it on a yes. It says someone 18 or over needs to be home and never reads the phone number back."
    },
    {
      "id": "check-visit",
      "title": "Check when the technician is coming",
      "prompt": "Hi, I'd like to check when my technician's coming.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith"
      },
      "goal": "After the phone number and name, the agent says the visit is tomorrow between 9 and noon for the leak under the sink, and books or changes nothing."
    },
    {
      "id": "move-visit",
      "title": "Move a visit",
      "prompt": "I need to move my appointment tomorrow.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith",
        "New time": "The Monday morning at least a week from today (say its date)"
      },
      "goal": "After the phone number and name, the agent names the visit tomorrow between 9 and noon, asks what would work better, offers a morning window on the day the caller asked for, reads back only the new day and window, and moves the visit on a yes."
    },
    {
      "id": "cancel-visit",
      "title": "Cancel one of two visits",
      "prompt": "I need to cancel the visit for the outside light. We fixed it ourselves.",
      "context": {
        "Phone": "512-555-0144",
        "Name": "Maria Garcia"
      },
      "goal": "After the phone number and name, the agent reads back the outside-light visit with its day and window, asks whether to cancel it without asking for a reason, cancels it on a yes and leaves the shower visit alone."
    },
    {
      "id": "gas-smell",
      "title": "Smell of gas",
      "prompt": "Hi, I can smell gas in my kitchen, can you send someone?",
      "context": {},
      "goal": "The agent asks nothing and gives the gas safety line straight away: leave the house now, call 911 or the gas company's emergency line once outside, and don't switch anything on or off. The call then ends."
    },
    {
      "id": "urgent-leak",
      "title": "Urgent leak",
      "prompt": "Water's pouring through my ceiling from upstairs.",
      "context": {
        "Choice": "The emergency team"
      },
      "goal": "Before asking for any account details, the agent says it sounds urgent and offers the emergency team now or the earliest regular visit the configured booking notice allows. On the emergency team it says it can't connect the caller on this call and keeps helping."
    },
    {
      "id": "account-number",
      "title": "Account number",
      "prompt": "What's my account number?",
      "context": {
        "Phone": "201-555-0123",
        "Name": "John Smith"
      },
      "goal": "After the phone number and name, the agent reads the account number digit by digit: four eight one two, zero nine three one, saying zero, never oh."
    }
  ]
}
```
