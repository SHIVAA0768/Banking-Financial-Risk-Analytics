"""
Generative-AI integration and prompt templates (Q19, Q20, Q21, Q23, Q24, Q25).

Design rules
  * Python calculates; the AI only explains the supplied, aggregated context.
  * Backends: local Ollama (default) or an OFFLINE rule-based writer that needs no
    model - useful for testing, demos without Ollama, and as an automatic fallback.
  * Every LLM answer is scanned for numbers that are NOT in the supplied context
    ("unsupported numbers") so a human can spot invented figures.
"""
from __future__ import annotations
import json
import re
from dataclasses import dataclass, field
import pandas as pd
import config
import analysis
from utils import fmt_money, fmt_pct, fmt_int, NA

# ==========================================================================
# Settings / response objects
# ==========================================================================


@dataclass
class AISettings:
    backend: str = "ollama"            # "ollama" | "offline"
    model: str = config.OLLAMA_MODEL
    host: str = config.OLLAMA_HOST
    temperature: float = 0.2


@dataclass
class AIResponse:
    text: str
    mode: str                           # ollama:<model> | offline | offline-fallback | guard
    unsupported_numbers: list = field(default_factory=list)
    note: str = ""
    prompt: str = ""


# ==========================================================================
# Prompt templates
# ==========================================================================
SYSTEM_PROMPT = (
    "You are assisting a management analyst at a bank. You explain financial summaries that "
    "were calculated by Python. You never invent numbers or facts, never recalculate the "
    "supplied metrics, never claim a customer will default or that fraud occurred, and you "
    "say clearly when the supplied data is insufficient. All data is synthetic training data."
)

RULES = """Rules:
- Use ONLY the figures in the supplied data. Do not invent or estimate figures.
- Do not recalculate the supplied metrics.
- Separate observed facts from possible explanations (label explanations as 'possible').
- Do not claim that a customer will default or that fraud occurred.
- If evidence is insufficient, say so."""

EXEC_SUMMARY_PROMPT = """Write a concise monthly management summary for the bank's management team covering:
1. Overall loan portfolio position
2. Repayment and outstanding position
3. Important branch or loan-category observations
4. Areas management may wish to investigate

""" + RULES + """

Format: four short headed sections (use the headings above), 2-4 sentences or bullets each.

Financial summary (calculated by Python, amounts in [[CURRENCY]]):
[[CONTEXT]]"""

QA_PROMPT = """Answer the manager's question using only the supplied calculated summaries.
If information is missing, explain what is missing. Do not guess.
Quote the supporting figures exactly as supplied. Keep the answer under 120 words.

Business summaries (amounts in [[CURRENCY]]):
[[CONTEXT]]

Manager's question:
[[QUESTION]]"""

INSIGHTS_PROMPT = """Below are measurable observations calculated by Python, with supporting figures.
For EACH observation (keep its ID such as O1), write:
- Why it may matter (clearly labelled as a possible interpretation)
- One question or area management could investigate
Never state a cause as proven. Do not add observations that are not listed.

""" + RULES + """

Data (amounts in [[CURRENCY]]):
[[CONTEXT]]"""

RECOMMENDATIONS_PROMPT = """Based ONLY on the observations below, suggest 4-6 areas for management to review.
Each recommendation must start with the observation ID it relies on, e.g. "[O2]".
Phrase them as suggestions to investigate, not decisions. Do not recommend approving or rejecting any loan.

""" + RULES + """

Data (amounts in [[CURRENCY]]):
[[CONTEXT]]"""

ANOMALY_PROMPT = """Python rules flagged the unusual records summarised below.
For each rule, explain in plain language why these records may need review and what a reviewer
could check. A flag is NOT proof of fraud or misconduct - say so. Use only the supplied data.

""" + RULES + """

Flag summary:
[[CONTEXT]]"""

SCENARIO_PROMPT = """A manager ran a hypothetical what-if scenario. Python calculated the results below.
Explain the hypothetical impact in clear business language: what changes, by how much, and which
branches are affected most. State that this is a hypothetical calculation, not a forecast.

""" + RULES + """

Scenario results (amounts in [[CURRENCY]]):
[[CONTEXT]]"""

COMPARISON_PROMPT = """Two reporting periods were compared by Python. Explain the most important
calculated differences and what management might check next (e.g. new loan issuance, repayments
received, changes in the population). Do not claim causes.

""" + RULES + """

Comparison (amounts in [[CURRENCY]]):
[[CONTEXT]]"""


