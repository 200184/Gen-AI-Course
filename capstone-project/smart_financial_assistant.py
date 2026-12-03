import csv
import io
import os
import time
import operator
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeoutError
from typing import Annotated, Any, Dict, List, Literal, Optional, TypedDict
import pandas as pd
from pydantic import BaseModel, Field
import streamlit as st

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate
from crewai import Agent, Task, Crew, Process, LLM
from langgraph.graph import StateGraph, START, END


def merge_dicts(left: Dict[str, Any], right: Dict[str, Any]) -> Dict[str, Any]:
    out = dict(left or {})
    out.update(right or {})
    return out


def safe_int(val: Any, default: int = 0) -> int:
    """Safely converts strings like '0.0', floats, ints, or blanks into an int."""
    if val is None or pd.isna(val):
        return default
    text = str(val).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return default
    return int(float(text))


def safe_float(val: Any, default: Optional[float] = 0.0) -> Optional[float]:
    """Safely converts strings, floats, ints, or blanks into a float."""
    if val is None or pd.isna(val):
        return default
    text = str(val).strip()
    if text == "" or text.lower() in {"nan", "none", "null"}:
        return default
    return float(text)


# ==========================================
# 1. STREAMLIT CONFIG & GEMINI SETUP
# ==========================================
st.set_page_config(
    page_title="Smart Financial Assistant",
    page_icon="🏦",
    layout="wide",
)

