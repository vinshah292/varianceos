"""
narrate.py -- Step 4: the AI writes the commentary (numbers in, words out).

The LLM receives ONLY the numbers the engine computed and writes board-ready
variance commentary. Every draft is run through the eval gate (Step 3); if the
model cites a number that isn't in the data, we tell it exactly which one was
wrong and make it rewrite. The model narrates; it never produces a number.

Uses Google Gemini via its REST API -- no SDK/dependency, free tier.
"""

from __future__ import annotations

import json
import os
import urllib.request

from .calc_engine import VarianceReport
from .eval_gate import check_narrative

GEMINI_MODEL = "gemini-2.5-flash"

_SYSTEM = (
    "You are a senior FP&A analyst writing board-ready variance commentary. "
    "RULES: Use ONLY the numbers in the DATA below. Never compute, estimate, or "
    "invent a number -- every dollar and percent you write must appear in the DATA. "
    "Round naturally ($1.2M, $167k, 18.7%). Write misses and overruns as positive "
    "magnitudes with direction words (e.g. '$167k under plan', 'overran by $122k') -- "
    "never print a negative-signed dollar figure like $-167k. Explain WHY operating "
    "income missed or beat plan, name the biggest account drivers and what they imply, "
    "and keep it TIGHT — roughly 90-110 words, professional, no filler."
)


def _load_key() -> str:
    if os.environ.get("GEMINI_API_KEY"):
        return os.environ["GEMINI_API_KEY"]
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = os.path.join(root, ".env")
    if os.path.exists(env):
        for line in open(env, encoding="utf-8"):
            if line.strip().startswith("GEMINI_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("GEMINI_API_KEY not set (in environment or .env)")


def facts_block(rep: VarianceReport, scope: str) -> str:
    """The computed numbers handed to the model -- the ONLY numbers it may use."""
    out = [
        f"Period: {scope}",
        f"Revenue: plan ${rep.revenue_budget:,.0f}, actual ${rep.revenue_actual:,.0f}",
        f"Total cost: plan ${rep.cost_budget:,.0f}, actual ${rep.cost_actual:,.0f}",
        f"Operating income: plan ${rep.operating_income_budget:,.0f}, "
        f"actual ${rep.operating_income_actual:,.0f}, "
        f"variance ${rep.operating_income_variance:,.0f}",
    ]
    margin = []
    if rep.revenue_budget:
        margin.append(f"plan {rep.operating_income_budget / rep.revenue_budget:.1%}")
    if rep.revenue_actual:
        margin.append(f"actual {rep.operating_income_actual / rep.revenue_actual:.1%}")
    if margin:
        out.append("Operating margin: " + ", ".join(margin))
    out += ["", "Material accounts (name | category | plan | actual | variance $ | "
            "impact on operating income $):"]
    for l in sorted(rep.material_lines(), key=lambda x: x.oi_contribution):
        out.append(f"  {l.line_item} | {l.category} | ${l.budget:,.0f} | ${l.actual:,.0f} "
                   f"| ${l.variance_dollars:,.0f} | ${l.oi_contribution:,.0f}")
    return "\n".join(out)


def _gemini_generate(prompt: str, model: str, key: str, temperature: float = 0.2) -> str:
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
           f"{model}:generateContent?key={key}")
    body = json.dumps({
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": temperature},
    }).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        d = json.load(r)
    try:
        return d["candidates"][0]["content"]["parts"][0]["text"].strip()
    except (KeyError, IndexError):
        raise RuntimeError(f"unexpected Gemini response: {json.dumps(d)[:400]}")


def narrate(rep: VarianceReport, scope: str = "YTD", model: str = GEMINI_MODEL,
            generate=None, max_tries: int = 3) -> dict:
    """Generate commentary and enforce the eval gate, retrying on any hallucinated
    number. `generate` can be injected (a function prompt->text) for offline tests."""
    if generate is None:
        key = _load_key()
        generate = lambda p: _gemini_generate(p, model, key)
    data = facts_block(rep, scope)
    prompt = f"{_SYSTEM}\n\nDATA:\n{data}\n\nWrite the commentary now."
    result = None
    text = ""
    for attempt in range(1, max_tries + 1):
        text = generate(prompt)
        result = check_narrative(rep, text)
        if result.passed:
            return {"narrative": text, "gate": result, "attempts": attempt, "verified": True}
        bad = ", ".join(t for t, _ in result.unsupported)
        prompt = (f"{_SYSTEM}\n\nDATA:\n{data}\n\nYour previous draft used numbers NOT in "
                  f"the DATA: {bad}. Rewrite using ONLY numbers that appear in the DATA.")
    # all retries exhausted without a clean draft -- caller MUST check "verified"
    return {"narrative": text, "gate": result, "attempts": max_tries, "verified": False}
