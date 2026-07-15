"""
charts.py -- Step 5: the variance waterfall (bridge from plan to actual operating income).

Clean flat bars in Nay's HLI palette (navy totals, GREEN = favorable to operating
income, RED = unfavorable), with a soft drop-shadow offset to the RIGHT only so it
never touches the axis. Values shown in $ thousands so labels stay short. Data-driven
off the VarianceReport -- numbers are never hand-typed. The y-axis is zoomed to the
bridge band so account-level deltas are legible next to the operating-income totals.
"""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import rcParams  # noqa: E402
from scipy.ndimage import gaussian_filter  # noqa: E402

from .calc_engine import VarianceReport  # noqa: E402

# Commonwealth Advisory palette
NAVY = "#1B4F72"; GREEN = "#1E7A4E"; RED = "#9E2B25"; INK = "#1C2833"; GREY = "#8A97A0"; GOLD = "#C5960C"
rcParams.update({"font.family": "DejaVu Sans", "font.size": 11, "text.color": INK,
                 "axes.edgecolor": "#C9D2D8", "axes.labelcolor": INK,
                 "xtick.color": INK, "ytick.color": INK})

_ABBR = {"subscriptions": "Subs", "professional": "Prof.", "advertising": "Ads",
         "infrastructure": "Infra", "engineering": "Eng.", "administrative": "Admin",
         "development": "Dev", "and": "&"}


# ---- soft drop shadow, offset to the RIGHT only (matplotlib agg_filter + blur) ----
class _Base:
    def get_pad(self, dpi): return 0
    def __call__(self, im, dpi):
        pad = self.get_pad(dpi)
        src = np.pad(im, [(pad, pad), (pad, pad), (0, 0)], "constant")
        return self.process(src, dpi), -pad, -pad


class DropShadow(_Base):
    def __init__(self, sigma=7, alpha=0.26, offset_x=7, color=(0.10, 0.12, 0.14)):
        self.sigma, self.alpha, self.offset_x, self.color = sigma, alpha, offset_x, color
    def get_pad(self, dpi): return int((self.sigma * 3 + self.offset_x) / 72 * dpi)
    def process(self, src, dpi):
        a = gaussian_filter(src[:, :, -1] * self.alpha, self.sigma / 72 * dpi)
        a = np.roll(a, int(self.offset_x / 72 * dpi), axis=1)   # shift RIGHT only
        tgt = np.zeros_like(src)
        for i, c in enumerate(self.color):
            tgt[:, :, i] = c
        tgt[:, :, 3] = a
        return tgt


def _clean(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(False)
    ax.tick_params(length=0)


def _short(name: str) -> str:
    name = name.split("(")[0].strip()
    words = [_ABBR.get(w.lower(), w) for w in name.split()]
    name = " ".join(words)
    if len(name) <= 12:
        return name
    best, bd = 1, 1e9
    for k in range(1, len(words)):
        d = abs(len(" ".join(words[:k])) - len(" ".join(words[k:])))
        if d < bd:
            bd, best = d, k
    return " ".join(words[:best]) + "\n" + " ".join(words[best:])


def _k(v: float) -> str:      # dollars -> "$1,234" in thousands
    return f"${v / 1000:,.0f}"


def variance_waterfall(rep: VarianceReport, out: str, top_n: int = 6,
                       figsize=(10.5, 5.0)) -> str:
    start, end = rep.operating_income_budget, rep.operating_income_actual
    drivers = sorted(((l.line_item, l.oi_contribution) for l in rep.lines),
                     key=lambda t: abs(t[1]), reverse=True)
    top = drivers[:top_n]
    other = sum(d for _, d in drivers[top_n:])
    steps = sorted(top, key=lambda t: t[1])            # biggest drag first, then helps
    if round(other, 2) != 0:
        steps.append(("All other accounts", other))

    cats = ["Plan"] + [_short(n) for n, _ in steps] + ["Actual"]
    bottoms, heights, colors, texts, cum = [0], [start], [NAVY], [start], [start]
    run = start
    for _, d in steps:
        bottoms.append(min(run, run + d)); heights.append(abs(d))
        colors.append(GREEN if d >= 0 else RED); texts.append(d); run += d; cum.append(run)
    bottoms += [0]; heights += [end]; colors += [NAVY]; texts += [end]
    x = list(range(len(cats)))

    fig, ax = plt.subplots(figsize=figsize, dpi=220)
    # shadow layer: same geometry as the bars, blurred + shifted right
    for b in ax.bar(x, heights, bottom=bottoms, color="black", width=0.6, zorder=2):
        b.set_agg_filter(DropShadow())
    ax.bar(x, heights, bottom=bottoms, color=colors, width=0.6, zorder=3)
    for i in range(len(cats) - 1):
        ax.plot([i + 0.3, i + 1 - 0.3], [cum[i], cum[i]], color="#CBD4DA", lw=1,
                ls=(0, (3, 3)), zorder=2.5)
    for i, (b, h, t) in enumerate(zip(bottoms, heights, texts)):
        total = i in (0, len(cats) - 1)
        lbl = _k(t) if total else ("+" if t >= 0 else "−") + f"{abs(t) / 1000:,.0f}"
        ax.annotate(lbl, (i, b + h), xytext=(0, 6), textcoords="offset points",
                    ha="center", va="bottom", fontsize=9, fontweight="bold",
                    color=(INK if total else (GREEN if t >= 0 else RED)), zorder=5)

    levels = cum + [start, end]
    lo, hi = min(levels), max(levels)
    span = max(hi - lo, 1)
    ax.set_ylim(lo - span * 0.26, hi + span * 0.34)
    ax.set_xticks(x); ax.set_xticklabels(cats, fontsize=8)
    ax.yaxis.set_major_formatter(lambda v, _: _k(v))
    ax.tick_params(axis="y", labelsize=8.5)
    _clean(ax)
    # small units label on the LEFT side of the y-axis (vertical)
    ax.set_ylabel("$ in thousands", fontsize=8, color=GREY, labelpad=6)
    fig.savefig(out, bbox_inches="tight", transparent=True, pad_inches=0.3)
    plt.close(fig)
    return out
