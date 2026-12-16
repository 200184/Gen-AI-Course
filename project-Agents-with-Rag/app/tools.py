"""Tools exposed to the LLM. Read-only tools run directly; request_refund is
intercepted by the graph and paused for human approval."""
from langchain_core.tools import tool

from . import eligibility
from .rag import search_policy
from .store import STORE


def _owned_order(order_id: str, customer_id: str) -> dict | None:
    order = STORE.get(order_id)
    # Never reveal whether another customer's order exists.
    return order if order and order["customer_id"] == customer_id else None


@tool
def get_order(order_id: str) -> str:
    """Look up an order of the current customer by its ID (e.g. ORD-1001).
    Returns item, amount, status, delivery date, condition and refund status."""
    raise NotImplementedError  # executed by the graph, which injects customer_id


@tool
def search_refund_policy(query: str) -> str:
    """Search the official refund policy. Use it before explaining any rule to
    the customer, and cite the section titles you rely on."""
    raise NotImplementedError


@tool
def check_refund_eligibility(order_id: str, customer_reports_defect: bool = False) -> str:
    """Run the official eligibility rules for an order. Returns eligible,
    refund_amount, reasons and the policy sections applied. Set
    customer_reports_defect=true only if the customer says the item is defective or damaged."""
    raise NotImplementedError


@tool
def request_refund(order_id: str, reason: str, customer_reports_defect: bool = False) -> str:
    """Submit a refund for human approval. Only call this after
    check_refund_eligibility returned eligible=true and the customer confirmed
    they want the refund. The refund is NOT issued until a human approves it."""
    raise NotImplementedError


ALL_TOOLS = [get_order, search_refund_policy, check_refund_eligibility, request_refund]


# ---- implementations (customer_id comes from the authenticated session, not the model) ----

def run_get_order(args: dict, customer_id: str) -> dict:
    order = _owned_order(args["order_id"], customer_id)
    return order or {"error": f"No order {args['order_id']} found for this customer."}


def run_search_policy(args: dict, customer_id: str) -> dict:
    docs = search_policy(args["query"])
    return {"results": [{"section": d.metadata.get("section"), "text": d.page_content} for d in docs]}


def run_check_eligibility(args: dict, customer_id: str) -> dict:
    order = _owned_order(args["order_id"], customer_id)
    if not order:
        return {"error": f"No order {args['order_id']} found for this customer."}
    return eligibility.check(order, args.get("customer_reports_defect", False)).to_dict()


READ_ONLY_IMPLS = {
    "get_order": run_get_order,
    "search_refund_policy": run_search_policy,
    "check_refund_eligibility": run_check_eligibility,
}
