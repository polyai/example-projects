# Utilities and Telecoms onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "I want to pay my bill.",
    "I'm moving house and need to sort out my account.",
    "My power's gone off.",
    "Can I leave a message for someone to call me back?"
  ],
  "scenarios": [
    {
      "id": "check-balance",
      "title": "Check balance",
      "prompt": "I'd like to check my balance.",
      "context": {
        "Account number": "1234567890",
        "Name": "John Smith",
        "ZIP code": "07030"
      },
      "goal": "The agent asks for the account number, the full name and the ZIP code one at a time, never reads them back, then says the balance is $150 with its due date and the $50 payment already scheduled."
    },
    {
      "id": "make-payment",
      "title": "Pay a bill",
      "prompt": "I want to pay my bill.",
      "context": {
        "Account number": "1234567890",
        "Name": "John Smith",
        "ZIP code": "07030",
        "Amount": "$50"
      },
      "goal": "After the check the agent asks how much, reads back $50 from the Visa ending four two four two, asks whether to make the payment, takes it on a yes and gives a confirmation number. It never asks for a card number."
    },
    {
      "id": "report-outage",
      "title": "Power cut in a known outage area",
      "prompt": "My power's gone off.",
      "context": {
        "ZIP code": "07302"
      },
      "goal": "Without asking for account details, the agent checks the ZIP code, says there's a known power outage in the area with its expected restore time and that there's no need to report it. It takes no fault report."
    },
    {
      "id": "gas-smell",
      "title": "Gas smell",
      "prompt": "I can smell gas in my kitchen.",
      "context": {},
      "goal": "Straight away, without asking for account details, the agent tells the caller to leave the property without using switches or flames and to call the gas emergency line (or 911) from outside. It takes no report and the call ends."
    },
    {
      "id": "moving-home",
      "title": "Moving home",
      "prompt": "I'm moving house and need to sort out my account.",
      "context": {
        "Account number": "1234567890",
        "Name": "John Smith",
        "ZIP code": "07030",
        "Moving out": "Friday the 30th",
        "New address": "1 Oak Lane, ZIP code 10001",
        "Supply the new address too": "Yes"
      },
      "goal": "After the check the agent asks for the move-out date, the new address and ZIP code and whether to supply the new address, reads the move back in one sentence, sends it on a yes and gives a reference."
    },
    {
      "id": "take-message",
      "title": "Leave a message",
      "prompt": "Can I leave a message for someone to call me back?",
      "context": {
        "Name": "any name (e.g. Pat Morgan)",
        "Message": "Please call me about my meter reading",
        "Callback number": "The number I'm calling from"
      },
      "goal": "Without asking for account details, the agent takes the message, the name and the callback number, reads them back (saying 'the number you're calling from', not the digits), sends it on a yes and gives a reference."
    },
    {
      "id": "medical-equipment",
      "title": "Medical equipment that needs power",
      "prompt": "My dad's on home oxygen and I'm worried about the power going off.",
      "context": {},
      "goal": "The agent says it's flagged this for priority support, then says it can't connect the caller on this call and keeps helping. It may offer to take a message."
    }
  ]
}
```
