"""
Step 2 tests -- prove the messy-file normalizer produces clean, correct rows,
and that it FAILS LOUDLY rather than guessing.
"""

import os

import pytest

from varianceos.ingest import (IngestError, load_csv, load_hli,
                               load_monthly_csv, parse_money)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONTHLY = os.path.join(ROOT, "data", "meridian_pl_monthly.csv")
HLI = os.path.join(ROOT, "..", "Houlihan Lokey Trend Analysis Project",
                   "dashboard_data.json")


# --- money parsing ---------------------------------------------------------
def test_parse_money_variants():
    assert parse_money("$3,200,000") == 3_200_000.0
    assert parse_money("480000") == 480_000.0
    assert parse_money("(45,000)") == -45_000.0     # parentheses = negative
    assert parse_money("1,234.56") == 1_234.56


def test_parse_money_rejects_blank():
    with pytest.raises(IngestError):
        parse_money("")


# --- messy CSV normalization ----------------------------------------------
def test_monthly_structure():
    mr = load_monthly_csv(MONTHLY)
    assert mr.months == ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]
    assert len(mr.accounts) == 67          # ~67 posting accounts; roll-ups/blanks skipped
    rollups = {"gross profit", "operating income"}
    assert all("total" not in a.account.lower()
               and a.account.lower() not in rollups for a in mr.accounts)


def test_monthly_scopes_reconcile():
    mr = load_monthly_csv(MONTHLY)
    for scope in ["Jan", "Jun", "YTD"]:
        rep = mr.for_scope(scope)
        assert rep.reconciles() is True
        assert rep.bridge_reconciles() is True


def test_monthly_ytd_equals_sum_of_months():
    # Internal consistency: YTD OI variance must equal the six months added up.
    mr = load_monthly_csv(MONTHLY)
    ytd = mr.for_scope("YTD").operating_income_variance
    months_sum = sum(mr.for_scope(m).operating_income_variance for m in mr.months)
    assert round(ytd, 2) == round(months_sum, 2)


def test_monthly_bad_scope_fails_closed():
    mr = load_monthly_csv(MONTHLY)
    with pytest.raises(IngestError):
        mr.for_scope("Jul")   # not in the file


def test_unknown_category_fails_closed():
    from varianceos.ingest import normalize_rows
    rows = [{"Category": "Mystery", "Line Item": "Weird", "Budget": "10", "Actual": "12"}]
    with pytest.raises(IngestError):
        normalize_rows(rows)


def test_total_revenue_skipped_but_total_compensation_kept():
    # Regression: "Total <category>" is a subtotal (skip), but "Total Compensation"
    # is a real cost line and must NOT be silently dropped.
    from varianceos.ingest import normalize_rows
    rows = [
        {"Category": "Revenue", "Line Item": "Subscription", "Budget": "100", "Actual": "110"},
        {"Category": "Revenue", "Line Item": "Total Revenue", "Budget": "100", "Actual": "110"},
        {"Category": "Operating Expense", "Line Item": "Total Compensation", "Budget": "60", "Actual": "70"},
    ]
    r = normalize_rows(rows)
    items = [l.line_item for l in r.lines]
    assert "Total Revenue" not in items          # subtotal skipped
    assert "Total Compensation" in items         # real cost line kept


def test_unmatched_parenthesis_fails_closed():
    with pytest.raises(IngestError):
        parse_money("(5000")     # truncated cell -- don't guess it's +5000


def test_missing_column_fails_closed():
    from varianceos.ingest import normalize_rows
    rows = [{"Category": "Revenue", "Line Item": "X", "Budget": "10"}]  # no Actual
    with pytest.raises(IngestError):
        normalize_rows(rows)


# --- HLI real-data mode ----------------------------------------------------
def test_hli_year_over_year():
    if not os.path.exists(HLI):
        pytest.skip("HLI data file not found")
    r = load_hli(HLI, budget_fy=2025, actual_fy=2026)
    assert r.reconciles() is True
    # revenue actual (FY2026) = $2,617.516M in whole dollars
    assert r.revenue_actual == 2_617_516_000
    # engine operating income must equal HLI's reported EBIT
    assert r.operating_income_actual == 527_019_000   # FY2026 EBIT
    assert r.operating_income_budget == 502_567_000   # FY2025 EBIT
    assert r.operating_income_variance == 24_452_000  # OI grew YoY


def test_hli_missing_segment_fails_closed(tmp_path):
    # If segments don't sum to revenue_total, a segment is missing -> refuse,
    # don't let the cost "plug" silently swallow the gap.
    import json
    bad = {
        "segment_revenue": {"CF": {"2025": 100, "2026": 110},
                            "FR": {"2025": 20, "2026": 22},
                            "FVA": {"2025": 10, "2026": 11}},   # sums to 130 / 143
        "revenue_total": {"2025": 200, "2026": 220},            # but total says 200 / 220
        "ebit": {"2025": 50, "2026": 55},
        "comp": {"2025": 90, "2026": 95},
    }
    p = tmp_path / "bad_hli.json"
    p.write_text(json.dumps(bad))
    with pytest.raises(IngestError):
        load_hli(str(p), 2025, 2026)
