"""Figure 2: loading and available fault current by revision."""

import matplotlib.pyplot as plt
import polars as pl
from matplotlib.patches import Patch

from ifc_network import CONFIG
from style import BLUE, CRITICAL, GRAY, GRID, INK, LIGHT, save


def before_after(df: pl.DataFrame):
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.8))
    fig.subplots_adjust(left=0.065, right=0.985, top=0.72, bottom=0.14, wspace=0.2)
    limit = CONFIG["limits"]["loading_pct"]
    board = CONFIG["reference"]["board_ka"]
    names = df["transformer"].unique().sort().to_list()
    panels = (("loading_pct", "Loading, % of nameplate", limit, "Dashed: 100 % of nameplate", 125),
              ("fault_ka", "Available fault current at 480 V, kA", board,
               f"Dashed: {board:g} kA board in dc-protection, for reference", 87.5))
    for ax, (column, heading, ref, label, top) in zip(axes, panels):
        for rev, shift, color in (("A", -0.2, LIGHT), ("B", 0.2, BLUE)):
            d = df.filter(pl.col("revision") == rev).sort("transformer")
            for i, row in enumerate(d.iter_rows(named=True)):
                y = row[column]
                over = column == "loading_pct" and row["result"] != "pass"
                ax.bar(i + shift, y, 0.36, color=CRITICAL if over else color)
                ax.text(i + shift, y + top * 0.012, f"{'▲ ' if over else ''}{y:.1f}", ha="center",
                        va="bottom", fontsize=9, color=INK, weight="bold" if over else "normal")
        ax.axhline(ref, color=INK, lw=1.2, ls=(0, (4, 3)), zorder=3)
        ax.text(0, 1.02, label, transform=ax.transAxes, va="bottom", fontsize=8.5, color=GRAY)
        ax.set(xlim=(-0.55, len(names) - 0.45), ylim=(0, top))
        ax.set_xticks(range(len(names)), names)
        ax.set_title(heading, loc="left", fontsize=11, weight="bold", pad=22)
        ax.grid(axis="y", color=GRID, lw=0.8)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.spines["bottom"].set_color(LIGHT)
        ax.tick_params(length=0, colors=GRAY, labelsize=9.5)
    fig.text(0.03, 0.94, "Figure 2. The larger T1 clears the overload and raises its fault current",
             fontsize=14, weight="bold", color=INK)
    fig.text(0.03, 0.893, "OpenDSS results for the two IFC revisions. Only T1's rating differs "
             "between them.", fontsize=9.5, color=GRAY)
    fig.legend(handles=[Patch(fc=LIGHT, label="Revision A"),
                        Patch(fc=CRITICAL, label="Revision A, overloaded"),
                        Patch(fc=BLUE, label="Revision B")],
               loc="upper left", bbox_to_anchor=(0.022, 0.87), ncols=3, frameon=False, fontsize=9)
    fig.text(0.03, 0.03, "Fault current is bolted three-phase, rms symmetrical, with no motor or "
             "UPS contribution. The IFC files contain no switchboard rating.", fontsize=8, color=GRAY)
    save(fig, "fig2_before_after.png")
