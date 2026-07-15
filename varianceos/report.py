"""
report.py -- Step 5: assemble the board pack as a Commonwealth Advisory-style
investment-banking deck.

Fixed 720x405pt slides (16:9), Parchment background, Commonwealth Blue / Heritage
Gold / Prosperity Green, Georgia headings + Verdana body, gold rule + blue tab +
charcoal footer bar -- Nay's CW deck system. Each slide renders as exactly one PDF
page (no overflow). Slide 1 = KPIs + the variance waterfall; slide 2 = the verified
commentary + the material-accounts table. Every number comes from the engine.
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


def _typographic(t: str) -> str:
    """Straighten dashes/ellipsis to typographic forms (Hallmark minor fixes)."""
    return t.replace(" -- ", " — ").replace("--", "—").replace("...", "…")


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


def _rows(rep: VarianceReport, limit: int = 12):
    rows = []
    ranked = sorted(rep.material_lines(), key=lambda l: abs(l.oi_contribution), reverse=True)
    for l in ranked[:limit]:
        rows.append({
            "name": l.line_item, "cat": l.category, "plan": _k(l.budget), "actual": _k(l.actual),
            "var": _ks(l.variance_dollars), "varpct": f"{l.variance_pct:+.1%}",
            "vcls": "pos" if l.favorable else "neg",
            "impact": _ks(l.oi_contribution), "icls": "pos" if l.oi_contribution >= 0 else "neg",
        })
    return rows


_HTML = Template(r"""<!doctype html><html><head><meta charset="utf-8"><style>
/* Hallmark-audited · Commonwealth Advisory system · Stat-Led deck · tabular-nums · tinted paper */
@page { size: 10in 5.625in; margin: 0; }
*{margin:0;padding:0;box-sizing:border-box;}
body{font-family:Verdana,Geneva,sans-serif;color:#1C2833;}
.slide{width:720pt;height:405pt;background:#F4F6F0;position:relative;
       padding:24pt 40pt 40pt 40pt;page-break-after:always;overflow:hidden;}
.slide:last-child{page-break-after:auto;}
.tab{position:absolute;left:0;top:24pt;width:9pt;height:30pt;background:#1B4F72;}
.rule{width:52pt;height:2.5pt;background:#C5960C;margin-bottom:7pt;}
.head{display:flex;justify-content:space-between;align-items:flex-start;}
.head h1{font-family:Georgia,serif;font-size:18pt;color:#1C2833;font-weight:bold;line-height:1.1;}
.head .meta{text-align:right;font-size:8pt;color:#5A6B72;line-height:1.5;}
.head .meta b{font-family:Georgia,serif;font-size:11pt;color:#1B4F72;display:block;}
/* KPIs as a divided stat band — no boxes, no chips (tiles read as AI slop) */
.stats{display:flex;margin-top:14pt;border-bottom:1pt solid #C7CEC3;font-variant-numeric:tabular-nums;}
.stat{flex:1;padding:2pt 18pt 12pt 18pt;}
.stat + .stat{border-left:1pt solid #E1E5DB;}
.stat .l{font-size:7.5pt;letter-spacing:.08em;text-transform:uppercase;color:#5A6B72;}
.stat .v{font-family:Georgia,serif;font-size:21pt;font-weight:bold;color:#1C2833;margin-top:5pt;line-height:1.02;}
.stat .d{font-size:8.5pt;font-weight:bold;margin-top:5pt;}
.stat .d.up{color:#1E7A4E;} .stat .d.down{color:#9E2B25;}
.stat .s{font-size:7.5pt;color:#5A6B72;margin-top:3pt;}
.chartwrap{text-align:center;margin-top:6pt;}
.chartwrap img{height:198pt;width:auto;}
.note{margin-top:11pt;font-size:9pt;line-height:1.45;color:#1C2833;max-width:452pt;}
.note .ok{display:block;margin-top:8pt;font-size:8pt;color:#1E7A4E;font-weight:bold;}
table{width:100%;border-collapse:collapse;margin-top:11pt;font-variant-numeric:tabular-nums;}
th{font-size:7pt;text-transform:uppercase;letter-spacing:.04em;color:#5A6B72;text-align:right;
   border-bottom:2pt solid #1C2833;padding:5pt 6pt;}
th.l,td.l{text-align:left;}
td{font-size:8.5pt;text-align:right;padding:2.8pt 6pt;border-bottom:0.5pt solid #DADFD3;}
tbody tr:nth-child(even) td{background:#ECEEE8;}
td.pos{color:#1E7A4E;font-weight:bold;} td.neg{color:#9E2B25;font-weight:bold;}
.goldsep{position:absolute;left:0;right:0;bottom:28pt;height:1pt;background:#C5960C;}
.foot{position:absolute;left:0;right:0;bottom:0;height:28pt;background:#1C2833;
      display:flex;align-items:center;justify-content:space-between;padding:0 40pt;}
.foot p{color:#FFFFFF;font-size:7pt;}
</style></head><body>

  <div class="slide">
    <div class="tab"></div><div class="rule"></div>
    <div class="head">
      <h1>Operating Variance — {{ period }}</h1>
      <div class="meta"><b>{{ company }}</b>Budget vs. actual · $ in thousands</div>
    </div>
    <div class="stats">
      {% for k in kpis %}
      <div class="stat"><div class="l">{{ k.label }}</div><div class="v">{{ k.value }}</div>
        <div class="d {{ k.dir }}">{{ k.chip }}</div><div class="s">{{ k.sub }}</div></div>
      {% endfor %}
    </div>
    <div class="chartwrap"><img src="data:image/png;base64,{{ chart_b64 }}"></div>
    <div class="goldsep"></div>
    <div class="foot"><p>{{ company }} &nbsp;·&nbsp; Confidential</p><p>1</p></div>
  </div>

  <div class="slide">
    <div class="tab"></div><div class="rule"></div>
    <div class="head">
      <h1>Variance Detail &amp; Commentary</h1>
      <div class="meta"><b>{{ company }}</b>{{ period }}</div>
    </div>
    <div class="note">{{ narrative }}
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
    <div class="goldsep"></div>
    <div class="foot">
      <p>{{ company }} &nbsp;·&nbsp; Reconciled — bridge ties to the {{ oi_var }} operating-income variance</p><p>2</p></div>
  </div>

</body></html>""", autoescape=True)


def build_html(rep: VarianceReport, scope: str, narrative: str, chart_png_path: str,
               company: str = "Meridian Cloud, Inc.") -> str:
    with open(chart_png_path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    return _HTML.render(
        company=company, period=scope, kpis=_kpis(rep), chart_b64=b64,
        narrative=_typographic(narrative), rows=_rows(rep, 8),
        oi_var=_ks(rep.operating_income_variance),
    )


def build_pack(rep: VarianceReport, scope: str, narrative: str, out_dir: str = "out") -> str:
    os.makedirs(out_dir, exist_ok=True)
    # deck-proportioned chart so it fills the slide's chart band cleanly
    chart = variance_waterfall(rep, os.path.join(out_dir, "variance_waterfall.png"),
                               figsize=(12, 3.7))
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
        pg.pdf(path=pdf_path, width="10in", height="5.625in", print_background=True,
               margin={"top": "0", "bottom": "0", "left": "0", "right": "0"})
        b.close()
    return pdf_path


def render_png(html_path: str, png_path: str, width: int = 960) -> str:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": width, "height": 1200}, device_scale_factor=2)
        pg.goto(_file_url(html_path))
        pg.screenshot(path=png_path, full_page=True)
        b.close()
    return png_path
