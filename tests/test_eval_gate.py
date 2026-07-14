"""
Step 3 tests -- prove the trust layer accepts a truthful narrative and REJECTS
one that cites a number the engine never produced.
"""

import os

from varianceos.eval_gate import check_narrative
from varianceos.ingest import load_monthly_csv

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONTHLY = os.path.join(ROOT, "data", "meridian_pl_monthly.csv")


def ytd():
    return load_monthly_csv(MONTHLY).for_scope("YTD")


def test_correct_narrative_passes():
    # every figure here is real (allowing for the LLM's rounding)
    good = ("Meridian planned $2.47M of operating income but delivered $2.01M, "
            "missing plan by $463k (-18.7%). Enterprise Subscriptions came in $167k "
            "under plan as a Q2 deal slipped, and Paid Advertising overran by $122k. "
            "Operating margin fell from 16.2% to 13.2%. 12 of 67 accounts were material.")
    res = check_narrative(ytd(), good)
    assert res.passed, res.summary()
    assert res.checked >= 7          # it really did check the numbers


def test_hallucinated_dollar_is_caught():
    bad = "A one-time restructuring charge of $1,234,567 hit the quarter."
    res = check_narrative(ytd(), bad)
    assert not res.passed
    assert any("1,234,567" in t for t, _ in res.unsupported)


def test_figure_outside_the_computed_set_is_caught():
    # a number the engine never produced (not within ~0.5% of ANY real figure)
    bad = "Enterprise Subscriptions came in $9,412,345 under plan."
    res = check_narrative(ytd(), bad)
    assert not res.passed
    assert any("9,412,345" in t for t, _ in res.unsupported)


def test_known_limitation_coincidental_match_can_pass():
    # HONEST LIMITATION: this gate checks a figure EXISTS in the computed set,
    # not that it's attributed to the right account. A wrong number that happens
    # to coincide with an unrelated real figure can slip through. Documented so
    # we know contextual attribution is the next hardening step.
    coincidental = "Marketing came in $400k under plan."   # wrong, but ~matches something
    res = check_narrative(ytd(), coincidental)
    assert res.passed   # <-- known gap, asserted so a future fix will flip this test


def test_wrong_percentage_is_caught():
    bad = "Operating income missed plan by 45%."   # real miss is 18.7%
    res = check_narrative(ytd(), bad)
    assert not res.passed
    assert any("45%" in t for t, k in res.unsupported if k == "percent")


def test_percent_written_as_a_word_is_checked():
    rep = ytd()
    # a WRONG percent written as a word must still be caught (not bypass the gate)
    assert not check_narrative(rep, "Operating income missed plan by 99.9 percent.").passed
    # a CORRECT percent written as a word must pass
    assert check_narrative(rep, "Operating margin was 13.2 percent.").passed


def test_total_revenue_variance_is_supported():
    rep = ytd()
    rev_var = abs(rep.revenue_actual - rep.revenue_budget)
    assert check_narrative(rep, f"Revenue came in ${rev_var:,.0f} under plan.").passed


def test_magnitude_suffix_not_grabbed_from_next_word():
    # regression: "$2,011,030 missed" must not be parsed as "$2,011,030 million"
    rep = ytd()
    txt = "Operating income of $2,011,030 missed plan; margin was 13.2%."
    res = check_narrative(rep, txt)
    assert res.passed, res.summary()


def test_years_and_counts_are_not_flagged():
    # bare numbers without a $/magnitude marker (years, account counts) are ignored
    txt = "In fiscal 2026, 12 of 67 accounts moved plan by more than the threshold."
    res = check_narrative(ytd(), txt)
    assert res.passed