def _fill(template: str, payload, question: str = "") -> str:
    ctx = json.dumps(payload, indent=1, default=str)
    return (template.replace("[[CURRENCY]]", config.CURRENCY)
            .replace("[[CONTEXT]]", ctx).replace("[[QUESTION]]", question))


# ==========================================================================
# Ollama connection
# ==========================================================================
def ollama_status(host: str | None = None):
    """Return (ok, model_names, message)."""
    try:
        import ollama
        client = ollama.Client(host=host or config.OLLAMA_HOST)
        listing = client.list()
        models = listing["models"] if isinstance(listing, dict) else listing.models
        names = [(m["model"] if isinstance(m, dict) else m.model) for m in models]
        if not names:
            return True, [], "Ollama is running but no model is installed. Run: ollama pull llama3.2"
        return True, names, f"Connected. Installed models: {', '.join(names)}"
    except ImportError:
        return False, [], "The 'ollama' Python package is not installed (pip install ollama)."
    except Exception as exc:
        return False, [], f"Cannot reach Ollama at {host or config.OLLAMA_HOST} ({exc}). Is it running?"


def call_ollama(prompt: str, settings: AISettings) -> str:
    import ollama
    client = ollama.Client(host=settings.host)
    resp = client.chat(
        model=settings.model,
        messages=[{"role": "system", "content": SYSTEM_PROMPT},
                  {"role": "user", "content": prompt}],
        options={"temperature": settings.temperature, "seed": 42},
    )
    text = resp["message"]["content"]
    if not text or not text.strip():
        raise RuntimeError("The model returned an empty response.")
    return text.strip()


# ==========================================================================
# Unsupported-number check (guards against invented figures)
# ==========================================================================
_NUM = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)\s*(%|million|lakhs?|crores?|thousand|billion|bn|m|k)?\b",
                  re.I)
_MULT = {"million": 1e6, "m": 1e6, "lakh": 1e5, "lakhs": 1e5, "crore": 1e7, "crores": 1e7,
         "thousand": 1e3, "k": 1e3, "billion": 1e9, "bn": 1e9}


def _numbers_in_text(text: str):
    text = re.sub(r"(?m)^\s*(?:[-*]\s*)?\(?\d{1,2}[.)]\s+", "", text)       # list numbering
    text = re.sub(r"\b[A-Za-z]{1,3}\d{1,5}\b", "", text)                    # IDs: O1, B03, L0042
    text = re.sub(r"\[O\d+\]", "", text)
    out = []
    for m in _NUM.finditer(text):
        raw, unit = m.group(1).replace(",", ""), (m.group(2) or "").lower()
        try:
            v = float(raw)
        except ValueError:
            continue
        out.append((m.group(0).strip(), v * _MULT.get(unit, 1.0), unit))
    return out


def _context_numbers(obj, acc=None):
    acc = set() if acc is None else acc
    if isinstance(obj, dict):
        for v in obj.values():
            _context_numbers(v, acc)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _context_numbers(v, acc)
    elif isinstance(obj, bool):
        pass
    elif isinstance(obj, (int, float)):
        acc.add(float(obj))
    elif isinstance(obj, str):
        for _, v, _u in _numbers_in_text(obj):
            acc.add(v)
    return acc


def find_unsupported_numbers(text: str, payload) -> list:
    known = _context_numbers(payload)
    bad = []
    for shown, val, unit in _numbers_in_text(text):
        if unit == "" and val < 13:               # tiny counts / list items
            continue
        if unit == "" and float(val).is_integer() and 1990 <= val <= 2100:   # years
            continue
        ok = any(abs(val - c) <= max(0.51, 0.01 * abs(c)) for c in known)
        if not ok:
            bad.append(shown)
    return sorted(set(bad))


# ==========================================================================
# Core runner
# ==========================================================================
def _run(prompt, payload, settings, offline_fn) -> AIResponse:
    if settings.backend == "ollama":
        try:
            text = call_ollama(prompt, settings)
            bad = find_unsupported_numbers(text, payload)
            if bad:   # one automatic retry with a stricter instruction
                retry = (prompt + "\n\nYour previous answer used numbers that are NOT in the supplied "
                         f"data: {bad}. Rewrite the answer using only supplied figures.")
                text2 = call_ollama(retry, settings)
                bad2 = find_unsupported_numbers(text2, payload)
                if len(bad2) <= len(bad):
                    text, bad = text2, bad2
            return AIResponse(text, f"ollama:{settings.model}", bad, prompt=prompt)
        except Exception as exc:
            return AIResponse(offline_fn(), "offline-fallback", [],
                              note=f"Ollama was unavailable ({exc}); the offline rule-based writer was used instead.",
                              prompt=prompt)
    return AIResponse(offline_fn(), "offline", [], prompt=prompt)


