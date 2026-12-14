"""
Central configuration for Part 2.

IMPORTANT: Open your real Part 1 workbook (Banking_Risk_Analysis_Final.xlsx) and make
the sheet / column names below match it EXACTLY. Never rename the original workbook
to suit this code - change this file instead.
"""
import os
from pathlib import Path

APP_TITLE = "Banking & Financial Risk Analytics - AI Report Generator"
BASE_DIR = Path(__file__).resolve().parent
SAMPLE_WORKBOOK = BASE_DIR / "sample_data" / "Banking_Risk_Analysis_Final.xlsx"

# Use "Rs." (safe in PDF fonts). Change to "INR", "$", etc. if you prefer.
CURRENCY = "Rs."

# --------------------------------------------------------------------------
# Workbook structure (sheet -> columns)
# --------------------------------------------------------------------------
REQUIRED_COLUMNS = {
    "Customer_Details":  ["Customer_ID", "Branch_ID"],
    "Loan_Applications": ["Loan_ID", "Customer_ID", "Loan_Amount", "Loan_Status"],
    "Repayment_History": ["Repayment_ID", "Loan_ID", "Amount_Due", "Amount_Paid"],
    "Branch_Details":    ["Branch_ID", "Branch_Name"],
}

# Used when present; the app degrades gracefully (with a warning) when absent.
OPTIONAL_COLUMNS = {
    "Customer_Details":  ["Age", "Employment_Type", "Monthly_Income", "City"],
    "Loan_Applications": ["Loan_Type", "Interest_Rate", "Loan_Tenure_Months",
                          "EMI_Amount", "Branch_ID"],
    "Repayment_History": ["Due_Date", "Payment_Date", "Payment_Status",
                          "Overdue_Days", "Risk_Category"],
    "Branch_Details":    ["City", "Region"],
}

PRIMARY_KEYS = {
    "Customer_Details": "Customer_ID",
    "Loan_Applications": "Loan_ID",
    "Repayment_History": "Repayment_ID",
    "Branch_Details": "Branch_ID",
}

NUMERIC_COLUMNS = {
    "Customer_Details": ["Age", "Monthly_Income"],
    "Loan_Applications": ["Loan_Amount", "Interest_Rate", "Loan_Tenure_Months", "EMI_Amount"],
    "Repayment_History": ["Amount_Due", "Amount_Paid", "Overdue_Days"],
    "Branch_Details": [],
}
DATE_COLUMNS = {"Repayment_History": ["Due_Date", "Payment_Date"]}

# --------------------------------------------------------------------------
# Business definitions - REUSE THE DEFINITIONS AGREED IN PART 1
# --------------------------------------------------------------------------
# Loans with these statuses are outside the portfolio scope (case-insensitive).
EXCLUDED_LOAN_STATUSES = ["Rejected", "Declined", "Pending", "Cancelled"]

# A repayment record is overdue when Overdue_Days > threshold AND money is still unpaid.
OVERDUE_DAYS_THRESHOLD = 0
# Only used if the workbook has no Overdue_Days column:
OVERDUE_STATUS_VALUES = ["overdue", "missed", "default", "delayed"]

# Order of the simplified Part 1 risk categories (low -> high)
RISK_ORDER = ["Low", "Medium", "High"]

# Minimum loans in a group before it is ranked on overdue % (avoids tiny-group noise)
MIN_GROUP_SIZE_FOR_PCT = 5

# --------------------------------------------------------------------------
# AI settings (local Ollama by default)
# --------------------------------------------------------------------------
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2")
OLLAMA_HOST = os.getenv("OLLAMA_HOST", "http://localhost:11434")

# Questions containing these words are forward-looking / outside the workbook.
UNSUPPORTED_HINTS = [
    "predict", "forecast", "next year", "next month", "next quarter", "will default",
    "probability", "likelihood", "fraud", "competitor", "stock price", "share price",
    "weather", "ceo", "employee", "staff", "market share", "inflation", "recommend a loan",
    "approve", "reject this",
]

# --------------------------------------------------------------------------
# KPI labels (key -> (label, kind)) and definitions shown in app and report
# --------------------------------------------------------------------------
KPI_LABELS = {
    "total_customers":      ("Total customers", "count"),
    "total_loans":          ("Total loans (in scope)", "count"),
    "total_loan_amount":    ("Total loan amount", "money"),
    "average_loan_amount":  ("Average loan amount", "money"),
    "total_amount_due":     ("Total repayment amount due", "money"),
    "repayments_received":  ("Repayments received", "money"),
    "outstanding_amount":   ("Outstanding amount", "money"),
    "overdue_loan_count":   ("Overdue loans", "count"),
    "overdue_percentage":   ("Overdue loans %", "pct"),
    "overdue_balance":      ("Overdue balance", "money"),
    "collection_rate_pct":  ("Collection rate %", "pct"),
}

KPI_DEFINITIONS = {
    "total_customers": "Count of distinct Customer_ID values in Customer_Details.",
    "total_loans": "Count of distinct Loan_ID values in Loan_Applications, excluding loans whose "
                   "status is in EXCLUDED_LOAN_STATUSES (config.py).",
    "total_loan_amount": "Sum of Loan_Amount for in-scope loans. Calculated at LOAN level so "
                         "repayment rows can never multiply it.",
    "total_amount_due": "Sum of Amount_Due over in-scope repayment records (negative values ignored).",
    "repayments_received": "Sum of Amount_Paid over in-scope repayment records. Negative values "
                           "(refunds / errors) are excluded and reported as a data-quality note.",
    "outstanding_amount": "Sum of positive (Amount_Due - Amount_Paid), calculated per repayment record. "
                          "Overpayments on one record do not offset shortfalls on another.",
    "overdue_loan_count": "Count of distinct loans having at least one repayment record with "
                          "Overdue_Days > 0 and an unpaid shortfall. The unit counted is LOANS.",
    "overdue_percentage": "Overdue loans / in-scope loans x 100.",
    "overdue_balance": "Sum of the unpaid shortfall on overdue repayment records.",
    "collection_rate_pct": "Repayments received / total amount due x 100.",
    "risk_category": "Latest Risk_Category per loan (by Due_Date) from Part 1. Simplified learning "
                    "indicator - not an official credit-risk grade.",
}

UNSUPPORTED_ANSWER = (
    "The uploaded workbook does not contain enough information to answer that question, so "
    "I cannot determine it. I can answer questions about: total customers, loans and loan "
    "amounts; repayments received; outstanding and overdue amounts; branch summaries; "
    "loan-category summaries; simplified risk categories; and monthly repayment trends."
)

SYNTHETIC_DISCLAIMER = (
    "All data used in this project is synthetic training data. Risk categories are simplified "
    "learning indicators, not official credit-risk grades or regulatory classifications."
)
HUMAN_REVIEW_STATEMENT = (
    "This report was prepared with AI assistance. AI-generated text (executive summary, insights "
    "and recommendations) explains Python-calculated figures but does not prove causes. A human "
    "reviewer must check the report before it is treated as a management document."
)
