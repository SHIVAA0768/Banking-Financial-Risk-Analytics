"""
Creates a SYNTHETIC test workbook with the same structure as the Part 1 final workbook.

Use it ONLY to test the app when you do not have your own file at hand.
Your real submission must use your actual Part 1 file: Banking_Risk_Analysis_Final.xlsx.

Run:  python generate_sample_data.py
"""
from pathlib import Path
import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
OUT = Path(__file__).parent / "sample_data" / "Banking_Risk_Analysis_Final.xlsx"

# branch, name, city, region, stress (higher = more missed payments)
BR = [("B01", "Hyderabad Main", "Hyderabad", "South", 0.9), ("B02", "Warangal Central", "Warangal", "South", 1.8),
      ("B03", "Karimnagar Road", "Karimnagar", "South", 1.2), ("B04", "Vijayawada Bazaar", "Vijayawada", "South", 0.8),
      ("B05", "Chennai Anna Nagar", "Chennai", "South", 0.6), ("B06", "Bengaluru MG Road", "Bengaluru", "South", 0.7),
      ("B07", "Mumbai Fort", "Mumbai", "West", 1.0), ("B08", "Delhi Connaught", "Delhi", "North", 1.4)]
branches = pd.DataFrame([b[:4] for b in BR], columns=["Branch_ID", "Branch_Name", "City", "Region"])
stress = {b[0]: b[4] for b in BR}

N_CUST, N_LOAN = 500, 700
cust_branch = rng.choice([b[0] for b in BR], N_CUST, p=[.2, .1, .1, .12, .12, .14, .12, .1])
city = dict(zip(branches.Branch_ID, branches.City))
customers = pd.DataFrame({
    "Customer_ID": [f"C{i:04d}" for i in range(1, N_CUST + 1)],
    "Age": rng.integers(21, 66, N_CUST),
    "Employment_Type": rng.choice(["Salaried", "Self-employed", "Business Owner", "Retired"], N_CUST, p=[.5, .25, .15, .1]),
    "Monthly_Income": (rng.lognormal(10.6, .45, N_CUST) // 500 * 500).astype(int),
    "City": [city[b] for b in cust_branch],
    "Branch_ID": cust_branch})

types = ["Home", "Personal", "Vehicle", "Education", "Business"]
tmult = {"Home": 0.6, "Personal": 1.6, "Vehicle": 1.3, "Education": 0.9, "Business": 1.2}
rng_amt = {"Home": (2_000_000, 9_000_000), "Personal": (50_000, 800_000), "Vehicle": (300_000, 1_500_000),
           "Education": (200_000, 2_000_000), "Business": (500_000, 5_000_000)}
rate = {"Home": (8, 10), "Personal": (11, 18), "Vehicle": (8.5, 12), "Education": (8, 11), "Business": (10, 16)}
tenure = {"Home": [120, 180, 240], "Personal": [12, 24, 36], "Vehicle": [36, 60, 84],
          "Education": [60, 84, 120], "Business": [36, 60, 84]}

lc = rng.integers(0, N_CUST, N_LOAN)
rows = []
for i, ci in enumerate(lc, 1):
    lt = rng.choice(types, p=[.2, .3, .22, .12, .16])
    amt = int(rng.uniform(*rng_amt[lt]) // 1000 * 1000)
    r = round(rng.uniform(*rate[lt]), 2)
    n = int(rng.choice(tenure[lt]))
    mr = r / 1200
    emi = int(round(amt * mr * (1 + mr) ** n / ((1 + mr) ** n - 1)))
    status = rng.choice(["Active", "Closed", "Rejected"], p=[.78, .14, .08])
    rows.append((f"L{i:04d}", customers.Customer_ID[ci], lt, amt, r, n, emi, status, cust_branch[ci]))
loans = pd.DataFrame(rows, columns=["Loan_ID", "Customer_ID", "Loan_Type", "Loan_Amount", "Interest_Rate",
                                    "Loan_Tenure_Months", "EMI_Amount", "Loan_Status", "Branch_ID"])

months = pd.date_range("2025-01-05", "2025-12-05", freq="MS") + pd.Timedelta(days=4)
rep, rid = [], 1
for _, ln in loans[loans.Loan_Status != "Rejected"].iterrows():
    n = int(rng.integers(3, 13)) if ln.Loan_Status == "Active" else int(rng.integers(3, 8))
    sched = months[-n:] if ln.Loan_Status == "Active" else months[:n]
    base = 0.025 * stress[ln.Branch_ID] * tmult[ln.Loan_Type]
    weak = rng.random() < 0.05 * stress[ln.Branch_ID] * tmult[ln.Loan_Type]
    for dd in sched:
        due = ln.EMI_Amount
        u = rng.random()
        pm = 0.40 if weak else base
        if ln.Loan_Status == "Closed" or u > pm + 0.12:
            paid, od, pdt = due, 0, dd - pd.Timedelta(days=int(rng.integers(0, 4))); st = "Paid"
        elif u > pm:
            od = int(rng.integers(3, 20)); paid, pdt, st = due, dd + pd.Timedelta(days=od), "Late"
        elif u > pm * 0.5:
            od = int(rng.integers(10, 60)); paid, pdt, st = round(due * rng.uniform(.3, .8)), dd + pd.Timedelta(days=od), "Partial"
        else:
            od = int(rng.integers(30, 95)); paid, pdt, st = 0, pd.NaT, "Missed"
        risk = "Low" if od == 0 else ("Medium" if od <= 30 else "High")
        rep.append((f"R{rid:06d}", ln.Loan_ID, dd, pdt, due, paid, st, od, risk)); rid += 1
repay = pd.DataFrame(rep, columns=["Repayment_ID", "Loan_ID", "Due_Date", "Payment_Date", "Amount_Due",
                                   "Amount_Paid", "Payment_Status", "Overdue_Days", "Risk_Category"])

# ---- inject a few deliberate anomalies so the optional anomaly feature has something to find
ix = repay.index[repay.Payment_Status == "Paid"][:12]
repay.loc[ix[0:3], "Amount_Paid"] = repay.loc[ix[0:3], "Amount_Due"] * 3          # R1 overpayment
repay.loc[ix[3], "Amount_Paid"] = -5000                                            # R2 negative
repay.loc[ix[4:6], "Payment_Date"] = pd.NaT                                        # R3 no date
repay.loc[ix[6:8], "Payment_Date"] = repay.loc[ix[6:8], "Due_Date"] - pd.Timedelta(days=75)  # R4
mi = repay.index[repay.Payment_Status == "Missed"][:2]
repay.loc[mi, "Overdue_Days"] = 0                                                  # R5
loans.loc[5, "EMI_Amount"] = loans.loc[5, "Loan_Amount"] * 2                       # R6
repay.loc[ix[8], "Loan_ID"] = "L9999"                                              # R8

OUT.parent.mkdir(exist_ok=True)
with pd.ExcelWriter(OUT, engine="openpyxl", datetime_format="YYYY-MM-DD", date_format="YYYY-MM-DD") as w:
    for name, df in [("Customer_Details", customers), ("Loan_Applications", loans),
                     ("Repayment_History", repay), ("Branch_Details", branches)]:
        df.to_excel(w, sheet_name=name, index=False)
        ws = w.sheets[name]
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = max(12, len(str(col[0].value)) + 4)
        ws.freeze_panes = "A2"
print(f"Created {OUT}  |  customers={len(customers)} loans={len(loans)} repayments={len(repay)}")
