"""
Step 1 tests -- prove the deterministic engine is correct BEFORE any AI touches it.
This is the ground truth the AI narration will later be graded against.
"""

import os

from varianceos.calc_engine import LineVariance, VarianceReport

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "data", "budget_vs_actual_sample.csv")


def report():
    return VarianceReport().load_csv(DATA)


def test_line_variance_math():
    sub = LineVariance("Revenue", "Subscription Revenue", 2_400_000, 2_520_000)
    assert sub.variance_dollars == 120_000
    assert round(sub.variance_pct, 4) == 0.05
    assert sub.favorable is True          # beat revenue budget
    assert sub.material is True           # $120k > $100k threshold


def test_cost_over_budget_is_unfavorable():
    hosting = LineVariance("COGS", "Hosting & Infrastructure", 210_000, 248_000)
    assert hosting.variance_dollars == 38_000
    assert hosting.favorable is False     # over budget on a cost = bad
    assert hosting.material is True        # 18.1% > 10% threshold


def test_subtotals_and_operating_income():
    r = report()
    assert r.revenue_budget == 2_700_000
    assert r.revenue_actual == 2_775_000
    assert r.cost_budget == 2_340_000
    assert r.cost_actual == 2_516_000
    assert r.operating_income_budget == 360_000
    assert r.operating_income_actual == 259_000
    assert r.operating_income_variance == -101_000   # we MISSED plan by $101k


def test_reconciles_on_good_data():
    assert report().reconciles() is True


def test_reconciles_fails_on_broken_data():
    # Same lines, but tamper with one actual so nothing foots -> must refuse.
    r = report()
    r.lines[0].actual += 1  # secretly change subscription revenue
    # totals recompute from the (now inconsistent) lines, so this still foots;
    # instead simulate a broken feed: an orphan number the subtotals can't see.
    r.lines.append(LineVariance("MysteryCategory", "Unmapped Line", 0, 500_000))
    assert r.reconciles() is False


def test_bridge_ties_to_operating_income_variance():
    r = report()
    assert r.bridge_reconciles() is True
    assert round(sum(d for _, d in r.bridge()), 2) == r.operating_income_variance


def test_material_lines_count():
    # Subscription ($), Services (-15%), Hosting (18%), Sales (14%), Marketing (20%)
    assert len(report().material_lines()) == 5
