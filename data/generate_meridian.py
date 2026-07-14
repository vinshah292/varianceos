"""
generate_meridian.py -- makes the synthetic "Meridian Cloud, Inc." monthly P&L.

Produces a REALISTIC, detailed P&L (~95 rows): ~67 GL posting accounts grouped
into sub-departments, with multi-level roll-up rows (Total <sub-group>, Total
<section>, Gross Profit, Operating Income) -- exported the MESSY way a real
ERP/Excel dump looks: GL codes, months across the columns, $ and commas, subtotal
rows, blank section breaks, synonym category labels.

Key realism used by the parser: POSTING ACCOUNTS HAVE A GL CODE; roll-up rows do
not. That is how the tool tells a real account from a subtotal (so it never
double-counts). Deterministic (seeded) so numbers are stable for tests.

Run:  python data/generate_meridian.py   ->  writes data/meridian_pl_monthly.csv
"""

import csv
import os
import random

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun"]
RNG = random.Random(20260714)   # fixed seed -> reproducible "actuals" noise


def L(code, name, base, growth=0.0, story=None):
    return (code, name, base, growth, story)


# STRUCTURE: section -> [ (sub_group, [leaf accounts]) ]
# story factors (per month) encode the narrative; None = lands near plan (small noise)
STRUCTURE = [
    ("Revenue", [
        ("Subscription Revenue", [
            L("4000", "Enterprise Subscriptions", 950000, 0.020, [1.00, 1.01, 1.00, 0.99, 0.94, 0.90]),
            L("4010", "Mid-Market Subscriptions", 500000, 0.015, [1.01, 1.00, 1.02, 1.01, 1.03, 1.02]),
            L("4020", "SMB / Self-Serve Subscriptions", 250000, 0.030, [1.06, 1.08, 1.09, 1.11, 1.10, 1.12]),
            L("4030", "Add-on / Upsell Modules", 125000, 0.020),
            L("4040", "Usage-Based / Overage Revenue", 80000, 0.020, [1.05, 1.08, 1.03, 1.10, 1.06, 1.12]),
            L("4050", "Setup / Activation Fees", 28000),
        ]),
        ("Services Revenue", [
            L("4100", "Professional Services", 145000, 0.0, [0.92, 0.88, 0.95, 0.90, 0.85, 0.93]),
            L("4110", "Implementation & Onboarding", 92000, 0.0, [0.95, 0.92, 0.97, 0.94, 0.90, 0.96]),
            L("4120", "Training & Certification", 40000),
            L("4130", "Premium Support Plans", 60000, 0.010),
            L("4140", "Managed Services", 46000, 0.010),
        ]),
        ("Other Revenue", [
            L("4200", "Partner / Channel Revenue", 92000, 0.020, [0.95, 0.98, 0.92, 1.00, 0.97, 0.94]),
            L("4210", "Marketplace / API Revenue", 33000, 0.030, [1.03, 1.05, 1.02, 1.06, 1.04, 1.07]),
        ]),
    ]),
    ("Cost of Revenue", [
        ("Hosting & Infrastructure", [
            L("5000", "Cloud Compute (AWS/GCP)", 82000, 0.030, [1.10, 1.13, 1.15, 1.17, 1.19, 1.21]),
            L("5010", "Cloud Storage", 18000, 0.030, [1.08, 1.10, 1.12, 1.14, 1.15, 1.17]),
            L("5020", "CDN & Bandwidth", 14000, 0.020),
            L("5030", "Database & Data Warehouse", 22000, 0.020),
            L("5040", "Monitoring & Observability", 9000, 0.020),
        ]),
        ("Third-Party Costs", [
            L("5100", "Data & Third-Party APIs", 22000, 0.010),
            L("5110", "Software Licenses (COGS)", 12000),
            L("5120", "AI / LLM API Costs", 16000, 0.050, [1.10, 1.15, 1.20, 1.25, 1.30, 1.35]),
            L("5130", "Third-Party Integrations", 8000, 0.010),
        ]),
        ("Delivery & Support", [
            L("5200", "Customer Support Salaries", 95000, 0.005),
            L("5210", "Professional Services Delivery", 55000),
            L("5220", "Implementation Team Salaries", 38000, 0.005),
            L("5230", "Technical Account Managers", 30000, 0.005),
        ]),
        ("Payment & Other COGS", [
            L("5300", "Payment Processing Fees", 32000, 0.020),
        ]),
    ]),
    ("Operating Expenses", [
        ("Sales & Marketing", [
            L("6000", "Sales Salaries & Commissions", 210000, 0.010, [1.00, 1.02, 1.01, 1.03, 1.04, 1.05]),
            L("6010", "Sales Development (SDR) Salaries", 65000, 0.010),
            L("6020", "Sales Engineering Salaries", 55000, 0.005),
            L("6030", "Marketing Salaries", 85000, 0.005),
            L("6040", "Paid Advertising", 90000, 0.0, [1.15, 1.20, 1.18, 1.25, 1.28, 1.30]),
            L("6050", "Content & SEO", 28000),
            L("6060", "Events & Conferences", 15000, 0.0, [1.00, 1.10, 4.50, 1.00, 1.20, 1.00]),
            L("6070", "Marketing Software / Tools", 18000),
            L("6080", "Partner / Channel Programs", 20000),
            L("6090", "PR & Communications", 12000),
            L("6100", "Brand / Creative", 15000),
        ]),
        ("Research & Development", [
            L("7000", "Engineering Salaries", 240000, 0.005, [0.96, 0.95, 0.97, 0.96, 0.98, 0.97]),
            L("7010", "Product Management Salaries", 55000, 0.005),
            L("7020", "Design / UX Salaries", 40000, 0.005),
            L("7030", "QA / Test Salaries", 35000, 0.005),
            L("7040", "DevOps / Infrastructure Salaries", 45000, 0.005),
            L("7050", "Dev Tools & Software", 20000),
            L("7060", "Cloud (non-prod / staging)", 15000, 0.020),
            L("7070", "Data Science / ML Salaries", 50000, 0.005),
            L("7080", "Security Engineering Salaries", 42000, 0.005),
        ]),
        ("General & Administrative", [
            L("8000", "Executive Salaries", 95000),
            L("8010", "Finance & Accounting Salaries", 48000),
            L("8020", "HR / People Ops Salaries", 35000),
            L("8030", "IT / Internal Systems", 28000, 0.005),
            L("8040", "Legal & Professional Fees", 20000, 0.0, [1.00, 1.10, 1.00, 5.00, 1.20, 1.00]),
            L("8050", "Accounting & Audit Fees", 15000, 0.0, [1.00, 1.00, 1.50, 1.00, 1.00, 1.20]),
            L("8060", "Office & Facilities", 22000),
            L("8070", "Rent", 40000),
            L("8080", "Utilities", 8000),
            L("8090", "Insurance", 15000),
            L("8100", "Software & Subscriptions (G&A)", 22000, 0.005),
            L("8110", "Recruiting & Hiring", 25000, 0.0, [0.80, 0.70, 0.90, 0.60, 0.70, 0.80]),
            L("8120", "Travel & Entertainment", 18000, 0.0, [1.05, 1.10, 1.20, 1.08, 1.15, 1.10]),
            L("8130", "Bank & Payment Fees (non-COGS)", 6000),
            L("8140", "Bad Debt Expense", 5000, 0.0, [1.20, 1.50, 1.30, 2.00, 1.80, 1.60]),
            L("8150", "Depreciation & Amortization", 20000),
            L("8160", "Board & Advisory Fees", 12000),
            L("8170", "Taxes & Licenses", 9000),
            L("8180", "Employee Benefits & Perks", 30000, 0.005),
            L("8190", "Contractors / Temp Labor", 22000),
        ]),
    ]),
]