st.markdown(
    """
    <style>
    .fl-badge {display:inline-block; padding:4px 12px; border-radius:999px; color:#fff;
               font-weight:600; font-size:0.85rem; white-space:nowrap; float:right;}
    .fl-chip {display:inline-block; padding:3px 10px; margin:0 6px 6px 0; border-radius:999px;
              background:#eef2f7; color:#1f2937; font-size:0.85rem; border:1px solid #d5dde6;}
    div[data-testid="stMetricValue"] {font-size:1.35rem;}
    div[data-testid="stMetricValue"] * {white-space:normal !important; overflow:visible !important;
                                        text-overflow:clip !important;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("🏦 Smart Financial Assistant")
st.caption(
    "Loan credit, payment fraud and investment research workflows · "
    "LangGraph + CrewAI + LangChain powered by **Gemini** (no OpenAI dependencies)"
)

with st.sidebar:
    st.header("🔑 Gemini API Setup")
    default_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""
    api_key = st.text_input(
        "Gemini API Key",
        value=default_key,
        type="password",
        placeholder="Paste your Gemini API key",
    )
    model_name = st.text_input("Model Name", value="gemini-3.6-flash")
    fallback_model = st.text_input("Fallback Model (on 503/overload)", value="gemini-2.5-flash")
    st.divider()
    st.markdown(
        "**Workflows Included:**\n"
        "- **F1:** Loan Application Credit Assessment\n"
        "- **F2:** Digital Payment Fraud Detection\n"
        "- **F3:** Investment Research Request Router"
    )
    st.divider()
    show_raw_json = st.checkbox("🛠️ Developer mode (show raw JSON)", value=False)

if not api_key.strip():
    st.warning("Enter your **Gemini API Key** in the left sidebar to run any workflow.")
    st.stop()

clean_key = api_key.strip()
os.environ["GEMINI_API_KEY"] = clean_key
os.environ["GOOGLE_API_KEY"] = clean_key


@st.cache_resource
def get_gemini_models(primary_model: str, backup_model: str, key: str):
    os.environ["GEMINI_API_KEY"] = key
    os.environ["GOOGLE_API_KEY"] = key
    lc_primary = ChatGoogleGenerativeAI(model=primary_model.strip(), temperature=0, max_retries=4)
    lc_backup = ChatGoogleGenerativeAI(model=backup_model.strip(), temperature=0, max_retries=4)
    ca_primary = LLM(model=f"gemini/{primary_model.strip()}", temperature=0)
    ca_backup = LLM(model=f"gemini/{backup_model.strip()}", temperature=0)
    return lc_primary, lc_backup, ca_primary, ca_backup


lc_primary, lc_backup, ca_primary, ca_backup = get_gemini_models(model_name, fallback_model, clean_key)


def invoke_with_model_fallback(chain_factory, payload: Dict[str, Any], max_attempts: int = 3):
    """Retries transient errors (such as 503 UNAVAILABLE) and falls back to backup LLM if needed."""
    last_err = None
    for attempt in range(max_attempts):
        llm_to_use = lc_primary if attempt < max_attempts - 1 else lc_backup
        try:
            chain = chain_factory(llm_to_use)
            return chain.invoke(payload)
        except Exception as exc:
            last_err = exc
            time.sleep(1.5 * (attempt + 1))
    raise last_err


def run_crew_with_fallback(
    agents: List[Agent],
    tasks: List[Task],
    backup_agents: List[Agent],
    backup_tasks: List[Task],
):
    try:
        return str(
            Crew(agents=agents, tasks=tasks, process=Process.sequential, memory=False, verbose=False).kickoff()
        )
    except Exception:
        return str(
            Crew(
                agents=backup_agents,
                tasks=backup_tasks,
                process=Process.sequential,
                memory=False,
                verbose=False,
            ).kickoff()
        )


# ==========================================
# 2. SCENARIO F1: LOAN CREDIT ASSESSMENT
# ==========================================
class F1LoanState(TypedDict):
    application_id: str
    raw_application: Dict[str, Any]
    normalized_data: Dict[str, Any]
    extraction_status: Dict[str, str]
    affordability_metrics: Dict[str, Any]
    credit_metrics: Dict[str, Any]
    merged_profile: Dict[str, Any]
    risk_tier: Literal["LOW_RISK", "MEDIUM_RISK", "HIGH_RISK", "ADDITIONAL_INFO_REQUIRED"]
    secondary_check_notes: Optional[str]
    final_recommendation: Dict[str, Any]
    errors: Annotated[List[str], operator.add]
    audit_trail: Annotated[List[str], operator.add]


class F1RecommendationPackage(BaseModel):
    decision_status: Literal[
        "CONDITIONAL_APPROVAL",
        "REFER_TO_UNDERWRITER",
        "HOLD_PENDING_DOCUMENTS",
    ]
    recommended_amount: float
    recommended_tenure_months: int
    interest_rate_tier: str
    conditions_precedent: List[str] = Field(description="Mandatory conditions before disbursement")
    key_risk_drivers: List[str]
    explainable_rationale: str


def _normalize_f1_row(row: Dict[str, Any]) -> Dict[str, Any]:
    if "application_id" in row and pd.notna(row.get("application_id")) and str(row.get("application_id")).strip() != "":
        return row

    status_pair = str(row.get("status_or_hint", "VALID|VALID")).split("|")
    inc_status = status_pair[0].strip() if len(status_pair) > 0 else "VALID"
    bank_status = status_pair[1].strip() if len(status_pair) > 1 else "VALID"
    amt = safe_float(row.get("amount_or_score"), 350000.0) or 350000.0
    score = safe_int(row.get("secondary_metric"), 720)
    verified_inc = 120000.0 if score >= 750 else (90000.0 if score >= 650 else 65000.0)
    existing_emi = 15000.0 if score >= 750 else (30000.0 if score >= 650 else 40000.0)

    return {
        "application_id": row.get("record_id", "APP-F1-CUSTOM"),
        "applicant_name": row.get("subject_name", "Applicant"),
        "age": 34,
        "employment_type": "Salaried",
        "monthly_income_stated": verified_inc,
        "requested_loan_amount": amt,
        "loan_tenure_months": 36,
        "loan_purpose": "Personal Loan",
        "existing_monthly_emi": existing_emi,
        "credit_score": score,
        "delinquencies_24m": 0 if score >= 750 else (1 if score >= 650 else 3),
        "credit_utilization_pct": 20.0 if score >= 750 else (50.0 if score >= 650 else 85.0),
        "income_doc_status": inc_status,
        "income_doc_verified_amount": verified_inc,
        "bank_stmt_status": bank_status,
        "avg_monthly_inflow": verified_inc * 0.96 if bank_status == "VALID" else None,
        "avg_monthly_outflow": verified_inc * 0.40 if bank_status == "VALID" else None,
        "bounced_cheques_6m": 0 if score >= 650 else 2,
    }


def f1_validate_and_extract(state: F1LoanState) -> Dict[str, Any]:
    raw = _normalize_f1_row(state["raw_application"])
    errors: List[str] = []
    audit = ["[f1_validate_and_extract] Validated application and extracted fields."]

    inc_status = str(raw.get("income_doc_status", "MISSING")).strip()
    bank_status = str(raw.get("bank_stmt_status", "MISSING")).strip()
    if inc_status != "VALID":
        errors.append(f"Income document status: {inc_status}")
    if bank_status != "VALID":
        errors.append(f"Bank statement status: {bank_status}")

    verified_inc = (
        safe_float(raw.get("income_doc_verified_amount"), 0.0) or 0.0
        if inc_status == "VALID"
        else 0.0
    )

    normalized = {
        "applicant_name": str(raw.get("applicant_name", "Unknown")),
        "age": safe_int(raw.get("age"), 30),
        "employment_type": str(raw.get("employment_type", "Salaried")),
        "verified_monthly_income": verified_inc,
        "requested_loan_amount": safe_float(raw.get("requested_loan_amount"), 0.0) or 0.0,
        "loan_tenure_months": max(1, safe_int(raw.get("loan_tenure_months"), 36)),
        "loan_purpose": str(raw.get("loan_purpose", "Personal Loan")),
        "existing_monthly_emi": safe_float(raw.get("existing_monthly_emi"), 0.0) or 0.0,
        "credit_score": safe_int(raw.get("credit_score"), 650),
        "delinquencies_24m": safe_int(raw.get("delinquencies_24m"), 0),
        "credit_utilization_pct": safe_float(raw.get("credit_utilization_pct"), 30.0) or 30.0,
        "avg_monthly_inflow": (
            safe_float(raw.get("avg_monthly_inflow"), None) if bank_status == "VALID" else None
        ),
        "avg_monthly_outflow": (
            safe_float(raw.get("avg_monthly_outflow"), None) if bank_status == "VALID" else None
        ),
        "bounced_cheques_6m": (
            safe_int(raw.get("bounced_cheques_6m"), 0) if bank_status == "VALID" else None
        ),
    }

    return {
        "normalized_data": normalized,
        "extraction_status": {"income": inc_status, "bank_stmt": bank_status},
        "errors": errors,
        "audit_trail": audit,
    }


def f1_affordability_branch(state: F1LoanState) -> Dict[str, Any]:
    d = state["normalized_data"]
    bank_valid = state["extraction_status"]["bank_stmt"] == "VALID"
    r = 0.12 / 12
    n = max(1, d["loan_tenure_months"])
    p = d["requested_loan_amount"]
    proposed_emi = p * r * ((1 + r) ** n) / (((1 + r) ** n) - 1) if p > 0 else 0.0
    total_emi = d["existing_monthly_emi"] + proposed_emi
    inc = d["verified_monthly_income"]
    dti_pct = round((total_emi / inc) * 100, 2) if inc > 0 else 999.0
    surplus = (
        round(d["avg_monthly_inflow"] - d["avg_monthly_outflow"] - proposed_emi, 2)
        if bank_valid and d["avg_monthly_inflow"] is not None and d["avg_monthly_outflow"] is not None
        else None
    )
    return {
        "affordability_metrics": {
            "proposed_monthly_emi": round(proposed_emi, 2),
            "dti_pct": dti_pct,
            "net_monthly_surplus": surplus,
            "cash_flow_verified": bank_valid,
        },
        "audit_trail": [f"[f1_affordability_branch] DTI={dti_pct}%, bank_valid={bank_valid}"],
    }


def f1_credit_branch(state: F1LoanState) -> Dict[str, Any]:
    d = state["normalized_data"]
    score = d["credit_score"]
    delinq = d["delinquencies_24m"]
    util = d["credit_utilization_pct"]
    bounces = d["bounced_cheques_6m"]

    if score >= 750 and delinq == 0 and util <= 30 and (bounces in (None, 0)):
        band = "PRIME"
    elif score >= 650 and delinq <= 1 and util <= 60 and (bounces in (None, 0)):
        band = "NEAR_PRIME"
    else:
        band = "SUBPRIME"

    return {
        "credit_metrics": {
            "credit_score": score,
            "delinquencies_24m": delinq,
            "credit_utilization_pct": util,
            "bounced_cheques_6m": bounces,
            "bureau_band": band,
        },
        "audit_trail": [f"[f1_credit_branch] bureau_band={band}"],
    }


def f1_merge_and_classify(state: F1LoanState) -> Dict[str, Any]:
    ext = state["extraction_status"]
    merged = {**state["affordability_metrics"], **state["credit_metrics"], "extraction_status": ext}

    if ext["income"] != "VALID" or ext["bank_stmt"] != "VALID":
        tier = "ADDITIONAL_INFO_REQUIRED"
    elif (
        merged["bureau_band"] == "SUBPRIME"
        or merged["dti_pct"] > 55.0
        or (merged["bounced_cheques_6m"] or 0) >= 2
    ):
        tier = "HIGH_RISK"
    elif merged["bureau_band"] == "PRIME" and merged["dti_pct"] <= 40.0:
        tier = "LOW_RISK"
    else:
        tier = "MEDIUM_RISK"

    return {
        "merged_profile": merged,
        "risk_tier": tier,
        "audit_trail": [f"[f1_merge_and_classify] risk_tier={tier}"],
    }


def f1_route_tier(state: F1LoanState) -> str:
    return {
        "LOW_RISK": "f1_auto_path",
        "MEDIUM_RISK": "f1_medium_crew_path",
        "HIGH_RISK": "f1_high_risk_path",
        "ADDITIONAL_INFO_REQUIRED": "f1_info_required_path",
    }[state["risk_tier"]]


def f1_auto_path(state: F1LoanState) -> Dict[str, Any]:
    return {
        "secondary_check_notes": "Low risk: straight-through conditional offer path.",
        "audit_trail": ["[f1_auto_path] Done."],
    }


def f1_medium_crew_path(state: F1LoanState) -> Dict[str, Any]:
    def make_agents(llm_obj):
        analyst = Agent(
            role="Retail Credit Risk Analyst",
            goal="Evaluate medium-risk loan affordability and propose risk-mitigating conditions.",
            backstory="Specializes in borderline DTI and near-prime retail lending.",
            llm=llm_obj,
            verbose=False,
        )
        task = Task(
            description=f"Review medium-risk loan {state['application_id']}: {state['merged_profile']}",
            expected_output="Concise risk notes and 2-3 mitigating conditions.",
            agent=analyst,
        )
        return [analyst], [task]

    a1, t1 = make_agents(ca_primary)
    a2, t2 = make_agents(ca_backup)
    notes = run_crew_with_fallback(a1, t1, a2, t2)
    return {
        "secondary_check_notes": notes,
        "audit_trail": ["[f1_medium_crew_path] CrewAI review complete."],
    }


def f1_high_risk_path(state: F1LoanState) -> Dict[str, Any]:
    return {
        "secondary_check_notes": "High risk: escalated for senior underwriter review.",
        "audit_trail": ["[f1_high_risk_path] Done."],
    }


def f1_info_required_path(state: F1LoanState) -> Dict[str, Any]:
    reasons = "; ".join(state["errors"]) or "Missing/corrupted document"
    return {
        "secondary_check_notes": f"Additional info required: {reasons}.",
        "audit_trail": ["[f1_info_required_path] Done."],
    }


def f1_generate_recommendation(state: F1LoanState) -> Dict[str, Any]:
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "Produce an explainable loan recommendation package with conditions precedent. "
            "Never issue an unconditional approval.",
        ),
        ("human", "ID: {app_id}\nTier: {tier}\nProfile: {profile}\nNotes: {notes}"),
    ])
    pkg = invoke_with_model_fallback(
        lambda llm_obj: prompt | llm_obj.with_structured_output(F1RecommendationPackage),
        {
            "app_id": state["application_id"],
            "tier": state["risk_tier"],
            "profile": state["merged_profile"],
            "notes": state["secondary_check_notes"],
        },
    )
    return {
        "final_recommendation": pkg.model_dump(),
        "audit_trail": ["[f1_generate_recommendation] Completed."],
    }


def build_f1_graph():
    g = StateGraph(F1LoanState)
    for name, fn in [
        ("f1_validate_and_extract", f1_validate_and_extract),
        ("f1_affordability_branch", f1_affordability_branch),
        ("f1_credit_branch", f1_credit_branch),
        ("f1_merge_and_classify", f1_merge_and_classify),
        ("f1_auto_path", f1_auto_path),
        ("f1_medium_crew_path", f1_medium_crew_path),
        ("f1_high_risk_path", f1_high_risk_path),
        ("f1_info_required_path", f1_info_required_path),
        ("f1_generate_recommendation", f1_generate_recommendation),
    ]:
        g.add_node(name, fn)

    g.add_edge(START, "f1_validate_and_extract")
    g.add_edge("f1_validate_and_extract", "f1_affordability_branch")
    g.add_edge("f1_validate_and_extract", "f1_credit_branch")
    g.add_edge("f1_affordability_branch", "f1_merge_and_classify")
    g.add_edge("f1_credit_branch", "f1_merge_and_classify")

    g.add_conditional_edges(
        "f1_merge_and_classify",
        f1_route_tier,
        {
            "f1_auto_path": "f1_auto_path",
            "f1_medium_crew_path": "f1_medium_crew_path",
            "f1_high_risk_path": "f1_high_risk_path",
            "f1_info_required_path": "f1_info_required_path",
        },
    )
    for p in ["f1_auto_path", "f1_medium_crew_path", "f1_high_risk_path", "f1_info_required_path"]:
        g.add_edge(p, "f1_generate_recommendation")
    g.add_edge("f1_generate_recommendation", END)
    return g.compile()


# ==========================================
# 3. SCENARIO F2: PAYMENT FRAUD DETECTION
# ==========================================
class FraudState(TypedDict):
    transaction_id: str
    raw_transaction: Dict[str, Any]
    velocity_signal: Dict[str, Any]
    device_signal: Dict[str, Any]
    location_signal: Dict[str, Any]
    merchant_signal: Dict[str, Any]
    behavior_signal: Dict[str, Any]
    fraud_risk_score: float
    risk_band: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    action_taken: Literal["ALLOW", "CHALLENGE", "HOLD_FOR_REVIEW", "DECLINE"]
    review_notes: str
    branch_timeouts: Annotated[List[str], operator.add]
    audit_trail: Annotated[List[str], operator.add]


def _normalize_f2_row(row: Dict[str, Any]) -> Dict[str, Any]:
    if "transaction_id" in row and pd.notna(row.get("transaction_id")) and str(row.get("transaction_id")).strip() != "":
        return row
    amt = safe_float(row.get("amount_or_score"), 1500.0) or 1500.0
    trust = safe_float(row.get("secondary_metric"), 0.8) or 0.8
    hint = str(row.get("status_or_hint", "Mumbai, IN -> Mumbai, IN"))
    parts = [p.strip() for p in hint.split("->")]
    loc = parts[0] if len(parts) > 0 else "Mumbai, IN"
    last_loc = parts[1] if len(parts) > 1 else loc
    return {
        "transaction_id": row.get("record_id", "TXN-F2-CUSTOM"),
        "customer_id": row.get("subject_name", "CUST-000"),
        "amount": amt,
        "merchant_category": "General",
        "merchant_chargeback_rate": 0.5 if trust >= 0.7 else (4.0 if trust >= 0.2 else 11.0),
        "device_id": "DEV-WEB",
        "device_trust_score": trust,
        "location": loc,
        "last_location": last_loc,
        "minutes_since_last_txn": 120 if trust >= 0.7 else (20 if trust >= 0.2 else 4),
        "txn_count_1h": 1 if trust >= 0.7 else (4 if trust >= 0.2 else 14),
        "historical_avg_amount": 1500.0,
    }


def _run_with_timeout(fn, timeout_sec: float, branch_name: str, fallback_signal: Dict[str, Any]):
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fn)
        try:
            return future.result(timeout=timeout_sec), []
        except FuturesTimeoutError:
            return {**fallback_signal, "timed_out": True}, [f"Timeout in {branch_name} after {timeout_sec}s"]


def velocity_check_node(state: FraudState) -> Dict[str, Any]:
    tx = _normalize_f2_row(state["raw_transaction"])

    def _calc():
        count_1h = safe_int(tx.get("txn_count_1h"), 1)
        mins = safe_float(tx.get("minutes_since_last_txn"), 999.0) or 999.0
        risk = min(
            1.0,
            round(
                (count_1h / 12.0) * 0.6
                + (1.0 if mins < 10 else 0.3 if mins < 30 else 0.05) * 0.4,
                3,
            ),
        )
        return {
            "txn_count_1h": count_1h,
            "minutes_since_last_txn": mins,
            "velocity_risk": risk,
            "timed_out": False,
        }

    sig, to = _run_with_timeout(_calc, 2.0, "velocity_check", {"velocity_risk": 0.35})
    return {
        "velocity_signal": sig,
        "branch_timeouts": to,
        "audit_trail": [f"[velocity_check] risk={sig['velocity_risk']}"],
    }


def device_risk_node(state: FraudState) -> Dict[str, Any]:
    tx = _normalize_f2_row(state["raw_transaction"])

    def _calc():
        trust = safe_float(tx.get("device_trust_score"), 0.5) or 0.5
        dev_id = str(tx.get("device_id", "UNKNOWN"))
        risk = round(max(0.0, min(1.0, 1.0 - trust)), 3)
        return {
            "device_id": dev_id,
            "device_trust_score": trust,
            "device_risk": risk,
            "timed_out": False,
        }

    sig, to = _run_with_timeout(_calc, 2.0, "device_risk", {"device_risk": 0.35})
    return {
        "device_signal": sig,
        "branch_timeouts": to,
        "audit_trail": [f"[device_risk] risk={sig['device_risk']}"],
    }


def location_anomaly_node(state: FraudState) -> Dict[str, Any]:
    tx = _normalize_f2_row(state["raw_transaction"])

    def _calc():
        loc = str(tx.get("location", ""))
        last_loc = str(tx.get("last_location", ""))
        mins = safe_float(tx.get("minutes_since_last_txn"), 999.0) or 999.0
        mismatch = bool(loc and last_loc and loc.strip().lower() != last_loc.strip().lower())
        impossible = mismatch and mins < 60
        risk = 0.9 if impossible else (0.45 if mismatch else 0.05)
        return {
            "location": loc,
            "last_location": last_loc,
            "impossible_travel": impossible,
            "location_risk": risk,
            "timed_out": False,
        }

    sig, to = _run_with_timeout(_calc, 2.0, "location_anomaly", {"location_risk": 0.35})
    return {
        "location_signal": sig,
        "branch_timeouts": to,
        "audit_trail": [f"[location_anomaly] risk={sig['location_risk']}"],
    }


def merchant_risk_node(state: FraudState) -> Dict[str, Any]:
    tx = _normalize_f2_row(state["raw_transaction"])

    def _calc():
        cb_rate = safe_float(tx.get("merchant_chargeback_rate"), 1.0) or 1.0
        cat = str(tx.get("merchant_category", "General"))
        risk = min(
            1.0,
            round(
                cb_rate / 10.0
                + (0.2 if "crypto" in cat.lower() or "highrisk" in cat.lower() else 0.0),
                3,
            ),
        )
        return {
            "merchant_category": cat,
            "merchant_chargeback_rate": cb_rate,
            "merchant_risk": risk,
            "timed_out": False,
        }

    sig, to = _run_with_timeout(_calc, 2.0, "merchant_risk", {"merchant_risk": 0.35})
    return {
        "merchant_signal": sig,
        "branch_timeouts": to,
        "audit_trail": [f"[merchant_risk] risk={sig['merchant_risk']}"],
    }


def customer_behavior_node(state: FraudState) -> Dict[str, Any]:
    tx = _normalize_f2_row(state["raw_transaction"])

    def _calc():
        amt = safe_float(tx.get("amount"), 0.0) or 0.0
        avg_amt = max(1.0, safe_float(tx.get("historical_avg_amount"), 1000.0) or 1000.0)
        ratio = round(amt / avg_amt, 2)
        risk = min(1.0, round(min(ratio / 15.0, 1.0), 3))
        return {
            "amount": amt,
            "historical_avg_amount": avg_amt,
            "amount_to_avg_ratio": ratio,
            "behavior_risk": risk,
            "timed_out": False,
        }

    sig, to = _run_with_timeout(_calc, 2.0, "customer_behavior", {"behavior_risk": 0.35})
    return {
        "behavior_signal": sig,
        "branch_timeouts": to,
        "audit_trail": [f"[customer_behavior] risk={sig['behavior_risk']}"],
    }


def merge_and_score_node(state: FraudState) -> Dict[str, Any]:
    weights = {
        "velocity": (0.20, state["velocity_signal"].get("velocity_risk", 0.35)),
        "device": (0.25, state["device_signal"].get("device_risk", 0.35)),
        "location": (0.20, state["location_signal"].get("location_risk", 0.35)),
        "merchant": (0.15, state["merchant_signal"].get("merchant_risk", 0.35)),
        "behavior": (0.20, state["behavior_signal"].get("behavior_risk", 0.35)),
    }
    score = round(sum(w * r for w, r in weights.values()) * 100, 1)

    if score >= 80:
        band = "CRITICAL"
    elif score >= 60:
        band = "HIGH"
    elif score >= 30:
        band = "MEDIUM"
    else:
        band = "LOW"

    return {
        "fraud_risk_score": score,
        "risk_band": band,
        "audit_trail": [f"[merge_and_score] score={score}, band={band}"],
    }


def route_fraud_action(state: FraudState) -> str:
    if state["branch_timeouts"] and state["fraud_risk_score"] >= 30:
        return "hold_review_node"
    return {
        "LOW": "allow_node",
        "MEDIUM": "challenge_node",
        "HIGH": "hold_review_node",
        "CRITICAL": "decline_node",
    }[state["risk_band"]]


def allow_node(state: FraudState) -> Dict[str, Any]:
    return {
        "action_taken": "ALLOW",
        "review_notes": "Low fraud score; cleared for authorization.",
        "audit_trail": ["[allow_node] ALLOW"],
    }


def challenge_node(state: FraudState) -> Dict[str, Any]:
    return {
        "action_taken": "CHALLENGE",
        "review_notes": "Suspicious moderate risk; require step-up verification.",
        "audit_trail": ["[challenge_node] CHALLENGE"],
    }


def hold_review_node(state: FraudState) -> Dict[str, Any]:
    def make_crew(llm_obj):
        inv = Agent(
            role="Payments Fraud Investigator",
            goal="Summarize high-risk or partial-signal payment anomalies for analyst hold review.",
            backstory="Specializes in card-not-present, velocity spikes, and anomalous payment locations.",
            llm=llm_obj,
            verbose=False,
        )
        task = Task(
            description=(
                f"Txn {state['transaction_id']} score={state['fraud_risk_score']} ({state['risk_band']}). "
                f"Signals: vel={state['velocity_signal']}, dev={state['device_signal']}, "
                f"loc={state['location_signal']}, mrc={state['merchant_signal']}, beh={state['behavior_signal']}, "
                f"timeouts={state['branch_timeouts']}."
            ),
            expected_output="Concise 3-bullet hold summary.",
            agent=inv,
        )
        return [inv], [task]

    a1, t1 = make_crew(ca_primary)
    a2, t2 = make_crew(ca_backup)
    notes = run_crew_with_fallback(a1, t1, a2, t2)
    return {
        "action_taken": "HOLD_FOR_REVIEW",
        "review_notes": notes,
        "audit_trail": ["[hold_review_node] HOLD_FOR_REVIEW"],
    }


def decline_node(state: FraudState) -> Dict[str, Any]:
    return {
        "action_taken": "DECLINE",
        "review_notes": "Critical fraud score; transaction declined.",
        "audit_trail": ["[decline_node] DECLINE"],
    }


def build_fraud_graph():
    g = StateGraph(FraudState)
    for name, fn in [
        ("velocity_check", velocity_check_node),
        ("device_risk", device_risk_node),
        ("location_anomaly", location_anomaly_node),
        ("merchant_risk", merchant_risk_node),
        ("customer_behavior", customer_behavior_node),
        ("merge_and_score", merge_and_score_node),
        ("allow_node", allow_node),
        ("challenge_node", challenge_node),
        ("hold_review_node", hold_review_node),
        ("decline_node", decline_node),
    ]:
        g.add_node(name, fn)

    for branch in ["velocity_check", "device_risk", "location_anomaly", "merchant_risk", "customer_behavior"]:
        g.add_edge(START, branch)
        g.add_edge(branch, "merge_and_score")

    g.add_conditional_edges(
        "merge_and_score",
        route_fraud_action,
        {
            "allow_node": "allow_node",
            "challenge_node": "challenge_node",
            "hold_review_node": "hold_review_node",
            "decline_node": "decline_node",
        },
    )
    for terminal in ["allow_node", "challenge_node", "hold_review_node", "decline_node"]:
        g.add_edge(terminal, END)

    return g.compile()


# ==========================================
# 4. SCENARIO F3: INVESTMENT RESEARCH ROUTER
# ==========================================
class RequestClassification(BaseModel):
    route_type: Literal["COMPANY_ANALYSIS", "MACRO_RESEARCH", "PORTFOLIO_ANALYSIS", "AMBIGUOUS_FALLBACK"]
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str


class StandardizedResearchResponse(BaseModel):
    route_type: str
    sources: List[str]
    assumptions: List[str]
    key_findings: List[str]
    risks: List[str]
    unanswered_questions: List[str]


class ResearchState(TypedDict):
    request_id: str
    raw_query: str
    ticker_or_topic: str
    route_type: Literal["COMPANY_ANALYSIS", "MACRO_RESEARCH", "PORTFOLIO_ANALYSIS", "AMBIGUOUS_FALLBACK"]
    classification_confidence: float
    branch_findings: Annotated[Dict[str, Any], merge_dicts]
    standardized_response: Dict[str, Any]
    audit_trail: Annotated[List[str], operator.add]


def classify_request_node(state: ResearchState) -> Dict[str, Any]:
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "Classify investment research requests into COMPANY_ANALYSIS, MACRO_RESEARCH, "
            "PORTFOLIO_ANALYSIS, or AMBIGUOUS_FALLBACK. Use AMBIGUOUS_FALLBACK when the request "
            "is vague or lacks a clear subject.",
        ),
        ("human", "Query: {query}\nHint: {hint}"),
    ])
    out = invoke_with_model_fallback(
        lambda llm_obj: prompt | llm_obj.with_structured_output(RequestClassification),
        {"query": state["raw_query"], "hint": state["ticker_or_topic"]},
    )
    final_route = "AMBIGUOUS_FALLBACK" if out.confidence < 0.65 else out.route_type
    return {
        "route_type": final_route,
        "classification_confidence": out.confidence,
        "audit_trail": [f"[classify_request] route={final_route} (conf={out.confidence:.2f})"],
    }


def financial_statement_node(state: ResearchState) -> Dict[str, Any]:
    return {
        "branch_findings": {
            "financial_statements": {
                "subject": state["ticker_or_topic"],
                "metrics": ["Revenue & earnings growth", "Operating/NIM margins", "Leverage & cash flows"],
            }
        },
        "audit_trail": ["[financial_statement_node] Prepared statement checklist."],
    }


def recent_news_earnings_node(state: ResearchState) -> Dict[str, Any]:
    return {
        "branch_findings": {
            "news_and_earnings": {
                "subject": state["ticker_or_topic"],
                "catalysts": ["Quarterly earnings & guidance", "Regulatory/central-bank updates", "Recent news catalysts"],
            }
        },
        "audit_trail": ["[recent_news_earnings_node] Prepared news/earnings checklist."],
    }


def macro_research_node(state: ResearchState) -> Dict[str, Any]:
    return {
        "branch_findings": {
            "macro_theme": {
                "theme": state["ticker_or_topic"],
                "indicators": ["Inflation/CPI trend", "Policy rates & liquidity", "Yield curve & fiscal policy"],
            }
        },
        "audit_trail": ["[macro_research_node] Prepared macro research scope."],
    }


def portfolio_analysis_node(state: ResearchState) -> Dict[str, Any]:
    return {
        "branch_findings": {
            "portfolio_risk": {
                "portfolio": state["ticker_or_topic"],
                "checks": ["Sector/asset exposure", "Top-5 concentration", "Volatility & liquidity risk"],
            }
        },
        "audit_trail": ["[portfolio_analysis_node] Prepared portfolio risk scope."],
    }


def ambiguous_fallback_node(state: ResearchState) -> Dict[str, Any]:
    return {
        "branch_findings": {
            "ambiguous_fallback": {
                "original_query": state["raw_query"],
                "possible_routes": ["COMPANY_ANALYSIS", "MACRO_RESEARCH", "PORTFOLIO_ANALYSIS"],
                "needed_clarification": "Specify exact company/ticker, macro theme, or portfolio identifier and horizon.",
            }
        },
        "audit_trail": ["[ambiguous_fallback_node] Routed to safe ambiguous fallback."],
    }


def route_research_primary(state: ResearchState) -> str:
    return {
        "COMPANY_ANALYSIS": "financial_statement_node",
        "MACRO_RESEARCH": "macro_research_node",
        "PORTFOLIO_ANALYSIS": "portfolio_analysis_node",
        "AMBIGUOUS_FALLBACK": "ambiguous_fallback_node",
    }[state["route_type"]]


def route_research_company_parallel(state: ResearchState) -> str:
    return "recent_news_earnings_node" if state["route_type"] == "COMPANY_ANALYSIS" else "synthesize_research"


def synthesize_research_node(state: ResearchState) -> Dict[str, Any]:
    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "Produce a standardized research response with sources, assumptions, key findings, risks, "
            "and unanswered questions. Clearly note any assumptions where live filings or portfolio "
            "holdings are not attached.",
        ),
        ("human", "Request ID: {req_id}\nRoute: {route}\nQuery: {query}\nFindings: {findings}"),
    ])
    resp = invoke_with_model_fallback(
        lambda llm_obj: prompt | llm_obj.with_structured_output(StandardizedResearchResponse),
        {
            "req_id": state["request_id"],
            "route": state["route_type"],
            "query": state["raw_query"],
            "findings": state["branch_findings"],
        },
    )
    return {
        "standardized_response": resp.model_dump(),
        "audit_trail": ["[synthesize_research_node] Standardized response ready."],
    }


def build_research_graph():
    g = StateGraph(ResearchState)
    g.add_node("classify_request", classify_request_node)
    g.add_node("financial_statement_node", financial_statement_node)
    g.add_node("recent_news_earnings_node", recent_news_earnings_node)
    g.add_node("macro_research_node", macro_research_node)
    g.add_node("portfolio_analysis_node", portfolio_analysis_node)
    g.add_node("ambiguous_fallback_node", ambiguous_fallback_node)
    g.add_node("synthesize_research", synthesize_research_node)

    g.add_edge(START, "classify_request")
    g.add_conditional_edges(
        "classify_request",
        route_research_primary,
        {
            "financial_statement_node": "financial_statement_node",
            "macro_research_node": "macro_research_node",
            "portfolio_analysis_node": "portfolio_analysis_node",
            "ambiguous_fallback_node": "ambiguous_fallback_node",
        },
    )
    g.add_conditional_edges(
        "classify_request",
        route_research_company_parallel,
        {
            "recent_news_earnings_node": "recent_news_earnings_node",
            "synthesize_research": "synthesize_research",
        },
    )
    for node_name in [
        "financial_statement_node",
        "recent_news_earnings_node",
        "macro_research_node",
        "portfolio_analysis_node",
        "ambiguous_fallback_node",
    ]:
        g.add_edge(node_name, "synthesize_research")

    g.add_edge("synthesize_research", END)
    return g.compile()


# ==========================================
# 5. UI HELPERS (cards, badges, metrics)
# ==========================================
TIER_STYLE = {
    "LOW_RISK": ("#15803d", "Low risk"),
    "MEDIUM_RISK": ("#b45309", "Medium risk"),
    "HIGH_RISK": ("#b91c1c", "High risk"),
    "ADDITIONAL_INFO_REQUIRED": ("#1d4ed8", "Info required"),
}
DECISION_LABEL = {
    "CONDITIONAL_APPROVAL": "Conditional approval",
    "REFER_TO_UNDERWRITER": "Refer to underwriter",
    "HOLD_PENDING_DOCUMENTS": "Hold for documents",
}
ACTION_STYLE = {
    "ALLOW": ("#15803d", "✅ Allow"),
    "CHALLENGE": ("#b45309", "🔐 Challenge"),
    "HOLD_FOR_REVIEW": ("#c2410c", "⏸️ Hold for review"),
    "DECLINE": ("#7f1d1d", "⛔ Decline"),
}
ROUTE_STYLE = {
    "COMPANY_ANALYSIS": ("#0f766e", "🏢 Company analysis"),
    "MACRO_RESEARCH": ("#1d4ed8", "🌍 Macro research"),
    "PORTFOLIO_ANALYSIS": ("#6d28d9", "📊 Portfolio analysis"),
    "AMBIGUOUS_FALLBACK": ("#c2410c", "❓ Needs clarification"),
}
SIGNALS = [
    ("Velocity", "velocity_signal", "velocity_risk", "20%"),
    ("Device", "device_signal", "device_risk", "25%"),
    ("Location", "location_signal", "location_risk", "20%"),
    ("Merchant", "merchant_signal", "merchant_risk", "15%"),
    ("Behaviour", "behavior_signal", "behavior_risk", "20%"),
]


def badge(text: str, color: str) -> str:
    return f'<span class="fl-badge" style="background:{color}">{text}</span>'


def chips(items: List[str]) -> str:
    return "".join(f'<span class="fl-chip">{i}</span>' for i in items)


def _st_version() -> tuple:
    try:
        return tuple(int(x) for x in st.__version__.split(".")[:2])
    except ValueError:
        return (0, 0)


# Streamlit 1.46+ replaced use_container_width with width="stretch".
STRETCH = {"width": "stretch"} if _st_version() >= (1, 46) else {"use_container_width": True}


def card():
    """Bordered container when the Streamlit version supports it."""
    try:
        return st.container(border=True)
    except TypeError:
        return st.container()


def fmt_num(val: Any, decimals: int = 0) -> str:
    try:
        return f"{float(val):,.{decimals}f}"
    except (TypeError, ValueError):
        return "—"


def render_audit(trail: List[str]):
    with st.expander("🧾 Audit trail: every step the workflow took"):
        for i, step in enumerate(trail, 1):
            if step.startswith("[") and "]" in step:
                node, msg = step[1:].split("]", 1)
                st.markdown(f"**{i}.** `{node}` {msg.strip()}")
            else:
                st.markdown(f"**{i}.** {step}")


def render_raw(obj: Dict[str, Any]):
    if show_raw_json:
        with st.expander("🛠️ Raw output (developer view)"):
            st.json(obj)


def pick_rows(df: pd.DataFrame, id_cols: List[str], key: str):
    """Row picker + Run / Clear buttons. Returns (rows_to_run or None, clear_clicked)."""
    id_col = next((c for c in id_cols if c in df.columns), None)
    ids = df[id_col].astype(str).tolist() if id_col else [str(i) for i in df.index]
    c1, c2, c3 = st.columns([3, 1, 1])
    choice = c1.selectbox(
        "Rows to process",
        ["All rows"] + ids,
        key=f"{key}_choice",
        help="Run the whole file or pick a single record.",
    )
    run = c2.button("▶ Run workflow", type="primary", key=f"{key}_run", **STRETCH)
    clear = c3.button("🗑️ Clear results", key=f"{key}_clear", **STRETCH)
    if not run:
        return None, clear
    if choice == "All rows":
        return df, clear
    return df[[x == choice for x in ids]], clear


def run_rows(rows: pd.DataFrame, label: str, invoke_fn) -> List[Dict[str, Any]]:
    results = []
    total = len(rows)
    bar = st.progress(0.0, text=f"Starting {label}…")
    for n, (_, row) in enumerate(rows.iterrows(), 1):
        row_dict = row.to_dict()
        bar.progress((n - 1) / total, text=f"Processing record {n} of {total}…")
        t0 = time.perf_counter()
        try:
            out = invoke_fn(row_dict)
        except Exception as exc:  # keep going if one row fails
            out = {"_error": str(exc), "_row": row_dict}
        out["_latency_ms"] = round((time.perf_counter() - t0) * 1000, 1)
        results.append(out)
    bar.progress(1.0, text=f"Done: {total} record(s) processed.")
    return results


def download(df: pd.DataFrame, name: str, key: str):
    st.download_button(
        "⬇️ Download results (CSV)",
        df.to_csv(index=False).encode("utf-8"),
        file_name=name,
        mime="text/csv",
        key=key,
    )


def read_csv_tolerant(source, text_col: Optional[str] = None) -> pd.DataFrame:
    """Read a CSV whose free-text column may contain unquoted commas.

    Rows with more fields than the header get the overflow joined back into text_col.
    """
    raw = source.getvalue().decode("utf-8-sig") if hasattr(source, "getvalue") else \
        open(source, encoding="utf-8-sig").read()
    rows = list(csv.reader(io.StringIO(raw)))
    if not rows:
        return pd.DataFrame()
    header = rows[0]
    if text_col in header:
        i = header.index(text_col)
        fixed = [header]
        for row in rows[1:]:
            extra = len(row) - len(header)
            if extra > 0:
                row = row[:i] + [",".join(row[i:i + extra + 1])] + row[i + extra + 1:]
            fixed.append(row)
        buf = io.StringIO()
        csv.writer(buf).writerows(fixed)
        raw = buf.getvalue()
    return pd.read_csv(io.StringIO(raw))


def load_csv(uploaded, scenario_tag: str, default_path: str,
             text_col: Optional[str] = None) -> Optional[pd.DataFrame]:
    if uploaded is not None:
        df = read_csv_tolerant(uploaded, text_col)
        if "scenario" in df.columns:
            df = df[df["scenario"] == scenario_tag].reset_index(drop=True)
        return df
    if os.path.exists(default_path):
        return read_csv_tolerant(default_path, text_col)
    return None


# ---------- F1 ----------
def invoke_f1(row_dict: Dict[str, Any]) -> Dict[str, Any]:
    app_id = str(row_dict.get("application_id") or row_dict.get("record_id") or "APP-F1")
    return build_f1_graph().invoke({
        "application_id": app_id,
        "raw_application": row_dict,
        "normalized_data": {},
        "extraction_status": {},
        "affordability_metrics": {},
        "credit_metrics": {},
        "merged_profile": {},
        "risk_tier": "MEDIUM_RISK",
        "secondary_check_notes": None,
        "final_recommendation": {},
        "errors": [],
        "audit_trail": [],
    })


def render_f1(results: List[Dict[str, Any]]):
    ok = [r for r in results if "_error" not in r]
    counts = {t: sum(1 for r in ok if r["risk_tier"] == t) for t in TIER_STYLE}
    cols = st.columns(5)
    cols[0].metric("Applications", len(results))
    for col, (tier, (_, label)) in zip(cols[1:], TIER_STYLE.items()):
        col.metric(label, counts[tier])

    summary = pd.DataFrame([{
        "Application": r["application_id"],
        "Applicant": r["normalized_data"].get("applicant_name", ""),
        "Risk tier": TIER_STYLE[r["risk_tier"]][1],
        "Decision": DECISION_LABEL.get(r["final_recommendation"].get("decision_status"), "—"),
        "Recommended amount": r["final_recommendation"].get("recommended_amount"),
        "Tenure (months)": r["final_recommendation"].get("recommended_tenure_months"),
        "DTI %": r["merged_profile"].get("dti_pct"),
    } for r in ok])
    if not summary.empty:
        st.dataframe(summary, **STRETCH, hide_index=True)
        download(summary, "f1_loan_results.csv", "f1_dl")

    for r in results:
        if "_error" in r:
            st.error(f"A record failed: {r['_error']}")
            continue
        rec = r["final_recommendation"]
        prof = r["merged_profile"]
        norm = r["normalized_data"]
        color, label = TIER_STYLE[r["risk_tier"]]
        with card():
            h1, h2 = st.columns([4, 1])
            h1.markdown(f"#### {r['application_id']} · {norm.get('applicant_name', '')}")
            h1.caption(
                f"{norm.get('loan_purpose', '')} · {norm.get('employment_type', '')} · "
                f"requested {fmt_num(norm.get('requested_loan_amount'))} over {norm.get('loan_tenure_months')} months"
            )
            h2.markdown(badge(label, color), unsafe_allow_html=True)

            m = st.columns(4)
            m[0].metric("Decision", DECISION_LABEL.get(rec.get("decision_status"), "—"))
            m[1].metric("Recommended amount", fmt_num(rec.get("recommended_amount")))
            m[2].metric("Tenure", f"{rec.get('recommended_tenure_months', '—')} months")
            m[3].metric("Rate tier", rec.get("interest_rate_tier", "—"))

            k = st.columns(4)
            k[0].metric("Debt-to-income", f"{fmt_num(prof.get('dti_pct'), 1)}%")
            k[1].metric("Proposed EMI", fmt_num(prof.get("proposed_monthly_emi")))
            k[2].metric("Bureau band", str(prof.get("bureau_band", "—")).replace("_", " ").title())
            k[3].metric("Credit score", prof.get("credit_score", "—"))

            left, right = st.columns(2)
            with left:
                st.markdown("**Conditions before disbursement**")
                for i, cond in enumerate(rec.get("conditions_precedent", [])):
                    st.checkbox(cond, key=f"f1_{r['application_id']}_cond_{i}")
            with right:
                st.markdown("**Key risk drivers**")
                st.markdown(chips(rec.get("key_risk_drivers", [])) or "None flagged", unsafe_allow_html=True)
                if r.get("errors"):
                    st.warning("Document issues: " + "; ".join(r["errors"]))

            st.info(f"**Why:** {rec.get('explainable_rationale', '')}")
            if r.get("secondary_check_notes") and r["risk_tier"] == "MEDIUM_RISK":
                with st.expander("🧑‍💼 Credit analyst notes (CrewAI)"):
                    st.markdown(r["secondary_check_notes"])
            render_audit(r["audit_trail"])
            render_raw(rec)


# ---------- F2 ----------
def invoke_f2(row_dict: Dict[str, Any]) -> Dict[str, Any]:
    txn_id = str(row_dict.get("transaction_id") or row_dict.get("record_id") or "TXN-F2")
    out = build_fraud_graph().invoke({
        "transaction_id": txn_id,
        "raw_transaction": row_dict,
        "velocity_signal": {},
        "device_signal": {},
        "location_signal": {},
        "merchant_signal": {},
        "behavior_signal": {},
        "fraud_risk_score": 0.0,
        "risk_band": "LOW",
        "action_taken": "ALLOW",
        "review_notes": "",
        "branch_timeouts": [],
        "audit_trail": [],
    })
    out["_customer"] = row_dict.get("customer_id") or row_dict.get("subject_name") or ""
    return out


def render_f2(results: List[Dict[str, Any]]):
    ok = [r for r in results if "_error" not in r]
    cols = st.columns(5)
    cols[0].metric("Transactions", len(results))
    for col, (action, (_, label)) in zip(cols[1:], ACTION_STYLE.items()):
        col.metric(label, sum(1 for r in ok if r["action_taken"] == action))

    summary = pd.DataFrame([{
        "Transaction": r["transaction_id"],
        "Customer": r.get("_customer", ""),
        "Action": ACTION_STYLE[r["action_taken"]][1],
        "Risk band": r["risk_band"],
        "Score": r["fraud_risk_score"],
        "Latency (ms)": r["_latency_ms"],
    } for r in ok])
    if not summary.empty:
        st.dataframe(
            summary,
            **STRETCH,
            hide_index=True,
            column_config={"Score": st.column_config.ProgressColumn("Score", min_value=0, max_value=100, format="%.1f")},
        )
        download(summary, "f2_fraud_results.csv", "f2_dl")

    for r in results:
        if "_error" in r:
            st.error(f"A transaction failed: {r['_error']}")
            continue
        color, label = ACTION_STYLE[r["action_taken"]]
        with card():
            h1, h2 = st.columns([4, 1])
            h1.markdown(f"#### {r['transaction_id']} · {r.get('_customer', '')}")
            beh = r["behavior_signal"]
            loc = r["location_signal"]
            h1.caption(
                f"Amount {fmt_num(beh.get('amount'))} (usual {fmt_num(beh.get('historical_avg_amount'))}) · "
                f"{loc.get('last_location', '')} → {loc.get('location', '')}"
            )
            h2.markdown(badge(label, color), unsafe_allow_html=True)

            m = st.columns(4)
            m[0].metric("Fraud score", f"{r['fraud_risk_score']:.1f} / 100")
            m[1].metric("Risk band", r["risk_band"].title())
            m[2].metric("Latency", f"{r['_latency_ms']} ms")
            m[3].metric("Timeouts", len(r["branch_timeouts"]))
            st.progress(min(r["fraud_risk_score"] / 100, 1.0), text="Overall fraud risk")

            st.markdown("**Signal breakdown** (risk 0 = safe, 1 = risky; weight in brackets)")
            left, right = st.columns(2)
            for i, (name, sig_key, risk_key, weight) in enumerate(SIGNALS):
                val = float(r[sig_key].get(risk_key, 0.0) or 0.0)
                target = left if i % 2 == 0 else right
                target.progress(min(val, 1.0), text=f"{name} ({weight}): {val:.2f}")

            if loc.get("impossible_travel"):
                st.warning("📍 Impossible travel: location changed within an hour of the last transaction.")
            if r["branch_timeouts"]:
                st.warning("⏱️ " + "; ".join(r["branch_timeouts"]))

            note = r["review_notes"]
            if r["action_taken"] == "HOLD_FOR_REVIEW":
                with st.expander("🕵️ Fraud investigator summary (CrewAI)", expanded=True):
                    st.markdown(note)
            elif r["action_taken"] == "ALLOW":
                st.success(note)
            elif r["action_taken"] == "CHALLENGE":
                st.warning(note)
            else:
                st.error(note)
            render_audit(r["audit_trail"])
            render_raw({k: v for k, v in r.items() if not k.startswith("_") and k != "raw_transaction"})


# ---------- F3 ----------
def invoke_f3(row_dict: Dict[str, Any]) -> Dict[str, Any]:
    req_id = str(row_dict.get("request_id") or row_dict.get("record_id") or "REQ-F3")
    raw_q = str(row_dict.get("raw_query") or row_dict.get("status_or_hint") or "")
    hint = str(row_dict.get("ticker_or_topic") or row_dict.get("subject_name") or "")
    return build_research_graph().invoke({
        "request_id": req_id,
        "raw_query": raw_q,
        "ticker_or_topic": hint,
        "route_type": "AMBIGUOUS_FALLBACK",
        "classification_confidence": 0.0,
        "branch_findings": {},
        "standardized_response": {},
        "audit_trail": [],
    })


def render_list(items: List[str], empty: str = "Nothing listed."):
    if not items:
        st.caption(empty)
    for item in items:
        st.markdown(f"- {item}")


def render_f3(results: List[Dict[str, Any]]):
    ok = [r for r in results if "_error" not in r]
    cols = st.columns(5)
    cols[0].metric("Requests", len(results))
    for col, (route, (_, label)) in zip(cols[1:], ROUTE_STYLE.items()):
        col.metric(label, sum(1 for r in ok if r["route_type"] == route))

    summary = pd.DataFrame([{
        "Request": r["request_id"],
        "Subject": r["ticker_or_topic"],
        "Route": ROUTE_STYLE[r["route_type"]][1],
        "Confidence": round(r["classification_confidence"], 2),
        "Findings": len(r["standardized_response"].get("key_findings", [])),
        "Open questions": len(r["standardized_response"].get("unanswered_questions", [])),
    } for r in ok])
    if not summary.empty:
        st.dataframe(
            summary,
            **STRETCH,
            hide_index=True,
            column_config={"Confidence": st.column_config.ProgressColumn("Confidence", min_value=0, max_value=1, format="%.2f")},
        )
        download(summary, "f3_research_results.csv", "f3_dl")

    for r in results:
        if "_error" in r:
            st.error(f"A request failed: {r['_error']}")
            continue
        resp = r["standardized_response"]
        color, label = ROUTE_STYLE[r["route_type"]]
        with card():
            h1, h2 = st.columns([4, 1])
            h1.markdown(f"#### {r['request_id']} · {r['ticker_or_topic']}")
            h1.markdown(f"> {r['raw_query']}")
            h2.markdown(badge(label, color), unsafe_allow_html=True)
            st.progress(min(r["classification_confidence"], 1.0),
                        text=f"Classifier confidence: {r['classification_confidence']:.2f} (fallback below 0.65)")

            if r["route_type"] == "AMBIGUOUS_FALLBACK":
                need = r["branch_findings"].get("ambiguous_fallback", {}).get("needed_clarification")
                st.warning(f"🤔 The request is too vague to route. {need or ''}")

            t1, t2, t3, t4, t5 = st.tabs([
                f"💡 Key findings ({len(resp.get('key_findings', []))})",
                f"⚠️ Risks ({len(resp.get('risks', []))})",
                f"📌 Assumptions ({len(resp.get('assumptions', []))})",
                f"📚 Sources ({len(resp.get('sources', []))})",
                f"❔ Open questions ({len(resp.get('unanswered_questions', []))})",
            ])
            with t1:
                render_list(resp.get("key_findings", []))
            with t2:
                render_list(resp.get("risks", []))
            with t3:
                render_list(resp.get("assumptions", []))
            with t4:
                render_list(resp.get("sources", []))
            with t5:
                render_list(resp.get("unanswered_questions", []))
            render_audit(r["audit_trail"])
            render_raw(resp)


# ==========================================
# 6. STREAMLIT TABS (F1, F2, F3)
# ==========================================
for key in ("f1_results", "f2_results", "f3_results"):
    st.session_state.setdefault(key, [])

tab_f1, tab_f2, tab_f3 = st.tabs([
    "💳 F1: Loan Credit Assessment",
    "🛡️ F2: Payment Fraud Detection",
    "📈 F3: Investment Research Router",
])

TABS = [
    (tab_f1, "f1", "Scenario F1 — Loan Application Credit Assessment",
     "Checks documents, affordability and credit history, then recommends a decision with conditions.",
     "loan_applications_test_data.csv", "F1_LOAN", ["application_id", "record_id"], None, invoke_f1, render_f1),
    (tab_f2, "f2", "Scenario F2 — Parallel Fraud Signals & Policy Router",
     "Scores each transaction from five parallel signals and decides to allow, challenge, hold or decline.",
     "fraud_transactions_test_data.csv", "F2_FRAUD", ["transaction_id", "record_id"], None, invoke_f2, render_f2),
    (tab_f3, "f3", "Scenario F3 — Investment Research Request Router",
     "Classifies each research request, routes it to the right analysis and returns a standard response.",
     "research_requests_test_data.csv", "F3_RESEARCH", ["request_id", "record_id"], "raw_query",
     invoke_f3, render_f3),
]

for tab, key, heading, blurb, default_csv, tag, id_cols, text_col, invoke_fn, render_fn in TABS:
    with tab:
        st.subheader(heading)
        st.caption(blurb)
        uploaded = st.file_uploader(
            f"Upload {default_csv} (or finance_capstone_sample_data.csv)",
            type=["csv"],
            key=f"{key}_uploader",
        )
        df = load_csv(uploaded, tag, default_csv, text_col)
        if df is None or df.empty:
            st.info("⬆️ Upload a CSV file above to get started.")
            continue

        with st.expander(f"📄 Preview input data ({len(df)} rows)"):
            st.dataframe(df, **STRETCH, hide_index=True)

        rows, clear = pick_rows(df, id_cols, key)
        if clear:
            st.session_state[f"{key}_results"] = []
        if rows is not None:
            st.session_state[f"{key}_results"] = run_rows(rows, heading.split(" — ")[0], invoke_fn)

        if st.session_state[f"{key}_results"]:
            st.divider()
            render_fn(st.session_state[f"{key}_results"])
