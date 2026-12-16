"""Deterministic refund rules.

The LLM explains the policy to the customer (grounded by RAG), but the
money decision is made here in code, so a prompt-injected or confused model
can never approve a refund the policy forbids.
"""
from dataclasses import asdict, dataclass, field
from datetime import date

from .config import SUPERVISOR_THRESHOLD, today


@dataclass
class Eligibility:
    eligible: bool
    refund_amount: float
    reasons: list[str] = field(default_factory=list)
    policy_sections: list[str] = field(default_factory=list)
    requires_supervisor: bool = False

    def to_dict(self):
        return asdict(self)


def check(order: dict, customer_reports_defect: bool = False) -> Eligibility:
    reasons, sections = [], []
    defective = order["condition"] == "defective" or customer_reports_defect

    if order["refund_status"] != "none":
        return Eligibility(False, 0.0, [f"Refund already {order['refund_status']}."], ["8. Duplicate refunds"])

    if order["status"] != "delivered" or not order.get("delivered_date"):
        return Eligibility(
            False, 0.0,
            ["Order has not been delivered yet; refuse delivery to get a refund."],
            ["5. Orders not yet delivered"],
        )

    days = (today() - date.fromisoformat(order["delivered_date"])).days

    if defective:
        sections.append("3. Defective items")
        if days > 90:
            reasons.append(f"Defect reported {days} days after delivery (limit 90).")
    else:
        window = 15 if order["category"] == "electronics" else 30
        sections.append("1. Return window")
        if days > window:
            reasons.append(f"Delivered {days} days ago; window for {order['category']} is {window} days.")
        if order["final_sale"]:
            sections.append("4. Final sale items")
            reasons.append("Item is final sale and not defective.")
        if order["condition"] not in ("unopened", "unused"):
            sections.append("2. Item condition")
            reasons.append(f"Item condition is '{order['condition']}' and not defective.")

    eligible = not reasons
    amount = round(order["amount"], 2) if eligible else 0.0
    if eligible:
        reasons.append(f"Within policy ({days} days since delivery).")
    return Eligibility(eligible, amount, reasons, sections, eligible and amount > SUPERVISOR_THRESHOLD)
