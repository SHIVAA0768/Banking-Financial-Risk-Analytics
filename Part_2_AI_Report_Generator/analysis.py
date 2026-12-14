"""
KPI calculation and summaries (Q18, Q21, Q23, Q24, Q25).

PYTHON IS THE SOURCE OF TRUTH FOR EVERY NUMBER. The AI only explains these results.

Anti-double-counting design:
  * loan-level measures (Loan_Amount) come from Loan_Applications only;
  * repayment-level measures (due / paid / outstanding) come from Repayment_History only;
  * repayment rows are aggregated to one row per loan BEFORE being combined with loans.
"""
from __future__ import annotations
import re
from dataclasses import dataclass, field
import numpy as np
import pandas as pd
import config
from utils import fmt_money, fmt_pct, fmt_int, NA

MONEY_TOKENS = ("Amount", "Received", "Balance", "Due", "Income")


@dataclass
class AnalysisResult:
    kpis: dict
    tables: dict
    notes: list
    observations: list
    reporting_period: str
    anomalies: pd.DataFrame
    loan_level: pd.DataFrame = field(repr=False, default=None)


# --------------------------------------------------------------------------
def _f(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else float(x)


def _prepare(data: dict):
    notes = []
    customers = data["Customer_Details"].copy()
    loans_raw = data["Loan_Applications"].copy().drop_duplicates("Loan_ID")
    repay = data["Repayment_History"].copy()
    branches = data["Branch_Details"].copy()

    # ---- loan status summary (all loans, before scope filter)
    status_tbl = (loans_raw.assign(Loan_Status=loans_raw["Loan_Status"].fillna("Unknown"))
                  .groupby("Loan_Status")
                  .agg(Loans=("Loan_ID", "nunique"), Loan_Amount=("Loan_Amount", "sum"))
                  .reset_index().sort_values("Loans", ascending=False))

    excl_mask = (loans_raw["Loan_Status"].astype(str).str.strip().str.lower()
                 .isin([s.lower() for s in config.EXCLUDED_LOAN_STATUSES]))
    all_ids = set(loans_raw["Loan_ID"])
    loans = loans_raw[~excl_mask].copy()
    if excl_mask.sum():
        notes.append(f"{int(excl_mask.sum())} loan(s) with status in "
                     f"{config.EXCLUDED_LOAN_STATUSES} were excluded from the portfolio scope.")

    # ---- branch + loan type on every loan
    cust_branch = customers.drop_duplicates("Customer_ID").set_index("Customer_ID")["Branch_ID"]
    mapped = loans["Customer_ID"].map(cust_branch)
    loans["Branch_ID"] = loans["Branch_ID"].where(loans["Branch_ID"].notna(), mapped) \
        if "Branch_ID" in loans.columns else mapped
    loans["Branch_ID"] = loans["Branch_ID"].fillna("Unknown")
    if "Loan_Type" not in loans.columns:
        loans["Loan_Type"] = "Not available"
        notes.append("Loan_Type column not found - loan-category analysis is limited.")
    loans["Loan_Type"] = loans["Loan_Type"].fillna("Not available")

    # ---- repayment rows
    valid = set(loans["Loan_ID"])
    orphan = int((~repay["Loan_ID"].isin(all_ids)).sum())
    if orphan:
        notes.append(f"{orphan} repayment record(s) refer to a Loan_ID not found in Loan_Applications "
                     f"and were excluded.")
    out_of_scope = int(repay["Loan_ID"].isin(all_ids - valid).sum())
    if out_of_scope:
        notes.append(f"{out_of_scope} repayment record(s) belong to out-of-scope loans and were excluded.")
    repay = repay[repay["Loan_ID"].isin(valid)].copy()

    due = repay["Amount_Due"].fillna(0)
    paid = repay["Amount_Paid"].fillna(0)
    neg = int((paid < 0).sum() + (due < 0).sum())
    if neg:
        notes.append(f"{neg} negative Amount_Due/Amount_Paid value(s) were treated as 0 in KPI "
                     f"calculations (see the anomaly list).")
    repay["Due_Row"] = due.clip(lower=0)
    repay["Paid_Row"] = paid.clip(lower=0)
    repay["Outstanding_Row"] = (repay["Due_Row"] - repay["Paid_Row"]).clip(lower=0)

    if "Overdue_Days" in repay.columns:
        flag = repay["Overdue_Days"].fillna(0) > config.OVERDUE_DAYS_THRESHOLD
    elif "Payment_Status" in repay.columns:
        flag = (repay["Payment_Status"].astype(str).str.lower()
                .str.contains("|".join(config.OVERDUE_STATUS_VALUES)))
        notes.append("Overdue_Days not found - overdue flag derived from Payment_Status.")
    else:
        flag = pd.Series(False, index=repay.index)
        notes.append("Neither Overdue_Days nor Payment_Status found - overdue measures are unavailable.")
    repay["Overdue_Row"] = flag & (repay["Outstanding_Row"] > 0)
    repay["Overdue_Balance_Row"] = repay["Outstanding_Row"].where(repay["Overdue_Row"], 0.0)

    loan_idx = loans.drop_duplicates("Loan_ID").set_index("Loan_ID")
    repay["Branch_ID"] = repay["Loan_ID"].map(loan_idx["Branch_ID"])
    repay["Loan_Type"] = repay["Loan_ID"].map(loan_idx["Loan_Type"])

    # ---- one row per loan (safe join)
    agg = repay.groupby("Loan_ID").agg(
        Due=("Due_Row", "sum"), Paid=("Paid_Row", "sum"),
        Outstanding=("Outstanding_Row", "sum"),
        Overdue_Balance=("Overdue_Balance_Row", "sum"),
        Overdue_Flag=("Overdue_Row", "max"))
    ll = loans.merge(agg, left_on="Loan_ID", right_index=True, how="left")
    for c in ["Due", "Paid", "Outstanding", "Overdue_Balance"]:
        ll[c] = ll[c].fillna(0.0)
    ll["Overdue_Flag"] = ll["Overdue_Flag"].fillna(False).astype(bool)

    if "Risk_Category" in repay.columns and repay["Risk_Category"].notna().any():
        r = repay.dropna(subset=["Risk_Category"])
        if "Due_Date" in r.columns:
            r = r.sort_values("Due_Date")
        ll["Risk_Category"] = ll["Loan_ID"].map(r.groupby("Loan_ID")["Risk_Category"].last()) \
            .fillna("Not assessed")
    return customers, loans, repay, ll, branches, status_tbl, notes


def _group(ll: pd.DataFrame, key: str) -> pd.DataFrame:
    g = ll.groupby(key).agg(
        Loans=("Loan_ID", "nunique"), Loan_Amount=("Loan_Amount", "sum"),
        Repayments_Received=("Paid", "sum"), Outstanding_Amount=("Outstanding", "sum"),
        Overdue_Loans=("Overdue_Flag", "sum"), Overdue_Balance=("Overdue_Balance", "sum")
    ).reset_index()
    g["Overdue_Loans"] = g["Overdue_Loans"].astype(int)
    g["Overdue_Pct"] = (g["Overdue_Loans"] / g["Loans"] * 100).round(2)
    return g


def analyse(data: dict) -> AnalysisResult:
    customers, loans, repay, ll, branches, status_tbl, notes = _prepare(data)

    # ---- branch table
    b = _group(ll, "Branch_ID")
    cc = (customers.drop_duplicates("Customer_ID").groupby("Branch_ID")["Customer_ID"]
          .nunique().rename("Customers").reset_index())
    keep = [c for c in ["Branch_ID", "Branch_Name", "Region"] if c in branches.columns]
    b = (b.merge(cc, on="Branch_ID", how="left")
          .merge(branches[keep].drop_duplicates("Branch_ID"), on="Branch_ID", how="left"))
    b["Branch_Name"] = b["Branch_Name"].fillna("Unknown branch")
    b["Customers"] = b["Customers"].fillna(0).astype(int)
    order = [c for c in ["Branch_ID", "Branch_Name", "Region", "Customers", "Loans", "Loan_Amount",
                         "Repayments_Received", "Outstanding_Amount", "Overdue_Loans",
                         "Overdue_Pct", "Overdue_Balance"] if c in b.columns]
    b = b[order].sort_values("Outstanding_Amount", ascending=False).reset_index(drop=True)

    lt = _group(ll, "Loan_Type").sort_values("Loan_Amount", ascending=False).reset_index(drop=True)

    tables = {"branch": b, "loan_type": lt, "status": status_tbl.reset_index(drop=True)}

    # ---- risk table
    if "Risk_Category" in ll.columns:
        rk = (ll.groupby("Risk_Category").agg(Loans=("Loan_ID", "nunique"),
              Loan_Amount=("Loan_Amount", "sum"), Outstanding_Amount=("Outstanding", "sum"))
              .reset_index())
        rank = {c.lower(): i for i, c in enumerate(config.RISK_ORDER)}
        rk["_o"] = rk["Risk_Category"].astype(str).str.lower().map(rank).fillna(99)
        rk = rk.sort_values("_o").drop(columns="_o").reset_index(drop=True)
        rk["Share_of_Loans_Pct"] = (rk["Loans"] / rk["Loans"].sum() * 100).round(2)
        tables["risk"] = rk
    else:
        notes.append("Risk_Category column not found - risk distribution is unavailable.")

    # ---- monthly trend
    period = NA
    if "Due_Date" in repay.columns and repay["Due_Date"].notna().any():
        m = repay.dropna(subset=["Due_Date"]).copy()
        m["Month"] = m["Due_Date"].dt.to_period("M").astype(str)
        mt = m.groupby("Month").agg(Amount_Due=("Due_Row", "sum"),
                                    Repayments_Received=("Paid_Row", "sum"),
                                    Outstanding_Amount=("Outstanding_Row", "sum"),
                                    Overdue_Records=("Overdue_Row", "sum")).reset_index()
        mt["Overdue_Records"] = mt["Overdue_Records"].astype(int)
        mt["Collection_Rate_Pct"] = (mt["Repayments_Received"] / mt["Amount_Due"].replace(0, np.nan) * 100).round(2)
        tables["monthly"] = mt
        period = (f"{m['Due_Date'].min():%b %Y} - {m['Due_Date'].max():%b %Y}")
    else:
        notes.append("Due_Date column not found - monthly trend and reporting period are unavailable.")

    # ---- KPIs (all from loan-level or repayment-level tables, never from a join of both)
    tot_due = float(repay["Due_Row"].sum())
    paid = float(repay["Paid_Row"].sum())
    n_loans = int(loans["Loan_ID"].nunique())
    n_over = int(ll["Overdue_Flag"].sum())
    kpis = {
        "total_customers": int(customers["Customer_ID"].nunique()),
        "total_loans": n_loans,
        "total_loan_amount": round(float(loans["Loan_Amount"].sum()), 2),
        "average_loan_amount": round(float(loans["Loan_Amount"].mean()), 2) if n_loans else None,
        "total_amount_due": round(tot_due, 2),
        "repayments_received": round(paid, 2),
        "outstanding_amount": round(float(repay["Outstanding_Row"].sum()), 2),
        "overdue_loan_count": n_over,
        "overdue_percentage": round(n_over / n_loans * 100, 2) if n_loans else None,
        "overdue_balance": round(float(repay["Overdue_Balance_Row"].sum()), 2),
        "collection_rate_pct": round(paid / tot_due * 100, 2) if tot_due else None,
    }

    res = AnalysisResult(kpis=kpis, tables=tables, notes=notes, observations=[],
                         reporting_period=period, anomalies=detect_anomalies(data), loan_level=ll)
    res.observations = build_observations(res)
    return res


# --------------------------------------------------------------------------
# Observations (Q21) - measurable facts found by Python
# --------------------------------------------------------------------------
def build_observations(res: AnalysisResult) -> list:
    k, t = res.kpis, res.tables
    obs = []

    def add(title, text, relevance, action):
        obs.append({"ID": f"O{len(obs) + 1}", "Title": title, "Observation": text,
                    "relevance": relevance, "action": action})

    b, lt = t["branch"], t["loan_type"]
    if len(b):
        r = b.loc[b["Outstanding_Amount"].idxmax()]
        share = r["Outstanding_Amount"] / k["outstanding_amount"] * 100 if k["outstanding_amount"] else 0
        add("Branch with highest outstanding amount",
            f"{r['Branch_Name']} ({r['Branch_ID']}) has the highest outstanding amount at "
            f"{fmt_money(r['Outstanding_Amount'])}, which is {fmt_pct(share, 1)} of the portfolio total.",
            "A large share of unpaid instalments sits in one branch, so results there influence the whole portfolio.",
            f"Review repayment follow-up and collection processes at {r['Branch_Name']}; "
            f"the figures alone do not establish the cause.")

        elig = b[b["Loans"] >= config.MIN_GROUP_SIZE_FOR_PCT]
        elig = elig if len(elig) else b
        r = elig.loc[elig["Overdue_Pct"].idxmax()]
        add("Branch with highest overdue percentage",
            f"{r['Branch_Name']} has the highest share of overdue loans: {fmt_pct(r['Overdue_Pct'])} "
            f"({fmt_int(r['Overdue_Loans'])} of {fmt_int(r['Loans'])} loans), compared with "
            f"{fmt_pct(k['overdue_percentage'])} for the whole portfolio.",
            "A share well above the portfolio rate may indicate weaker repayment behaviour in that branch's book.",
            f"Compare {r['Branch_Name']}'s loan mix and customer profile with other branches before drawing conclusions.")

        r = b.loc[b["Overdue_Balance"].idxmax()]
        add("Branch with highest overdue balance",
            f"{r['Branch_Name']} has the largest overdue balance at {fmt_money(r['Overdue_Balance'])}.",
            "Overdue balance measures money at stake, not just the number of loans.",
            f"Ask {r['Branch_Name']} for an ageing breakdown of its overdue balance.")

        tot = b["Loan_Amount"].sum()
        r = b.loc[b["Loan_Amount"].idxmax()]
        add("Largest branch by loan amount",
            f"{r['Branch_Name']} holds the largest loan book at {fmt_money(r['Loan_Amount'])} "
            f"({fmt_pct(r['Loan_Amount'] / tot * 100, 1)} of total loan amount).",
            "Concentration in a single branch increases the portfolio's sensitivity to that branch's performance.",
            "Check whether branch concentration is intended and monitored.")

    if len(lt) and lt["Loan_Type"].nunique() > 1:
        r = lt.loc[lt["Loan_Amount"].idxmax()]
        add("Loan category with largest total loan amount",
            f"{r['Loan_Type']} loans account for the largest total loan amount at {fmt_money(r['Loan_Amount'])} "
            f"({fmt_pct(r['Loan_Amount'] / lt['Loan_Amount'].sum() * 100, 1)} of the portfolio).",
            "The largest category drives overall exposure.",
            f"Monitor {r['Loan_Type']} repayment trends closely given its weight in the portfolio.")
        elig = lt[lt["Loans"] >= config.MIN_GROUP_SIZE_FOR_PCT]
        elig = elig if len(elig) else lt
        r = elig.loc[elig["Overdue_Pct"].idxmax()]
        add("Loan category with highest overdue percentage",
            f"{r['Loan_Type']} loans have the highest overdue percentage at {fmt_pct(r['Overdue_Pct'])} "
            f"({fmt_int(r['Overdue_Loans'])} of {fmt_int(r['Loans'])} loans).",
            "Repayment difficulty may be concentrated in a product type.",
            f"Examine repayment trends for {r['Loan_Type']} loans and compare them with portfolio size.")

    if k["collection_rate_pct"] is not None:
        add("Overall collection rate",
            f"Repayments received of {fmt_money(k['repayments_received'])} cover {fmt_pct(k['collection_rate_pct'])} "
            f"of the {fmt_money(k['total_amount_due'])} due, leaving {fmt_money(k['outstanding_amount'])} outstanding.",
            "The gap between amount due and amount received is the main driver of outstanding balances.",
            "Track the collection rate monthly and investigate sustained declines.")

    if "risk" in t:
        rk = t["risk"]
        hi = rk[rk["Risk_Category"].astype(str).str.lower() == "high"]
        if len(hi):
            h = hi.iloc[0]
            add("High-risk category share",
                f"{fmt_int(h['Loans'])} loans ({fmt_pct(h['Share_of_Loans_Pct'])} of loans) are in the "
                f"'{h['Risk_Category']}' simplified risk category, with {fmt_money(h['Outstanding_Amount'])} outstanding.",
                "This is a simplified Part 1 indicator, not an official credit grade, but shows where attention may be needed.",
                "Review the High category's composition by branch and loan type.")

    if "monthly" in t and len(t["monthly"]) > 1:
        mt = t["monthly"].copy()
        r = mt.loc[mt["Outstanding_Amount"].idxmax()]
        add("Month with highest outstanding amount",
            f"{r['Month']} shows the highest monthly outstanding amount at {fmt_money(r['Outstanding_Amount'])} "
            f"(collection rate {fmt_pct(r['Collection_Rate_Pct'])}).",
            "A spike month can point to seasonal or process effects.",
            f"Investigate what happened in {r['Month']} (e.g., issuance volume, collection campaigns).")
        mt["chg"] = mt["Outstanding_Amount"].diff()
        if mt["chg"].notna().any():
            r = mt.loc[mt["chg"].idxmax()]
            add("Largest month-on-month rise in outstanding",
                f"Outstanding amount rose most in {r['Month']}, by {fmt_money(r['chg'])} versus the previous month.",
                "Sharp rises may reflect more loans reaching due dates rather than worse behaviour.",
                "Read this alongside new loan issuance and changes in the reporting population.")
    return obs


# --------------------------------------------------------------------------
# Anomalies (Q23) - simple rules; a flag is NOT proof of fraud
# --------------------------------------------------------------------------
RULE_EXPLANATIONS = {
    "R1 Overpayment": "Amount paid is more than 1.5x the amount due. Could be an advance payment, a data-entry "
                      "error or a duplicated posting.",
    "R2 Negative amount": "A due or paid amount is negative. Could be a refund/reversal or an entry error.",
    "R3 Paid but no payment date": "An amount was paid but the payment date is blank, so timing cannot be verified.",
    "R4 Paid long before due date": "Payment date is more than 30 days before the due date. Could be a prepayment "
                                    "or a date error.",
    "R5 Unpaid but not flagged overdue": "A shortfall exists on an old due date but Overdue_Days is 0, so the overdue "
                                         "flag may be stale or wrong.",
    "R6 EMI exceeds loan amount": "EMI is greater than the whole loan amount, which is unusual.",
    "R7 Unusual loan terms": "Loan amount is zero/negative or the interest rate is above 40%.",
    "R8 Orphan repayment": "Repayment refers to a Loan_ID that does not exist in Loan_Applications.",
}


def detect_anomalies(data: dict) -> pd.DataFrame:
    rows = []

    def add(rule, sheet, rid, detail):
        rows.append({"Rule": rule, "Sheet": sheet, "Record_ID": rid, "Detail": detail})

    rp = data["Repayment_History"]
    ln = data["Loan_Applications"]
    due, paid = rp["Amount_Due"], rp["Amount_Paid"]

    for _, r in rp[(paid > 1.5 * due) & (due > 0)].iterrows():
        add("R1 Overpayment", "Repayment_History", r["Repayment_ID"],
            f"Paid {fmt_money(r['Amount_Paid'])} vs due {fmt_money(r['Amount_Due'])}")
    for _, r in rp[(paid < 0) | (due < 0)].iterrows():
        add("R2 Negative amount", "Repayment_History", r["Repayment_ID"],
            f"Due {fmt_money(r['Amount_Due'])}, paid {fmt_money(r['Amount_Paid'])}")
    if "Payment_Date" in rp.columns:
        for _, r in rp[(paid > 0) & rp["Payment_Date"].isna()].iterrows():
            add("R3 Paid but no payment date", "Repayment_History", r["Repayment_ID"],
                f"Paid {fmt_money(r['Amount_Paid'])} with blank Payment_Date")
        if "Due_Date" in rp.columns:
            early = rp[(rp["Due_Date"] - rp["Payment_Date"]).dt.days > 30]
            for _, r in early.iterrows():
                add("R4 Paid long before due date", "Repayment_History", r["Repayment_ID"],
                    f"Paid {(r['Due_Date'] - r['Payment_Date']).days} days before due date")
    if "Overdue_Days" in rp.columns and "Due_Date" in rp.columns and rp["Due_Date"].notna().any():
        latest = rp["Due_Date"].max()
        stale = rp[((due - paid) > 0) & (rp["Overdue_Days"].fillna(0) == 0)
                   & ((latest - rp["Due_Date"]).dt.days > 45)]
        for _, r in stale.iterrows():
            add("R5 Unpaid but not flagged overdue", "Repayment_History", r["Repayment_ID"],
                f"Shortfall {fmt_money(r['Amount_Due'] - r['Amount_Paid'])}, Overdue_Days = 0")
    if "EMI_Amount" in ln.columns:
        for _, r in ln[ln["EMI_Amount"] > ln["Loan_Amount"]].iterrows():
            add("R6 EMI exceeds loan amount", "Loan_Applications", r["Loan_ID"],
                f"EMI {fmt_money(r['EMI_Amount'])} > loan {fmt_money(r['Loan_Amount'])}")
    bad = (ln["Loan_Amount"] <= 0)
    if "Interest_Rate" in ln.columns:
        bad = bad | (ln["Interest_Rate"] > 40)
    for _, r in ln[bad].iterrows():
        add("R7 Unusual loan terms", "Loan_Applications", r["Loan_ID"],
            f"Loan amount {fmt_money(r['Loan_Amount'])}, interest rate {r.get('Interest_Rate', 'n/a')}")
    for _, r in rp[~rp["Loan_ID"].isin(ln["Loan_ID"])].iterrows():
        add("R8 Orphan repayment", "Repayment_History", r["Repayment_ID"], f"Unknown Loan_ID {r['Loan_ID']}")
    return pd.DataFrame(rows, columns=["Rule", "Sheet", "Record_ID", "Detail"])


# --------------------------------------------------------------------------
# What-if (Q24) and period comparison (Q25)
# --------------------------------------------------------------------------
def what_if_overdue_reduction(res: AnalysisResult, reduction_pct: float) -> dict:
    k = res.kpis
    f = max(0.0, min(100.0, reduction_pct)) / 100
    rec = k["overdue_balance"] * f
    new_paid = k["repayments_received"] + rec
    scen = {
        "overdue_balance": round(k["overdue_balance"] - rec, 2),
        "outstanding_amount": round(k["outstanding_amount"] - rec, 2),
        "repayments_received": round(new_paid, 2),
        "collection_rate_pct": round(new_paid / k["total_amount_due"] * 100, 2) if k["total_amount_due"] else None,
        "overdue_loan_count_estimate": int(round(k["overdue_loan_count"] * (1 - f))),
    }
    b = res.tables["branch"][["Branch_Name", "Overdue_Balance", "Outstanding_Amount"]].copy()
    b["Overdue_Balance_After"] = (b["Overdue_Balance"] * (1 - f)).round(2)
    b["Outstanding_After"] = (b["Outstanding_Amount"] - b["Overdue_Balance"] * f).round(2)
    return {
        "scenario": f"Overdue balances reduced by {reduction_pct:g}%",
        "baseline": {x: k[x] for x in ["overdue_balance", "outstanding_amount", "repayments_received",
                                       "collection_rate_pct", "overdue_loan_count"]},
        "after_scenario": scen,
        "recovered_amount": round(rec, 2),
        "assumptions": ["The reduction is treated as recovered cash and applied proportionally to every overdue "
                        "balance.",
                        "The overdue loan count is a proportional estimate, not an exact figure.",
                        "This is a hypothetical calculation, not a forecast."],
        "branch_impact": b.head(10).to_dict("records"),
        "_branch_df": b,
    }


def compare_kpis(a: AnalysisResult, b: AnalysisResult) -> pd.DataFrame:
    rows = []
    for key, (label, kind) in config.KPI_LABELS.items():
        va, vb = a.kpis.get(key), b.kpis.get(key)
        if va is None or vb is None:
            continue
        chg = vb - va
        rows.append({"KPI": label, "Period_A": va, "Period_B": vb, "Change": round(chg, 2),
                     "Change_Pct": round(chg / va * 100, 2) if va else None})
    return pd.DataFrame(rows)


def comparison_warnings(a: AnalysisResult, b: AnalysisResult) -> list:
    w = []
    if a.reporting_period == b.reporting_period:
        w.append("Both workbooks cover the same reporting period - confirm you uploaded two different months.")
    if a.kpis["total_customers"] == 0 or b.kpis["total_customers"] == 0:
        w.append("One workbook has no customers.")
    w.append("Comparison assumes both workbooks use identical KPI definitions (same config.py).")
    return w


# --------------------------------------------------------------------------
# Context for the AI (compact, aggregated - no customer-level records)
# --------------------------------------------------------------------------
def _records(df: pd.DataFrame, n: int | None = None) -> list:
    d = df.head(n) if n else df
    return json_safe(d.to_dict("records"))


def json_safe(obj):
    if isinstance(obj, dict):
        return {k: json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        return None if np.isnan(obj) else round(float(obj), 2)
    if isinstance(obj, (np.bool_,)):
        return bool(obj)
    return obj


def build_context(res: AnalysisResult, topics: set | None = None) -> dict:
    t = res.tables
    ctx = {
        "reporting_period": res.reporting_period,
        "currency": config.CURRENCY,
        "metric_definitions": {k: config.KPI_DEFINITIONS[k] for k in
                               ["total_loans", "outstanding_amount", "overdue_loan_count",
                                "overdue_percentage", "collection_rate_pct"]},
        "kpis": json_safe(res.kpis),
        "branch_summary": _records(t["branch"]),
        "loan_type_summary": _records(t["loan_type"]),
    }
    if "risk" in t and (topics is None or "risk" in topics):
        ctx["risk_distribution"] = _records(t["risk"])
    if "monthly" in t and (topics is None or "trend" in topics):
        ctx["monthly_trend"] = _records(t["monthly"])
    if topics is None:
        ctx["loan_status_summary"] = _records(t["status"])
        ctx["observations"] = [{"ID": o["ID"], "Title": o["Title"], "Observation": o["Observation"]}
                               for o in res.observations]
    ctx["notes"] = res.notes + [config.SYNTHETIC_DISCLAIMER]
    return ctx


# --------------------------------------------------------------------------
# Question routing (Q20)
# --------------------------------------------------------------------------
_TOPIC_PATTERNS = {
    "branch": r"branch|region|city|location",
    "overdue": r"overdue|late\b|delinquen|arrears|past due",
    "outstanding": r"outstanding|unpaid|balance|pending|shortfall",
    "repayment": r"repay|paid|collect|payment|received|emi",
    "risk": r"\brisk",
    "trend": r"month|trend|chang|over time|period|compar",
    "customers": r"customer|borrower",
    "loans": r"\bloans?\b|portfolio|amount|disburs|exposure|total",
    "loan_type": r"loan type|categor|product|\btypes?\b",
}


def detect_topics(question: str, loan_types=()) -> tuple[set, bool]:
    """Return (topics, is_unsupported)."""
    ql = question.lower()
    if any(h in ql for h in config.UNSUPPORTED_HINTS):
        return set(), True
    topics = {t for t, p in _TOPIC_PATTERNS.items() if re.search(p, ql)}
    if any(str(lt).lower() in ql for lt in loan_types):
        topics.add("loan_type")
    return topics, not topics


def supporting_tables(topics: set, res: AnalysisResult) -> dict:
    t = res.tables
    out = {"Key figures": pd.DataFrame(
        [{"Metric": config.KPI_LABELS[k][0], "Value": k} for k in res.kpis if k in config.KPI_LABELS])}
    out["Key figures"]["Value"] = [fmt_kpi_local(k, res.kpis[k]) for k in out["Key figures"]["Value"]]
    if "branch" in topics:
        out["Branch summary"] = pretty(t["branch"])
    if "loan_type" in topics:
        out["Loan-category summary"] = pretty(t["loan_type"])
    if "risk" in topics and "risk" in t:
        out["Risk distribution"] = pretty(t["risk"])
    if "trend" in topics and "monthly" in t:
        out["Monthly trend"] = pretty(t["monthly"])
    return out


def fmt_kpi_local(key, value):
    from utils import fmt_kpi
    return fmt_kpi(key, value)


def pretty(df: pd.DataFrame) -> pd.DataFrame:
    """Formatted copy for display / reports (strings)."""
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_bool_dtype(out[c]) or not pd.api.types.is_numeric_dtype(out[c]):
            continue
        if c.endswith("Pct"):
            out[c] = out[c].map(lambda v: "" if pd.isna(v) else f"{v:,.2f}%")
        elif any(tok in c for tok in MONEY_TOKENS):
            out[c] = out[c].map(lambda v: "" if pd.isna(v) else f"{v:,.0f}")
        else:
            out[c] = out[c].map(lambda v: "" if pd.isna(v) else f"{v:,.0f}")
    return out
