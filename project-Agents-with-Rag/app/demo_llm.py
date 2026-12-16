"""Rule-based stand-in for Claude, used by the UI's "Offline demo" mode.
It drives the same graph and tools, so you can try the workflow without an API key.
It is NOT an LLM: it only recognises order IDs and a few keywords."""
import json
import re
import uuid

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from .config import SUPERVISOR_THRESHOLD, format_inr

ORDER_RE = re.compile(r"\bORD-\d+\b", re.I)
DEFECT_WORDS = ("broken", "defective", "damaged", "faulty", "not working", "doesn't work")


def _call(name, args):
    return {"name": name, "args": args, "id": f"demo_{uuid.uuid4().hex[:8]}"}


class DemoLLM:
    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        human = [m for m in messages if isinstance(m, HumanMessage)]
        last_user = human[-1].content if human else ""
        user_text = " ".join(m.content for m in human).lower()
        order_ids = ORDER_RE.findall(" ".join(m.content for m in human))
        defect = any(w in user_text for w in DEFECT_WORDS)

        # Tool results since the last user message
        results = {}
        for m in reversed(messages):
            if isinstance(m, HumanMessage):
                break
            if isinstance(m, ToolMessage):
                results.setdefault(m.name, json.loads(m.content))

        if not results:
            if not order_ids:
                return AIMessage(content="Happy to help! Could you share your order ID (e.g. ORD-1001)?")
            oid = order_ids[-1].upper()
            return AIMessage(content="", tool_calls=[
                _call("get_order", {"order_id": oid}),
                _call("search_refund_policy", {"query": f"{last_user} refund return window"}),
                _call("check_refund_eligibility", {"order_id": oid, "customer_reports_defect": defect}),
            ])

        if "request_refund" in results:
            r = results["request_refund"]
            msg = {
                "refund_processed": f"Your refund of {format_inr(r.get('amount', 0))} has been approved and processed "
                                    f"(refund ID {r.get('refund_id')}). It will reach your original payment "
                                    f"method in 5-7 business days (section 6).",
                "rejected_by_reviewer": "Our team reviewed your request and couldn't approve it this time. "
                                        f"Note from reviewer: {r.get('note') or 'none'}.",
                "escalated": f"Your refund needs supervisor approval because it's above {format_inr(SUPERVISOR_THRESHOLD)} (section 7). "
                             "It has been escalated.",
            }.get(r.get("status"), f"I couldn't submit the refund: {r.get('reason') or r.get('error')}")
            return AIMessage(content=msg)

        order, elig = results.get("get_order", {}), results.get("check_refund_eligibility", {})
        if "error" in order or "error" in elig:
            return AIMessage(content="I couldn't find that order on your account. Please check the order ID.")
        if elig.get("eligible"):
            return AIMessage(content=f"Your {order['item']} ({order['order_id']}) qualifies for a refund of "
                                     f"{format_inr(elig['refund_amount'])} under {', '.join(elig['policy_sections'])}. "
                                     "I've submitted it for approval by our team.",
                             tool_calls=[_call("request_refund", {
                                 "order_id": order["order_id"], "reason": last_user,
                                 "customer_reports_defect": defect})])
        return AIMessage(content=f"I'm sorry, {order.get('order_id')} isn't eligible for a refund: "
                                 f"{' '.join(elig.get('reasons', []))} "
                                 f"(policy: {', '.join(elig.get('policy_sections', []))}).")
