"""
ingest.py -- Step 2: turn messy real-world files into clean rows the engine trusts.

Real finance exports are messy: different column names, dollar signs, commas,
parentheses for negatives, subtotal rows that would double-count. This layer
normalizes all of that into LineVariance rows -- and FAILS LOUDLY (never guesses)
if it can't map a column or a category, because a silent mis-map corrupts the math.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass

from .calc_engine import LineVariance, VarianceReport


class IngestError(ValueError):
    """Raised when input can't be trusted -- fail closed, don't guess."""


# Column-header synonyms -> the canonical field we need.
_CATEGORY_HEADERS = {"category", "segment", "account type", "type", "group"}
_LINE_HEADERS = {"line item", "account", "description", "line", "item", "gl account"}
_BUDGET_HEADERS = {"budget", "plan", "planned", "forecast", "budgeted"}
_ACTUAL_HEADERS = {"actual", "actuals", "actual amount", "ytd actual", "current"}
# GL account-code column: posting accounts have a code, roll-up rows don't.
_CODE_HEADERS = {"acct #", "account #", "account code", "account number",
                 "gl #", "gl code", "gl account #", "acct code", "code"}

# Category-VALUE synonyms -> the category the engine understands.
_CATEGORY_MAP = {
    "revenue": "Revenue", "rev": "Revenue", "sales revenue": "Revenue",
    "net revenue": "Revenue",
    "cogs": "COGS", "cost of revenue": "COGS", "cost of goods sold": "COGS",
    "cost of sales": "COGS", "cor": "COGS",
    "operating expense": "Operating Expense", "operating expenses": "Operating Expense",
    "opex": "Operating Expense", "sg&a": "Operating Expense", "sga": "Operating Expense",
    "expenses": "Operating Expense",
}

# Rows that are subtotals/derived totals -> skip (they would double-count).
# Exact-label matches ("Total" alone is always a subtotal):
_SKIP_EXACT = {
    "total", "subtotal", "grand total", "gross profit", "gross margin",
    "contribution margin", "operating income", "operating profit",
    "ebit", "ebitda", "net income", "net profit", "pre-tax income",
    "income before taxes",
}
# "Total/Subtotal/Sum of <category>" -> skip, but ONLY when the remainder is a
# category word. This keeps a real line like "Total Compensation" (compensation
# is not a category) while dropping "Total Revenue".
_TOTAL_PREFIXES = ("total", "subtotal", "sum of", "sum")
_CATEGORY_WORDS = {
    "revenue", "revenues", "sales", "cogs", "cost of revenue", "cost of sales",
    "cost of goods sold", "operating expense", "operating expenses", "opex",
    "expense", "expenses",
}


def parse_money(raw) -> float:
    """'$3,200,000' -> 3200000.0 ; '(45,000)' -> -45000.0 ; '' -> error."""
    if raw is None:
        raise IngestError("missing amount")
    s = str(raw).strip()
    if s == "":
        raise IngestError("blank amount")
    negative = s.startswith("(") and s.endswith(")")
    if negative:
        s = s[1:-1]
    if "(" in s or ")" in s:  # a stray, unmatched paren -> don't guess the sign
        raise IngestError(f"unmatched parenthesis in amount: {raw!r}")
    s = s.replace("$", "").replace(",", "").replace(" ", "")
    if s == "":
        raise IngestError(f"unparseable amount: {raw!r}")
    try:
        value = float(s)
    except ValueError:
        raise IngestError(f"unparseable amount: {raw!r}")
    return -value if negative else value


def _match_header(headers, wanted) -> str | None:
    for h in headers:
        if h.strip().lower() in wanted:
            return h
    return None


def _canonical_category(raw: str) -> str:
    key = raw.strip().lower()
    if key in _CATEGORY_MAP:
        return _CATEGORY_MAP[key]
    raise IngestError(
        f"unknown category {raw!r} -- add it to ingest._CATEGORY_MAP so the "
        f"engine can classify it as revenue or cost (we never guess)."
    )


def _is_skippable(line_item: str) -> bool:
    li = line_item.strip().lower()
    if li == "":
        return True
    if li in _SKIP_EXACT:
        return True
    for prefix in _TOTAL_PREFIXES:
        if li.startswith(prefix + " ") and li[len(prefix) + 1:].strip() in _CATEGORY_WORDS:
            return True
    return False


def normalize_rows(rows: list[dict]) -> VarianceReport:
    if not rows:
        raise IngestError("no rows found in file")
    headers = list(rows[0].keys())
    cat_h = _match_header(headers, _CATEGORY_HEADERS)
    line_h = _match_header(headers, _LINE_HEADERS)
    bud_h = _match_header(headers, _BUDGET_HEADERS)
    act_h = _match_header(headers, _ACTUAL_HEADERS)
    missing = [name for name, h in
               [("category", cat_h), ("line item", line_h),
                ("budget", bud_h), ("actual", act_h)] if h is None]
    if missing:
        raise IngestError(
            f"could not find a column for: {', '.join(missing)}. "
            f"Saw headers {headers}. Add the synonym in ingest.py."
        )
    report = VarianceReport()
    for row in rows:
        line_item = (row.get(line_h) or "").strip()
        if _is_skippable(line_item):
            continue
        report.lines.append(LineVariance(
            category=_canonical_category(row[cat_h]),
            line_item=line_item,
            budget=parse_money(row[bud_h]),
            actual=parse_money(row[act_h]),
        ))
    if not report.lines:
        raise IngestError("no data rows left after skipping totals/blanks")
    return report


def load_csv(path: str) -> VarianceReport:
    """Messy-tolerant CSV loader (Step 2). Handles odd headers, $/commas, totals."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    return normalize_rows(rows)


