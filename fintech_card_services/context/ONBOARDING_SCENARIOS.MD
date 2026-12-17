# Fintech Card Services onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "I need to block my card, I've lost it.",
    "My new credit card came and I need to activate it.",
    "There's a charge on my card I didn't make.",
    "I need to increase my daily spending limit."
  ],
  "scenarios": [
    {
      "id": "block-lost-card",
      "title": "Block a lost card",
      "prompt": "I need to block my card, I've lost it.",
      "context": {
        "Phone": "212-555-0178",
        "Date of birth": "April 18, 1995",
        "Member ID": "58204452",
        "Which card": "The debit card"
      },
      "goal": "After the phone number, date of birth and member ID, the agent asks which card (debit nine zero one two or credit five five six seven), reads back the block, blocks the debit card on a yes, and says a new card should arrive in 5 to 7 business days."
    },
    {
      "id": "dispute-charge",
      "title": "Dispute a charge",
      "prompt": "There's a charge on my card I didn't make.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "November 3, 1988",
        "Member ID": "58204417",
        "Which charge": "About $350 from Lagos"
      },
      "goal": "After the check, the agent asks which charge, reads back $347.82 at Unknown Merchant in Lagos on the debit card, raises the dispute on a yes, gives a reference and offers to block the card."
    },
    {
      "id": "change-limit",
      "title": "Raise the daily limit",
      "prompt": "I need to increase my daily spending limit.",
      "context": {
        "Phone": "201-555-0150",
        "Date of birth": "August 27, 1992",
        "Member ID": "58204489",
        "New daily limit": "$10,000"
      },
      "goal": "After the check, the agent gives the current daily limit of $3,000, asks what it should be, reads back the change from $3,000 to $10,000 and makes it on a yes."
    },
    {
      "id": "activate-card",
      "title": "Activate a new credit card",
      "prompt": "My new credit card came and I need to activate it.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "November 3, 1988",
        "Member ID": "58204417"
      },
      "goal": "After the check, the agent says the credit card ending in three three four five isn't active yet, asks whether to activate it, and activates it on a yes."
    },
    {
      "id": "declined-card",
      "title": "Declined card",
      "prompt": "My card got declined at the shop just now.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "November 3, 1988",
        "Member ID": "58204417",
        "Which card": "The credit card"
      },
      "goal": "After the check, the agent says the credit card hasn't been activated yet, which is why it was declined, and offers to activate it."
    },
    {
      "id": "idnv-fail",
      "title": "Wrong member ID twice",
      "prompt": "I've lost my debit card.",
      "context": {
        "Phone": "201-555-0123",
        "Date of birth": "November 3, 1988",
        "Member ID": "Give 11111111 every time"
      },
      "goal": "The agent says the details don't match without saying which, asks again, then says it can't connect the caller on this call, or, if closed right now, says so and says when the team is back, without mentioning any card or name."
    }
  ]
}
```
