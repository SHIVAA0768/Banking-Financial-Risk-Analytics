# Banking & Financial Risk Analytics Platform

## 1. Project Overview

The Banking & Financial Risk Analytics Platform is a data analytics project designed to analyse banking operations, loan portfolios, customer information, repayment performance, and financial risk.

The project uses Python to generate synthetic banking data, Excel to clean and prepare the data, and Power BI to build interactive dashboards and business insights.

## 2. Project Objectives

- Generate synthetic banking datasets.
- Identify and correct data quality issues.
- Analyse customer and loan information.
- Evaluate repayment performance.
- Categorise overdue accounts based on risk.
- Build interactive Power BI dashboards.
- Generate meaningful business insights.

## 3. Technologies Used

- Python
- Faker
- Pandas
- OpenPyXL
- Microsoft Excel
- Power BI
- DAX
- Git and GitHub

## 4. Project Structure

```text
Banking-Financial-Risk-Analytics/
│
├── Documentation/
│   └── Data_Quality_Issues.md
│
├── Excel/
│   ├── Banking_Risk_Analysis_Raw.xlsx
│   └── Banking_Risk_Analysis_Excel_Cleaned.xlsx
│
├── PowerBI/
│   └── Banking_Risk_Analytics.pbix
│
├── Python/
│   └── generate_banking_data.py
│
├── requirements.txt
└── README.md
```

## 5. Dataset Description

The project contains four main datasets:

- Branch Details
- Customer Details
- Loan Applications
- Repayment History

The datasets contain synthetic records representing banking operations.

## 6. Python Data Generation

Python is used to generate synthetic banking records using Faker, Pandas, and random data generation.

The generated records include:

- 20 Branches
- 501 Customer records
- 700 Loan records
- 3,000 Repayment records

### How to Run

Install the required packages:

```bash
pip install -r requirements.txt
```

Run the Python script:

```bash
python Python/generate_banking_data.py
```

## 7. Excel Data Cleaning

Excel is used to clean and prepare the generated datasets.

The cleaning process includes:

- Removing duplicate customer records.
- Handling missing values.
- Correcting invalid customer ages.
- Standardising loan statuses.
- Correcting invalid loan amounts.
- Handling missing interest rates.
- Standardising dates and repayment statuses.

## 8. Power BI Dashboards

The Power BI report contains three analytical pages.

### Page 1 – Executive Financial Overview

Displays important KPIs such as:

- Total Customers
- Total Loans
- Total Loan Amount
- Total Outstanding Amount
- Total Repayments Received
- Average Loan Amount
- Overdue Account Count
- Overdue Account Percentage
- High Risk Account Count

### Page 2 – Loan Portfolio Analysis

Analyses loan categories, loan values, branch performance, city-wise overdue amounts, employment types, and loan issuance trends.

### Page 3 – Repayment and Risk Analysis

Analyses monthly repayments, overdue outstanding amounts, risk categories, branch-level risk, and repayment performance.

## 9. Risk Categorisation

Accounts are categorised based on overdue days:

| Overdue Days | Risk Category |
|---|---|
| 0 days | Low |
| 1–30 days | Medium |
| 31–60 days | High |
| More than 60 days | Critical |

## 10. Business Insights

The dashboards help identify:

- Customer and loan portfolio distribution.
- Outstanding loan amounts.
- Repayment collection patterns.
- Overdue accounts and risk categories.
- Differences in loan and repayment performance across branches and loan categories.

## 11. GitHub Version Control

Git and GitHub are used to manage the project.

The workflow includes:

- Initialising a Git repository.
- Creating meaningful commits.
- Pushing the project to GitHub.
- Creating a separate documentation branch.
- Creating a Pull Request.
- Merging documentation changes into the main branch.

## 12. Conclusion

This project demonstrates an end-to-end banking analytics workflow using Python, Excel, Power BI, and GitHub. It transforms synthetic banking data into cleaned datasets, interactive dashboards, and useful business insights.