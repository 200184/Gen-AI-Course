"""Headless UI test: chat -> approval queue -> approve -> refund processed (offline demo mode)."""
import os

os.environ["REFUND_AGENT_TODAY"] = "2026-12-16"
for k in ("ANTHROPIC_API_KEY", "GOOGLE_API_KEY", "GEMINI_API_KEY"):
    os.environ.pop(k, None)

from streamlit.testing.v1 import AppTest  # noqa: E402

from app import store  # noqa: E402


def test_ui_refund_approval_flow():
    store.STORE.__init__()
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    assert at.sidebar.radio[0].value.startswith("Offline")

    at.chat_input[0].set_value("I want to return my headphones, order ORD-1001").run()
    assert any("waiting for human approval" in i.value for i in at.info)

    approve = next(b for b in at.button if "Approve" in b.label)
    approve.click().run()

    assert not at.info
    chat = " ".join(m.markdown[0].value for m in at.chat_message if m.markdown)
    assert "processed" in chat
    assert store.STORE.get("ORD-1001")["refund_status"] == "processed"


def test_ui_ineligible_order():
    store.STORE.__init__()
    at = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    at.chat_input[0].set_value("refund ORD-1002 please").run()
    chat = " ".join(m.markdown[0].value for m in at.chat_message if m.markdown)
    assert "isn't eligible" in chat
    assert not at.info