# --- HLI real-data mode: year-over-year on actual SEC-sourced numbers --------
_HLI_SEGMENTS = {"CF": "Corporate Finance", "FR": "Financial Restructuring",
                 "FVA": "Financial & Valuation Advisory"}


def load_hli(json_path: str, budget_fy: int = 2025, actual_fy: int = 2026) -> VarianceReport:
    """Build a variance report from Nay's HLI SEC data: prior FY = 'budget',
    latest FY = 'actual'. Values are $ in millions in the file; converted to whole
    dollars so the same engine + thresholds apply. Costs split into Compensation
    and Other Opex (a plug = revenue - EBIT - comp) so the engine's operating
    income equals HLI's reported EBIT."""
    with open(json_path, encoding="utf-8") as f:
        d = json.load(f)
    bf, af = str(budget_fy), str(actual_fy)

    def mm(x):  # $millions -> whole dollars
        return round(x * 1_000_000)

    try:
        # Guard: our segment list must cover ALL revenue, or the cost "plug"
        # below would silently absorb a missing segment (understating both
        # Revenue and OpEx). If HLI restructures segments, fail loudly.
        for yr, label in ((bf, budget_fy), (af, actual_fy)):
            seg_sum = sum(d["segment_revenue"][k][yr] for k in _HLI_SEGMENTS)
            if abs(seg_sum - d["revenue_total"][yr]) > 0.01:
                raise IngestError(
                    f"FY{label}: segments sum to {seg_sum:.3f}M but revenue_total "
                    f"is {d['revenue_total'][yr]:.3f}M -- a segment is missing "
                    f"from _HLI_SEGMENTS."
                )
        rep = VarianceReport()
        for key, name in _HLI_SEGMENTS.items():
            rep.lines.append(LineVariance("Revenue", name,
                                          mm(d["segment_revenue"][key][bf]),
                                          mm(d["segment_revenue"][key][af])))
        rep.lines.append(LineVariance("Operating Expense", "Compensation & Benefits",
                                      mm(d["comp"][bf]), mm(d["comp"][af])))
        other_b = d["revenue_total"][bf] - d["ebit"][bf] - d["comp"][bf]
        other_a = d["revenue_total"][af] - d["ebit"][af] - d["comp"][af]
        rep.lines.append(LineVariance("Operating Expense", "Other Operating Expenses",
                                      mm(other_b), mm(other_a)))
    except KeyError as e:
        raise IngestError(f"fiscal year or key {e} not found in {json_path}") from e
    return rep


