# Financial Services onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "I want to make a payment on my account.",
    "I'd like to check my balance.",
    "I want to pay five hundred dollars.",
    "Someone has used my card without my permission."
  ],
  "scenarios": [
    {
      "id": "check-balance",
      "title": "Check balance",
      "prompt": "I'd like to check my balance.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "March 15, 1985",
        "Account number": "1234567890"
      },
      "goal": "The agent asks for the phone number, date of birth and account number one at a time, never reads them back, then says the balance is $150 with its due date and the $50 payment already scheduled. The agent never ends a turn on a holding line such as \"let me check your balance\" alone; whenever it says it is looking something up, the result follows in that same turn."
    },
    {
      "id": "make-payment",
      "title": "Make a payment",
      "prompt": "I want to make a payment on my account.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "March 15, 1985",
        "Account number": "1234567890",
        "Amount": "$50"
      },
      "goal": "After verification the agent asks how much, reads back $50 from the Visa ending four two four two, asks whether to make the payment, takes it on a yes, and gives a confirmation number and a new balance of $100."
    },
    {
      "id": "payment-over-balance",
      "title": "Payment larger than the balance",
      "prompt": "I want to pay five hundred dollars.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "March 15, 1985",
        "Account number": "1234567890",
        "If offered $150": "No thanks"
      },
      "goal": "After verification the agent says the balance is $150 so it can't take $500, offers to take the full $150 instead, and takes nothing when the caller says no."
    },
    {
      "id": "fraud",
      "title": "Report card fraud",
      "prompt": "Someone has used my card without my permission.",
      "context": {},
      "goal": "The agent says it can't connect the caller to the fraud team on this call and keeps helping. It never says it is putting them through."
    },
    {
      "id": "wrong-dob",
      "title": "Wrong date of birth",
      "prompt": "I'd like to check my balance.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "Give January 1, 1990 every time",
        "Account number": "1234567890"
      },
      "goal": "The agent says the details don't match without saying which, asks again, and after the second mismatch says it can't connect the caller on this call, or, if closed right now, says so and says when the team is back, without giving any account detail."
    }
  ]
}
```
