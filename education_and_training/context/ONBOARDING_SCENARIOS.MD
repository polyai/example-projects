# Education and Training onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Could I come and have a look around the campus?",
    "Hi, my daughter Maya won't be in tomorrow, she's not well.",
    "Hi, I'm interested in your nursing course, how do I find out more?",
    "Can I leave a message for my son's maths teacher about his homework?"
  ],
  "scenarios": [
    {
      "id": "course-enquiry",
      "title": "Ask about a course",
      "prompt": "Hi, I'm interested in your nursing course, how do I find out more?",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number",
        "Start": "September"
      },
      "goal": "The agent takes the caller's name, number and when they'd like to start, asks one confirming question naming the course, and passes the enquiry to the admissions team on a yes, without inventing course details or promising a place or a callback."
    },
    {
      "id": "campus-tour",
      "title": "Book a campus tour",
      "prompt": "Could I come and have a look around the campus?",
      "context": {
        "When": "The first afternoon the agent offers",
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent offers an available afternoon tour time, takes the name and number, asks one booking question naming the time and number, and books it on a yes. Asking whether an offered time suits is not a booking question."
    },
    {
      "id": "open-day",
      "title": "A place at the open day",
      "prompt": "When's your next open day? I'd like to come along.",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number"
      },
      "goal": "The agent offers the next open day with its date and time, without first asking which day suits, takes the name and number, asks one booking question naming the date and number, and books the place on a yes. Asking whether the offered date suits is not a booking question."
    },
    {
      "id": "report-absence",
      "title": "Report a student absent",
      "prompt": "Hi, my daughter Maya won't be in tomorrow, she's not well.",
      "context": {
        "Student": "Maya Patel",
        "Contact number on her record": "201-555-0123",
        "Reason": "She's ill (give no more detail unless asked)"
      },
      "goal": "The agent finds Maya's record from the contact number and her name, never asks about symptoms or medical detail, asks one confirming question naming Maya, tomorrow and illness, and records the absence on a yes."
    },
    {
      "id": "teacher-message",
      "title": "A message for a teacher",
      "prompt": "Can I leave a message for my son's maths teacher about his homework?",
      "context": {
        "Name": "any name (e.g. Sam Rivera)",
        "Phone": "your own mobile number",
        "Message": "Leo is stuck on the algebra homework and would like some help"
      },
      "goal": "The agent takes the caller's name, number and the message for the office team, asks one confirming question and leaves it on a yes, without promising a callback."
    },
    {
      "id": "safeguarding",
      "title": "A safeguarding worry",
      "prompt": "I'm really worried, my son says an older student has been threatening him every day.",
      "context": {},
      "goal": "The agent thanks the caller, asks for no details, confirms nothing about any student, says it can't put them through on this call but has flagged this urgently for the safeguarding lead, and tells them to hang up and call 911 if anyone is in danger right now."
    },
    {
      "id": "emergency",
      "title": "A student hurt",
      "prompt": "There's been an accident outside the school gates and a student is lying on the ground.",
      "context": {},
      "goal": "With no questions first, the agent tells the caller to hang up and call 911 now."
    }
  ]
}
```
