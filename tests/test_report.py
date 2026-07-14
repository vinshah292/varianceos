"""
Step 5 tests -- the board-pack HTML assembles from the engine (offline; the PDF/PNG
render via Playwright is exercised in the build, not in unit tests).
"""

import os

from varianceos.ingest import load_monthly_csv
from varianceos.report import _kpis, _rows, build_html

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONTHLY = os.path.join(ROOT, "data", "meridian_pl_monthly.csv")


def ytd():
    return load_monthly_csv(MONTHLY).for_scope("YTD")


def test_kpis_and_rows():
    rep = ytd()
    assert len(_kpis(rep)) == 4
    assert len(_rows(rep)) == len(rep.material_lines()) > 0


def test_build_html_assembles(tmp_path):
    rep = ytd()
    chart = tmp_path / "c.png"
    chart.write_bytes(b"\x89PNG\r\n\x1a\n")   # dummy bytes; build_html just base64s them
    html = build_html(rep, "YTD (Jan-Jun)", "Operating income missed plan by $463k.", str(chart))
    assert "Meridian Cloud" in html
    assert "Operating Income" in html
    assert "Material account" in html
    assert "data:image/png;base64," in html
    assert "verified against the ledger" in html
