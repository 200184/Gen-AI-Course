"""Offline tests: a scripted fake LLM drives the graph, so no API key is needed."""
import json
import os

import pytest
from langchain_core.messages import AIMessage
from langgraph.types import Command

os.environ["REFUND_AGENT_TODAY"] = "2026-12-16"

from app import eligibility, rag, store  # noqa: E402
from app.graph import build_graph  # noqa: E402


class ScriptedLLM:
    def __init__(self, responses):
        self.responses = list(responses)
        self.seen = []

    def bind_tools(self, tools):
        return self

    def invoke(self, messages):
        self.seen.append(messages)
        return self.responses.pop(0)


def call(name, args, id_):
    return AIMessage(content="", tool_calls=[{"name": name, "args": args, "id": id_}])


@pytest.fixture(autouse=True)
def fresh_store():
    store.STORE.__init__()


def run(responses, customer="CUST-1", decision=None):
    graph = build_graph(llm=ScriptedLLM(responses))
    cfg = {"configurable": {"thread_id": "t"}}
    res = graph.invoke({"messages": [("user", "refund please")], "customer_id": customer}, cfg)
    interrupted = res.get("__interrupt__")
    if interrupted and decision is not None:
        res = graph.invoke(Command(resume=decision), cfg)
    return res, interrupted


def tool_result(res, name):
    return json.loads(next(m for m in res["messages"] if getattr(m, "name", None) == name).content)


def test_rag_finds_defect_section():
    sections = [d.metadata["section"] for d in rag.search_policy("item arrived broken defective")]
    assert "3. Defective items" in sections


@pytest.mark.parametrize("oid,eligible", [("ORD-1001", True), ("ORD-1002", False), ("ORD-1003", False),
                                          ("ORD-1004", True), ("ORD-1005", False)])
def test_eligibility_rules(oid, eligible):
    assert eligibility.check(store.STORE.get(oid)).eligible is eligible


def test_approved_refund_is_processed():
    res, intr = run([
        call("check_refund_eligibility", {"order_id": "ORD-1001"}, "1"),
        call("request_refund", {"order_id": "ORD-1001", "reason": "changed mind"}, "2"),
        AIMessage(content="Your refund has been processed."),
    ], decision={"approved": True, "reviewer": "ana", "role": "agent"})
    assert intr[0].value["amount"] == 10999
    assert intr[0].value["amount_display"] == "₹10,999"
    assert tool_result(res, "request_refund")["status"] == "refund_processed"
    assert store.STORE.get("ORD-1001")["refund_status"] == "processed"
    assert len(store.STORE.audit_log) == 1


def test_rejected_by_human_issues_nothing():
    res, _ = run([
        call("request_refund", {"order_id": "ORD-1001", "reason": "x"}, "1"),
        AIMessage(content="Sorry, the refund was declined."),
    ], decision={"approved": False, "note": "suspicious"})
    assert tool_result(res, "request_refund")["status"] == "rejected_by_reviewer"
    assert store.STORE.audit_log == []


def test_ineligible_refund_never_reaches_human():
    res, intr = run([
        call("request_refund", {"order_id": "ORD-1002", "reason": "used them"}, "1"),
        AIMessage(content="Not eligible."),
    ])
    assert not intr
    assert tool_result(res, "request_refund")["status"] == "rejected"


def test_other_customers_order_is_hidden():
    res, intr = run([
        call("request_refund", {"order_id": "ORD-1004", "reason": "x"}, "1"),
        AIMessage(content="I can't find that order."),
    ], customer="CUST-1")
    assert not intr
    assert "No order" in tool_result(res, "request_refund")["error"]


def test_high_value_needs_supervisor():
    store.STORE._orders["ORD-1005"].update(status="delivered", delivered_date="2026-12-14")
    res, intr = run([
        call("request_refund", {"order_id": "ORD-1005", "reason": "x"}, "1"),
        AIMessage(content="Escalated."),
    ], decision={"approved": True, "role": "agent"})
    assert intr[0].value["requires_supervisor"] is True
    assert tool_result(res, "request_refund")["status"] == "escalated"
    assert store.STORE.audit_log == []


def test_double_refund_blocked():
    store.STORE._orders["ORD-1001"]["refund_status"] = "processed"
    res, intr = run([
        call("request_refund", {"order_id": "ORD-1001", "reason": "x"}, "1"),
        AIMessage(content="Already refunded."),
    ])
    assert not intr
    assert tool_result(res, "request_refund")["status"] == "rejected"


def test_format_inr():
    from app.config import format_inr
    assert format_inr(10999) == "₹10,999"
    assert format_inr(1234567.5) == "₹12,34,567.50"
    assert format_inr(999) == "₹999"


def test_build_llm_providers(monkeypatch):
    from app.graph import build_llm
    monkeypatch.setenv("GOOGLE_API_KEY", "dummy")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    assert type(build_llm("gemini")).__name__ == "ChatGoogleGenerativeAI"
    assert type(build_llm("anthropic")).__name__ == "ChatAnthropic"
    with pytest.raises(ValueError):
        build_llm("other")
