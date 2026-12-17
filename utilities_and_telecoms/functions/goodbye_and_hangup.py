from _gen import *  # <AUTO GENERATED>


def goodbye(conv) -> str:
    if conv.state.paid_this_call:
        return "Thanks for calling, and thanks for your payment. Have a good day!"
    company = (
        (getattr(conv.variant, "site_name", "") or "").strip() if conv.variant else ""
    )
    return (
        f"Thanks for calling {company}. Have a good day!"
        if company
        else "Thanks for calling. Have a good day!"
    )


@func_description("Say goodbye/end only after caller says nothing else is needed.")
def goodbye_and_hangup(conv: Conversation):
    return {"utterance": goodbye(conv), "hangup": True}
