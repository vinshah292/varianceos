# VarianceOS

> Drop in a messy monthly P&L, get back a board-ready variance deck. Every number is computed by tested Python; an LLM writes the commentary; an **eval gate proves the words match the math** before anything ships.

**AI concept:** deterministic calculation + LLM narration + a numeric-consistency eval gate. **The LLM never produces a number.**

![VarianceOS board deck](docs/variance_pack.png)

---

## Why this exists

Finance can't hand an LLM the numbers — models hallucinate figures, and a report that misstates one number can't be trusted on any of them. VarianceOS splits the job so the AI is *structurally incapable* of getting a number wrong:

- **Tested Python computes every figure** — line variances, materiality, the operating-income bridge. Reproducible and auditable.
- **A free LLM (Gemini) writes the board commentary** — from the computed numbers only.
- **An eval gate checks every figure in the AI's text against the ledger** and makes the model rewrite on any mismatch. Nothing ships until the prose ties to the math.

That is the whole thesis: **AI narrates, code calculates, an eval gate proves it.**

## How the data flows

```
 messy monthly P&L
        │
        ▼
 [1] normalize        wide months, GL codes, subtotals, $/commas, synonyms → clean rows
        │             (fails LOUDLY on anything it can't map — never guesses)
        ▼
 [2] CALC ENGINE      every variance, materiality flag, and the OI bridge — pure tested Python
        │             (numbers are created HERE and nowhere else)
        ▼
 [3] EVAL GATE        pull every number out of the AI draft; each must match the engine
        │             (mismatch → tell the model which number is wrong → regenerate)
        ▼
 [4] AI NARRATION     free Gemini writes the board commentary from the computed numbers
        │
        ▼
 [5] BOARD DECK       KPI band + waterfall + verified commentary + material-accounts table → PDF
```

## What it does

- Ingests a **real-world monthly, account-level** budget-vs-actual export (67 GL accounts, months across the columns, subtotal roll-ups, dollar formatting, synonym headers) and normalizes it — using the GL code to drop roll-up rows so nothing double-counts.
- Rolls up to **any single month or YTD**.
- Computes line variances, materiality, and the **operating-income bridge** — each account's contribution sums *exactly* to the OI variance.
- Writes **gate-verified** commentary with a free LLM.
- Renders a **Commonwealth-styled, 2-slide PDF board deck** (divided KPI stat band, waterfall, commentary with a verified badge, material-accounts table, reconciliation tie-out).
- Also runs on **real SEC-sourced Houlihan Lokey data** in a year-over-year mode.

## The trust layer (the part that matters)

The eval gate reads the AI's commentary, extracts every dollar and percent, and confirms each is within a rounding tolerance of a number the engine computed. A truthful summary passes; an invented figure is caught and named:

```
AI draft:  "Marketing overspend of $1,850,000 drove the gap, a 45% miss."
Gate:      FAIL — $1,850,000 and 45% are not in the computed numbers → regenerate
```

The gate itself is tested (including regression tests for every bug two independent code reviews caught — a magnitude-suffix parsing bug, a percent-as-a-word bypass, a subtotal double-count). **34 tests, all offline and deterministic.**

## Run it yourself

```bash
pip install -e ".[all]"
python -m playwright install chromium        # for the PDF render

python -m pytest -q                          # prove the maths + the gate (no API key needed)

echo "GEMINI_API_KEY=your_free_key" > .env   # free key at aistudio.google.com
python -m varianceos                         # build out/variance_pack.pdf end to end
```

## Live demo (web app)

A one-page uploader — drop a monthly P&L, get the gate-verified deck rendered in your browser.

```bash
pip install -e ".[web]"
uvicorn app:app --reload        # then open http://localhost:8000  (or /sample)
```

Deploy free on Render: connect this repo, set `GEMINI_API_KEY` as a secret, and it builds the included `Dockerfile` (`render.yaml` is pre-configured). No paid services anywhere.

## What this demonstrates

- A **deterministic calc engine with unit tests** — the thing that makes a finance tool trustworthy.
- **LLM integration with a real eval/trust layer**, not just prompting — the difference between using AI and engineering with it.
- **Messy real-world data ingestion** that fails closed instead of silently corrupting numbers.
- **Brand-grade PDF generation** from data.
- Runs at **$0** — standard-library LLM calls on a free tier, local rendering.

## Project structure

```
varianceos/
  calc_engine.py   deterministic variance + operating-income bridge
  ingest.py        messy monthly-file normalizer + real HLI (SEC) mode
  eval_gate.py     the numeric-consistency trust layer
  narrate.py       Gemini commentary, gate-checked with retry
  charts.py        the variance waterfall (transparent, CW palette)
  report.py        the 2-slide CW-branded board deck (HTML → PDF)
  __main__.py      one-command end-to-end demo
data/              synthetic "Meridian Cloud" monthly P&L + generator
tests/             34 offline tests
```

## License

MIT — see [LICENSE](LICENSE).
