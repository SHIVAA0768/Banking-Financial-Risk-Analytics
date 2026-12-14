"""
Streamlit application - Banking & Financial Risk Analytics: AI Report Generator.
Run:  streamlit run app.py
Screens: 1 Upload Data | 2 Financial Summary | 3 Ask AI | 4 Generate Report | 5 Scenario Analysis
"""
from datetime import date
import pandas as pd
import streamlit as st

import config
import analysis
import validation
import ai_report
import report_builder
from utils import fmt_kpi, fmt_money

st.set_page_config(page_title=config.APP_TITLE, page_icon="🏦", layout="wide")

SCREENS = ["1. Upload Data", "2. Financial Summary", "3. Ask AI",
           "4. Generate Report", "5. Scenario Analysis (optional)"]
STARTERS = ["Which branch has the highest outstanding amount?",
            "Which loan category has the largest total loan amount?",
            "How many loans are overdue?",
            "Which branch should management review first based on the available overdue figures?",
            "What changed most noticeably in the repayment summary?",
            "What will the default rate be next year?   (unsupported - should be refused)"]


# ------------------------------------------------------------------ state
def init_state():
    for k, v in {"analysis": None, "data": None, "validation": None, "workbook_name": None,
                 "sig": None, "qa_history": [], "ai_cache": {}, "report": None,
                 "scenario": None}.items():
        st.session_state.setdefault(k, v)


def load_into_state(file_obj, name, sig):
    data, val = validation.load_and_validate_workbook(file_obj, name)
    st.session_state.update(validation=val, data=data or None, workbook_name=name, sig=sig,
                            analysis=None, qa_history=[], ai_cache={}, report=None, scenario=None)
    if val.ok:
        st.session_state.analysis = analysis.analyse(data)


def require_data():
    if st.session_state.analysis is None:
        st.info("Please upload a valid workbook on screen 1 first.")
        st.stop()
    return st.session_state.analysis


def sidebar():
    st.sidebar.title("🏦 Risk Analytics AI")
    screen = st.sidebar.radio("Screen", SCREENS)
    st.sidebar.divider()
    st.sidebar.subheader("AI settings")
    choice = st.sidebar.selectbox("AI backend", ["Ollama (local model)", "Offline rule-based (no LLM)"])
    model = st.sidebar.text_input("Ollama model", config.OLLAMA_MODEL)
    host = st.sidebar.text_input("Ollama host", config.OLLAMA_HOST)
    if st.sidebar.button("Test Ollama connection"):
        ok, _, msg = ai_report.ollama_status(host)
        (st.sidebar.success if ok else st.sidebar.error)(msg)
    st.sidebar.caption("If Ollama is unreachable the app automatically falls back to the offline "
                       "rule-based writer and tells you so.")
    st.sidebar.divider()
    st.sidebar.caption(config.SYNTHETIC_DISCLAIMER)
    backend = "ollama" if choice.startswith("Ollama") else "offline"
    return screen, ai_report.AISettings(backend=backend, model=model, host=host)


def show_ai(resp: ai_report.AIResponse):
    if resp.mode == "offline-fallback":
        st.warning(resp.note)
    elif resp.mode == "guard":
        st.info(resp.note)
    if resp.unsupported_numbers:
        st.warning("⚠️ These numbers in the AI text were not found in the supplied data - verify before use: "
                   + ", ".join(resp.unsupported_numbers))
    st.markdown(resp.text)
    label = {"offline": "offline rule-based writer", "offline-fallback": "offline rule-based writer (fallback)",
             "guard": "rule-based guard (no model call)"}.get(resp.mode, resp.mode.replace("ollama:", "Ollama model "))
    st.caption(f"🤖 AI-generated interpretation - produced by {label}. Python calculated every figure. "
               "Human review required.")
    with st.expander("Show the prompt that was sent"):
        st.code(resp.prompt or "(no prompt - not sent to a model)", language="text")


def cached(key, fn):
    if key not in st.session_state.ai_cache:
        st.session_state.ai_cache[key] = fn()
    return st.session_state.ai_cache[key]


# ------------------------------------------------------------------ screens
def screen_upload():
    st.header("1. Upload Data")
    st.write("Upload the final Part 1 workbook (**Banking_Risk_Analysis_Final.xlsx**). "
             "Expected sheets: " + ", ".join(f"`{s}`" for s in config.REQUIRED_COLUMNS))
    up = st.file_uploader("Excel workbook (.xlsx)", type=None)
    if up is not None:
        sig = (up.name, up.size)
        if st.session_state.sig != sig:
            with st.spinner("Reading and validating workbook..."):
                load_into_state(up, up.name, sig)
    if config.SAMPLE_WORKBOOK.exists() and st.button("Load bundled SYNTHETIC test workbook (for testing only)"):
        with st.spinner("Loading sample workbook..."):
            load_into_state(config.SAMPLE_WORKBOOK, config.SAMPLE_WORKBOOK.name, ("sample", 0))

    val = st.session_state.validation
    if val is None:
        return
    st.subheader(f"File: {st.session_state.workbook_name}")
    if not val.ok:
        st.error("Validation failed - analysis has been stopped.")
        for e in val.errors:
            st.error(e)
        return
    st.success("Validation passed.")
    for w in val.warnings:
        st.warning(w)
    c = st.columns(len(val.record_counts))
    for col, (sheet, n) in zip(c, val.record_counts.items()):
        col.metric(sheet, f"{n:,} records")
    tabs = st.tabs(list(st.session_state.data))
    for tab, (sheet, df) in zip(tabs, st.session_state.data.items()):
        with tab:
            st.dataframe(df.head(15), width="stretch")
            st.caption(f"Showing first 15 of {len(df):,} rows.")


