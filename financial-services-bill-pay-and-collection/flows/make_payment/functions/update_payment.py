from _gen import *  # <AUTO GENERATED>
from functions import billing, idnv, payments


@func_description(
    "Save/change amount, funding method or day and obtain readback; tool checks rules and supplies next question/offer."
)
@func_parameter(
    "amount",
    "The amount they said, as a number (50, 275.50), even over the balance or limit; 'all' for the full balance.",
)
@func_parameter(
    "payment_method",
    "The ID of the card or account they chose, from the listed IDs; 'new' for one not on file. Blank if they haven't chosen; never choose for them.",
)
@func_parameter(
    "pay_date",
    "The day they chose, worked out as YYYY-MM-DD (today's date for today); blank if they haven't said.",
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
        matched = billing.match_method(payment_method, on_file)
        if matched is None:
            asks.append(billing.method_problem(payment_method, on_file))
        elif matched == billing.NEW_METHOD:
            asks.append(payments.NOT_ON_FILE)
        elif matched not in methods:
            asks.append(payments.not_by_phone(conv))
        else:
            p["method"] = matched

    if str(pay_date or "").strip():
        when, problem = billing.date_problem(conv, pay_date)
        if problem:
            asks.append(problem)
        else:
            p["date"] = when

    value, problem = billing.parse_amount(amount)
    if problem:
        asks.append(problem)
    elif value is not None:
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