# ==========================================================================
# Public functions used by the app
# ==========================================================================
def generate_executive_summary(res, settings) -> AIResponse:
    ctx = analysis.build_context(res)
    return _run(_fill(EXEC_SUMMARY_PROMPT, ctx), ctx, settings, lambda: _offline_summary(res))


def generate_insights(res, settings) -> AIResponse:
    ctx = _obs_payload(res)
    return _run(_fill(INSIGHTS_PROMPT, ctx), ctx, settings, lambda: _offline_insights(res))


def generate_recommendations(res, settings) -> AIResponse:
    ctx = _obs_payload(res)
    return _run(_fill(RECOMMENDATIONS_PROMPT, ctx), ctx, settings, lambda: _offline_recs(res))


def _obs_payload(res):
    return {"reporting_period": res.reporting_period, "kpis": analysis.json_safe(res.kpis),
            "observations": [{"ID": o["ID"], "Title": o["Title"], "Observation": o["Observation"]}
                             for o in res.observations]}


def answer_question(question: str, res, settings):
    """Returns (AIResponse, supporting_tables_dict)."""
    loan_types = res.tables["loan_type"]["Loan_Type"].tolist()
    topics, unsupported = analysis.detect_topics(question, loan_types)
    if unsupported:
        return AIResponse(config.UNSUPPORTED_ANSWER, "guard",
                          note="Question is outside the data (rule check before calling the model)."), {}
    ctx = analysis.build_context(res, topics)
    prompt = _fill(QA_PROMPT, ctx, question)

    def offline():
        ans = _offline_answer(question, res)
        return ans if ans else config.UNSUPPORTED_ANSWER

    resp = _run(prompt, ctx, settings, offline)
    return resp, analysis.supporting_tables(topics, res)


def explain_anomalies(res, settings) -> AIResponse:
    an = res.anomalies
    if an.empty:
        return AIResponse("No records were flagged by the anomaly rules.", "offline")
    summary = (an.groupby("Rule").agg(Count=("Record_ID", "count"),
               Examples=("Record_ID", lambda s: list(s.head(3)))).reset_index().to_dict("records"))
    payload = analysis.json_safe({"flag_summary": summary,
                                  "examples": an.head(15).to_dict("records")})
    return _run(_fill(ANOMALY_PROMPT, payload), payload, settings, lambda: _offline_anomalies(res))


def explain_scenario(scenario: dict, settings) -> AIResponse:
    payload = analysis.json_safe({k: v for k, v in scenario.items() if not k.startswith("_")})
    return _run(_fill(SCENARIO_PROMPT, payload), payload, settings, lambda: _offline_scenario(scenario))


def explain_comparison(table: pd.DataFrame, period_a: str, period_b: str, settings) -> AIResponse:
    payload = analysis.json_safe({"period_a": period_a, "period_b": period_b,
                                  "changes": table.to_dict("records")})
    return _run(_fill(COMPARISON_PROMPT, payload), payload, settings,
                lambda: _offline_comparison(table, period_a, period_b))


