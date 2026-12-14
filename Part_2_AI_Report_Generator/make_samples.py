"""
Generates the evidence files for submission from the bundled SYNTHETIC workbook (or your own):
  sample_reports/Management_Report_sample.docx / .pdf
  sample_reports/kpi_output_table.csv
  sample_reports/sample_qa_and_insights.md
Usage:  python make_samples.py [path_to_workbook.xlsx] [--ollama]
Without --ollama the offline rule-based writer is used; with it, your local model is used.
"""
import sys
from pathlib import Path
import pandas as pd
import config, validation, analysis, ai_report, report_builder
from utils import fmt_kpi

args = [a for a in sys.argv[1:] if not a.startswith("--")]
path = Path(args[0]) if args else config.SAMPLE_WORKBOOK
settings = ai_report.AISettings(backend="ollama" if "--ollama" in sys.argv else "offline")
out = config.BASE_DIR / "sample_reports"; out.mkdir(exist_ok=True)

data, val = validation.load_and_validate_workbook(path)
if not val.ok:
    sys.exit("Validation failed: " + "; ".join(val.errors))
res = analysis.analyse(data)

kpi = pd.DataFrame([{"KPI": config.KPI_LABELS[k][0], "Value": fmt_kpi(k, v), "Raw_Value": v}
                    for k, v in res.kpis.items()])
kpi.to_csv(out / "kpi_output_table.csv", index=False)

md = [f"# Sample Q&A and insights ({settings.backend} mode)\n", "## Q&A (Q20)\n"]
for q in ["Which branch has the highest outstanding amount?",
          "Which loan category has the largest total loan amount?",
          "How many loans are overdue?",
          "Which branch should management review first based on the available overdue figures?",
          "What changed most noticeably in the repayment summary?",
          "What will the default rate be next year?"]:
    r, _ = ai_report.answer_question(q, res, settings)
    md.append(f"**Q:** {q}\n\n**A ({r.mode}):** {r.text}\n")
ins, recs = ai_report.generate_insights(res, settings), ai_report.generate_recommendations(res, settings)
md += ["## Observations, AI explanation and recommendations (Q21)\n", ins.text, "\n### Recommendations\n", recs.text]
(out / "sample_qa_and_insights.md").write_text("\n".join(md), encoding="utf-8")

summ = ai_report.generate_executive_summary(res, settings)
ai = {"executive_summary": summ.text, "insights": ins.text, "recommendations": recs.text}
(out / "Management_Report_sample.docx").write_bytes(report_builder.build_docx_report(res, ai))
(out / "Management_Report_sample.pdf").write_bytes(report_builder.build_pdf_report(res, ai))
print("Created files in", out)
