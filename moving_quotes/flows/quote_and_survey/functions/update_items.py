from _gen import *  # <AUTO GENERATED>
from functions import moves


@func_description(
    "Save anything heavy or unusual the caller is moving (a piano, a safe, a pool table, a hot tub), or that there's nothing like that. Call it whenever they say or change it. It works out the range and says what to ask next."
)
@func_parameter(
    "special_items",
    "Every heavy or unusual item, comma-separated, each one of: upright_piano, grand_piano, safe, pool_table, hot_tub, other (anything else heavy or unusual, like a gun safe bolted down or a large sculpture); name an item twice if there are two, e.g. 'safe, safe'. 'none' if nothing like that: everyday furniture and boxes are 'none'.",
)
@func_parameter(
    "hazardous",
    "'true' if the caller mentioned moving fuel, gas cylinders, chemicals or other hazardous materials; otherwise 'false'.",
)
def update_items(conv: Conversation, flow: Flow, special_items: str, hazardous: str):
    req = moves.request(conv)
    if req["booked"] and not req["offer"]:
        return (
            "The survey is already booked; the estimator goes over every item then. Ask if "
            "there's anything else."
        )
    hazard = moves.confirm.is_true(hazardous)
    items = moves.items_from(special_items)
    if items is None and not (hazard and not str(special_items or "").strip()):
        return (
            f"special_items must be 'none' or one or more of: {', '.join(moves.ITEMS)}, "
            "comma-separated. Call update_items again with them."
        )
    if items is not None:
        req["items"] = items
    elif req["items"] is None:
        req["items"] = []
    return moves.offer_next(conv, req, lead=moves.HAZARD_LINE if hazard else "")