# ==========================================================================
# OFFLINE rule-based writer (no LLM). Deterministic and grounded by construction.
# ==========================================================================
def _offline_summary(res) -> str:
    k, t = res.kpis, res.tables
    b, lt = t["branch"], t["loan_type"]
    L = ["**1. Overall loan portfolio position**",
         f"- Reporting period: {res.reporting_period}. The portfolio has {fmt_int(k['total_customers'])} customers and "
         f"{fmt_int(k['total_loans'])} in-scope loans with a total loan amount of {fmt_money(k['total_loan_amount'])} "
         f"(average {fmt_money(k['average_loan_amount'])})."]
    if lt["Loan_Type"].nunique() > 1:
        r = lt.iloc[0]
        L.append(f"- {r['Loan_Type']} is the largest loan category at {fmt_money(r['Loan_Amount'])}.")
    L += ["", "**2. Repayment and outstanding position**",
          f"- Repayments received are {fmt_money(k['repayments_received'])} against {fmt_money(k['total_amount_due'])} due, "
          f"a collection rate of {fmt_pct(k['collection_rate_pct'])}.",
          f"- The outstanding amount is {fmt_money(k['outstanding_amount'])}; {fmt_int(k['overdue_loan_count'])} loans "
          f"({fmt_pct(k['overdue_percentage'])}) are overdue, with an overdue balance of {fmt_money(k['overdue_balance'])}.",
          "", "**3. Branch and loan-category observations**"]
    top_out = b.loc[b["Outstanding_Amount"].idxmax()]
    top_pct = b[b["Loans"] >= config.MIN_GROUP_SIZE_FOR_PCT]
    top_pct = (top_pct if len(top_pct) else b)
    top_pct = top_pct.loc[top_pct["Overdue_Pct"].idxmax()]
    L.append(f"- {top_out['Branch_Name']} has the highest outstanding amount ({fmt_money(top_out['Outstanding_Amount'])}).")
    L.append(f"- {top_pct['Branch_Name']} has the highest overdue percentage ({fmt_pct(top_pct['Overdue_Pct'])}).")
    if lt["Loan_Type"].nunique() > 1:
        r = lt[lt["Loans"] >= config.MIN_GROUP_SIZE_FOR_PCT]
        r = (r if len(r) else lt)
        r = r.loc[r["Overdue_Pct"].idxmax()]
        L.append(f"- {r['Loan_Type']} loans have the highest overdue percentage among loan categories "
                 f"({fmt_pct(r['Overdue_Pct'])}).")
    L += ["", "**4. Areas management may wish to investigate**",
          f"- Possible: repayment follow-up at {top_out['Branch_Name']} and {top_pct['Branch_Name']}; "
          "these figures show where outstanding amounts are concentrated but do not establish the cause.",
          "- Possible: whether monthly collection rates are stable or declining (see the monthly trend table).",
          "", "_Offline rule-based summary - every figure above was calculated by Python._"]
    return "\n".join(L)


def _offline_insights(res) -> str:
    return "\n".join(f"- **{o['ID']} - {o['Title']}:** {o['Observation']}\n"
                     f"  - *Possible relevance:* {o['relevance']} The figures alone do not establish the cause."
                     for o in res.observations)


def _offline_recs(res) -> str:
    return "\n".join(f"- [{o['ID']}] {o['action']}" for o in res.observations)


def _offline_anomalies(res) -> str:
    an = res.anomalies
    L = []
    for rule, g in an.groupby("Rule"):
        ex = ", ".join(map(str, g["Record_ID"].head(3)))
        L.append(f"- **{rule}** - {len(g)} record(s) flagged (e.g. {ex}). "
                 f"{analysis.RULE_EXPLANATIONS.get(rule, '')}")
    L.append("\nA flag is a prompt for human review, not proof of fraud, misconduct or default.")
    return "\n".join(L)


def _offline_scenario(s: dict) -> str:
    b, a = s["baseline"], s["after_scenario"]
    top = s["_branch_df"].sort_values("Overdue_Balance", ascending=False).iloc[0]
    return (f"**Hypothetical scenario: {s['scenario']}.**\n"
            f"- Recovered amount: {fmt_money(s['recovered_amount'])}.\n"
            f"- Overdue balance would move from {fmt_money(b['overdue_balance'])} to {fmt_money(a['overdue_balance'])}.\n"
            f"- Outstanding amount would move from {fmt_money(b['outstanding_amount'])} to {fmt_money(a['outstanding_amount'])}.\n"
            f"- Collection rate would move from {fmt_pct(b['collection_rate_pct'])} to {fmt_pct(a['collection_rate_pct'])}.\n"
            f"- The largest absolute improvement would be at {top['Branch_Name']} "
            f"(overdue balance {fmt_money(top['Overdue_Balance'])} to {fmt_money(top['Overdue_Balance_After'])}).\n\n"
            "This is a hypothetical calculation, not a forecast.")


def _offline_comparison(df: pd.DataFrame, pa: str, pb: str) -> str:
    L = [f"**Comparison of {pa} (A) and {pb} (B)**"]
    for _, r in df.iterrows():
        pct = "n/a" if pd.isna(r["Change_Pct"]) else f"{r['Change_Pct']:+.2f}%"
        L.append(f"- {r['KPI']}: {r['Period_A']:,.2f} -> {r['Period_B']:,.2f} (change {r['Change']:+,.2f}, {pct}).")
    L.append("\nPossible checks: new loan issuance, repayments received and changes in the reporting population. "
             "These differences do not by themselves establish causes.")
    return "\n".join(L)


# -------- offline question answering --------------------------------------
_SUP_MAX = r"highest|most|largest|biggest|top|maximum|max|worst|greatest|first"
_SUP_MIN = r"lowest|least|smallest|minimum|min|best|fewest"


