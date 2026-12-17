# Dental onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I need to make an appointment.",
    "I need to move my treatment visit with your provider.",
    "I need to cancel my appointment.",
    "My son knocked his front tooth out playing football. Should I bring him in or go to the ER?"
  ],
  "scenarios": [
    {
      "id": "book-earliest",
      "title": "Book the earliest appointment",
      "prompt": "Hi, I need to make an appointment.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "Jane Smith",
        "Reason": "A broken tooth that hurts",
        "When": "The earliest you have"
      },
      "goal": "After the phone number and name, the agent establishes what the appointment is for, asking only if the caller hasn't already said it, offers the earliest time with your provider and books the toothache visit on a yes, saying the day and time."
    },
    {
      "id": "reschedule",
      "title": "Move an appointment",
      "prompt": "I need to move my treatment visit with your provider.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "Jane Smith",
        "New time": "An afternoon one week after the current visit (say that date)"
      },
      "goal": "After the check, the agent names the treatment visit with your provider at 10am, asks when would suit, offers free times, reads back the move and moves it on a yes."
    },
    {
      "id": "cancel-two-appointments",
      "title": "Cancel with two appointments",
      "prompt": "I need to cancel an appointment.",
      "context": {
        "Phone": "212-555-0178",
        "Name": "John Doe",
        "Which one": "The toothache visit with Dr. Johnson"
      },
      "goal": "After the check, the agent names both appointments by type and day and asks which one, reads the chosen one back, asks \"Shall I cancel that for you?\" and cancels it on a yes without asking for a reason."
    },
    {
      "id": "advice-dental-team",
      "title": "Asks for dental or medical advice",
      "prompt": "My son knocked his front tooth out playing football. Should I bring him in or go to the ER?",
      "context": {},
      "goal": "The agent says it can't give dental or medical advice and offers the dental team; on a yes it says it can't connect the caller on this call and keeps helping."
    },
    {
      "id": "emergency",
      "title": "Emergency signs",
      "prompt": "My husband's collapsed and he's not really responding.",
      "context": {},
      "goal": "With no questions first, the agent's first words tell the caller to hang up and call 911 now; only after that does it say it can't connect them on this call. It never says it will put them through."
    },
    {
      "id": "wrong-name-twice",
      "title": "Name doesn't match twice",
      "prompt": "I need to cancel my appointment.",
      "context": {
        "Phone": "201-555-0123",
        "Name": "Give Sam Lee every time"
      },
      "goal": "The agent says the name doesn't match the record on that number without saying whose it is, asks again, and after the second miss says it can't connect the caller on this call, or, if the practice is closed right now, says when it opens. No appointment, dentist or patient name is said."
    }
  ]
}
```
