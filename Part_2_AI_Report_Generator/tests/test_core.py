"""Run:  pytest -q   (from Part_2_AI_Report_Generator)"""
import io, sys
from pathlib import Path
import pandas as pd
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analysis, validation, ai_report, config, report_builder


def tiny(**over):
    d = {
        "Customer_Details": pd.DataFrame({"Customer_ID": ["C1", "C2"], "Branch_ID": ["B1", "B2"]}),
        "Loan_Applications": pd.DataFrame({
            "Loan_ID": ["L1", "L2", "L3"], "Customer_ID": ["C1", "C2", "C2"], "Loan_Type": ["Home", "Vehicle", "Home"],
            "Loan_Amount": [1000.0, 500.0, 300.0], "Loan_Status": ["Active", "Active", "Rejected"],
            "Branch_ID": ["B1", "B2", "B2"]}),
        "Repayment_History": pd.DataFrame({
            "Repayment_ID": ["R1", "R2", "R3", "R4"], "Loan_ID": ["L1", "L1", "L1", "L2"],
            "Due_Date": pd.to_datetime(["2025-01-05", "2025-02-05", "2025-03-05", "2025-01-05"]),
            "Amount_Due": [100.0, 100.0, 100.0, 50.0], "Amount_Paid": [100.0, 40.0, 0.0, 50.0],
            "Overdue_Days": [0, 10, 30, 0], "Risk_Category": ["Low", "Medium", "High", "Low"]}),
        "Branch_Details": pd.DataFrame({"Branch_ID": ["B1", "B2"], "Branch_Name": ["North", "South"]}),
    }
    d.update(over)
    return d


def test_no_double_counting_of_loan_amount():
    k = analysis.analyse(tiny()).kpis
    assert k["total_loans"] == 2                      # rejected loan excluded
    assert k["total_loan_amount"] == 1500.0           # L1 has 3 repayment rows but counts once
    assert k["total_customers"] == 2


def test_repayment_kpis():
    k = analysis.analyse(tiny()).kpis
    assert k["total_amount_due"] == 350.0
    assert k["repayments_received"] == 190.0
    assert k["outstanding_amount"] == 160.0           # 0 + 60 + 100 + 0
    assert k["overdue_loan_count"] == 1               # only L1, counted once despite 2 overdue rows
    assert k["overdue_balance"] == 160.0
    assert k["overdue_percentage"] == 50.0


def test_branch_summary_totals_match_kpis():
    r = analysis.analyse(tiny())
    b = r.tables["branch"]
    assert b["Loan_Amount"].sum() == r.kpis["total_loan_amount"]
    assert b["Outstanding_Amount"].sum() == r.kpis["outstanding_amount"]


def test_latest_risk_per_loan():
    rk = analysis.analyse(tiny()).tables["risk"].set_index("Risk_Category")
    assert rk.loc["High", "Loans"] == 1 and rk.loc["Low", "Loans"] == 1


def _xlsx(sheets: dict) -> io.BytesIO:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for n, df in sheets.items():
            df.to_excel(w, sheet_name=n, index=False)
    buf.seek(0)
    return buf


def test_valid_workbook_passes():
    data, val = validation.load_and_validate_workbook(_xlsx(tiny()), "ok.xlsx")
    assert val.ok and val.record_counts["Loan_Applications"] == 3


def test_missing_sheet_error():
    d = tiny(); d.pop("Branch_Details")
    _, val = validation.load_and_validate_workbook(_xlsx(d), "x.xlsx")
    assert not val.ok and "Branch_Details" in val.errors[0]


def test_missing_column_error_names_sheet_and_column():
    d = tiny(); d["Loan_Applications"] = d["Loan_Applications"].drop(columns=["Loan_Amount"])
    _, val = validation.load_and_validate_workbook(_xlsx(d), "x.xlsx")
    assert not val.ok and "Loan_Applications" in val.errors[0] and "Loan_Amount" in val.errors[0]


def test_empty_sheet_error():
    d = tiny(); d["Customer_Details"] = d["Customer_Details"].iloc[0:0]
    _, val = validation.load_and_validate_workbook(_xlsx(d), "x.xlsx")
    assert not val.ok and "empty" in val.errors[0].lower()


def test_wrong_file_type_and_corrupt_file():
    _, v1 = validation.load_and_validate_workbook(io.BytesIO(b"hello"), "data.csv")
    _, v2 = validation.load_and_validate_workbook(io.BytesIO(b"not excel"), "data.xlsx")
    assert not v1.ok and not v2.ok


def test_duplicate_loan_ids_removed():
    d = tiny(); la = d["Loan_Applications"]
    d["Loan_Applications"] = pd.concat([la, la.iloc[[0]]], ignore_index=True)
    data, val = validation.load_and_validate_workbook(_xlsx(d), "x.xlsx")
    assert val.ok and any("duplicate" in w for w in val.warnings)
    assert analysis.analyse(data).kpis["total_loan_amount"] == 1500.0


def test_unsupported_question_guard():
    res = analysis.analyse(tiny())
    resp, _ = ai_report.answer_question("What will the default rate be next year?", res,
                                        ai_report.AISettings(backend="offline"))
    assert resp.mode == "guard" and "cannot determine" in resp.text


def test_offline_answer_is_grounded():
    res = analysis.analyse(tiny())
    resp, _ = ai_report.answer_question("Which branch has the highest outstanding amount?", res,
                                        ai_report.AISettings(backend="offline"))
    assert "North" in resp.text and "160" in resp.text


def test_unsupported_number_detector():
    payload = {"kpis": {"outstanding_amount": 18000000, "overdue_loan_count": 42}}
    assert ai_report.find_unsupported_numbers("Outstanding is Rs. 18,000,000 across 42 loans.", payload) == []
    assert ai_report.find_unsupported_numbers("Outstanding is Rs. 25,000,000.", payload) != []
    assert ai_report.find_unsupported_numbers("About 18 million is outstanding.", payload) == []


def test_unknown_backend_falls_back_when_ollama_missing():
    res = analysis.analyse(tiny())
    s = ai_report.AISettings(backend="ollama", host="http://127.0.0.1:9")   # nothing listens here
    resp = ai_report.generate_executive_summary(res, s)
    assert resp.mode == "offline-fallback" and resp.text


def test_report_files_build():
    res = analysis.analyse(tiny())
    ai = {"executive_summary": "- ok", "insights": "- ok", "recommendations": "- [O1] ok"}
    assert report_builder.build_docx_report(res, ai)[:2] == b"PK"
    assert report_builder.build_pdf_report(res, ai)[:4] == b"%PDF"


def test_what_if_and_comparison():
    res = analysis.analyse(tiny())
    sc = analysis.what_if_overdue_reduction(res, 10)
    assert sc["after_scenario"]["overdue_balance"] == pytest.approx(144.0)
    cmp = analysis.compare_kpis(res, res)
    assert (cmp["Change"] == 0).all()
