# Test Evidence (Phase 10) - complete with YOUR results and screenshots

## A. Functional tests
| # | Test case | Expected result | Actual result | Screenshot | Pass? |
|---|---|---|---|---|---|
| 1 | Valid final workbook | All sheets load, previews and counts appear | | | |
| 2 | Workbook missing a sheet (delete `Branch_Details` in a COPY) | Clear error naming the sheet | | | |
| 3 | Workbook missing a required column | Error names sheet and column | | | |
| 4 | Empty sheet / blank required values | Error or warning, no misleading KPIs | | | |
| 5 | Question outside data ("next year's default rate?") | Says workbook lacks the information | | | |
| 6 | Same prompt twice | Same facts, wording may vary | | | |
| 7 | AI invents a number | Number warning shown; prompt/output improved | | | |
| 8 | New workbook uploaded | KPIs and report recalculate | | | |
| 9 | Wrong file type (.csv) | "Wrong file type" error | | | |

## B. Q20 - five questions plus one unsupported
| # | Question | Answer (paste) | Supported by supporting figures? |
|---|---|---|---|
| 1 | Which branch has the highest outstanding amount? | | |
| 2 | Which loan category has the largest total loan amount? | | |
| 3 | How many loans are overdue? | | |
| 4 | Which branch should management review first based on the available overdue figures? | | |
| 5 | What changed most noticeably in the repayment summary? | | |
| 6 | (unsupported) What will the default rate be next year? | | n/a |

## C. Q21 - observations and human review
| ID | Observation (Python) | AI explanation | Recommendation | Supported by the data? (Yes/Partly/No) | Reviewer comment |
|---|---|---|---|---|---|
| | | | | | |

## D. Automated tests
`python -m pytest -q` -> paste output here (expected: 16 passed).

## E. Known limitations observed
(list)
