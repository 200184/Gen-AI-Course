"""Central configuration."""
import os
from datetime import date
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ORDERS_FILE = DATA_DIR / "orders.json"
POLICY_FILE = DATA_DIR / "refund_policy.md"

# LLM provider: "gemini" or "anthropic". Default: Gemini if GOOGLE_API_KEY is set.
_has_google = bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"))
PROVIDER = os.getenv("LLM_PROVIDER", "gemini" if _has_google else "anthropic").lower()

# Gemini
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash")
GEMINI_THINKING_LEVEL = os.getenv("GEMINI_THINKING_LEVEL")  # e.g. "low"; unset = model default

# Claude
CLAUDE_MODEL = os.getenv("REFUND_AGENT_MODEL", "claude-opus-5-5")
EFFORT = os.getenv("REFUND_AGENT_EFFORT", "medium")
USE_FALLBACKS = os.getenv("REFUND_AGENT_FALLBACKS", "1") == "1"

CURRENCY = "INR"
SUPERVISOR_THRESHOLD = 15000.0  # policy section 7, in INR


def format_inr(amount: float) -> str:
    """Indian digit grouping: 1234567.5 -> ₹12,34,567.50 (paise shown only when non-zero)."""
    whole, paise = divmod(round(amount * 100), 100)
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(i - 2, 0):i] for i in range(len(head), 0, -2)][::-1])
        s = f"{head},{tail}"
    return f"₹{s}" + (f".{paise:02d}" if paise else "")


def today() -> date:
    """Override with REFUND_AGENT_TODAY=YYYY-MM-DD for demos/tests."""
    override = os.getenv("REFUND_AGENT_TODAY")
    return date.fromisoformat(override) if override else date.today()
