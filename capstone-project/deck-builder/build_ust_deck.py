"""Step 2 of the deck build: create Smart_Financial_Assistant_Capstone.pptx on the UST template.

Usage:
    python build_ust_deck.py base_clean.pptx ../Smart_Financial_Assistant_Capstone.pptx

base_clean.pptx is the UST template with its sample slides removed (see strip_template.py).
Slide content and speaker notes are based on ../finance-capstone-project.py and the Scenario CSVs.
Requires python-pptx.
"""
import sys
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE, MSO_CONNECTOR
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.oxml.ns import qn
from lxml import etree

BASE = sys.argv[1]
OUT = sys.argv[2]

TEAL = "006E74"
LTEAL = "0097AC"
NAVY = "003C51"
SAND = "ECECE1"
PURPLE = "881E87"
GREEN = "01B27C"
CORAL = "FC6A59"
GREY = "7A7480"
INK = "231F20"
WHITE = "FFFFFF"

prs = Presentation(BASE)
LAYOUTS = {l.name.strip(): l for l in prs.slide_masters[0].slide_layouts}


def add(name):
    return prs.slides.add_slide(LAYOUTS[name])


def rgb(h):
    return RGBColor.from_string(h)


def _run(p, text, size=None, bold=False, color=INK):
    r = p.add_run()
    r.text = text
    if size:
        r.font.size = Pt(size)
    r.font.bold = bold
    r.font.color.rgb = rgb(color)
    return r


def no_bullet(p):
    pPr = p._p.get_or_add_pPr()
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum"):
        for el in pPr.findall(qn(tag)):
            pPr.remove(el)
    pPr.set("marL", "0")
    pPr.set("indent", "0")
    etree.SubElement(pPr, qn("a:buNone"))


def fill_ph(ph, items):
    """items: list of (text, kind) where kind in {'h','p','b'}: heading, plain para, bullet.
    A tuple (bold_lead, rest, 'lead') writes a bold lead-in followed by normal text."""
    tf = ph.text_frame
    first = True
    for it in items:
        p = tf.paragraphs[0] if first else tf.add_paragraph()
        first = False
        kind = it[-1]
        if kind == "h":
            no_bullet(p)
            _run(p, it[0], bold=True)
            p.space_after = Pt(8)
        elif kind == "p":
            no_bullet(p)
            _run(p, it[0])
            p.space_after = Pt(6)
        elif kind == "lead":
            no_bullet(p)
            _run(p, it[0], bold=True)
            _run(p, it[1])
            p.space_after = Pt(10)
        else:  # bullet
            _run(p, it[0])
            p.space_after = Pt(6)


