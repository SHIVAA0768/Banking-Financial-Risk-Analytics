# Responsible AI, Data Privacy and Known Limitations

## Controls implemented
| Rule from the brief | How the app enforces it |
|---|---|
| Synthetic data only | Disclaimer on every screen sidebar and in the report |
| Aggregated context only | `analysis.build_context()` sends KPIs and group summaries - no customer rows |
| Python is the source of truth | All KPIs in `analysis.py`; prompts forbid recalculation |
| Never invent figures | Prompts + `find_unsupported_numbers()` warns when a number is not in the context; automatic one-time retry |
| Unsupported questions | `detect_topics()` refuses forward-looking / out-of-scope questions *before* calling the model; prompt tells the model to say data is insufficient |
| Label AI text | "AI-generated" captions in the UI; labelled blocks in the report |
| Human review | Report cover says DRAFT; methodology section contains the review statement |
| Risk categories are simplified | Stated in the report's risk section and methodology |
| Flag is not proof | Anomaly screen, explanation prompt and report wording |
| No automated decisions | No approve/reject functionality; such questions are refused |

## Known limitations
* Local small models can still paraphrase poorly or ignore instructions; the number check catches invented
  figures but cannot catch every unsupported claim - always review.
* Question routing is keyword-based; unusual phrasing may be refused or routed to the wrong summary.
* "Overdue loan" counts loans with *any* overdue record in the period (not only currently overdue).
* Risk category per loan = latest repayment record's category.
* What-if overdue-loan count is a proportional estimate.
* Outstanding amount is computed from the repayment records supplied; future instalments are not included.
* PDF uses standard fonts (currency written as "Rs.").
