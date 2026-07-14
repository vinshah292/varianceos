"""
calc_engine.py -- the deterministic heart of VarianceOS.

DESIGN PRINCIPLE (do not break):
Every number is computed here, in plain Python. The AI/LLM layer never
produces a number -- it only writes commentary ABOUT the numbers this engine
produces. That split is what makes the tool trustworthy for finance.

Lifted and extended from Nay's fpa-variance-analyzer/src/variance_engine.py.
New in VarianceOS: the operating-income "bridge" (each line's contribution to
the total OI variance), which is what the waterfall chart draws.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field

# --- Materiality rules: what counts as "worth flagging" --------------------
# YOUR CALL (Nay). A line is flagged material if EITHER threshold is crossed.
PCT_THRESHOLD = 0.10         # 10% off budget, OR
DOLLAR_THRESHOLD = 100_000   # $100k off budget in absolute dollars

# Which categories are revenue vs. cost (drives favorable/unfavorable logic).
REVENUE_CATEGORIES = {"Revenue"}
COST_CATEGORIES = {"COGS", "Operating Expense"}


@dataclass
class LineVariance:
    """One P&L line: what we budgeted vs. what actually happened."""
    category: str
    line_item: str
    budget: float
    actual: float

    @property
    def variance_dollars(self) -> float:
        # Actual minus budget. Positive = more than planned.
        return self.actual - self.budget

    @property
    def variance_pct(self) -> float:
        if self.budget == 0:
            return 0.0
        return self.variance_dollars / self.budget

    @property
    def favorable(self) -> bool:
        # Beating budget on revenue is good; going over on cost is bad.
        if self.category in REVENUE_CATEGORIES:
            return self.variance_dollars >= 0
        return self.variance_dollars <= 0

    @property
    def material(self) -> bool:
        return (abs(self.variance_pct) >= PCT_THRESHOLD
                or abs(self.variance_dollars) >= DOLLAR_THRESHOLD)

    @property
    def oi_contribution(self) -> float:
        """How this single line moved operating income vs. budget.
        Revenue over budget lifts OI (+); cost over budget drags OI (-).
        The sum of every line's oi_contribution equals the total OI variance
        -- that identity is the 'bridge' and we test it to prove the math ties."""
        if self.category in REVENUE_CATEGORIES:
            return self.variance_dollars
        return -self.variance_dollars


@dataclass
class VarianceReport:
    """The whole month: all lines, their subtotals, and the guardrails."""
    lines: list[LineVariance] = field(default_factory=list)

    def load_csv(self, path: str) -> "VarianceReport":
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                self.lines.append(LineVariance(
                    category=row["Category"].strip(),
                    line_item=row["Line Item"].strip(),
                    budget=float(row["Budget"]),
                    actual=float(row["Actual"]),
                ))
        return self

    # --- Subtotals -------------------------------------------------------
    def _sum(self, categories, attr) -> float:
        return sum(getattr(l, attr) for l in self.lines if l.category in categories)

    @property
    def revenue_budget(self): return self._sum(REVENUE_CATEGORIES, "budget")
    @property
    def revenue_actual(self): return self._sum(REVENUE_CATEGORIES, "actual")
    @property
    def cost_budget(self):    return self._sum(COST_CATEGORIES, "budget")
    @property
    def cost_actual(self):    return self._sum(COST_CATEGORIES, "actual")

    @property
    def operating_income_budget(self): return self.revenue_budget - self.cost_budget
    @property
    def operating_income_actual(self): return self.revenue_actual - self.cost_actual

    @property
    def operating_income_variance(self):
        return self.operating_income_actual - self.operating_income_budget

    def material_lines(self):
        return [l for l in self.lines if l.material]

    # --- The bridge (drivers) -------------------------------------------
    def bridge(self) -> list[tuple[str, float]]:
        """Ordered walk from budgeted OI to actual OI: each line's contribution.
        Deltas sum to operating_income_variance. This is what the waterfall draws."""
        return [(l.line_item, l.oi_contribution) for l in self.lines]

    # --- Reconciliation guardrails --------------------------------------
    def reconciles(self) -> bool:
        """Sanity check: line-level budget/actual must foot to the totals.
        If this ever fails, the input data is broken -- stop, don't report."""
        line_budget = sum(l.budget for l in self.lines)
        line_actual = sum(l.actual for l in self.lines)
        total_budget = self.revenue_budget + self.cost_budget
        total_actual = self.revenue_actual + self.cost_actual
        return (round(line_budget, 2) == round(total_budget, 2)
                and round(line_actual, 2) == round(total_actual, 2))

    def bridge_reconciles(self) -> bool:
        """The bridge must sum to the OI variance, or the driver view is a lie."""
        return round(sum(d for _, d in self.bridge()), 2) == round(
            self.operating_income_variance, 2)


def _fmt(n: float) -> str:
    return f"${n:,.0f}"


def print_report(rep: VarianceReport) -> None:
    print(f"\n{'Line Item':<28}{'Budget':>14}{'Actual':>14}{'Var $':>14}{'Var %':>9}  Flag")
    print("-" * 92)
    for l in rep.lines:
        flag = ("FAV" if l.favorable else "UNFAV") if l.material else ""
        print(f"{l.line_item:<28}{_fmt(l.budget):>14}{_fmt(l.actual):>14}"
              f"{_fmt(l.variance_dollars):>14}{l.variance_pct:>8.1%}  {flag}")
    print("-" * 92)
    oi_b, oi_a = rep.operating_income_budget, rep.operating_income_actual
    oi_v = rep.operating_income_variance
    oi_pct = oi_v / oi_b if oi_b else 0
    print(f"{'OPERATING INCOME':<28}{_fmt(oi_b):>14}{_fmt(oi_a):>14}{_fmt(oi_v):>14}{oi_pct:>8.1%}")
    print(f"\nReconciliation check:  {'PASS' if rep.reconciles() else 'FAIL - data does not foot'}")
    print(f"Bridge ties to OI var: {'PASS' if rep.bridge_reconciles() else 'FAIL'}")
    print(f"Material lines flagged: {len(rep.material_lines())} of {len(rep.lines)}")


if __name__ == "__main__":
    import os
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sample = os.path.join(repo_root, "data", "budget_vs_actual_sample.csv")
    print_report(VarianceReport().load_csv(sample))