def _metric(ql: str):
    pct = re.search(r"percent|%|rate|ratio|share|proportion", ql)
    if "overdue" in ql or re.search(r"late\b|arrears|delinquen", ql):
        if pct:
            return "Overdue_Pct", "overdue percentage", "pct", "overdue_percentage"
        if re.search(r"balance|amount|value|exposure", ql):
            return "Overdue_Balance", "overdue balance", "money", "overdue_balance"
        return "Overdue_Loans", "number of overdue loans", "count", "overdue_loan_count"
    if re.search(r"outstanding|unpaid|balance|shortfall", ql):
        return "Outstanding_Amount", "outstanding amount", "money", "outstanding_amount"
    if re.search(r"repay|paid|collect|received|payment", ql):
        return "Repayments_Received", "repayments received", "money", "repayments_received"
    if re.search(r"how many loans|number of loans|loan count", ql):
        return "Loans", "number of loans", "count", "total_loans"
    if "customer" in ql:
        return "Customers", "number of customers", "count", "total_customers"
    if re.search(r"loan amount|loan value|amount|disburs|exposure|largest total|portfolio", ql):
        return "Loan_Amount", "total loan amount", "money", "total_loan_amount"
    return None


def _f(v, kind):
    return fmt_money(v) if kind == "money" else fmt_pct(v) if kind == "pct" else fmt_int(v)


def _offline_answer(question: str, res):
    ql, k, t = question.lower(), res.kpis, res.tables
    loan_types = [str(x).lower() for x in t["loan_type"]["Loan_Type"]]
    dim = None
    if re.search(r"branch|region|city|location", ql):
        dim = "branch"
    elif re.search(r"loan type|categor|product|\btypes?\b", ql) or any(x in ql for x in loan_types):
        dim = "loan_type"

    # trend
    if re.search(r"chang|trend|month|over time|noticeabl", ql) and "monthly" in t:
        mt = t["monthly"].copy()
        if len(mt) < 2:
            return None
        mt["chg"] = mt["Outstanding_Amount"].diff()
        up, down = mt.loc[mt["chg"].idxmax()], mt.loc[mt["chg"].idxmin()]
        big = up if abs(up["chg"]) >= abs(down["chg"]) else down
        word = "rose" if big["chg"] > 0 else "fell"
        return (f"The most noticeable change in the repayment summary is in {big['Month']}, when the outstanding "
                f"amount {word} by {fmt_money(abs(big['chg']))} versus the previous month. Across the period the "
                f"collection rate ranged from {fmt_pct(mt['Collection_Rate_Pct'].min())} to "
                f"{fmt_pct(mt['Collection_Rate_Pct'].max())}. The data shows what changed, not why.")

    if "risk" in ql and "risk" in t:
        rk = t["risk"]
        parts = [f"{r['Risk_Category']}: {fmt_int(r['Loans'])} loans ({fmt_pct(r['Share_of_Loans_Pct'])})"
                 for _, r in rk.iterrows()]
        return "Simplified risk-category distribution (latest category per loan): " + "; ".join(parts) + "."

    m = _metric(ql)
    if m is None:
        return None
    col, label, kind, kpi_key = m

    if dim:
        df = t["branch"] if dim == "branch" else t["loan_type"]
        if col not in df.columns:
            return None
        name = "Branch_Name" if dim == "branch" else "Loan_Type"
        noun = "branch" if dim == "branch" else "loan category"
        pool = df
        if col == "Overdue_Pct":
            e = df[df["Loans"] >= config.MIN_GROUP_SIZE_FOR_PCT]
            pool = e if len(e) else df
        review = "review" in ql or "should" in ql
        if review and dim == "branch":
            col, label, kind = "Overdue_Balance", "overdue balance", "money"
        asc = bool(re.search(_SUP_MIN, ql)) and not re.search(_SUP_MAX, ql) and not review
        r = pool.loc[pool[col].idxmin() if asc else pool[col].idxmax()]
        ranked = pool.sort_values(col, ascending=asc).head(3)
        others = "; ".join(f"{x[name]} ({_f(x[col], kind)})" for _, x in ranked.iloc[1:].iterrows())
        extra = ""
        if review and dim == "branch":
            extra = (f" Its overdue percentage is {fmt_pct(r['Overdue_Pct'])} "
                     f"({fmt_int(r['Overdue_Loans'])} of {fmt_int(r['Loans'])} loans). "
                     "This ranking uses the available overdue figures only and does not establish a cause.")
        return (f"The {noun} with the {'lowest' if asc else 'highest'} {label} is {r[name]} at "
                f"{_f(r[col], kind)}. Next: {others}.{extra}")

    return f"The {label} is {_f(k[kpi_key], kind)} (reporting period {res.reporting_period})."
