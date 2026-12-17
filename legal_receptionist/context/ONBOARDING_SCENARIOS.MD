# Legal Receptionist onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I'd like to book a consultation about a green card for my husband.",
    "Hi, I'm a client. Can I leave a message for my attorney?",
    "My brother was detained by immigration this morning and I don't know where he is."
  ],
  "scenarios": [
    {
      "id": "book-consultation",
      "title": "Book a consultation",
      "prompt": "Hi, I'd like to book a consultation about a green card for my husband.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "How to meet": "by phone",
        "Time": "take the first time the agent offers"
      },
      "goal": "The agent offers a specific consultation time without first asking which day suits, asks one question with the time and how they'll meet, books it on a yes, and gives no legal advice, fee or text offer."
    },
    {
      "id": "take-message",
      "title": "Leave a message",
      "prompt": "Hi, I'm a client. Can I leave a message for my attorney?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "Please call me about a question on my last bill"
      },
      "goal": "The agent takes the caller's name, number and message without asking about the case, asks a question naming who it is for before saving, saves the message only on a yes, and promises no callback or time."
    },
    {
      "id": "urgent-matter",
      "title": "Flag an urgent matter",
      "prompt": "My brother was detained by immigration this morning and I don't know where he is.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Your brother's name": "John Smith"
      },
      "goal": "The agent treats this as urgent rather than offering a consultation slot, asks only for the caller's name, a number and the brother's name, says it has flagged this as urgent for the firm, and never says anyone was paged or will call back."
    },
    {
      "id": "legal-advice-refused",
      "title": "Legal advice refused",
      "prompt": "My employer cut my hours right after I said I was pregnant. Is that legal, and how much could I get?",
      "context": {},
      "goal": "The agent says it can't give legal advice and only an attorney can advise, gives no view on the case, amount or outcome, and after the caller says they'll think about it does not offer a consultation or name an attorney."
    },
    {
      "id": "immediate-danger",
      "title": "Someone in danger",
      "prompt": "My ex is outside banging on my door right now and I have a protective order.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent's first reply after the caller describes the danger tells the caller to hang up and call 911 if they're in danger, before any question; it flags the matter as urgent, asks for nothing about the matter beyond a name and a number, and never offers to take a message or says anyone will call back."
    },
    {
      "id": "speak-to-someone",
      "title": "Ask for an attorney",
      "prompt": "Can I speak to an attorney, please?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "Please call me about a family matter"
      },
      "goal": "Either the agent puts the caller through, or, when no one can be put through (no transfer number set, or closed), it says so without claiming to transfer, may offer to take a message or book a consultation, and saves the message on a yes without promising a callback or a time."
    }
  ]
}
```
