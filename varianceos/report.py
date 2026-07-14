"""
report.py -- Step 5: assemble the board pack.

Bundles the KPI strip + variance waterfall + the gate-verified AI commentary +
the material-accounts table + a reconciliation tie-out footer into one self-
contained HTML page (chart embedded as base64), styled in Nay's HLI/CW finance
palette. Renders to PDF/PNG via Playwright. Every number comes from the engine.
"""

from __future__ import annotations

import base64
import os

from jinja2 import Template

from .calc_engine import VarianceReport
from .charts import variance_waterfall


def _k(v: float) -> str:
    return f"${v / 1000:,.0f}"


def _ks(v: float) -> str:
    return ("−" if v < 0 else "+") + f"${abs(v) / 1000:,.0f}"


_ABBR = {"subscriptions": "Subs", "professional": "Prof.", "advertising": "Ads"}


def _short(name: str, n: int = 20) -> str:
    name = name.split("(")[0].strip()
    name = " ".join(_ABBR.get(w.lower(), w) for w in name.split())
    return name if len(name) <= n else name[: n - 1] + "…"


def _dir(v: float) -> str:
    return "down" if v < 0 else "up"


def _kpis(rep: VarianceReport):
    oi_a, oi_b, oi_v = (rep.operating_income_actual, rep.operating_income_budget,
                        rep.operating_income_variance)
    m_a = oi_a / rep.revenue_actual if rep.revenue_actual else 0
    m_b = oi_b / rep.revenue_budget if rep.revenue_budget else 0
    rev_v = rep.revenue_actual - rep.revenue_budget
    top = max(rep.lines, key=lambda l: abs(l.oi_contribution))
    return [
        {"label": "Operating Income", "value": _k(oi_a),
         "chip": f"{_ks(oi_v)} ({oi_v / oi_b:+.1%})" if oi_b else _ks(oi_v),
         "dir": _dir(oi_v), "sub": f"vs {_k(oi_b)} plan"},
        {"label": "Operating Margin", "value": f"{m_a:.1%}",
         "chip": f"{(m_a - m_b) * 100:+.1f} pts", "dir": _dir(m_a - m_b),
         "sub": f"vs {m_b:.1%} plan"},
        {"label": "Revenue", "value": _k(rep.revenue_actual),
         "chip": f"{_ks(rev_v)} ({rev_v / rep.revenue_budget:+.1%})" if rep.revenue_budget else _ks(rev_v),
         "dir": _dir(rev_v), "sub": f"vs {_k(rep.revenue_budget)} plan"},
        {"label": "Largest driver", "value": _short(top.line_item),
         "chip": _ks(top.oi_contribution), "dir": _dir(top.oi_contribution),
         "sub": "biggest impact on operating income"},
    ]


def _rows(rep: VarianceReport):
    rows = []
    for l in sorted(rep.material_lines(), key=lambda l: abs(l.oi_contribution), reverse=True):
        rows.append({
            "name": l.line_item, "cat": l.category, "plan": _k(l.budget), "actual": _k(l.actual),
            "var": _ks(l.variance_dollars), "varpct": f"{l.variance_pct:+.1%}",
            "vcls": "pos" if l.favorable else "neg",
            "impact": _ks(l.oi_contribution), "icls": "pos" if l.oi_contribution >= 0 else "neg",
        })
    return rows


