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
    page_title="Finance Multi-Workflow Lab (F1, F2, F3)",
    page_icon="🏦",
    layout="wide",
)

st.title("🏦 Finance Multi-Workflow Lab — Scenarios F1, F2 & F3")
st.caption("LangGraph + CrewAI + LangChain powered by **gemini-3.6-flash** (Zero OpenAI dependencies)")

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
# 5. STREAMLIT TABS (F1, F2, F3)
# ==========================================
tab_f1, tab_f2, tab_f3 = st.tabs([
    "💳 F1: Loan Credit Assessment",
    "🛡️ F2: Payment Fraud Detection",
    "📈 F3: Investment Research Router",
])

with tab_f1:
    st.subheader("Scenario F1 — Loan Application Credit Assessment")
    f1_file = st.file_uploader(
        "Upload loan_applications_test_data.csv (or finance_capstone_sample_data.csv)",
        type=["csv"],
        key="f1_uploader",
    )
    f1_df = None
    if f1_file is not None:
        f1_df = pd.read_csv(f1_file)
        if "scenario" in f1_df.columns:
            f1_df = f1_df[f1_df["scenario"] == "F1_LOAN"].reset_index(drop=True)
    elif os.path.exists("loan_applications_test_data.csv"):
        f1_df = pd.read_csv("loan_applications_test_data.csv")

    if f1_df is not None and not f1_df.empty:
        st.dataframe(f1_df, use_container_width=True)
        if st.button("Run F1 Loan Assessment", type="primary", key="run_f1"):
            f1_graph = build_f1_graph()
            for _, row in f1_df.iterrows():
                row_dict = row.to_dict()
                app_id = str(row_dict.get("application_id") or row_dict.get("record_id") or "APP-F1")
                out = f1_graph.invoke({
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
                with st.expander(f"{out['application_id']} → {out['risk_tier']}"):
                    st.json(out["final_recommendation"])
                    st.code("\n".join(out["audit_trail"]), language="text")
    else:
        st.info("Upload a CSV file above to test Scenario F1.")

with tab_f2:
    st.subheader("Scenario F2 — Parallel Fraud Signals & Policy Router")
    f2_file = st.file_uploader(
        "Upload fraud_transactions_test_data.csv (or finance_capstone_sample_data.csv)",
        type=["csv"],
        key="f2_uploader",
    )
    f2_df = None
    if f2_file is not None:
        f2_df = pd.read_csv(f2_file)
        if "scenario" in f2_df.columns:
            f2_df = f2_df[f2_df["scenario"] == "F2_FRAUD"].reset_index(drop=True)
    elif os.path.exists("fraud_transactions_test_data.csv"):
        f2_df = pd.read_csv("fraud_transactions_test_data.csv")

    if f2_df is not None and not f2_df.empty:
        st.dataframe(f2_df, use_container_width=True)
        if st.button("Run F2 Fraud Graph", type="primary", key="run_f2"):
            f2_graph = build_fraud_graph()
            summary = []
            for _, r in f2_df.iterrows():
                r_dict = r.to_dict()
                txn_id = str(r_dict.get("transaction_id") or r_dict.get("record_id") or "TXN-F2")
                t0 = time.perf_counter()
                out = f2_graph.invoke({
                    "transaction_id": txn_id,
                    "raw_transaction": r_dict,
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
                ms = round((time.perf_counter() - t0) * 1000, 1)
                summary.append({
                    "Transaction ID": out["transaction_id"],
                    "Action": out["action_taken"],
                    "Risk Band": out["risk_band"],
                    "Score": out["fraud_risk_score"],
                    "Latency (ms)": ms,
                })
                with st.expander(f"{out['transaction_id']} → {out['action_taken']} (Score: {out['fraud_risk_score']})"):
                    st.write(out["review_notes"])
                    st.code("\n".join(out["audit_trail"]), language="text")
            st.dataframe(pd.DataFrame(summary), use_container_width=True)
    else:
        st.info("Upload a CSV file above to test Scenario F2.")

with tab_f3:
    st.subheader("Scenario F3 — Investment Research Request Router")
    f3_file = st.file_uploader(
        "Upload research_requests_test_data.csv (or finance_capstone_sample_data.csv)",
        type=["csv"],
        key="f3_uploader",
    )
    f3_df = None
    if f3_file is not None:
        f3_df = pd.read_csv(f3_file)
        if "scenario" in f3_df.columns:
            f3_df = f3_df[f3_df["scenario"] == "F3_RESEARCH"].reset_index(drop=True)
    elif os.path.exists("research_requests_test_data.csv"):
        f3_df = pd.read_csv("research_requests_test_data.csv")

    if f3_df is not None and not f3_df.empty:
        st.dataframe(f3_df, use_container_width=True)
        if st.button("Run F3 Research Router", type="primary", key="run_f3"):
            f3_graph = build_research_graph()
            for _, r in f3_df.iterrows():
                r_dict = r.to_dict()
                req_id = str(r_dict.get("request_id") or r_dict.get("record_id") or "REQ-F3")
                raw_q = str(r_dict.get("raw_query") or r_dict.get("status_or_hint") or "")
                hint = str(r_dict.get("ticker_or_topic") or r_dict.get("subject_name") or "")
                out = f3_graph.invoke({
                    "request_id": req_id,
                    "raw_query": raw_q,
                    "ticker_or_topic": hint,
                    "route_type": "AMBIGUOUS_FALLBACK",
                    "classification_confidence": 0.0,
                    "branch_findings": {},
                    "standardized_response": {},
                    "audit_trail": [],
                })
                with st.expander(f"{out['request_id']} → {out['route_type']}"):
                    st.json(out["standardized_response"])
                    st.code("\n".join(out["audit_trail"]), language="text")
    else:
        st.info("Upload a CSV file above to test Scenario F3.")