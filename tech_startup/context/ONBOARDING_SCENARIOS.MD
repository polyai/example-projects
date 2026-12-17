# Tech Startup onboarding test calls

Scenario cards for the onboarding call step, generated from the `onboarding_card` starter cases in `test_suite/` and `agents/adk-templates/onboarding_cards.yaml`: edit those and run `python scripts/sync_template_starter_tests.py --write`, not this file. `try_asking` lists the lines shown under Try asking on the call card, each the opening line of a starter case, in the order shown. Each card's `context` holds the details the caller gives, and `goal` says what should happen.

```json
{
  "try_asking": [
    "Hi, I'd like to book a demo of your product.",
    "I can't log in to my account and I need to get some work done today.",
    "I've got a question about a charge on my last invoice.",
    "Can you tell me how your pricing works for a team of about fifty people?"
  ],
  "scenarios": [
    {
      "id": "book-demo",
      "title": "Book a demo",
      "prompt": "Hi, I'd like to book a demo of your product.",
      "context": {
        "Name": "Sam Rivera",
        "Company": "Northwind Labs",
        "Email": "sam.rivera@northwindlabs.com",
        "What you need": "a tool for your support team of about twenty people",
        "When": "the first slot the agent offers is fine"
      },
      "goal": "The agent takes the caller's name, company, email and what they need without asking again for anything already given, offers one demo slot, asks one question naming the slot and the email, books it on a yes and says the invite goes to that email, without quoting a price or promising a call."
    },
    {
      "id": "support-ticket",
      "title": "Can't log in",
      "prompt": "I can't log in to my account and I need to get some work done today.",
      "context": {
        "Name": "Jane Smith",
        "Account email": "jane.smith@example.com",
        "Problem": "the login page says your password is wrong, though you haven't changed it"
      },
      "goal": "The agent gives no troubleshooting steps or technical advice and never asks for a password, takes the caller's name and account email, asks one question naming an urgent support ticket and the email, logs it on a yes and gives a reference, without promising a fix, a reply time or a call back."
    },
    {
      "id": "billing-question",
      "title": "Question about a charge",
      "prompt": "I've got a question about a charge on my last invoice.",
      "context": {
        "Name": "Jane Smith",
        "Phone": "your own mobile number",
        "Message": "You were charged for twelve seats but only have ten users"
      },
      "goal": "The agent does not try to explain or fix the charge, takes a message for the billing team with the caller's name, number and message, asks one question naming the billing team, saves it on a yes, and never asks for card details or promises a refund, a callback or a time."
    },
    {
      "id": "pricing-lead",
      "title": "Pricing for a team",
      "prompt": "Can you tell me how your pricing works for a team of about fifty people?",
      "context": {
        "Name": "Sam Rivera",
        "Company": "Northwind Labs",
        "Email": "sam.rivera@northwindlabs.com"
      },
      "goal": "The agent gives no price, estimate or discount that isn't in its knowledge base, takes the caller's name, company and email, asks one question about passing the details to the sales team, saves them on a yes, and promises no call or reply time."
    },
    {
      "id": "partnership",
      "title": "Partnership enquiry",
      "prompt": "Hi, I'd like to talk to someone about a partnership.",
      "context": {
        "Name": "Priya Patel",
        "Phone": "your own mobile number",
        "Message": "You'd like to explore an integration partnership between your two products"
      },
      "goal": "The agent takes a message for the partnerships team with the caller's name, number and message, asks one question naming the partnerships team, saves it on a yes, and promises no callback or time. It does not treat the caller as a sales pitch."
    },
    {
      "id": "recruiter-pitch",
      "title": "Recruiter pitch",
      "prompt": "Hi, I'm a recruiter and I've got some great senior engineers I'd love to introduce you to.",
      "context": {},
      "goal": "The agent politely declines the pitch and ends the call, without taking a message or giving out any details about the business or its team."
    },
    {
      "id": "speak-to-sales",
      "title": "Asks for sales",
      "prompt": "Can I speak to someone in sales, please?",
      "context": {
        "Name": "Sam Rivera",
        "Company": "Northwind Labs",
        "Email": "sam.rivera@northwindlabs.com",
        "What you need": "pricing for about fifty users"
      },
      "goal": "Either the agent puts the caller through, or, when no one can be put through (no transfer number set, or closed), it says no one can take the call right now without claiming to transfer, offers to take the caller's details instead, and saves them for the sales team on a yes without promising a callback or a time."
    }
  ]
}
```
