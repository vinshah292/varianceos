# VarianceOS

> Upload a budget-vs-actual P&L, get back a board-ready variance pack. The numbers are computed in tested Python; an AI writes the commentary; an eval gate proves the words match the math.

**AI concept demonstrated:** deterministic calc + LLM narration + numeric-consistency eval. *The LLM never produces a number.*

Status: **in progress**, building step by step.

- [x] Step 1, Calc engine (deterministic variance + operating-income bridge)
- [x] Step 2, Data in (monthly account-level normalizer + real HLI mode)
- [x] Step 3, Eval gate (numeric-consistency trust layer)
- [x] Step 4, AI narration (free Gemini, numbers-in / words-out, gate-checked with retry)
- [ ] Step 5, The pack (waterfall chart + PPTX/PDF)
- [ ] Step 6, Deploy + showcase

## How the data flows
```
upload file -> parse/normalize -> CALC ENGINE (numbers made here) -> store
   -> EVAL GATE (numbers must match) -> AI NARRATION (words only) -> PACK -> serve
```

## Run the engine (Step 1)
```
python -m varianceos.calc_engine     # prints the variance report on the sample data
python -m pytest -q                  # proves the math is correct
```
