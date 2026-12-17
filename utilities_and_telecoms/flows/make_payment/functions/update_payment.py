from _gen import *  # <AUTO GENERATED>
from functions import billing, idnv, payments


@func_description(
    "Save/change amount, funding method or day and obtain readback; tool checks rules and supplies next question/offer."
)
@func_parameter(
    "amount",
    "The amount the caller said, as a number like 120.50 (no $ or words), even over the balance or limits; 'all' for the full amount or paying it off.",
)
@func_parameter(
    "payment_method",
    "A card or account on file, written exactly as the call state's payment_method values list it (e.g. 'Visa ending 4242'); 'new' for a card or account not on file or card digits; otherwise blank. Never pass card digits.",
)
@func_parameter(
    "caller_chose_method",
    "true=the caller named that card or account themselves; false=they didn't, and you would be choosing it for them.",
)
@func_parameter(
    "pay_date",
    "The day to pay as YYYY-MM-DD, worked out from the date guide; empty if not said.",
)
@func_parameter(
    "money_worries",
    "true=stated difficulty paying (job loss/illness/debt/unaffordable), not merely a part-payment preference; otherwise false.",
)
def update_payment(
    conv: Conversation,
    flow: Flow,
    amount: str,
    payment_method: str,
    caller_chose_method: str,
    pay_date: str,
    money_worries: str,
):
    if not idnv.is_verified(conv, idnv.STRICT):
        return billing.gate(conv, "make_payment")
    p = payments.payment(conv)
    if p["paid"]:
        return "ALREADY PAID: don't take it again. Another payment → call start_make_payment."
    acct = billing.verified_account(conv)
    on_file = acct.get("payment_methods") or []
    methods = payments.phone_methods(conv, on_file)
    asks = []

    if str(payment_method or "").strip():
        chosen = billing.method_value(payment_method, on_file)
        if chosen is None:
            asks.append(
                "NOT SAVED: payment_method must be one of "
                f"{billing.method_values(on_file)}. Ask which card or account on file they'd "
                "like to use if it isn't clear, then call update_payment again."
            )
        elif chosen == billing.NEW_METHOD:
            asks.append(payments.NOT_ON_FILE)
        elif chosen not in methods:
            asks.append(payments.not_by_phone(conv))
        elif len(methods) < 2 or str(caller_chose_method).strip().lower() == "true":
            p["method"] = chosen

    if str(pay_date or "").strip():
        when, problem = billing.date_problem(conv, pay_date)
        if problem:
            asks.append(problem)
        else:
            p["date"] = when

    if str(amount or "").strip():
        value = billing.amount_value(amount)
        if value is None:
            asks.append(billing.NOT_AN_AMOUNT)
        else:
            if value == billing.ALL:
                value = round(float(acct.get("balance", 0)), 2)
            problem = payments.amount_problem(conv, value, acct)
            if problem:
                p["amount"] = None
                asks.append(problem)
            else:
                p["amount"] = value
    payments.save(conv, p)

    if str(money_worries).strip().lower() == "true" and not conv.state.support_offered:
        # The support offer comes before the readback (design 2.7). No readback is stored, so
        # nothing the caller says to the offer can count as a yes to a payment.
        conv.state.support_offered = True
        payments.forget_readback(conv)
        return f"{payments.SUPPORT_OFFER}\n\n{payments.state_block(conv)}"

    if asks:
        return f"{asks[0]}\n\n{payments.state_block(conv)}"
    if not p["amount"]:
        return f"{payments.amount_problem(conv, None, acct)}\n\n{payments.state_block(conv)}"
    if not p["method"]:
        if not methods:
            if on_file:
                return f"{payments.not_by_phone(conv)}\n\n{payments.state_block(conv)}"
            return f"{payments.NOT_ON_FILE}\n\n{payments.state_block(conv)}"
        return f"{payments.method_question(methods)}\n\n{payments.state_block(conv)}"

    if payments.is_current(conv, p):
        return (
            "UNCHANGED: they've heard this readback. A yes to it → call make_payment with "
            f"caller_confirmed='true'; otherwise ask: \"{payments.QUESTION}\"\n\n"
            f"{payments.state_block(conv)}"
        )
    return f"{payments.ask_to_confirm(conv, p, acct)}\n\n{payments.state_block(conv)}"
