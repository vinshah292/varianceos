"""
eval_gate.py -- Step 3: the trust layer ("AI narrates, code proves").

Before any AI-written commentary is allowed out, this gate checks that EVERY
number the narrative mentions actually matches a figure the deterministic engine
computed. If the narrative cites a number the engine never produced, the gate
FAILS and names the unsupported figure. That is what stops the LLM from
inventing or misstating a number -- the reason a finance team can trust it.

Matching is tolerant of the way an LLM rounds ("$2.47M", "$167k", "18.7%"): a
figure passes if it is within ~0.5% of any real engine number. A genuinely wrong
number (e.g. "$400k" when the real variance was $167k) is not close to anything
the engine produced, so it gets flagged.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .calc_engine import VarianceReport


@dataclass
class GateResult:
    passed: bool
    unsupported: list   # list of (text, kind)
    checked: int

    def summary(self) -> str:
        if self.passed:
            return f"PASS -- all {self.checked} figures in the narrative match the engine."
        out = [f"FAIL -- {len(self.unsupported)} of {self.checked} figures are NOT "
               f"supported by the engine:"]
        for text, kind in self.unsupported:
            out.append(f"  - {text}  ({kind} not found in the computed numbers)")
        return "\n".join(out)


def allowed_numbers(rep: VarianceReport):
    """Every dollar and percent figure the engine legitimately produced
    (stored as absolute values -- we match on magnitude)."""
    dollars, pcts = set(), set()

    def add_dollar(v):
        dollars.add(round(abs(float(v)), 2))

    def add_pct(p):
        pcts.add(round(abs(p) * 100, 1))
        pcts.add(round(abs(p) * 100))

    for l in rep.lines:
        for v in (l.budget, l.actual, l.variance_dollars, l.oi_contribution):
            add_dollar(v)
        add_pct(l.variance_pct)
    for v in (rep.revenue_budget, rep.revenue_actual, rep.cost_budget, rep.cost_actual,
              rep.operating_income_budget, rep.operating_income_actual,
              rep.operating_income_variance,
              rep.revenue_actual - rep.revenue_budget,     # total revenue variance
              rep.cost_actual - rep.cost_budget):          # total cost variance
        add_dollar(v)
    if rep.operating_income_budget:
        add_pct(rep.operating_income_variance / rep.operating_income_budget)
    if rep.revenue_budget:
        add_pct(rep.operating_income_budget / rep.revenue_budget)   # plan margin
        add_pct((rep.revenue_actual - rep.revenue_budget) / rep.revenue_budget)  # revenue var %
    if rep.revenue_actual:
        add_pct(rep.operating_income_actual / rep.revenue_actual)   # actual margin
    if rep.cost_budget:
        add_pct((rep.cost_actual - rep.cost_budget) / rep.cost_budget)  # cost var %
    return dollars, pcts


_PCT_RE = re.compile(r'-?\d+(?:\.\d+)?\s*(?:%|percent|per\s*cent)', re.IGNORECASE)
# A magnitude suffix is either attached (no space): $2M, $167k, $3bn
# OR a full word after a space: $2 million. This prevents grabbing the "m" from
# a following word (e.g. "$2,011,030 missed" must NOT read as "$2,011,030 m").
_MONEY_RE = re.compile(
    r'\$?\s*-?\d[\d,]*(?:\.\d+)?(?:k|m|bn)?(?:\s*(?:thousand|million|billion))?',
    re.IGNORECASE)
_MULT = {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6, "bn": 1e9, "billion": 1e9}


def _to_dollar(tok: str):
    t = tok.strip().lower().replace("$", "").replace(",", "").replace(" ", "")
    mult = 1.0
    for suf, m in _MULT.items():
        if t.endswith(suf):
            mult = m
            t = t[:-len(suf)]
            break
    try:
        return float(t) * mult
    except ValueError:
        return None


def check_narrative(rep: VarianceReport, narrative: str,
                    pct_tol: float = 0.15, rel_tol: float = 0.005) -> GateResult:
    dollars, pcts = allowed_numbers(rep)
    unsupported, checked = [], 0

    # percentages first, then blank them out so they aren't re-read as dollars
    for m in _PCT_RE.finditer(narrative):
        checked += 1
        num = re.sub(r'\s*(?:%|percent|per\s*cent)', '', m.group(), flags=re.IGNORECASE)
        val = abs(float(num.strip()))
        if not any(abs(val - p) <= pct_tol for p in pcts):
            unsupported.append((m.group().strip(), "percent"))
    text = _PCT_RE.sub(" ", narrative)

    for m in _MONEY_RE.finditer(text):
        tok = m.group().strip()
        # only treat as a financial figure if it is marked with $ or a magnitude word
        has_marker = ("$" in tok) or bool(
            re.search(r'(k|m|bn|thousand|million|billion)$', tok, re.IGNORECASE))
        if not has_marker:
            continue
        val = _to_dollar(tok)
        if val is None:
            continue
        val = abs(val)
        checked += 1
        if not any(abs(val - d) <= max(1.0, d * rel_tol) for d in dollars):
            unsupported.append((tok, "dollar"))

    return GateResult(len(unsupported) == 0, unsupported, checked)