# --- Monthly, account-level mode --------------------------------------------
# Real P&L exports are WIDE: accounts down the rows, months across the columns,
# with a Plan and an Actual per month. We parse that into per-account monthly
# figures, then "collapse" to a single-period VarianceReport for a chosen scope
# (one month, or YTD = all months summed) that the engine already understands.

_MONTH_ORDER = ["jan", "feb", "mar", "apr", "may", "jun",
                "jul", "aug", "sep", "oct", "nov", "dec"]
_MONTH_FULL = {"jan": "january", "feb": "february", "mar": "march", "apr": "april",
               "may": "may", "jun": "june", "jul": "july", "aug": "august",
               "sep": "september", "oct": "october", "nov": "november", "dec": "december"}


@dataclass
class MonthlyAccount:
    category: str
    account: str
    plan: dict          # month label -> planned $
    actual: dict        # month label -> actual $


@dataclass
class MonthlyReport:
    accounts: list
    months: list        # ordered month labels present in the file

    def for_scope(self, scope: str) -> VarianceReport:
        """Collapse to a single-period report the engine can read.
        scope = a month label (e.g. 'Mar') or 'YTD' (all months summed)."""
        rep = VarianceReport()
        if scope.upper() == "YTD":
            for a in self.accounts:
                rep.lines.append(LineVariance(
                    a.category, a.account,
                    sum(a.plan[m] for m in self.months),
                    sum(a.actual[m] for m in self.months)))
        elif scope in self.months:
            for a in self.accounts:
                rep.lines.append(LineVariance(
                    a.category, a.account, a.plan[scope], a.actual[scope]))
        else:
            raise IngestError(
                f"unknown scope {scope!r}. Use 'YTD' or one of {self.months}.")
        return rep


def _parse_cell(raw) -> float:
    if raw is None or str(raw).strip() == "":
        return 0.0          # a blank monthly cell means no activity that month
    return parse_money(raw)


def _detect_month_columns(headers):
    """Find (label, plan_col, actual_col) for each month that has BOTH a plan
    and an actual column, in calendar order."""
    found = {}
    for h in headers:
        hl = h.strip().lower()
        for m3 in _MONTH_ORDER:
            full = _MONTH_FULL[m3]
            if not (hl == m3 or hl.startswith(m3 + " ")
                    or hl == full or hl.startswith(full + " ")):
                continue
            entry = found.setdefault(m3, {"label": h.split()[0]})
            if "actual" in hl:
                entry["actual"] = h
            elif "plan" in hl or "budget" in hl or "forecast" in hl:
                entry["plan"] = h
            break
    ordered = []
    for m3 in _MONTH_ORDER:
        e = found.get(m3)
        if e and "plan" in e and "actual" in e:
            ordered.append((e["label"], e["plan"], e["actual"]))
    return ordered


def load_monthly_csv(path: str) -> MonthlyReport:
    """Load a wide, account-level, month-by-month budget-vs-actual export."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise IngestError("no rows found in file")
    headers = list(rows[0].keys())
    cat_h = _match_header(headers, _CATEGORY_HEADERS)
    acct_h = _match_header(headers, _LINE_HEADERS)
    if cat_h is None or acct_h is None:
        raise IngestError(f"could not find category/account columns. Saw {headers}.")
    month_cols = _detect_month_columns(headers)
    if not month_cols:
        raise IngestError(
            f"no month columns found (need e.g. 'Jan Plan' + 'Jan Actual'). "
            f"Saw {headers}.")
    code_h = _match_header(headers, _CODE_HEADERS)   # GL code column, if present
    months = [label for label, _, _ in month_cols]
    accounts = []
    for row in rows:
        account = (row.get(acct_h) or "").strip()
        # A row with a GL-code column but no code is a roll-up/subtotal -> skip.
        if code_h is not None and (row.get(code_h) or "").strip() == "":
            continue
        if _is_skippable(account):
            continue
        plan = {label: _parse_cell(row.get(pcol)) for label, pcol, _ in month_cols}
        actual = {label: _parse_cell(row.get(acol)) for label, _, acol in month_cols}
        accounts.append(MonthlyAccount(_canonical_category(row[cat_h]),
                                       account, plan, actual))
    if not accounts:
        raise IngestError("no account rows left after skipping totals/blanks")
    return MonthlyReport(accounts, months)
