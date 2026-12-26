"""Figures 2 and 3: loading and fault current by revision, and fault current against the utility."""

from math import inf

import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from matplotlib.patches import Patch

from ifc_network import CONFIG
from options import fault_ka
from screens import INDETERMINATE
from style import BLUE, GRAY, GRID, INK, LIGHT, ORANGE, save

COLOR = {"A": LIGHT, "B": BLUE, "C": ORANGE}


def clean(ax):
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(LIGHT)
    ax.tick_params(length=0, colors=GRAY, labelsize=9.5)


def by_revision(df: pl.DataFrame, board_ka: float, labels: dict[str, str], title: str):
    """Revisions with no results are left out of the bars and named in the legend."""
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.8))
    fig.subplots_adjust(left=0.05, right=0.985, top=0.72, bottom=0.14, wspace=0.13)
    limit = CONFIG["limits"]["loading_pct"]
    names = df["transformer"].unique().sort().to_list()
    panels = (("loading_pct", "Loading, % of nameplate", limit, "Dashed: 100 % of nameplate", 125),
              ("fault_ka", "Available fault current at 480 V, kA", board_ka,
               f"Dashed: illustrative {board_ka:g} kA switchboard rating", 87.5))
    for ax, (column, heading, ref, label, top) in zip(axes, panels):
        for k, (rev, color) in enumerate(COLOR.items()):
            d = df.filter(pl.col("revision") == rev).sort("transformer")
            for name, y in d.select("transformer", column).iter_rows():
                if y is None:
                    continue
                x = names.index(name) + (k - 1) * 0.28
                over = y > ref + 1e-3
                ax.bar(x, y, 0.26, color=color)
                ax.text(x, y + top * 0.012, f"▲\n{y:.1f}" if over else f"{y:.1f}", ha="center",
                        va="bottom", fontsize=8.5, color=INK, linespacing=1.0,
                        weight="bold" if over else "normal")
        ax.axhline(ref, color=INK, lw=1.2, ls=(0, (4, 3)), zorder=3)
        ax.text(0, 1.02, label, transform=ax.transAxes, va="bottom", fontsize=8.5, color=GRAY)
        ax.set(xlim=(-0.55, len(names) - 0.45), ylim=(0, max(top, 1.15 * (df[column].max() or 0))))
        ax.set_xticks(range(len(names)), names)
        ax.set_title(heading, loc="left", fontsize=11, weight="bold", pad=22)
        ax.grid(axis="y", color=GRID, lw=0.8)
        clean(ax)
    fig.text(0.03, 0.94, f"Figure 2. {title}", fontsize=14, weight="bold", color=INK)
    fig.text(0.03, 0.893, "OpenDSS results for each IFC revision. ▲ marks a value above the "
             "dashed line.", fontsize=9.5, color=GRAY)
    solved = set(df["revision"])
    text = {r: f"{r}, {labels[r][0].lower()}{labels[r][1:]}" + ("" if r in solved else " (indeterminate)")
            for r in COLOR}
    fig.legend(handles=[Patch(fc=COLOR[r], label=t) for r, t in text.items()], loc="upper left",
               bbox_to_anchor=(0.022, 0.87), ncols=3, frameon=False, fontsize=9)
    fig.text(0.03, 0.03, "Fault current is bolted three-phase, rms symmetrical, with no motor or "
             "UPS contribution. The IFC files contain no switchboard rating.", fontsize=8, color=GRAY)
    save(fig, "fig2_revisions.png")


def source_strength(nets: dict, designs: list[dict], board_ka: float):
    """Fault current against utility strength, for the largest unit in each design it can draw."""
    fig, ax = plt.subplots(figsize=(10, 5.6))
    fig.subplots_adjust(left=0.07, right=0.8, top=0.8, bottom=0.17)
    s = np.geomspace(100, 5000, 200)
    marks = [d for d in designs if d["revision"] in ("B", "C") and d["board_ka"] == board_ka
             and d["outcome"] != INDETERMINATE]
    ends = []
    for d in marks:
        net, color = nets[d["revision"]], COLOR[d["revision"]]
        b = net.of("board")[0].props
        tx = max((t.props for t in net.of("transformer")), key=lambda t: fault_ka(t, inf, b["SourceXR"]))
        y = [fault_ka(tx, x, b["SourceXR"]) for x in s]
        ax.plot(s, y, color=color, lw=2)
        z = np.hypot(tx["Rpct"], tx["Xpct"])
        ax.text(5250, y[-1], f"{d['design']}: {tx['RatedKVA'] / 1e3:g} MVA, {z:.2f} %\ninfinite source: "
                f"{fault_ka(tx, inf, b['SourceXR']):.1f} kA", fontsize=9, color=INK, va="center")
        ends.append(y[-1])
        lim = d["source_limit_mva"]
        if lim and 100 <= lim <= 5000:
            ax.plot(lim, board_ka, "o", ms=9, mfc=color, mec="white", mew=2, zorder=5)
            ax.annotate(f"{lim:,.0f} MVA", (lim, board_ka), xytext=(-6, 9), ha="right",
                        textcoords="offset points", fontsize=9.5, weight="bold", color=INK)
    for ka in sorted({d["board_ka"] for d in designs}):
        ax.axhline(ka, color=INK, lw=1.2, ls=(0, (4, 3)), zorder=1)
        ax.text(102, ka + 0.8, f"{ka:g} kA board", fontsize=8.5, color=GRAY)
    now = b["FaultMVA"]
    ax.axvline(now, color=LIGHT, lw=1)
    ax.text(now * 1.02, 41.5, f"Study source, {now:g} MVA", fontsize=8.5, color=GRAY)
    ax.set(xscale="log", xlim=(100, 5000), ylim=(40, max(105, *(1.1 * e for e in ends))))
    ax.set_xticks([100, 200, 500, 1000, 2000, 5000],
                  ["100", "200", "500", "1,000", "2,000", "5,000"])
    ax.minorticks_off()
    ax.set_xlabel("Utility three-phase short-circuit strength, MVA", fontsize=9.5, color=INK)
    ax.grid(color=GRID, lw=0.8)
    clean(ax)
    last = marks[-1]
    lim = last["source_limit_mva"]
    title = (f"No utility strength takes design {last['design']} past {board_ka:g} kA" if lim is None
             else f"Design {last['design']} reaches {board_ka:g} kA at a {lim:,.0f} MVA utility")
    fig.text(0.03, 0.94, f"Figure 3. {title}", fontsize=14, weight="bold", color=INK)
    fig.text(0.03, 0.885, "Fault current at one 480 V bus, kA, for the unit with the highest fault "
             f"current. Dots mark where a design reaches {board_ka:g} kA.", fontsize=9.5, color=GRAY)
    fig.text(0.03, 0.03, "Closed-form calculation, held to OpenDSS within 0.01 % by the tests. "
             "Nominal impedance, no motor contribution.", fontsize=8, color=GRAY)
    save(fig, "fig3_source_strength.png")
