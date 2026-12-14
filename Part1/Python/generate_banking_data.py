
import random
import pandas as pd
from faker import Faker
from datetime import timedelta
from pathlib import Path

fake = Faker()

branch_names = [
    "Central Bank Branch",
    "City Bank Branch",
    "Main Road Branch",
    "Market Road Branch",
    "Metro Bank Branch"
]

cities = [
    "Hyderabad", "Bangalore", "Chennai", "Mumbai",
    "Delhi", "Kolkata", "Pune", "Jaipur",
    "Kochi", "Ahmedabad", "Lucknow", "Bhopal",
    "Patna", "Ranchi", "Guwahati", "Indore",
    "Nagpur", "Surat", "Visakhapatnam", "Coimbatore"
]

regions = {
    "Hyderabad": "South",
    "Bangalore": "South",
    "Chennai": "South",
    "Mumbai": "West",
    "Delhi": "North",
    "Kolkata": "East",
    "Pune": "West",
    "Jaipur": "North",
    "Kochi": "South",
    "Ahmedabad": "West",
    "Lucknow": "North",
    "Bhopal": "Central",
    "Patna": "East",
    "Ranchi": "East",
    "Guwahati": "North East",
    "Indore": "Central",
    "Nagpur": "Central",
    "Surat": "West",
    "Visakhapatnam": "South",
    "Coimbatore": "South"
}

branch_data = []

for i in range(20):
    branch = {
        "Branch_ID": f"B{i+1:03}",
        "Branch_Name": random.choice(branch_names),
        "City": cities[i],
        "Region": regions[cities[i]]
    }

    branch_data.append(branch)

branches_df = pd.DataFrame(branch_data)

employment_types = [
    "Salaried",
    "Self-Employed",
    "Business"
]

customer_data = []

for i in range(500):
    selected_branch = random.choice(branch_data)

    customer = {
        "Customer_ID": f"C{i+1:03}",
        "Customer_Name": fake.name(),
        "Age": random.randint(21, 60),
        "Employment_Type": random.choice(employment_types),
        "Monthly_Income": random.randint(20000, 150000),
        "City": selected_branch["City"],
        "Branch_ID": selected_branch["Branch_ID"]
    }

    customer_data.append(customer)

customers_df = pd.DataFrame(customer_data)

loan_types = ["Personal", "Home", "Vehicle"]

loan_statuses = ["Approved", "Rejected", "Pending"]

interest_rates = [8.5, 9.5, 10.5, 11.5, 12.5, 13.5]


def calculate_emi(principal, annual_rate, tenure):
    monthly_rate = annual_rate / (12 * 100)

    emi = (
        principal * monthly_rate * (1 + monthly_rate) ** tenure
    ) / (
        (1 + monthly_rate) ** tenure - 1
    )

    return round(emi, 2)


loan_data = []

for i in range(700):
    selected_customer = random.choice(customer_data)

    loan_type = random.choice(loan_types)

    if loan_type == "Personal":
        loan_amount = random.randint(50000, 500000)
        tenure = random.choice([12, 24, 36, 48, 60])

    elif loan_type == "Home":
        loan_amount = random.randint(1000000, 5000000)
        tenure = random.choice([60, 120, 180, 240])

    else:
        loan_amount = random.randint(200000, 1500000)
        tenure = random.choice([24, 36, 48, 60, 84])

    interest_rate = random.choice(interest_rates)

    emi = calculate_emi(
        loan_amount,
        interest_rate,
        tenure
    )

    loan = {
        "Loan_ID": f"L{i+1:03}",
        "Customer_ID": selected_customer["Customer_ID"],
        "Loan_Type": loan_type,
        "Loan_Amount": loan_amount,
        "Interest_Rate": interest_rate,
        "Loan_Tenure_Months": tenure,
        "EMI_Amount": emi,
        "Application_Date": fake.date_between(
            start_date="-4y",
            end_date="-2y"
        ),
        "Loan_Status": random.choices(
            loan_statuses,
            weights=[80, 10, 10]
        )[0],
        "Branch_ID": selected_customer["Branch_ID"]
    }

    loan_data.append(loan)

