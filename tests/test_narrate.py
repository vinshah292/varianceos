"""
Step 4 tests -- offline (no network). We inject a fake LLM to prove the
generate -> gate-check -> retry loop behaves, so the real Gemini call is the
only thing not covered here (it's exercised in the live demo instead).
"""

import os

from varianceos.ingest import load_monthly_csv
from varianceos.narrate import facts_block, narrate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MONTHLY = os.path.join(ROOT, "data", "meridian_pl_monthly.csv")


def ytd():
    return load_monthly_csv(MONTHLY).for_scope("YTD")


def test_facts_block_only_contains_computed_numbers():
    rep = ytd()
    facts = facts_block(rep, "YTD")
    assert "Operating income" in facts
    assert f"{rep.operating_income_variance:,.0f}" in facts
    # every material account is offered to the model
    assert len(rep.material_lines()) > 0
    for l in rep.material_lines():
        assert l.line_item in facts


def test_loop_retries_bad_draft_then_passes():
    rep = ytd()
    good = "Operating income missed plan by $463k (-18.7%), delivering $2.01M."
    bad = "A surprise $999,999,999 write-off sank the quarter."
    seq = iter([bad, good])
    out = narrate(rep, generate=lambda p: next(seq))
    assert out["gate"].passed
    assert out["attempts"] == 2


def test_facts_block_handles_zero_revenue():
    from varianceos.calc_engine import LineVariance, VarianceReport
    rep = VarianceReport(lines=[LineVariance("Operating Expense", "Legal", 0, 5000)])
    facts = facts_block(rep, "YTD")     # zero revenue -> must not crash
    assert "Operating margin" not in facts


def test_loop_flags_persistent_hallucination():
    rep = ytd()
    out = narrate(rep, generate=lambda p: "A charge of $88,888,888 hit.", max_tries=2)
    assert not out["gate"].passed
    assert out["attempts"] == 2