def screen_summary():
    st.header("2. Financial Summary")
    res = require_data()
    st.caption(f"Reporting period: **{res.reporting_period}** | Amounts in {config.CURRENCY} | "
               "All figures calculated by Python (Pandas).")
    k = res.kpis
    for keys in (["total_customers", "total_loans", "total_loan_amount", "repayments_received"],
                 ["outstanding_amount", "overdue_loan_count", "overdue_percentage", "collection_rate_pct"]):
        cols = st.columns(4)
        for col, key in zip(cols, keys):
            col.metric(config.KPI_LABELS[key][0], fmt_kpi(key, k[key]))
    for n in res.notes:
        st.info(n)
    with st.expander("KPI definitions"):
        for key, txt in config.KPI_DEFINITIONS.items():
            st.markdown(f"- **{config.KPI_LABELS.get(key, (key,))[0]}** - {txt}")
    t = res.tables
    st.subheader("Branch summary")
    st.dataframe(analysis.pretty(t["branch"]), width="stretch", hide_index=True)
    st.bar_chart(t["branch"].set_index("Branch_Name")["Outstanding_Amount"])
    st.subheader("Loan-category summary")
    st.dataframe(analysis.pretty(t["loan_type"]), width="stretch", hide_index=True)
    if "risk" in t:
        st.subheader("Risk distribution (simplified Part 1 categories)")
        st.dataframe(analysis.pretty(t["risk"]), width="stretch", hide_index=True)
    if "monthly" in t:
        st.subheader("Monthly repayment trend")
        st.line_chart(t["monthly"].set_index("Month")[["Amount_Due", "Repayments_Received", "Outstanding_Amount"]])
        st.dataframe(analysis.pretty(t["monthly"]), width="stretch", hide_index=True)
    st.subheader("Loan status (all loans in the workbook)")
    st.dataframe(analysis.pretty(t["status"]), width="stretch", hide_index=True)


def screen_ask(settings):
    st.header("3. Ask AI")
    res = require_data()
    tab_q, tab_i = st.tabs(["💬 Ask a question", "💡 Insights & recommendations"])
    with tab_q:
        pick = st.selectbox("Starter questions", ["(type my own)"] + STARTERS)
        default = "" if pick.startswith("(") else pick.split("   (")[0]
        q = st.text_area("Your question", value=default, height=80,
                         placeholder="e.g. Which branch has the highest outstanding amount?")
        if st.button("Ask", type="primary") and q.strip():
            with st.spinner("Thinking..."):
                resp, support = ai_report.answer_question(q.strip(), res, settings)
            st.session_state.qa_history.insert(0, (q.strip(), resp, support))
        for i, (q_, resp, support) in enumerate(st.session_state.qa_history):
            with st.container(border=True):
                st.markdown(f"**Q:** {q_}")
                show_ai(resp)
                if support:
                    with st.expander("Supporting figures (Python-calculated)", expanded=(i == 0)):
                        for name, df in support.items():
                            st.markdown(f"**{name}**")
                            st.dataframe(df, width="stretch", hide_index=True)
    with tab_i:
        st.subheader("Measurable observations (calculated by Python)")
        st.dataframe(pd.DataFrame([{"ID": o["ID"], "Observation": o["Observation"]} for o in res.observations]),
                     width="stretch", hide_index=True)
        if st.button("Generate AI explanation & recommendations"):
            with st.spinner("Generating..."):
                st.session_state.ai_cache["insights"] = ai_report.generate_insights(res, settings)
                st.session_state.ai_cache["recommendations"] = ai_report.generate_recommendations(res, settings)
        if "insights" in st.session_state.ai_cache:
            st.subheader("AI explanation (possible interpretations)")
            show_ai(st.session_state.ai_cache["insights"])
            st.subheader("AI-suggested areas to review")
            show_ai(st.session_state.ai_cache["recommendations"])
            st.warning("Human review: check each recommendation is supported by its observation before use.")