def tb(slide, x, y, w, h, text, size=16, bold=False, color=INK, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    s = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = s.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    for i, line in enumerate(text.split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        _run(p, line, size, bold, color)
    return s


def box(slide, x, y, w, h, title, sub=None, fill=SAND, tcolor=INK, tsize=16, ssize=14,
        align=PP_ALIGN.LEFT):
    s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    s.fill.solid()
    s.fill.fore_color.rgb = rgb(fill)
    s.line.fill.background()
    s.shadow.inherit = False
    tf = s.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = tf.margin_right = Inches(0.15)
    tf.margin_top = tf.margin_bottom = Inches(0.05)
    p = tf.paragraphs[0]
    p.alignment = align
    _run(p, title, tsize, True, tcolor)
    if sub:
        p2 = tf.add_paragraph()
        p2.alignment = align
        _run(p2, sub, ssize, False, tcolor)
    return s


def arrow(slide, x1, y1, x2, y2):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = rgb(GREY)
    c.line.width = Pt(1.75)
    ln = c.line._get_or_add_ln()
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")


def lede(slide, text):
    tb(slide, 0.4, 1.35, 12.53, 0.5, text, size=18)


def bar(slide, text, y=5.9, h=0.75, size=15):
    box(slide, 0.4, y, 12.53, h, text, fill=SAND, tsize=size)


def table(slide, y, col_w, rows, row_h=0.5, size=14):
    t = slide.shapes.add_table(len(rows), len(col_w), Inches(0.4), Inches(y), Inches(sum(col_w)),
                               Inches(row_h * len(rows))).table
    for j, cw in enumerate(col_w):
        t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        t.rows[i].height = Inches(row_h)
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.margin_left = c.margin_right = Inches(0.1)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.fill.solid()
            c.fill.fore_color.rgb = rgb(TEAL if i == 0 else (WHITE if i % 2 else SAND))
            p = c.text_frame.paragraphs[0]
            c.text_frame.word_wrap = True
            if i == 0:
                _run(p, str(val), size, True, WHITE)
            else:
                _run(p, str(val), size, j == len(row) - 1, INK)


def drop_ph(slide, idx):
    for ph in slide.placeholders:
        if ph.placeholder_format.idx == idx:
            ph._element.getparent().remove(ph._element)
            return


NOTES = []

# 1 ---------------------------------------------------------------- Cover
s = add("Cover slide option 7")
drop_ph(s, 10)
s.placeholders[1].text = "Smart Financial Assistant"
s.placeholders[11].text = "Finance multi-workflow lab: loan credit, payment fraud and investment research"
s.placeholders[12].text = "Gen AI course capstone project"
NOTES.append(
    "Hi everyone. My capstone is a Smart Financial Assistant: one Streamlit app that runs three finance "
    "workflows (loan credit assessment, payment fraud detection and investment research routing). "
    "It's built with LangGraph for the workflow, CrewAI and LangChain for the AI parts, and Gemini as the model. "
    "The idea running through the whole project is to break each money decision into small steps that can be "
    "checked and explained.")

# 2 ---------------------------------------------------------------- Problem
s = add("Three Content")
s.placeholders[0].text = "The problem with one big prompt"
fill_ph(s.placeholders[1], [("1  Rigid logic", "h"),
        ("One fixed script breaks as soon as a case falls outside what it was written for", "p")])
fill_ph(s.placeholders[2], [("2  Unchecked answers", "h"),
        ("A single large prompt mixes data checks and judgment, with no verification step", "p")])
fill_ph(s.placeholders[13], [("3  Hard to trust", "h"),
        ("Users get a verdict without a trail of the checks and reasons behind it", "p")])
bar(s, "The fix: split each decision into steps, run checks in parallel, and record why each decision was made.")
NOTES.append(
    "Why not just send everything to one big prompt? Three reasons. First, fixed logic breaks on cases nobody "
    "planned for. Second, one prompt mixes data checks and judgment, and nothing verifies the answer. Third, "
    "the user gets a verdict with no trail, which is not acceptable for credit or fraud decisions. "
    "So the design splits the work into steps, runs checks in parallel and records why each decision was made.")

# 3 ---------------------------------------------------------------- Workflows
s = add("Three Content")
s.placeholders[0].text = "One app, three finance workflows"
fill_ph(s.placeholders[1], [("F1 · Loan credit assessment", "h"),
        ("Ends in a conditional approval, an underwriter referral, or a hold for missing documents", "p"),
        ("Input: loan application CSV", "b"), ("Output: decision, amount, tenure, conditions", "b")])
fill_ph(s.placeholders[2], [("F2 · Payment fraud detection", "h"),
        ("Scores each transaction from five parallel signals, then picks an action", "p"),
        ("Input: transaction CSV", "b"), ("Output: Allow, Challenge, Hold or Decline", "b")])
fill_ph(s.placeholders[13], [("F3 · Investment research router", "h"),
        ("Classifies a research request and sends it to the right analysis scope", "p"),
        ("Input: research request CSV", "b"), ("Output: route, findings, risks, open questions", "b")])
bar(s, "Sidebar settings: Gemini API key, primary model gemini-3.6-flash, fallback model gemini-2.5-flash.")
NOTES.append(
    "The app has three tabs, one per scenario. F1 handles loan applications: it ends with a conditional "
    "approval, a referral to an underwriter, or a hold for missing documents. F2 scores card transactions from "
    "five signals and picks Allow, Challenge, Hold or Decline. F3 takes a research question, works out what kind "
    "of question it is, and sends it to the right analysis scope. In the sidebar the user enters a Gemini API key. "
    "The default model is gemini-3.6-flash, with gemini-2.5-flash as backup.")

# 4 ---------------------------------------------------------------- Layers
s = add("Four Content")
s.placeholders[0].text = "Four layers, one explainable decision"
fill_ph(s.placeholders[1], [("Streamlit interface", "h"),
        ("Three tabs, CSV upload, a data preview and a Run button per scenario. Holds no decision logic.", "p")])
fill_ph(s.placeholders[2], [("LangGraph workflows", "h"),
        ("Each scenario is a state graph with nodes, parallel branches and conditional routing", "p")])
fill_ph(s.placeholders[13], [("CrewAI and LangChain", "h"),
        ("LangChain makes Gemini calls with structured output. CrewAI agents review only the hard cases.", "p")])
fill_ph(s.placeholders[14], [("Reliability", "h"),
        ("Cleans rows, retries model calls, falls back to a backup model and times out slow signals", "p")])
bar(s, "LangGraph controls the flow. CrewAI agents run only when a case needs them.")
NOTES.append(
    "There are four layers. Streamlit is only the interface: upload a CSV, preview it, press Run. "
    "LangGraph holds the logic: each scenario is a state graph with nodes, parallel branches and conditional "
    "edges. LangChain makes the Gemini calls and forces structured output with Pydantic schemas. CrewAI agents "
    "only run for the hard cases. The reliability layer handles cleaning, retries, model fallback and timeouts. "
    "Keeping these apart makes each piece easy to test.")

# 5 ---------------------------------------------------------------- F1 graph
s = add("Title Only")
s.placeholders[0].text = "F1 · Loan graph: check, score, then route"
lede(s, "Income and bank checks run first. Affordability and credit checks run in parallel.")
box(s, 0.4, 3.2, 2.4, 1.1, "Validate & extract", "income + bank documents", fill=NAVY, tcolor=WHITE,
    align=PP_ALIGN.CENTER)
box(s, 3.3, 2.3, 2.5, 1.05, "Affordability", "proposed EMI, DTI, surplus", align=PP_ALIGN.CENTER)
box(s, 3.3, 4.15, 2.5, 1.05, "Credit check", "bureau band", align=PP_ALIGN.CENTER)
box(s, 6.4, 3.2, 2.1, 1.1, "Merge & classify", "risk tier", fill=NAVY, tcolor=WHITE, align=PP_ALIGN.CENTER)
arrow(s, 2.8, 3.6, 3.3, 2.82)
arrow(s, 2.8, 3.9, 3.3, 4.67)
arrow(s, 5.8, 2.82, 6.4, 3.5)
arrow(s, 5.8, 4.67, 6.4, 4.0)
tiers = [("LOW_RISK", "Conditional offer", GREEN, INK),
         ("MEDIUM_RISK", "CrewAI credit analyst review", SAND, INK),
         ("HIGH_RISK", "Senior underwriter review", CORAL, INK),
         ("ADDITIONAL_INFO_REQUIRED", "Request missing documents", NAVY, WHITE)]
for i, (t, sub, f, c) in enumerate(tiers):
    y = 1.95 + i * 0.95
    box(s, 9.2, y, 3.73, 0.82, t, sub, fill=f, tcolor=c, tsize=16, ssize=14)
    arrow(s, 8.5, 3.75, 9.2, y + 0.41)
bar(s, "All four paths go to Gemini, which writes a structured package: decision status, amount, tenure, "
       "rate tier, conditions precedent, key risk drivers and a rationale.")
NOTES.append(
    "Here is the F1 graph. The first node checks the income document and bank statement and builds clean fields. "
    "Then two branches run in parallel: affordability works out the proposed EMI, the debt-to-income ratio and "
    "the monthly surplus, and the credit branch assigns a bureau band. Both results merge into one profile and a "
    "risk tier. Each tier goes down its own path, and the medium-risk path calls a CrewAI credit analyst. "
    "Every path finishes with Gemini writing a structured recommendation. The prompt says it must never give an "
    "unconditional approval.")

# 6 ---------------------------------------------------------------- F1 rules
s = add("Title Only")
s.placeholders[0].text = "F1 · How the risk tier is decided"
lede(s, "The first rule that matches wins. Checks run in the order shown.")
table(s, 1.95, [3.4, 5.2, 3.93], [
    ["Tier", "Rule", "What happens next"],
    ["ADDITIONAL_INFO_REQUIRED", "Income or bank statement is not VALID", "Lists the missing or corrupt documents"],
    ["HIGH_RISK", "Bureau band SUBPRIME, DTI above 55%, or 2+ bounced cheques in 6 months",
     "Escalated to a senior underwriter"],
    ["LOW_RISK", "Bureau band PRIME and DTI at or below 40%", "Straight-through conditional offer"],
    ["MEDIUM_RISK", "Everything else", "CrewAI analyst adds 2–3 conditions"],
], row_h=0.62, size=15)
bar(s, "DTI = (existing EMI + proposed EMI) ÷ verified monthly income, with a 12% annual rate for the proposed "
       "EMI. PRIME: score 750+, no delinquencies, utilisation ≤ 30%, no bounced cheques. NEAR_PRIME: score 650+, "
       "≤ 1 delinquency, utilisation ≤ 60%. Otherwise SUBPRIME.", y=5.35, h=1.3, size=14)
NOTES.append(
    "These are the actual rules from the code, checked in this order. If either document isn't valid, we stop "
    "and ask for more information. Next, a subprime band, a DTI above 55 percent, or two or more bounced cheques "
    "means high risk. A prime band with DTI at or below 40 percent means low risk. Everything else is medium risk. "
    "The EMI uses a fixed 12 percent annual rate, which is one of the assumptions I come back to under limitations.")

# 7 ---------------------------------------------------------------- F1 samples
s = add("Title Only")
s.placeholders[0].text = "F1 · Six test applications"
lede(s, "Expected routes come from the test file. Applicant names are left out.")
table(s, 1.95, [2.1, 1.5, 1.7, 1.5, 3.4, 2.33], [
    ["Application", "Credit score", "Requested", "Tenure (mo)", "Bank statement", "Expected route"],
    ["APP-2026-001", "785", "300,000", "36", "VALID", "LOW_RISK"],
    ["APP-2026-002", "690", "450,000", "48", "VALID", "MEDIUM_RISK"],
    ["APP-2026-003", "580", "600,000", "60", "VALID", "HIGH_RISK"],
    ["APP-2026-004", "760", "400,000", "36", "CORRUPTED_UNREADABLE", "ADDITIONAL_INFO"],
    ["APP-2026-005", "715", "250,000", "24", "MISSING_PAGES", "ADDITIONAL_INFO"],
    ["APP-2026-006", "810", "800,000", "48", "VALID", "LOW_RISK"],
], row_h=0.5, size=15)
bar(s, "Two applications have good credit scores but unreadable or incomplete bank statements. The graph stops "
       "at a document request instead of guessing.")
NOTES.append(
    "This is the F1 test file. It has six applications, each with an expected route, and covers every tier: two "
    "low risk, one medium, one high, and two that need more information. Those two have good credit scores, but "
    "one bank statement is unreadable and the other has missing pages. That's the point: the graph doesn't guess. "
    "It asks for the documents. I left the applicant names off the slide.")

# 8 ---------------------------------------------------------------- F2 graph
s = add("Title Only")
s.placeholders[0].text = "F2 · Fraud graph: five signals at once"
lede(s, "Each signal gives a risk from 0 to 1. The weighted total is a score from 0 to 100.")
signals = [("Velocity · 20%", "Txn count in last hour, gap since last"),
           ("Device · 25%", "Low device trust means higher risk"),
           ("Location · 20%", "Location change within 60 minutes"),
           ("Merchant · 15%", "Chargeback rate, risky category"),
           ("Behaviour · 20%", "Amount vs. the usual amount")]
for i, (t, sub) in enumerate(signals):
    y = 1.95 + i * 0.8
    box(s, 0.4, y, 4.6, 0.7, t, sub, fill=SAND, tsize=16, ssize=13)
    arrow(s, 5.0, y + 0.35, 6.0, 3.95)
box(s, 6.0, 3.35, 2.1, 1.2, "Weighted score", "0 to 100", fill=NAVY, tcolor=WHITE, align=PP_ALIGN.CENTER)
acts = [("LOW · under 30  →  ALLOW", GREEN, INK), ("MEDIUM · 30–59  →  CHALLENGE", SAND, INK),
        ("HIGH · 60–79  →  HOLD FOR REVIEW", CORAL, INK), ("CRITICAL · 80+  →  DECLINE", PURPLE, WHITE)]
for i, (t, f, c) in enumerate(acts):
    y = 1.95 + i * 0.95
    box(s, 8.7, y, 4.23, 0.75, t, fill=f, tcolor=c, tsize=15)
    arrow(s, 8.1, 3.95, 8.7, y + 0.375)
bar(s, "Safety net: a signal that takes longer than 2 seconds uses a default value. A timed-out case that scores "
       "30 or more goes to hold review.", y=6.0, h=0.7)
NOTES.append(
    "F2 is fraud detection. Five signal nodes start at the same time: velocity, device trust, location, merchant "
    "risk and customer behaviour. Each returns a risk between 0 and 1. They are weighted (device trust carries the "
    "most, at 25 percent) and combined into a score from 0 to 100. The score sets the band, and the band sets the "
    "action. Each signal runs with a 2-second timeout. If one times out and the score is 30 or more, the "
    "transaction goes to hold review, where a CrewAI fraud investigator writes a short summary for the analyst.")

# 9 ---------------------------------------------------------------- F2 samples
s = add("Title Only")
s.placeholders[0].text = "F2 · Four test transactions"
lede(s, "The sample moves from a trusted device and a normal amount to an emulator device and a large wire.")
table(s, 1.95, [2.8, 2.2, 2.2, 2.6, 2.73], [
    ["Transaction", "Amount", "Device trust", "Minutes since last", "Expected action"],
    ["TXN-F2-001", "1,250", "0.95", "180", "ALLOW"],
    ["TXN-F2-002", "18,500", "0.48", "25", "CHALLENGE"],
    ["TXN-F2-003", "95,000", "0.15", "8", "HOLD_FOR_REVIEW"],
    ["TXN-F2-004", "250,000", "0.05", "3", "DECLINE"],
], row_h=0.55, size=15)
bar(s, "TXN-F2-004 combines three red flags: an emulator device, a Moscow location 3 minutes after a Chennai "
       "transaction, and an amount far above the usual 3,000.", y=5.0)
NOTES.append(
    "The four test transactions go from obviously fine to obviously bad. The first is a small grocery payment on a "
    "trusted device in the same city: allow. The last is a 250,000 wire to a high-risk merchant from an emulator "
    "device, in Moscow, three minutes after a transaction in Chennai: decline. The two in between show the "
    "challenge and hold-for-review paths.")

# 10 --------------------------------------------------------------- F3 router
s = add("Title Only")
s.placeholders[0].text = "F3 · Research router: classify first, then route"
lede(s, "Gemini labels the request. A confidence below 0.65 goes to the safe fallback.")
box(s, 0.4, 2.9, 2.3, 1.1, "Research request", "user question", fill=NAVY, tcolor=WHITE, align=PP_ALIGN.CENTER)
box(s, 3.3, 2.9, 2.6, 1.1, "Classify", "Gemini, structured output", align=PP_ALIGN.CENTER)
arrow(s, 2.7, 3.45, 3.3, 3.45)
routes = [("COMPANY_ANALYSIS", "financial statements, then news and earnings", TEAL, WHITE),
          ("MACRO_RESEARCH", "inflation, policy rates, yield curve", SAND, INK),
          ("PORTFOLIO_ANALYSIS", "sector exposure, top-5 concentration, volatility", SAND, INK),
          ("AMBIGUOUS_FALLBACK", "asks for a ticker, theme or portfolio ID", CORAL, INK)]
for i, (t, sub, f, c) in enumerate(routes):
    y = 1.95 + i * 0.95
    box(s, 6.8, y, 6.13, 0.8, t, sub, fill=f, tcolor=c, tsize=16, ssize=14)
    arrow(s, 5.9, 3.45, 6.8, y + 0.4)
tb(s, 0.4, 4.4, 5.6, 1.3, "Why the fallback exists: a vague request such as \"look into that thing we "
   "discussed\" has no clear subject, so the router asks for clarification instead of guessing.", size=16)
bar(s, "Every route ends in one standard response: route, sources, assumptions, key findings, risks and "
       "unanswered questions.")
NOTES.append(
    "F3 is a router. Gemini first classifies the request, with a confidence score, into company analysis, macro "
    "research, portfolio analysis, or ambiguous. If confidence is below 0.65, we treat it as ambiguous whatever "
    "the label. Company analysis runs two branches: financial statements, and news and earnings. Each route "
    "prepares its own scope. Then a synthesis step writes one standard response with sources, assumptions, "
    "findings, risks and open questions.")

# 11 --------------------------------------------------------------- F3 samples
s = add("Title Only")
s.placeholders[0].text = "F3 · Four test requests"
lede(s, "Expected routes come from the test file. Analyst names are left out.")
table(s, 1.95, [2.4, 5.4, 4.73], [
    ["Request", "Subject", "Expected route"],
    ["REQ-F3-001", "HDFCBANK", "COMPANY_ANALYSIS"],
    ["REQ-F3-002", "INDIA_MACRO_RATES", "MACRO_RESEARCH"],
    ["REQ-F3-003", "ALPHA_GROWTH_PORTFOLIO", "PORTFOLIO_ANALYSIS"],
    ["REQ-F3-004", "AMBIGUOUS (no clear subject)", "AMBIGUOUS_FALLBACK"],
], row_h=0.55, size=15)
bar(s, "Answers state their assumptions. Live filings and portfolio holdings are not attached, so the response "
       "says so instead of presenting them as fact.", y=5.0)
NOTES.append(
    "These are the four test requests: one company, one macro theme, one portfolio, and one deliberately vague "
    "request, 'can we look into that thing we discussed'. The vague one should land in the fallback, which asks "
    "for a ticker, theme or portfolio ID. Because no live filings or holdings are attached yet, the response is "
    "told to state its assumptions openly.")

# 12 --------------------------------------------------------------- Safeguards
s = add("Sidebar Right")
s.placeholders[0].text = "Safeguards built into the code"
fill_ph(s.placeholders[1], [
    ("Retries: ", "model calls retry on temporary errors such as 503 overload, waiting longer each time", "lead"),
    ("Model fallback: ", "the last attempt switches to the backup model, gemini-2.5-flash by default", "lead"),
    ("Crew fallback: ", "if a CrewAI review fails, the same review runs again on the backup model", "lead"),
    ("Timeouts: ", "each fraud signal has 2 seconds; a slow signal uses a safe default and is recorded", "lead"),
    ("Clean inputs: ", "older or non-standard rows are mapped to standard fields before any check", "lead"),
])
fill_ph(s.placeholders[2], [("Why it matters", "h"),
        ("Every run keeps an audit trail. Each decision lists the checks and fallbacks behind it.", "p"),
        ("Clean data in, traceable decisions out", "h")])
NOTES.append(
    "These are the safeguards in the code. Model calls retry on temporary errors such as a 503 overload, waiting "
    "longer each time, and the final attempt switches to the backup model. CrewAI reviews have the same fallback. "
    "Fraud signals are time-limited and fall back to a neutral value. Rows in an older format are converted to the "
    "standard fields before any check runs. And every node writes to an audit trail, which the app shows under "
    "each result.")

# 13 --------------------------------------------------------------- Challenges
s = add("Two Content")
s.placeholders[0].text = "Challenges and limitations"
fill_ph(s.placeholders[1], [("Challenges we solved", "h"),
        ("Inconsistent model output: structured schemas for every decision", "b"),
        ("Messy CSV files: validation and defaults run before any decision", "b"),
        ("Mixed data formats: older row layouts are mapped to standard fields", "b"),
        ("Slow, costly agents: CrewAI runs only for borderline loans and held transactions", "b")])
fill_ph(s.placeholders[2], [("Limitations", "h"),
        ("Built and tested on sample CSV data, not live bank or market feeds", "b"),
        ("Fixed assumptions: a 12% loan rate and hand-set fraud weights, not calibrated on labelled data", "b"),
        ("Not financial or legal advice; outputs need human review", "b")])
NOTES.append(
    "Some challenges along the way. Model output wasn't consistent, so every AI step returns a Pydantic schema. "
    "The CSVs were messy, so there are safe conversion helpers for blanks and odd number formats. Agents are slow "
    "and cost money, so CrewAI only runs where it adds value. As for limitations: this has only been tested on "
    "sample data, the loan rate and fraud weights are assumptions rather than calibrated values, and none of this "
    "is financial advice. A human still has to review the output.")

# 14 --------------------------------------------------------------- Next
s = add("Four Content")
s.placeholders[0].text = "What comes next"
fill_ph(s.placeholders[1], [("Measured evaluation", "h"),
        ("Compare outputs with the expected routes and actions, and track accuracy and false alarms", "p")])
fill_ph(s.placeholders[2], [("Live data feeds", "h"),
        ("Connect bank statements, bureau and market APIs in place of uploaded CSV files", "p")])
fill_ph(s.placeholders[13], [("Human review queue", "h"),
        ("Let analysts approve, correct or override flagged decisions in Streamlit", "p")])
fill_ph(s.placeholders[14], [("More scenarios", "h"),
        ("Add budgeting and insurance claims using the same graph pattern", "p")])
bar(s, "The test files already hold expected routes and actions, so evaluation can start right away.")
NOTES.append(
    "Next steps. First, proper evaluation: the test files already contain expected routes and actions, so I can "
    "measure accuracy and false alarms automatically. After that: live data feeds in place of CSV uploads, a "
    "review queue in Streamlit where analysts can override decisions, and more scenarios built on the same "
    "graph pattern.")

# 15 --------------------------------------------------------------- Questions
s = add("Questions")
s.placeholders[0].text = "Questions?"
NOTES.append(
    "Thank you. I'm happy to take questions, or to show a live run of any of the three workflows.")

# 16 --------------------------------------------------------------- Closing
s = add("Closing boundless impact slide 01")
NOTES.append(
    "To sum up: break the decision into steps, run independent checks in parallel, and explain every answer.")

assert len(NOTES) == len(prs.slides)
for sl, n in zip(prs.slides, NOTES):
    sl.notes_slide.notes_text_frame.text = n

prs.save(OUT)
print("saved", OUT, len(prs.slides))
