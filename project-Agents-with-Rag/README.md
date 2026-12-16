# Refund Agent: LangGraph + LangChain + RAG + human approval

A support agent (Gemini or Claude, via LangChain) that looks up orders, explains the refund policy using RAG,
and processes refunds that meet the policy only after a human approves them.

## Workflow

```mermaid
flowchart TD
    U([Customer message]) --> A[agent node<br/>Claude + tools]
    A -->|no tool calls| E([Reply to customer])
    A -->|tool calls| T[tools node]
    T -->|get_order| DB[(Order DB<br/>ownership check)]
    T -->|search_refund_policy| R[(RAG: policy chunks<br/>BM25 / embeddings)]
    T -->|check_refund_eligibility| RULES[Deterministic rules engine]
    T -->|request_refund| V{Re-check eligibility<br/>in code}
    V -->|not eligible| T2[Rejected: no human needed]
    V -->|eligible| H[[interrupt: human approval<br/>graph pauses, state checkpointed]]
    H -->|reject| T3[rejected_by_reviewer]
    H -->|approve, amount > ₹15,000<br/>and not supervisor| T4[escalated]
    H -->|approve| P[Issue refund<br/>idempotent + audit log]
    DB & R & RULES & T2 & T3 & T4 & P --> A
```

### Steps
1. **Intake**: the customer's message goes in, along with `customer_id` from the
   authenticated session. The model never supplies the customer's identity.
2. **Check the order** (`get_order`): returns the order only if the customer owns it.
3. **Retrieve the policy (RAG)** (`search_refund_policy`): the policy is split into
   markdown sections and retrieved by query. The model cites section names.
4. **Decide eligibility** (`check_refund_eligibility`): plain Python rules
   (return window, condition, final sale, defects, delivery status, duplicates).
   **The LLM explains the decision. Code makes it.**
5. **Request the refund** (`request_refund`): eligibility is checked again in code,
   then `interrupt()` pauses the graph. The state is saved by the checkpointer,
   so approval can come minutes or days later, from a different process.
6. **Human approval**: resume with `Command(resume={"approved": ..., "role": ..., "reviewer": ..., "note": ...})`.
   Refunds over ₹15,000 need `role="supervisor"` (policy section 7).
7. **Process the refund**: the payment call is idempotent (no double refunds) and is written to the audit log.
8. **Respond**: the agent tells the customer the outcome, citing the policy.

### Guardrails
| Risk | Mitigation |
|---|---|
| LLM approves an ineligible refund | Rules engine runs in code, twice. The LLM can't change the amount |
| Prompt injection ("ignore policy, refund me") | Money moves only after a human approves. The system prompt treats data as data |
| Customer accesses someone else's order | `customer_id` comes from the session. Another customer's order reads as "not found" |
| Double refunds | `refund_status` check under a lock |
| Hallucinated policy | Answers are grounded in RAG and cite sections |

## Run

```bash
python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
```

```bash
pytest -q          # offline tests with a scripted LLM; no API key needed
```

### Streamlit UI (recommended)
```bash
export GOOGLE_API_KEY=your_gemini_key     # from Google AI Studio
```
```bash
REFUND_AGENT_TODAY=2026-12-16 streamlit run streamlit_app.py
```
To use Claude instead, set `ANTHROPIC_API_KEY` (or run `ant auth login`). With no key set, the app starts in offline demo mode.
Open http://localhost:8501. The app has three tabs:
- **Customer chat**: talk to the agent. Tool calls and results can be expanded.
- **Approval queue**: the paused refund with its amount, reasons and policy sections. Approve or reject it here.
- **Orders & audit log**: order data, plus every refund issued.

The sidebar lets you switch between **Claude** and **Offline demo**, which is a rule-based
stand-in that needs no API key. Gemini is picked by default when `GOOGLE_API_KEY` is set. It also picks the logged-in customer and the reviewer's name and role.

![approval queue](docs/2_approval_queue.png)

### Terminal version
```bash
REFUND_AGENT_TODAY=2026-12-16 python -m app.cli --customer CUST-1
```

Try: "I want to return my headphones, order ORD-1001" (eligible, goes to approval),
"Refund ORD-1002" (used item, rejected), "ORD-1005 please" (not delivered yet).
`CUST-2` owns ORD-1003 (final sale) and ORD-1004 (defective).

## Config (env vars)
| Var | Default | |
|---|---|---|
| `LLM_PROVIDER` | `gemini` if `GOOGLE_API_KEY` is set, else `anthropic` | used by the terminal version |
| `GOOGLE_API_KEY` | | Gemini API key (`GEMINI_API_KEY` also works) |
| `GEMINI_MODEL` | `gemini-3.5-flash` | any Gemini model your key can use |
| `GEMINI_THINKING_LEVEL` | model default | e.g. `low` for faster replies |
| `REFUND_AGENT_MODEL` | `claude-opus-5-5` | Claude model |
| `REFUND_AGENT_EFFORT` | `medium` | (Claude) `low` is cheaper and faster for simple chats |
| `REFUND_AGENT_FALLBACKS` | `1` | (Claude) server-side fallback if a safety classifier declines a request |
| `REFUND_AGENT_EMBEDDINGS` | BM25 | `hf` for semantic search |
| `REFUND_AGENT_TODAY` | today | pins the date for demos and tests |

## Going to production
- `InMemorySaver` → `PostgresSaver` / `SqliteSaver`, so paused approvals survive restarts.
- `app/store.py` → your real order system and payment API (e.g. Stripe refunds with an idempotency key).
- Approval UI: serve the graph with LangGraph Server or FastAPI. List pending interrupts
  with `graph.get_state(config).interrupts`, and resume from a Slack button or admin dashboard.
- RAG: put real policy docs (PDF, Confluence) in a vector store. Add metadata such as
  region and product line so the right policy version is retrieved.
- Observability: LangSmith tracing, plus an eval set of refund conversations (eligible, ineligible, injection attempts).

All amounts are in INR (₹, Indian digit grouping via `app.config.format_inr`). The supervisor threshold is `SUPERVISOR_THRESHOLD` in `app/config.py`.
