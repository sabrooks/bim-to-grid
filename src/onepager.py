"""Fill onepager.template.html and photograph it with Chrome, if Chrome is installed."""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from conclusions import binding, thermal
from ifc_network import REPO, Network
from screens import FAIL, PASS

CHROME = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "google-chrome",
          "chromium")
SIZE = (816, 1056)


def oneline_svg(net: Network, rev: dict, board_ka: float) -> str:
    """Compact one-line of revision B with A-to-B loading and fault current on each branch."""
    board = net.of("board")[0]
    txs = net.of("transformer")
    w, x0 = 336, 42
    step = (w - 2 * x0) / (len(txs) - 1)
    t = ['<text x="{}" y="{}" class="{}" text-anchor="middle">{}</text>']
    out = [f'<svg viewBox="0 0 {w} 212" width="{w}" height="212">',
           f'<circle cx="{w / 2}" cy="13" r="10" class="l"/>',
           (f'<path d="M{w / 2 - 6} 13q3 -7 6 0t6 0" class="l"/>'),
           f'<text x="{w / 2 + 18}" y="17" class="s">Utility, {board.props["FaultMVA"]:g} MVA</text>',
           f'<path d="M{w / 2} 23V40" class="l"/><path d="M{x0 - 14} 40H{w - x0 + 14}" class="b"/>']
    for i, tx in enumerate(txs):
        x = x0 + i * step
        a, b = rev["A"][tx.name], rev["B"][tx.name]
        load = net.fed_by(tx.guid)[0]
        changed = a["rated_kva"] != b["rated_kva"]
        out += [f'<path d="M{x} 40V60M{x} 91V150" class="l"/>',
                f'<circle cx="{x}" cy="70" r="10" class="{"h" if changed else "l"}"/>',
                f'<circle cx="{x}" cy="81" r="10" class="{"h" if changed else "l"}"/>',
                f'<path d="M{x - 14} 112H{x + 14}" class="b"/>',
                f'<path d="M{x - 5} 143h10l-5 8z" fill="#000"/>',
                f'<rect x="{x - 30}" y="152" width="60" height="22" class="r"/>',
                t[0].format(x, 167, "s", f"{load.name} {load.props['KW'] / 1e3:g} MW"),
                f'<text x="{x + 14}" y="80" class="m">{tx.name}</text>',
                t[0].format(x, 191, "s", f"{b['rated_kva'] / 1e3:g} MVA"),
                t[0].format(x, 207, "k" if b["fault_ka"] > board_ka else "s",
                            f"{b['fault_ka']:.1f} kA")]
    return "\n".join([*out, "</svg>"])


def design_rows(designs) -> str:
    def cell(bad, text):
        return f'<td class="n{" bad" if bad else ""}">{text}</td>'
    return "\n".join(
        f'<tr{" class=ok" if d["outcome"] == PASS else ""}>'
        f'<td><b>{d["design"]}</b> {d["label"]}</td>'
        + cell(FAIL in (d["loading"], d["current"]), binding(d["max_loading_pct"], d["max_current_pct"], d))
        + cell(d["fault_duty"] == FAIL, f"{d['max_fault_ka']:.1f} kA")
        + f'<td class="n">{d["board_ka"]:g} kA</td></tr>' for d in designs)


def kpis(changes, rev, board_ka) -> str:
    """Before and after for the first transformer edited between A and B."""
    first = [c for c in changes if c["step"] == "A-B"]
    name = next(c["item"] for c in first if c["kind"] == "transformer")
    a, b = rev["A"][name], rev["B"][name]
    over = b["fault_ka"] - board_ka

    def box(bad, value, text):
        return f'<div{" class=bad" if bad else ""}><b>{value}</b>{text}</div>'
    n = len(first)
    return "\n".join([
        box(thermal(b) == FAIL, f"{a['loading_pct']:.1f} → {b['loading_pct']:.1f} %",
            f"{name} loading. Thermal screens: {thermal(a)} to {thermal(b)}"),
        box(over > 0, f"{a['fault_ka']:.1f} → {b['fault_ka']:.1f} kA",
            f"{name} 480 V fault current: {abs(over):.1f} kA {'over' if over > 0 else 'under'} an "
            f"illustrative {board_ka:g} kA board"),
        box(False, f"{n} {'property' if n == 1 else 'edits'}",
            f"changed in the model from revision A to B, at {name}"
            + (" and elsewhere" if len({c['item'] for c in first}) > 1 else ""))])


def render(fill, values, net, rev, designs, changes, sources, photograph=True):
    """Needs every revision solved and a transformer edit to show. Otherwise the old picture is
    deleted, because it would describe different results."""
    out = REPO / "figures" / "one-page-summary.png"
    ready = all(rev.values()) and all(d["reason"] is None for d in designs) and any(
        c["step"] == "A-B" and c["kind"] == "transformer" and c["change"] == "property"
        for c in changes)
    if not ready:
        out.unlink(missing_ok=True)
        print(f"{out.name} not drawn: a revision is INDETERMINATE or no transformer was edited")
        return None
    board_ka = designs[0]["board_ka"]
    v = values | {"svg:oneline": oneline_svg(net, rev, board_ka),
                  "rows:options": design_rows(designs), "html:kpi": kpis(changes, rev, board_ka),
                  "n_enriched": sources["enrichment"], "n_assumed": sources["assumption"]}
    html = fill((REPO / "onepager.template.html").read_text(), v)
    chrome = next((c for c in CHROME if shutil.which(c)), None)
    if chrome is None or not photograph:
        out.unlink(missing_ok=True)
        print(f"{out.name} not drawn" + ("" if chrome else ": Chrome not found"))
        return html
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        page, shot = Path(d) / "page.html", Path(d) / "shot.png"
        page.write_text(html)
        subprocess.run([chrome, "--headless=new", f"--user-data-dir={d}/profile", "--no-first-run",
                        "--hide-scrollbars", "--force-device-scale-factor=2",
                        "--virtual-time-budget=8000", f"--window-size={SIZE[0]},{SIZE[1]}",
                        f"--screenshot={shot}", page.as_uri()],
                       check=True, capture_output=True, timeout=60, env=os.environ)
        shutil.copy(shot, out)
    print(out.relative_to(REPO))
    return html
