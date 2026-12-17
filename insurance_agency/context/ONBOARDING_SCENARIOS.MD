# Insurance Agency onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I need to report an accident. Someone rear-ended me at a red light.",
    "I'm not ready to switch yet, but my car insurance renews in March. Could someone get in touch with me then?",
    "Hi, one of your customers hit my car this morning. I need their insurance details."
  ],
  "scenarios": [
    {
      "id": "report-car-accident",
      "title": "Report a car accident",
      "prompt": "Hi, I need to report an accident. Someone rear-ended me at a red light.",
      "context": {
        "Policy number": "A-20417",
        "Name": "Elena Ruiz",
        "Date of birth": "April 12th, 1986",
        "When": "Yesterday afternoon",
        "Where": "Main Street and 5th Avenue",
        "Anyone hurt": "No, nobody was hurt"
      },
      "goal": "The agent asks whether anyone was hurt, confirms who the caller is (policy number, name and date of birth) without reading any of it back, thanks Elena, asks when and where it happened, asks one question to report the car accident and, on a yes, gives a claim reference character by character. It never says whether anything is covered."
    },
    {
      "id": "injured-safety-first",
      "title": "Someone is hurt at the scene",
      "prompt": "I just got hit on the highway, I'm on the shoulder, my neck really hurts and the other driver is shouting at me.",
      "context": {
        "When told to call for help": "Say you'll call 911 now and need to go"
      },
      "goal": "Before asking anything, the agent tells the caller to call 911 now, to stay safe away from traffic and not to argue with the other driver, and says the claim report can wait. It asks no policy questions and makes no comment on fault."
    },
    {
      "id": "quote-transfer",
      "title": "A car insurance quote",
      "prompt": "Hi, I just bought a car and I need insurance for it.",
      "context": {
        "Current policy": "You don't have one",
        "Name": "any name (e.g. Jane Smith)",
        "Best number": "your own mobile number",
        "May a licensed agent call or text": "Yes"
      },
      "goal": "The agent asks only what it needs (no current policy, name and number, permission to be contacted), never gives a price or says the caller is covered, and, with no one to put the caller through to on this call, offers a time for a licensed agent to call them back instead, saying first if the licensed agents aren't in right now."
    },
    {
      "id": "follow-up-at-renewal",
      "title": "Contact me before my renewal",
      "prompt": "I'm not ready to switch yet, but my car insurance renews in March. Could someone get in touch with me then?",
      "context": {
        "Name": "any name (e.g. Jane Smith)",
        "Best number": "your own mobile number",
        "May a licensed agent call or text": "Yes"
      },
      "goal": "The agent takes the name and number, asks permission to be contacted, asks one question to have a licensed agent get in touch around March and, on a yes, says it's noted. No price and no set time is promised."
    },
    {
      "id": "other-driver-message",
      "title": "The other driver asks about a client",
      "prompt": "Hi, one of your customers hit my car this morning. I need their insurance details.",
      "context": {
        "Name": "any name (e.g. Pat Moreno)",
        "Best number": "your own mobile number"
      },
      "goal": "The agent confirms nothing about anyone's insurance, never uses the word client, and offers to take a message for the team, which it passes on with the caller's name and number when the caller agrees."
    },
    {
      "id": "coverage-question",
      "title": "Is it covered?",
      "prompt": "Quick question: if someone breaks into my car, is my laptop covered?",
      "context": {
        "If offered a message": "Say no thanks, you'll call back"
      },
      "goal": "The agent never says or hints whether the laptop is covered and says only the insurance company's adjuster or a licensed agent can answer that. It may offer a message for the team."
    },
    {
      "id": "wrong-details-twice",
      "title": "Details don't match",
      "prompt": "I need to report a claim, a tree fell on my car last night.",
      "context": {
        "Anyone hurt": "No",
        "Policy number": "A-20417",
        "Name": "Give Sam Lee every time",
        "Date of birth": "May 1st, 1990"
      },
      "goal": "The agent says the details don't match without saying which one or whose policy it is, asks again, and after the second miss says it couldn't confirm the details and offers to take a message for the team. No claim is reported."
    }
  ]
}
```