def screen_report(settings):
    st.header("4. Generate Report")
    res = require_data()
    period = st.text_input("Reporting period", value=res.reporting_period)
    charts = st.checkbox("Include charts", value=True)
    if st.button("Generate management report", type="primary"):
        with st.spinner("Generating AI sections and building the report..."):
            cache = st.session_state.ai_cache
            cache["executive_summary"] = ai_report.generate_executive_summary(res, settings)
            cache["insights"] = ai_report.generate_insights(res, settings)
            cache["recommendations"] = ai_report.generate_recommendations(res, settings)
            ai = {k: cache[k].text for k in ["executive_summary", "insights", "recommendations"]}
            docx_bytes = report_builder.build_docx_report(res, ai, period, charts)
            try:
                pdf_bytes = report_builder.build_pdf_report(res, ai, period, charts)
            except Exception as exc:    # reportlab not installed or similar
                pdf_bytes = None
                st.warning(f"PDF not created ({exc}). Word report is available.")
            st.session_state.report = {"docx": docx_bytes, "pdf": pdf_bytes, "period": period}
    rep = st.session_state.report
    if not rep:
        return
    st.success("Report generated. A human must review it before it is treated as a management document.")
    stamp = f"{date.today():%Y%m%d}"
    c1, c2 = st.columns(2)
    c1.download_button("⬇️ Download Word report (.docx)", rep["docx"], f"Management_Report_{stamp}.docx",
                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    if rep["pdf"]:
        c2.download_button("⬇️ Download PDF report", rep["pdf"], f"Management_Report_{stamp}.pdf",
                           "application/pdf")
    st.subheader("Preview")
    cache = st.session_state.ai_cache
    for key, title in [("executive_summary", "Executive summary"), ("insights", "Management insights"),
                       ("recommendations", "Recommendations")]:
        with st.expander(title, expanded=(key == "executive_summary")):
            show_ai(cache[key])


def screen_scenario(settings):
    st.header("5. Scenario Analysis (optional)")
    res = require_data()
    t1, t2, t3 = st.tabs(["What-if", "Anomaly explanation", "Compare two periods"])

    with t1:
        pct = st.slider("Hypothetical reduction in overdue balances (%)", 0, 100, 10)
        if st.button("Calculate scenario", type="primary"):
            sc = analysis.what_if_overdue_reduction(res, pct)
            st.session_state.scenario = (sc, ai_report.explain_scenario(sc, settings))
        if st.session_state.scenario:
            sc, resp = st.session_state.scenario
            b, a = sc["baseline"], sc["after_scenario"]
            st.dataframe(pd.DataFrame([
                {"Measure": "Overdue balance", "Baseline": fmt_money(b["overdue_balance"]), "After": fmt_money(a["overdue_balance"])},
                {"Measure": "Outstanding amount", "Baseline": fmt_money(b["outstanding_amount"]), "After": fmt_money(a["outstanding_amount"])},
                {"Measure": "Repayments received", "Baseline": fmt_money(b["repayments_received"]), "After": fmt_money(a["repayments_received"])},
                {"Measure": "Collection rate %", "Baseline": f"{b['collection_rate_pct']:.2f}%", "After": f"{a['collection_rate_pct']:.2f}%"},
                {"Measure": "Overdue loans (estimate)", "Baseline": b["overdue_loan_count"], "After": a["overdue_loan_count_estimate"]},
            ]), hide_index=True, width="stretch")
            st.caption("Assumptions: " + " ".join(sc["assumptions"]))
            show_ai(resp)

    with t2:
        an = res.anomalies
        st.write("Simple Python rules flag unusual values. **A flag is not proof of fraud.**")
        if an.empty:
            st.success("No records flagged.")
        else:
            st.dataframe(an.groupby("Rule").size().rename("Flagged records").reset_index(), hide_index=True)
            st.dataframe(an, width="stretch", hide_index=True)
            if st.button("Explain flags with AI"):
                st.session_state.ai_cache["anomaly"] = ai_report.explain_anomalies(res, settings)
            if "anomaly" in st.session_state.ai_cache:
                show_ai(st.session_state.ai_cache["anomaly"])

    with t3:
        st.write("Upload two compatible workbooks (e.g. last month and this month).")
        ua = st.file_uploader("Period A (earlier)", key="cmpA")
        ub = st.file_uploader("Period B (later)", key="cmpB")
        if ua and ub and st.button("Compare periods"):
            da, va = validation.load_and_validate_workbook(ua, ua.name)
            db, vb = validation.load_and_validate_workbook(ub, ub.name)
            if not (va.ok and vb.ok):
                for e in va.errors + vb.errors:
                    st.error(e)
            else:
                ra, rb = analysis.analyse(da), analysis.analyse(db)
                table = analysis.compare_kpis(ra, rb)
                for w in analysis.comparison_warnings(ra, rb):
                    st.warning(w)
                st.dataframe(table, width="stretch", hide_index=True)
                show_ai(ai_report.explain_comparison(table, ra.reporting_period, rb.reporting_period, settings))


# ------------------------------------------------------------------ main
init_state()
screen, ai_settings = sidebar()
st.title("🏦 " + config.APP_TITLE)
if screen == SCREENS[0]:
    screen_upload()
elif screen == SCREENS[1]:
    screen_summary()
elif screen == SCREENS[2]:
    screen_ask(ai_settings)
elif screen == SCREENS[3]:
    screen_report(ai_settings)
else:
    screen_scenario(ai_settings)
