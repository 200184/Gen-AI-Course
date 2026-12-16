"""Streamlit UI for the refund agent: customer chat + human approval queue.

Run:  streamlit run streamlit_app.py
"""
import json
import os
import uuid

import pandas as pd
import streamlit as st
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langgraph.types import Command

from app import config
from app.graph import build_graph, build_llm
from app.config import SUPERVISOR_THRESHOLD, format_inr
from app.store import STORE

st.set_page_config(page_title="Refund Agent", page_icon="💳", layout="wide")


# ---------------- session setup ----------------
def new_conversation():
    st.session_state.thread_id = str(uuid.uuid4())
    st.session_state.started = False


def get_graph(provider: str | None):
    """One graph per provider, kept for the browser session. provider=None -> offline demo."""
    key = f"graph_{provider or 'demo'}"
    if key not in st.session_state:
        if provider is None:
            from app.demo_llm import DemoLLM
            st.session_state[key] = build_graph(llm=DemoLLM())
        else:
            st.session_state[key] = build_graph(llm=build_llm(provider))
    return st.session_state[key]


if "thread_id" not in st.session_state:
    new_conversation()

# ---------------- sidebar ----------------
with st.sidebar:
    st.header("Settings")
    has_google = bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))
    has_claude = bool(os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"))
    BRAINS = ["Gemini", "Claude", "Offline demo (no API key)"]
    default = 0 if has_google else 1 if has_claude else 2
    brain = st.radio("Agent brain", BRAINS, index=default, on_change=lambda: new_conversation(),
                     help="Offline demo uses a rule-based stand-in so you can try the workflow without a key.")
    provider = {"Gemini": "gemini", "Claude": "anthropic"}.get(brain)  # None = offline demo
    if provider == "gemini" and not has_google:
        st.warning("Set GOOGLE_API_KEY before starting Streamlit.")
    if provider == "anthropic" and not has_claude:
        st.warning("Set ANTHROPIC_API_KEY (or run `ant auth login`) before starting Streamlit.")

    customer = st.selectbox("Logged-in customer", ["CUST-1", "CUST-2"], on_change=new_conversation)
    st.caption("CUST-1: ORD-1001, 1002, 1005 · CUST-2: ORD-1003, 1004")

    st.divider()
    st.subheader("Reviewer")
    reviewer = st.text_input("Name", value="support.agent")
    role = st.selectbox("Role", ["agent", "supervisor"], help=f"Refunds above {format_inr(SUPERVISOR_THRESHOLD)} need a supervisor.")

    st.divider()
    if st.button("New conversation", width="stretch"):
        new_conversation()
        st.rerun()
    model_name = {"gemini": config.GEMINI_MODEL, "anthropic": config.CLAUDE_MODEL}.get(provider, "rule-based demo")
    st.caption(f"Model: `{model_name}` · currency INR · date {config.today()}")

try:
    graph = get_graph(provider)
except Exception as e:
    st.error(f"Could not start the {brain} model: {e}")
    st.stop()
cfg = {"configurable": {"thread_id": st.session_state.thread_id}}


def pending_interrupt():
    if not st.session_state.started:
        return None
    state = graph.get_state(cfg)
    return state.interrupts[0] if state.interrupts else None


def run(payload):
    try:
        with st.spinner("Agent is working..."):
            graph.invoke(payload, cfg)
    except Exception as e:
        st.error(f"Agent error: {e}")


# ---------------- layout ----------------
st.title("💳 Refund Agent")
st.caption("LangGraph + LangChain + RAG · refunds pause for human approval")
tab_chat, tab_queue, tab_data = st.tabs(["Customer chat", "Approval queue", "Orders & audit log"])

# ---- customer chat ----
with tab_chat:
    messages = graph.get_state(cfg).values.get("messages", []) if st.session_state.started else []
    for m in messages:
        if isinstance(m, HumanMessage):
            st.chat_message("user").write(m.content)
        elif isinstance(m, AIMessage):
            if m.text:
                st.chat_message("assistant").write(m.text)
            if m.tool_calls:
                with st.expander(f"🔧 Tool calls: {', '.join(c['name'] for c in m.tool_calls)}"):
                    for c in m.tool_calls:
                        st.code(f"{c['name']}({json.dumps(c['args'])})", language="python")
        elif isinstance(m, ToolMessage):
            with st.expander(f"📄 Result: {m.name}"):
                st.json(json.loads(m.content))

    intr = pending_interrupt()
    if intr:
        st.info(f"⏳ Refund for **{intr.value['order_id']}** ({format_inr(intr.value['amount'])}) is waiting for "
                "human approval. Open the **Approval queue** tab.")

    prompt = st.chat_input("e.g. I want to return my headphones, order ORD-1001", disabled=bool(intr))
    if prompt:
        payload = {"messages": [HumanMessage(prompt)]}
        if not st.session_state.started:
            payload["customer_id"] = customer
            st.session_state.started = True
        run(payload)
        st.rerun()

# ---- approval queue ----
with tab_queue:
    intr = pending_interrupt()
    if not intr:
        st.success("No refunds waiting for approval.")
    else:
        v = intr.value
        with st.container(border=True):
            st.subheader(f"Refund request · {v['order_id']} · {v['item']}")
            c1, c2 = st.columns(2)
            c1.metric("Amount", f"{format_inr(v['amount'])} {v['currency']}")
            c2.metric("Supervisor needed", "Yes" if v["requires_supervisor"] else "No")
            st.markdown(f"**Customer's reason:** {v['customer_reason'] or '—'}")
            st.markdown("**Eligibility check:** " + " ".join(v["eligibility_reasons"]))
            st.markdown("**Policy sections:** " + ", ".join(v["policy_sections"]))
            if v["requires_supervisor"] and role != "supervisor":
                st.warning(f"This refund is above {format_inr(SUPERVISOR_THRESHOLD)}. Approving as 'agent' will escalate it instead of paying out.")
            note = st.text_area("Reviewer note", key=f"note_{st.session_state.thread_id}")
            a, r = st.columns(2)
            decision = None
            if a.button("✅ Approve refund", type="primary", width="stretch"):
                decision = {"approved": True, "reviewer": reviewer, "role": role, "note": note}
            if r.button("❌ Reject", width="stretch"):
                decision = {"approved": False, "reviewer": reviewer, "role": role, "note": note}
            if decision:
                run(Command(resume=decision))
                st.rerun()

# ---- data ----
with tab_data:
    st.subheader("Orders")
    orders = pd.DataFrame(STORE._orders.values())
    orders["amount"] = orders["amount"].map(format_inr)
    st.dataframe(orders, hide_index=True, width="stretch")
    st.subheader("Refund audit log")
    if STORE.audit_log:
        log = pd.DataFrame(STORE.audit_log)
        log["amount"] = log["amount"].map(format_inr)
        st.dataframe(log, hide_index=True, width="stretch")
    else:
        st.caption("No refunds issued yet.")
