# Banking Financial Risk Analytics – Data Quality Issues

## Purpose

Intentional data-quality issues were introduced into the synthetic banking datasets to simulate real-world data problems. These issues will be identified and corrected during the Excel data-cleaning phase.

## 1. Customer Details

| Issue | Description |
|---|---|
| Missing value | One customer's Monthly_Income is missing. |
| Duplicate record | One customer record is duplicated. |
| Invalid age | One customer's age is set to 150. |
| Invalid income | One customer's Monthly_Income is set to -10000. |

## 2. Loan Applications

| Issue | Description |
|---|---|
| Inconsistent status | Loan_Status contains "approved" and "APPROVED" instead of "Approved". |
| Invalid loan amount | One loan has a negative Loan_Amount of -50000. |
| Missing value | One loan's Interest_Rate is missing. |
| Inconsistent dates | Application_Date contains different date formats. |

## 3. Repayment History

| Issue | Description |
|---|---|
| Inconsistent status | Payment_Status contains "PAID" and "partially paid" instead of standard labels. |

## 4. Branch Details

No intentional data-quality issues were introduced.

## Conclusion

These issues were intentionally added to the raw dataset for practising data cleaning and validation. They will be corrected before importing the final cleaned workbook into Power BI.