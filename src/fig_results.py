"""Figures 2 and 3: loading and fault current by revision, and fault current against the utility."""

from math import inf

import matplotlib.pyplot as plt
import numpy as np
import polars as pl
from matplotlib.patches import Patch

from ifc_network import CONFIG
from options import fault_ka
from style import BLUE, GRAY, GRID, INK, LIGHT, ORANGE, save

COLOR = {"A": LIGHT, "B": BLUE, "C": ORANGE}


def clean(ax):
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(LIGHT)
    ax.tick_params(length=0, colors=GRAY, labelsize=9.5)


def by_revision(df: pl.DataFrame, board_ka: float):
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
            for i, y in enumerate(d[column]):
                x = i + (k - 1) * 0.28
                over = y > ref + 1e-3
                ax.bar(x, y, 0.26, color=color)
                ax.text(x, y + top * 0.012, f"▲\n{y:.1f}" if over else f"{y:.1f}", ha="center",
                        va="bottom", fontsize=8.5, color=INK, linespacing=1.0,
                        weight="bold" if over else "normal")
        ax.axhline(ref, color=INK, lw=1.2, ls=(0, (4, 3)), zorder=3)
        ax.text(0, 1.02, label, transform=ax.transAxes, va="bottom", fontsize=8.5, color=GRAY)
        ax.set(xlim=(-0.55, len(names) - 0.45), ylim=(0, top))
        ax.set_xticks(range(len(names)), names)
        ax.set_title(heading, loc="left", fontsize=11, weight="bold", pad=22)
        ax.grid(axis="y", color=GRID, lw=0.8)
        clean(ax)
    fig.text(0.03, 0.94, "Figure 2. Fixing the overload adds a fault-duty problem; "
             "higher impedance removes both", fontsize=14, weight="bold", color=INK)
    fig.text(0.03, 0.893, "OpenDSS results for the three IFC revisions. ▲ marks a value above the "
             "dashed line.", fontsize=9.5, color=GRAY)
    text = {"A": "A, original", "B": "B, T1 at 4 MVA", "C": "C, all four at 7 % impedance"}
    fig.legend(handles=[Patch(fc=COLOR[r], label=t) for r, t in text.items()], loc="upper left",
               bbox_to_anchor=(0.022, 0.87), ncols=3, frameon=False, fontsize=9)
    fig.text(0.03, 0.03, "Fault current is bolted three-phase, rms symmetrical, with no motor or "
             "UPS contribution. The IFC files contain no switchboard rating.", fontsize=8, color=GRAY)
    save(fig, "fig2_revisions.png")


def source_strength(nets: dict, designs: list[dict]):
    """How strong the utility can get before the 4 MVA units pass each board rating."""
    fig, ax = plt.subplots(figsize=(10, 5.6))
    fig.subplots_adjust(left=0.07, right=0.8, top=0.8, bottom=0.17)
    s = np.geomspace(100, 5000, 200)
    marks = {d["design"]: d for d in designs}
    for rev, note in (("B", "B: 5.73 %"), ("C", "C: 7.00 %")):
        net = nets[rev]
        tx = net.of("transformer")[0].props
        b = net.of("board")[0].props
        y = [fault_ka(tx, x, b["SourceXR"]) for x in s]
        ax.plot(s, y, color=COLOR[rev], lw=2)
        ax.text(5250, y[-1], f"{note}\ninfinite source: {fault_ka(tx, inf, b['SourceXR']):.1f} kA",
                fontsize=9, color=INK, va="center")
        lim = marks[rev]["source_limit_mva"]
        ax.plot(lim, marks[rev]["board_ka"], "o", ms=9, mfc=COLOR[rev], mec="white", mew=2, zorder=5)
        ax.annotate(f"{lim:,.0f} MVA", (lim, marks[rev]["board_ka"]), xytext=(-6, 9), ha="right",
                    textcoords="offset points", fontsize=9.5, weight="bold", color=INK)
    for ka in sorted({d["board_ka"] for d in designs}):
        ax.axhline(ka, color=INK, lw=1.2, ls=(0, (4, 3)), zorder=1)
        ax.text(102, ka + 0.8, f"{ka:g} kA board", fontsize=8.5, color=GRAY)
    now = b["FaultMVA"]
    ax.axvline(now, color=LIGHT, lw=1)
    ax.text(now * 1.02, 41.5, f"Study source, {now:g} MVA", fontsize=8.5, color=GRAY)
    ax.set(xscale="log", xlim=(100, 5000), ylim=(40, 105))
    ax.set_xticks([100, 200, 500, 1000, 2000, 5000],
                  ["100", "200", "500", "1,000", "2,000", "5,000"])
    ax.minorticks_off()
    ax.set_xlabel("Utility three-phase short-circuit strength, MVA", fontsize=9.5, color=INK)
    ax.grid(color=GRID, lw=0.8)
    clean(ax)
    fig.text(0.03, 0.94, "Figure 3. Higher impedance holds only while the utility stays below "
             f"{marks['C']['source_limit_mva']:,.0f} MVA", fontsize=14, weight="bold", color=INK)
    fig.text(0.03, 0.885, "Fault current at one 480 V bus, kA, for a 4 MVA transformer. Dots mark "
             "where each design reaches 65 kA.", fontsize=9.5, color=GRAY)
    fig.text(0.03, 0.03, "Closed-form calculation, held to OpenDSS within 0.01 % by the tests. "
             "Nominal impedance, no motor contribution.", fontsize=8, color=GRAY)
    save(fig, "fig3_source_strength.png")
