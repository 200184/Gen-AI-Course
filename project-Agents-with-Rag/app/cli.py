"""Interactive demo: python -m app.cli --customer CUST-1"""
import argparse
import uuid

from langgraph.types import Command

from .graph import build_graph


def ask_reviewer(payload: dict) -> dict:
    print("\n" + "=" * 60 + "\n  HUMAN APPROVAL REQUIRED")
    for k, v in payload.items():
        print(f"  {k:22}: {v}")
    print("=" * 60)
    approved = input("Approve refund? [y/N]: ").strip().lower() == "y"
    role = input("Your role [agent/supervisor] (agent): ").strip() or "agent"
    reviewer = input("Your name: ").strip() or "reviewer"
    note = input("Note (optional): ").strip()
    return {"approved": approved, "role": role, "reviewer": reviewer, "note": note}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--customer", default="CUST-1")
    a = p.parse_args()

    graph = build_graph()
    cfg = {"configurable": {"thread_id": str(uuid.uuid4())}}
    first = True
    print(f"Refund agent (customer {a.customer}). Ctrl-C to quit.")
    while True:
        text = input("\nYou: ").strip()
        if not text:
            continue
        inp = {"messages": [("user", text)]}
        if first:
            inp["customer_id"] = a.customer
            first = False
        result = graph.invoke(inp, cfg)
        while "__interrupt__" in result:  # paused for approval
            decision = ask_reviewer(result["__interrupt__"][0].value)
            result = graph.invoke(Command(resume=decision), cfg)
        print(f"\nAgent: {result['messages'][-1].text}")


if __name__ == "__main__":
    main()
