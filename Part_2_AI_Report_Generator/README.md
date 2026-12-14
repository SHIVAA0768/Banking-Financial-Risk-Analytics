# Part 2 - AI-Powered Financial Analysis & Report Generator

A Streamlit app that reads the Part 1 final Excel workbook, calculates KPIs with **Pandas**,
passes only **aggregated** results to a Generative-AI model (local **Ollama** by default), answers
management questions and produces a downloadable **Word / PDF** report.

> **Python calculates. AI explains.** Every number comes from `analysis.py`; the model never sees
> raw customer rows and never does arithmetic. LLM answers are scanned for numbers that are not in
> the supplied data and flagged.

## 1. Folder contents

| File | Responsibility |
|---|---|
| `app.py` | Streamlit interface (5 screens) |
| `config.py` | **Sheet/column names, KPI definitions, thresholds, Ollama model** - edit this to match your workbook |
| `validation.py` | Load workbook, check sheets/columns, clean types, friendly errors (Q17) |
| `analysis.py` | KPIs, branch/loan-type/risk/monthly summaries, observations, anomaly rules, what-if, comparison (Q18, Q21, Q23-25) |
| `ai_report.py` | Prompt templates, Ollama calls, offline fallback, unsupported-number check, Q&A (Q19, Q20) |
| `report_builder.py` | Word (`python-docx`) and PDF (`reportlab`) report with charts (Q22) |
| `utils.py` | Formatting helpers |
| `generate_sample_data.py` | Builds a **synthetic** test workbook in `sample_data/` |
| `make_samples.py` | Produces evidence files in `sample_reports/` |
| `tests/test_core.py` | 16 automated tests (no double counting, validation errors, guards, reports) |
| `sample_reports/` | Example `.docx`, `.pdf`, KPI table, Q&A and insight samples |
| `screenshots/` | Put your submission screenshots here |

## 2. Setup

```bash
cd Part_2_AI_Report_Generator
python -m venv .venv
# Windows:  .venv\Scripts\activate        macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
```

### Local AI with Ollama (recommended, no API cost)
1. Install Ollama from https://ollama.com and start it.
2. Pull a model that fits your computer, e.g. `ollama pull llama3.2` (smaller: `llama3.2:1b`).
3. Test it: `ollama run llama3.2 "Say hello"`.
4. In the app sidebar set the **model name** exactly as installed (`ollama list`) and click **Test Ollama connection**.

No Ollama? Choose **Offline rule-based (no LLM)** in the sidebar - the app still works fully (deterministic
text). If Ollama is selected but unreachable, the app falls back automatically and says so.

## 3. Run

```bash
streamlit run app.py
```

1. **Upload Data** - upload `Banking_Risk_Analysis_Final.xlsx` (or click the bundled *synthetic* test workbook button).
2. **Financial Summary** - KPIs, branch / loan-category / risk / monthly tables and charts.
3. **Ask AI** - questions + *Insights & recommendations* tab.
4. **Generate Report** - preview and download `.docx` and `.pdf`.
5. **Scenario Analysis (optional)** - what-if, anomaly explanation, two-period comparison.

## 4. Connect to YOUR Part 1 workbook (do this first)
1. Open your real workbook and note exact sheet and column names.
2. Edit `REQUIRED_COLUMNS`, `OPTIONAL_COLUMNS` and the business definitions in `config.py`
   (`EXCLUDED_LOAN_STATUSES`, `OVERDUE_DAYS_THRESHOLD`, `RISK_ORDER`). **Do not rename the workbook's sheets/columns.**
3. Work on a **copy** of the workbook while testing.
4. Re-run `python -m pytest -q` and `python make_samples.py path/to/your.xlsx` (add `--ollama` to use your model).

Column matching ignores case and surrounding spaces. Optional columns that are missing produce a warning and
reduce the analysis instead of crashing.

## 5. Key KPI rules (full list: `Project_Documentation/KPI_Definitions.md`)
* Loan amounts are summed from `Loan_Applications` only; repayment measures from `Repayment_History` only;
  repayment rows are rolled up to one row per loan **before** combining - so loan values are never multiplied.
* Outstanding = sum of positive (`Amount_Due - Amount_Paid`) per repayment record.
* Overdue loan = distinct loan with >= 1 repayment record where `Overdue_Days > 0` **and** an unpaid shortfall.

## 6. Mapping to assignment questions
| Question | Where | Evidence to submit |
|---|---|---|
| Q17 Upload app | `app.py`, `validation.py` | Screenshots: valid upload + a validation error (upload a file missing a sheet) |
| Q18 KPIs | `analysis.py` | `sample_reports/kpi_output_table.csv` + `Project_Documentation/KPI_Definitions.md` |
| Q19 Gen-AI | `ai_report.py` | Prompts in the file + executive summary from the report |
| Q20 Q&A | Ask AI screen | 5 question screenshots + 1 unsupported (see `sample_qa_and_insights.md`) |
| Q21 Insights | Ask AI -> Insights tab | 5+ observations, AI explanation, **your human review** (`Test_Evidence.md`) |
| Q22 Report | Generate Report screen | `.docx` (+ `.pdf`) |
| Q23 Anomalies | Scenario screen -> Anomaly tab | Rules (`analysis.RULE_EXPLANATIONS`), examples, AI explanation |
| Q24 What-if | Scenario screen -> What-if tab | Input %, calculation, AI explanation |
| Q25 Compare | Scenario screen -> Compare tab | Two workbooks, comparison table, narrative |

## 7. Testing
```bash
python -m pytest -q
```
Also complete the manual test table in `Project_Documentation/Test_Evidence.md`.

## 8. Responsible AI
Synthetic data only; aggregated context only; Python is the source of truth; AI text is labelled and the
report is marked DRAFT; flags are not proof of fraud; no automated loan decisions; human review required.
See `Project_Documentation/Responsible_AI_and_Limitations.md`.

## 9. Troubleshooting
| Problem | Fix |
|---|---|
| "Cannot reach Ollama" | Start Ollama; check host `http://localhost:11434`; the app falls back to offline mode |
| "model not found" | `ollama pull <model>` and type the same name in the sidebar |
| Validation error on my workbook | Update `config.py` to your exact sheet/column names |
| Very slow answers | Use a smaller model (`llama3.2:1b`) |
| Warning about numbers not in data | The model invented/recalculated a figure - rephrase, regenerate, or edit before use |