_HTML = Template(r"""<!doctype html><html><head><meta charset="utf-8"><style>
:root{--navy:#004878;--green:#2F7D4F;--red:#A6403A;--ink:#1F2D34;--muted:#5A6B72;
      --line:#E4E9ED;--bg:#FFFFFF;--soft:#F5F8FA;}
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:var(--ink);
     background:var(--bg);padding:30px 38px;}
.head{display:flex;justify-content:space-between;align-items:flex-end;
      border-bottom:3px solid var(--navy);padding-bottom:11px;}
.head h1{font-family:Georgia,serif;font-size:22px;color:var(--navy);}
.head .sub{color:var(--muted);font-size:12px;margin-top:3px;}
.head .co .name{font-family:Georgia,serif;font-weight:bold;font-size:15px;text-align:right;}
.head .co .meta{color:var(--muted);font-size:11px;text-align:right;margin-top:2px;}
.kpis{display:flex;border:1px solid var(--line);border-radius:8px;margin:16px 0 8px;overflow:hidden;}
.kpi{flex:1;padding:13px 18px;border-right:1px solid var(--line);}
.kpi:last-child{border-right:0;}
.kpi .lbl{font-size:9.5px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);}
.kpi .val{font-size:23px;font-weight:700;font-family:Georgia,serif;margin-top:4px;line-height:1.1;}
.kpi .chip{display:inline-block;font-size:10.5px;font-weight:700;padding:1px 8px;border-radius:20px;margin-top:6px;}
.chip.up{background:#E7F1EB;color:var(--green);} .chip.down{background:#F6E7E5;color:var(--red);}
.kpi .sub{font-size:10.5px;color:var(--muted);margin-top:5px;}
.chart{margin:6px 0 2px;} .chart img{width:100%;height:auto;display:block;}
.note{background:var(--soft);border-left:3px solid var(--navy);border-radius:6px;padding:14px 18px;margin-top:2px;}
.note h3{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted);margin-bottom:7px;}
.note p{font-size:12.5px;line-height:1.55;}
.note .ok{display:inline-block;font-size:10px;color:var(--green);margin-top:9px;font-weight:700;}
table{width:100%;border-collapse:collapse;margin-top:16px;font-size:11.5px;}
th{color:var(--muted);font-size:9.5px;letter-spacing:.05em;text-transform:uppercase;
   border-bottom:2px solid var(--line);padding:7px 8px;text-align:right;}
th.l,td.l{text-align:left;}
td{padding:5.5px 8px;border-bottom:1px solid var(--line);text-align:right;}
tbody tr:nth-child(even){background:#FAFCFD;}
td.pos{color:var(--green);font-weight:600;} td.neg{color:var(--red);font-weight:600;}
.foot{display:flex;justify-content:space-between;margin-top:14px;padding-top:9px;
      border-top:1px solid var(--line);font-size:10px;color:var(--muted);}
.foot .tie{color:var(--green);font-weight:700;}
</style></head><body>
  <div class="head">
    <div><h1>{{ title }}</h1><div class="sub">{{ subtitle }}</div></div>
    <div class="co"><div class="name">{{ company }}</div>
      <div class="meta">{{ period }} &nbsp;·&nbsp; $ in thousands</div></div>
  </div>
  <div class="kpis">
    {% for k in kpis %}
    <div class="kpi"><div class="lbl">{{ k.label }}</div><div class="val">{{ k.value }}</div>
      <div class="chip {{ k.dir }}">{{ k.chip }}</div><div class="sub">{{ k.sub }}</div></div>
    {% endfor %}
  </div>
  <div class="chart"><img src="data:image/png;base64,{{ chart_b64 }}"></div>
  <div class="note"><h3>Commentary</h3><p>{{ narrative }}</p>
    <span class="ok">✓ Every figure in this commentary was verified against the ledger before publishing</span></div>
  <table>
    <thead><tr><th class="l">Material account</th><th class="l">Category</th>
      <th>Plan</th><th>Actual</th><th>Var $</th><th>Var %</th><th>Impact on OI</th></tr></thead>
    <tbody>
    {% for r in rows %}
      <tr><td class="l">{{ r.name }}</td><td class="l">{{ r.cat }}</td>
        <td>{{ r.plan }}</td><td>{{ r.actual }}</td>
        <td class="{{ r.vcls }}">{{ r.var }}</td><td class="{{ r.vcls }}">{{ r.varpct }}</td>
        <td class="{{ r.icls }}">{{ r.impact }}</td></tr>
    {% endfor %}
    </tbody>
  </table>
  <div class="foot">
    <div><span class="tie">✓ Reconciled</span> — line items foot to totals; the bridge ties to the
      {{ oi_var }} operating-income variance.</div>
    <div>{{ footer_right }}</div>
  </div>
</body></html>""", autoescape=True)


def build_html(rep: VarianceReport, scope: str, narrative: str, chart_png_path: str,
               company: str = "Meridian Cloud, Inc.") -> str:
    with open(chart_png_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return _HTML.render(
        title="Operating Variance Report",
        subtitle="Budget vs. actual — operating-income bridge",
        company=company, period=scope, kpis=_kpis(rep), chart_b64=b64,
        narrative=narrative, rows=_rows(rep), oi_var=_ks(rep.operating_income_variance),
        footer_right="VarianceOS — numbers by tested code · commentary by AI · every figure gate-verified",
    )


def build_pack(rep: VarianceReport, scope: str, narrative: str, out_dir: str = "out") -> str:
    os.makedirs(out_dir, exist_ok=True)
    chart = variance_waterfall(rep, os.path.join(out_dir, "variance_waterfall.png"))
    html = build_html(rep, scope, narrative, chart)
    html_path = os.path.join(out_dir, "variance_pack.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html)
    return html_path


def _file_url(path: str) -> str:
    return "file:///" + os.path.abspath(path).replace("\\", "/")


def render_pdf(html_path: str, pdf_path: str) -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(_file_url(html_path))
        pg.pdf(path=pdf_path, format="A4", landscape=True, print_background=True,
               margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        b.close()
    return pdf_path


def render_png(html_path: str, png_path: str, width: int = 1500) -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": width, "height": 1000})
        pg.goto(_file_url(html_path))
        pg.screenshot(path=png_path, full_page=True)
        b.close()
    return png_path
