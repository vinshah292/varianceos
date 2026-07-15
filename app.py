"""
app.py -- FastAPI web demo for VarianceOS.

  GET  /         landing + upload page (or "try the sample")
  GET  /sample   build the gate-verified deck from the bundled Meridian sample
  POST /report   build the deck from an uploaded monthly budget-vs-actual P&L

Run locally:   uvicorn app:app --reload
Needs GEMINI_API_KEY in the environment (or a local .env) for the narration step.
"""

import os
import tempfile

from fastapi import FastAPI, File, UploadFile
from fastapi.responses import HTMLResponse

from varianceos.charts import variance_waterfall
from varianceos.ingest import IngestError, load_monthly_csv
from varianceos.report import build_html
from varianceos.narrate import narrate

ROOT = os.path.dirname(os.path.abspath(__file__))
SAMPLE = os.path.join(ROOT, "data", "meridian_pl_monthly.csv")

app = FastAPI(title="VarianceOS")

LANDING = """<!doctype html><html><head><meta charset="utf-8"><title>VarianceOS</title>
<style>
:root{--navy:#1B4F72;--gold:#C5960C;--ink:#1C2833;--paper:#F4F6F0;--muted:#5A6B72;}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,Segoe UI,Verdana,sans-serif;background:var(--paper);color:var(--ink);
     min-height:100vh;display:flex;align-items:center;justify-content:center;padding:40px;}
.card{max-width:660px;width:100%;}
.rule{width:52px;height:3px;background:var(--gold);margin-bottom:14px;}
h1{font-family:Georgia,serif;font-size:34px;color:var(--navy);}
.sub{color:var(--muted);margin:8px 0 20px;font-size:15px;line-height:1.55;}
.thesis{font-size:13px;background:#FBFCFA;border-left:3px solid var(--navy);
        padding:12px 16px;margin-bottom:24px;line-height:1.55;}
form{border:1.5px dashed #B9C2B4;background:#FBFCFA;border-radius:10px;padding:26px;text-align:center;}
input[type=file]{margin-bottom:16px;font-size:14px;max-width:100%;}
.btn{background:var(--navy);color:#fff;border:0;padding:11px 22px;border-radius:6px;
     font-size:14px;font-weight:600;cursor:pointer;text-decoration:none;display:inline-block;}
.or{margin:16px 0;color:var(--muted);font-size:13px;}
.sample{color:var(--navy);font-weight:600;text-decoration:none;border-bottom:1px solid var(--gold);}
.foot{margin-top:22px;font-size:12px;color:var(--muted);line-height:1.5;}
</style></head><body>
<div class="card">
  <div class="rule"></div>
  <h1>VarianceOS</h1>
  <p class="sub">Drop in a monthly budget-vs-actual P&amp;L. Get back a board-ready variance deck &mdash;
     numbers computed by tested code, commentary written by AI, every figure verified against the ledger.</p>
  <div class="thesis"><b>AI narrates, code calculates, an eval gate proves it.</b> The model writes the
     story but is structurally incapable of publishing a number the tested engine didn't produce.</div>
  <form action="/report" method="post" enctype="multipart/form-data">
    <div><input type="file" name="file" accept=".csv" required></div>
    <button class="btn" type="submit">Build the deck</button>
    <div class="or">&mdash; or &mdash;</div>
    <a class="sample" href="/sample">Try it on the sample company &rarr;</a>
  </form>
  <p class="foot">Wide monthly export: GL accounts down the rows, months across the columns; subtotal
     rows and $ formatting are fine &mdash; it normalizes the mess and fails loudly on anything it can't map.</p>
</div></body></html>"""

_ERR = """<!doctype html><meta charset="utf-8"><body style="font-family:Verdana,sans-serif;
background:#F4F6F0;color:#1C2833;padding:48px;max-width:640px;margin:auto">
<h2 style="color:#9E2B25;font-family:Georgia,serif">Couldn't read that file</h2>
<p style="margin-top:10px;line-height:1.5">{msg}</p>
<p style="margin-top:18px"><a href="/" style="color:#1B4F72">&larr; try again</a></p></body>"""


def _build(csv_path: str) -> str:
    rep = load_monthly_csv(csv_path).for_scope("YTD")
    memo = narrate(rep, scope="YTD (Jan-Jun 2026)")
    chart = variance_waterfall(rep, os.path.join(tempfile.gettempdir(), "vos_chart.png"),
                               figsize=(12, 3.7))
    return build_html(rep, "YTD (Jan-Jun 2026)", memo["narrative"], chart)


@app.get("/", response_class=HTMLResponse)
def index():
    return LANDING


@app.get("/sample", response_class=HTMLResponse)
def sample():
    return _build(SAMPLE)


@app.post("/report", response_class=HTMLResponse)
async def report(file: UploadFile = File(...)):
    data = await file.read()
    with tempfile.NamedTemporaryFile("wb", suffix=".csv", delete=False) as f:
        f.write(data)
        path = f.name
    try:
        return _build(path)
    except IngestError as e:
        return HTMLResponse(_ERR.format(msg=str(e)), status_code=400)
    finally:
        os.unlink(path)
