"""Figure 1: one-line drawn from the connectivity in an IFC file. Nothing here is hard-coded to
the four-hall layout; equipment, order and ratings all come from the network."""

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Circle, Polygon, Rectangle

from conclusions import binding, thermal
from ifc_network import Network
from screens import FAIL
from style import CRITICAL, GRAY, INK, SURFACE, save

LW = 1.6


def draw(net: Network, results: dict[str, dict], board_ka: float, title: str,
         name="fig1_oneline.png"):
    """results: loading row per transformer name. board_ka: screen for 480 V fault current."""
    txs = net.of("transformer")
    board = net.of("board")[0]
    fig, ax = plt.subplots(figsize=(10, 7.4))
    fig.subplots_adjust(0, 0, 1, 1)
    ax.set(xlim=(0, 100), ylim=(0, 74))
    ax.axis("off")

    def text(x, y, s, size=9, color=INK, weight="normal", **kw):
        ax.text(x, y, s, fontsize=size, color=color, fontweight=weight, zorder=6, **kw)

    def line(xs, ys, lw=LW, color=INK):
        ax.plot(xs, ys, color=color, lw=lw, solid_capstyle="butt", zorder=2)

    text(4, 70, title, 14, weight="bold")
    text(4, 67.3, f"Drawn from the port connections in {net.file}. ▲ marks loading or current above 100 %, or "
         f"fault current above the illustrative {board_ka:g} kA screen.", 9, GRAY)

    ax.add_patch(Circle((50, 60), 2.7, fc=SURFACE, ec=INK, lw=LW, zorder=3))
    t = np.linspace(-1, 1, 60)
    ax.plot(50 + 1.6 * t, 60 + 0.95 * np.sin(np.pi * t), color=INK, lw=1.2, zorder=4)
    b = board.props
    text(55, 60.4, "Utility", 10.5, weight="bold")
    text(55, 58.2, f"{b['LineKV']:g} kV · {b['FaultMVA']:g} MVA · X/R = {b['SourceXR']:g}", 8.5, GRAY)

    pitch = 92 / len(txs)
    xs = [4 + pitch * (i + 0.36) for i in range(len(txs))]
    line([50, 50], [57.3, 51])
    line([xs[0] - 4, xs[-1] + 4], [51, 51], lw=5)
    text(xs[0] - 4, 52.6, f"{board.name} · {b['LineKV']:g} kV", 9.5, weight="bold")

    for x, tx in zip(xs, txs):
        r = results[tx.name]
        bad = thermal(r) == FAIL
        c = CRITICAL if bad else INK
        line([x, x], [51, 42.5])
        for dy in (1.8, -1.8):
            ax.add_patch(Circle((x, 38.1 + dy), 2.6, fc="none", ec=c, lw=2.6 if bad else LW,
                                zorder=3))
        text(x + 4, 40.2, tx.name, 10.5, c, "bold")
        text(x + 4, 38.0, f"{tx.props['RatedKVA']:,.0f} kVA", 8.5, c if bad else GRAY)
        text(x + 4, 35.8, f"{'▲ ' if bad else ''}{binding(r['loading_pct'], r['current_pct'], r)}", 9.5, c, "bold")
        line([x, x], [33.7, 26])
        line([x - 4, x + 4], [26, 26], lw=4)
        ka = r["fault_ka"]
        over = ka is not None and ka > board_ka
        text(x + 5, 26, f"{tx.props['SecondaryKV'] * 1e3:g} V", 8.5, GRAY, va="center")
        text(x + 1.2, 22.4, "fault unsolved" if ka is None else f"{'▲ ' if over else ''}{ka:.1f} kA fault", 9.5,
             CRITICAL if over else INK, "bold")

        loads = net.fed_by(tx.guid)
        for i, load in enumerate(loads):
            dx = x + (i - (len(loads) - 1) / 2) * 5
            line([dx, dx], [26, 16])
            ax.add_patch(Polygon([(dx - 1.2, 16.4), (dx + 1.2, 16.4), (dx, 14.8)], closed=True,
                                 fc=INK, ec=INK, zorder=4))
        w = pitch * 0.82
        ax.add_patch(Rectangle((x - pitch * 0.3, 7.4), w, 7.4, fc="#f3f2ee", ec=INK, lw=LW,
                               zorder=3))
        mid = x - pitch * 0.3 + w / 2
        text(mid, 12.3, " + ".join(ld.name for ld in loads) + f" · {r['demand_kw'] / 1e3:g} MW", 9.5,
             weight="bold", ha="center", va="center")
        text(mid, 9.7, f"{r['space']} · {loads[0].props['PF']:g} PF", 8.5, GRAY, ha="center",
             va="center")
    text(4, 2.6, "The electrical equipment and ratings are synthetic. Cables, UPSs, cooling and "
         "protection are not in the model.", 8, GRAY)
    save(fig, name)