def _plan(base, growth):
    return [round(base * (1 + growth) ** m) for m in range(6)]


def _actual(plans, story):
    if story is not None:
        return [round(plans[m] * story[m]) for m in range(6)]
    # lands near plan, with small deterministic noise so actuals aren't identical
    return [round(plans[m] * (1 + RNG.uniform(-0.015, 0.02))) for m in range(6)]


def _money(n):
    return f"${n:,.0f}"


def _row(code, category, subcat, account, plans, actuals):
    r = [code, category, subcat, account]
    for m in range(6):
        r += [_money(plans[m]) if plans else "", _money(actuals[m]) if actuals else ""]
    return r


def write_csv(path):
    header = ["Acct #", "Category", "Sub-Category", "Account"]
    for mo in MONTHS:
        header += [f"{mo} Plan", f"{mo} Actual"]

    section_totals = {}
    out = [header]

    for section, groups in STRUCTURE:
        sec_p, sec_a = [0] * 6, [0] * 6
        for subname, leaves in groups:
            grp_p, grp_a = [0] * 6, [0] * 6
            for code, name, base, growth, story in leaves:
                p = _plan(base, growth)
                a = _actual(p, story)
                out.append(_row(code, section, subname, name, p, a))
                grp_p = [grp_p[m] + p[m] for m in range(6)]
                grp_a = [grp_a[m] + a[m] for m in range(6)]
            # sub-group roll-up (no GL code -> parser skips it)
            out.append(_row("", section, "", f"Total {subname}", grp_p, grp_a))
            sec_p = [sec_p[m] + grp_p[m] for m in range(6)]
            sec_a = [sec_a[m] + grp_a[m] for m in range(6)]
            out.append([])  # blank
        out.append(_row("", section, "", f"Total {section}", sec_p, sec_a))
        section_totals[section] = (sec_p, sec_a)
        # cross-section roll-ups
        if section == "Cost of Revenue":
            rp, ra = section_totals["Revenue"]
            cp, ca = section_totals["Cost of Revenue"]
            gp_p = [rp[m] - cp[m] for m in range(6)]
            gp_a = [ra[m] - ca[m] for m in range(6)]
            section_totals["Gross Profit"] = (gp_p, gp_a)
            out.append(_row("", "", "", "Gross Profit", gp_p, gp_a))
        out.append([])  # blank

    # Operating Income = Gross Profit - Total Operating Expenses
    gp_p, gp_a = section_totals["Gross Profit"]
    op_p, op_a = section_totals["Operating Expenses"]
    oi_p = [gp_p[m] - op_p[m] for m in range(6)]
    oi_a = [gp_a[m] - op_a[m] for m in range(6)]
    out.append(_row("", "", "", "Operating Income", oi_p, oi_a))

    with open(path, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(out)
    return sum(1 for r in out[1:] if r and r[0])  # posting accounts (skip header)


if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "meridian_pl_monthly.csv")
    n = write_csv(out)
    print(f"wrote {out} with {n} posting accounts")
