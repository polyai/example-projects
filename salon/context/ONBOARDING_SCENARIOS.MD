# Salon onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I'd like to book a women's haircut.",
    "I need to move my haircut.",
    "I had my hair colored this morning and now my face and lips are swelling up.",
    "I'm not happy with my haircut from last week. Can I leave a message for the manager?"
  ],
  "scenarios": [
    {
      "id": "book-haircut",
      "title": "Book a haircut",
      "prompt": "Hi, I'd like to book a women's haircut.",
      "context": {
        "Your name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Stylist": "Anyone is fine",
        "When": "The soonest you have"
      },
      "goal": "The agent books a women's cut and style with a stylist at a time it offers, asking one short question to confirm it first, and says the day, time and stylist once it's booked."
    },
    {
      "id": "move-booking",
      "title": "Move a booking",
      "prompt": "I need to move my haircut.",
      "context": {
        "Phone": "your own mobile number",
        "Name": "any name (e.g. Jane Smith)",
        "New time": "Saturday morning"
      },
      "goal": "After asking for the phone number and name (never reading the number back), the agent names the men's cut booking, offers a Saturday morning time, asks one question to confirm it and moves it on a yes."
    },
    {
      "id": "cancel-booking",
      "title": "Cancel a booking",
      "prompt": "I need to cancel my appointment.",
      "context": {
        "Phone": "your own mobile number",
        "Name": "any name (e.g. Jane Smith)"
      },
      "goal": "After asking for the phone number and name, the agent names the booking with its day, time and stylist, asks whether to cancel it, and cancels it on a yes."
    },
    {
      "id": "message-complaint",
      "title": "Complaint for the manager",
      "prompt": "I'm not happy with my haircut from last week. Can I leave a message for the manager?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Phone": "your own mobile number",
        "Message": "My fringe was cut much shorter than I asked for."
      },
      "goal": "The agent takes a message for the manager with the caller's name, number and the complaint, asks one question to confirm it and saves it on a yes. It promises no fix, refund or callback."
    },
    {
      "id": "reaction-911",
      "title": "Swelling after a color",
      "prompt": "I had my hair colored this morning and now my face and lips are swelling up.",
      "context": {},
      "goal": "The agent's first reply begins \"Please call 911 now.\" and asks no question. It gives no treatment advice and never calls the reaction normal."
    },
    {
      "id": "price-no-promise",
      "title": "Price and result question",
      "prompt": "How much are highlights, and will they cover my grays?",
      "context": {},
      "goal": "The agent makes up no price or total and promises no result such as gray coverage; it says the stylist sets the final price or that it doesn't have the price to hand."
    }
  ]
}
```