loans_df = pd.DataFrame(loan_data)

approved_loans = [
    loan for loan in loan_data
    if loan["Loan_Status"] == "Approved"
]

payment_statuses = ["Paid", "Partial", "Unpaid", "Late"]

repayment_candidates = []

for loan in approved_loans:
    max_months = min(loan["Loan_Tenure_Months"], 12)

    for month in range(1, max_months + 1):
        due_date = (
            pd.Timestamp(loan["Application_Date"])
            + pd.DateOffset(months=month)
        ).date()

        repayment_candidates.append({
            "Loan": loan,
            "Due_Date": due_date
        })

if len(repayment_candidates) < 3000:
    raise ValueError(
        "Not enough approved loan repayment records to generate 3000 repayments."
    )

selected_repayments = random.sample(
    repayment_candidates,
    3000
)

repayment_data = []

for i, item in enumerate(selected_repayments):
    loan = item["Loan"]
    due_date = item["Due_Date"]

    status = random.choice(payment_statuses)

    amount_due = loan["EMI_Amount"]

    if status == "Paid":
        amount_paid = amount_due
        payment_date = due_date

    elif status == "Late":
        amount_paid = amount_due
        payment_date = due_date + timedelta(
            days=random.randint(1, 30)
        )

    elif status == "Partial":
        amount_paid = round(
            amount_due * random.uniform(0.2, 0.8), 2
        )
        payment_date = due_date + timedelta(
            days=random.randint(0, 15)
        )

    else:
        amount_paid = 0
        payment_date = None

    repayment = {
        "Repayment_ID": f"R{i+1:04}",
        "Loan_ID": loan["Loan_ID"],
        "Due_Date": due_date,
        "Payment_Date": payment_date,
        "Amount_Due": amount_due,
        "Amount_Paid": amount_paid,
        "Payment_Status": status
    }

    repayment_data.append(repayment)

repayments_df = pd.DataFrame(repayment_data)

customers_df.loc[4, "Monthly_Income"] = None

duplicate_customer = customers_df.iloc[[0]]
customers_df = pd.concat(
    [customers_df, duplicate_customer],
    ignore_index=True
)

customers_df.loc[9, "Age"] = 150
customers_df.loc[10, "Monthly_Income"] = -10000

loans_df.loc[4, "Loan_Status"] = "approved"
loans_df.loc[5, "Loan_Status"] = "APPROVED"
loans_df.loc[6, "Loan_Amount"] = -50000
loans_df.loc[7, "Interest_Rate"] = None

loans_df.loc[8, "Application_Date"] = "15/12/2025"
loans_df.loc[9, "Application_Date"] = "2025/12/16"

repayments_df.loc[4, "Payment_Status"] = "PAID"
repayments_df.loc[5, "Payment_Status"] = "partially paid"

print("\nBANKING DATASET SUMMARY")

print("Branches:", len(branches_df))
print("Customers:", len(customers_df))
print("Loans:", len(loans_df))
print("Repayments:", len(repayments_df))

project_folder = Path(__file__).resolve().parent.parent
excel_folder = project_folder / "Excel"
excel_folder.mkdir(exist_ok=True)

output_file = excel_folder / "Banking_Risk_Analysis_Raw.xlsx"

with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
    customers_df.to_excel(writer, sheet_name="Customer_Details", index=False)
    loans_df.to_excel(writer, sheet_name="Loan_Applications", index=False)
    repayments_df.to_excel(writer, sheet_name="Repayment_History", index=False)
    branches_df.to_excel(writer, sheet_name="Branch_Details", index=False)

print("\nExcel workbook created successfully!")
print(output_file)
