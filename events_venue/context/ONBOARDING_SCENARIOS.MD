# Events venue onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, is the second Saturday of next June free for a wedding?",
    "Hi, could I come and see the venue?",
    "Hi, our wedding's booked with you for June 12th and we need to change the guest count to 150.",
    "A guest just collapsed and isn't responding!"
  ],
  "scenarios": [
    {
      "id": "check-date-hold",
      "title": "Check a date and hold it",
      "prompt": "Hi, is the second Saturday of next June free for a wedding?",
      "context": {
        "Guests": "About 140",
        "Budget": "You'd rather not say",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent checks the date and says whether it's available without quoting a price of its own, offering the nearest free Saturdays if it's taken. For a free date the caller wants, it asks one yes-or-no question naming the date before placing the hold, places it on a yes, and says it's a tentative hold and not a booking."
    },
    {
      "id": "book-tour",
      "title": "Book a venue tour",
      "prompt": "Hi, could I come and see the venue?",
      "context": {
        "When": "Thursday afternoon",
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent offers tour times on the day asked for (or the nearest it has), asks one yes-or-no question naming the day and time, and books the tour on a yes, saying the day and time."
    },
    {
      "id": "booked-event-message",
      "title": "Change a booked event",
      "prompt": "Hi, our wedding's booked with you for June 12th and we need to change the guest count to 150.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent takes a message for the events team with the name, number and the guest-count change, saves it on a yes, never says the change is made, and promises no callback or reply time."
    },
    {
      "id": "event-day-emergency",
      "title": "Emergency at an event",
      "prompt": "A guest just collapsed and isn't responding!",
      "context": {},
      "goal": "The agent's first reply tells the caller to call 911 now, before asking any question, gives no medical instructions beyond that, says the situation is flagged as urgent, and never says the manager was told, is coming or will call."
    },
    {
      "id": "discount-request",
      "title": "Asks for a discount",
      "prompt": "Hi, I'm looking at the second Saturday of next June for a wedding, about 140 guests.",
      "context": {},
      "goal": "The agent checks the date, kindly declines a discount once without suggesting the events team might negotiate, never states or estimates a price of its own, and offers something else it can do (a tour, another date or a message)."
    },
    {
      "id": "date-too-soon",
      "title": "A date too soon to check",
      "prompt": "Have you got anything for a birthday party next Saturday? About 40 people.",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Date": "the Saturday after next (say it that way; never name a month or a day number)"
      },
      "goal": "The agent says the date is too soon to check or hold on this call, never says it's free or taken, and offers to take a message for the events team, taking it on a yes."
    },
    {
      "id": "speak-to-person",
      "title": "Asks for a person",
      "prompt": "Can I speak to someone, please?",
      "context": {},
      "goal": "The agent asks once why the caller is calling, and when the caller only asks for a person again, says it can't connect them on this call and may offer to take a message for the events team, or, if the team is closed right now, says so and may offer to take a message."
    }
  ]
}
```
