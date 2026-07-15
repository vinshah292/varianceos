"""
Run the full demo end to end:
    messy monthly P&L  ->  clean numbers  ->  gate-verified AI commentary  ->  board deck

    python -m varianceos          # builds out/variance_pack.pdf from the sample data

Needs a free GEMINI_API_KEY (in .env or the environment) for the narration step.
The maths and the eval gate run without any key -- `python -m pytest` proves them.
"""

import os

from .ingest import load_monthly_csv
from .narrate import narrate
from .report import build_pack, render_pdf


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    data = os.path.join(root, "data", "meridian_pl_monthly.csv")
    out = os.path.join(root, "out")

    report = load_monthly_csv(data).for_scope("YTD")
    print(f"Loaded {len(report.lines)} accounts | "
          f"operating income {report.operating_income_variance/1000:,.0f}k vs plan | "
          f"reconciles={report.reconciles()}")

    memo = narrate(report, scope="YTD (Jan-Jun 2026)")
    status = "VERIFIED" if memo["verified"] else "UNVERIFIED — gate failed"
    print(f"Commentary written and {status} ({memo['attempts']} attempt(s))")

    html = build_pack(report, "YTD (Jan-Jun 2026)", memo["narrative"], out_dir=out)
    pdf = render_pdf(html, os.path.join(out, "variance_pack.pdf"))
    print(f"Board deck: {pdf}")


if __name__ == "__main__":
    main()
