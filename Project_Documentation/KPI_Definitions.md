# KPI Definitions and Calculation Rules (Q18)

Reuse the definitions agreed in Part 1. Change them in `config.py` if your Part 1 rules differ.

| KPI | Definition | Unit / note |
|---|---|---|
| Total customers | Distinct `Customer_ID` in `Customer_Details` | customers |
| Total loans | Distinct `Loan_ID` in `Loan_Applications`, excluding statuses in `EXCLUDED_LOAN_STATUSES` (Rejected, Declined, Pending, Cancelled) | loans |
| Total loan amount | Sum of `Loan_Amount` for in-scope loans, at loan level | currency |
| Total amount due | Sum of `Amount_Due` over in-scope repayment records (negatives treated as 0) | currency |
| Repayments received | Sum of `Amount_Paid` (negatives excluded and reported) | currency |
| Outstanding amount | Sum of max(`Amount_Due` - `Amount_Paid`, 0) **per repayment record** | currency |
| Overdue loans | Distinct loans with >= 1 record where `Overdue_Days` > 0 AND shortfall > 0 | **loans** |
| Overdue % | Overdue loans / in-scope loans x 100 | % |
| Overdue balance | Sum of shortfall on overdue records | currency |
| Collection rate | Repayments received / total amount due x 100 | % |
| Risk distribution | Latest `Risk_Category` per loan (by `Due_Date`) | simplified Part 1 indicator |
| Branch / loan-category summary | Loan-level measures grouped by `Branch_ID` / `Loan_Type`; branch names joined from `Branch_Details` | - |

## Avoiding double counting
1. A loan has many repayment rows. Loan values are **never** joined onto repayment rows.
2. Repayment rows are aggregated to one row per loan, then merged to the loan table (one-to-one).
3. Primary-key duplicates (Customer_ID, Loan_ID, Repayment_ID, Branch_ID) are removed with a warning.
4. Repayments referring to unknown or out-of-scope loans are excluded and reported.
5. Unit tests (`tests/test_core.py`) prove branch totals equal portfolio totals.

## Data-quality handling
Non-numeric amounts and invalid dates are ignored with warnings; blank required values are reported;
missing optional columns reduce analysis with a note; empty sheets stop the analysis with a clear error.

## Anomaly rules (flags, not proof of fraud)
R1 overpayment (>1.5x due) | R2 negative amount | R3 paid without payment date | R4 paid >30 days before due |
R5 shortfall on old due date but Overdue_Days = 0 | R6 EMI > loan amount | R7 non-positive loan amount or
interest > 40% | R8 repayment for unknown Loan_ID.
