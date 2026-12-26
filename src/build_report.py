"""Draw the figures and fill report.template.md from saved results, writing report.md.
    uv run python src/build_report.py

Every {{placeholder}} in the template must be filled; the build fails if any is left.
"""

import json
import re
from importlib.metadata import version

import polars as pl

from fig_oneline import draw as draw_oneline
from fig_results import before_after
from ifc_network import REPO, read
from run_study import MODELS, RESULTS

TEMPLATE = REPO / "report.template.md"
REPORT = REPO / "report.md"
TOLERANCE = {"loading_pct": 0.05, "current_pct": 0.05, "v_min_pu": 5e-4, "fault_ka": 0.05}
LABEL = {"loading_pct": ("Loading, % of nameplate", ".1f"),
         "current_pct": ("Current, % of rated", ".1f"),
         "v_min_pu": ("Lowest 480 V bus, pu", ".4f"),
         "fault_ka": ("Fault current at 480 V, kA", ".1f")}


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def number(s):
    try:
        return f"{float(s):,.5g}" if abs(float(s)) < 1000 else f"{float(s):,.0f}"
    except (TypeError, ValueError):
        return s or "—"


def main():
    df = pl.read_csv(RESULTS / "loading.csv")
    changes = pl.read_csv(RESULTS / "changes.csv", infer_schema=False).to_dicts()
    findings = pl.read_csv(RESULTS / "findings.csv", infer_schema=False).to_dicts()
    inv = json.loads((RESULTS / "inventory.json").read_text())
    rev = {k: {r["transformer"]: r for r in df.filter(pl.col("revision") == k).to_dicts()}
           for k in ("A", "B")}

    # The narrative describes one transformer upsized to clear one overload. Stop if the models
    # no longer say that, rather than publish prose that does not match the tables.
    over = {k: [n for n, r in rows.items() if r["result"] != "pass"] for k, rows in rev.items()}
    if len(changes) != 1 or changes[0]["field"] != "RatedKVA" or over != {
            "A": [changes[0]["item"]], "B": []}:
        raise SystemExit(f"report.template.md no longer fits: changes={changes}, over={over}")
    chg = changes[0]
    a, b = rev["A"][chg["item"]], rev["B"][chg["item"]]

    impact = []
    for n in sorted(rev["A"].keys() & rev["B"].keys()):
        for col, (label, f) in LABEL.items():
            x, y = rev["A"][n][col], rev["B"][n][col]
            if abs(x - y) > TOLERANCE[col]:
                impact.append([n, label, f"{x:{f}}", f"{y:{f}}"])
    untouched = [n for n in rev["A"] if n not in {r[0] for r in impact}]

    # The same finding in several files is one row.
    where = {}
    for f in findings:
        key = (f["severity"], f["check"], f["item"], f["message"])
        where.setdefault(key, []).append({"source": "Published"}.get(f["model"], f["model"]))
    src, cur = inv["models"]["source"], inv["models"]["A"]
    ab = inv["A_to_B"]

    v = {
        "chg_item": chg["item"], "chg_old": number(chg["old"]), "chg_new": number(chg["new"]),
        "kva": f"{a['output_kva']:,.0f}", "short": f"{a['output_kva'] - a['rated_kva']:.0f}",
        "t1_a": f"{a['loading_pct']:.1f}", "t1_b": f"{b['loading_pct']:.1f}",
        "amp_a": f"{a['current_pct']:.1f}",
        "ka_a": f"{a['fault_ka']:.1f}", "ka_b": f"{b['fault_ka']:.1f}",
        "ka_rise": f"{100 * (b['fault_ka'] / a['fault_ka'] - 1):.0f}",
        "vmin": f"{df['v_min_pu'].min():.3f}",
        "n_compared": f"{ab['compared']:,}", "n_edited": len(ab["edited"]),
        "n_added": ab["added"], "n_removed": ab["removed"],
        "src_conn": src["counts"]["IfcRelConnectsPorts"],
        "src_owners": " and ".join(f"{n} belong to {s}" for s, n in src["connections"].items()),
        "converged": f"{sum(all(r['converged'] for r in rows.values()) for rows in rev.values())} of {len(rev)}",
        "gap": f"{max(0.001, (df['demand_kw'] - df['served_kw']).abs().max()):.3f}",
        "ifcopenshell": version("ifcopenshell"), "dss_python": version("dss-python"),
        "table:changes": table(
            ["Item", "GlobalId", "Change", "Revision A", "Revision B"],
            [[c["item"], f"`{c['guid']}`", c["field"] or c["change"], number(c["old"]),
              number(c["new"])] for c in changes]),
        "table:impact": table(["Affected", "Result", "Revision A", "Revision B"], impact)
        + (f"\n\nNo result at {', '.join(untouched)} moved by more than rounding." if untouched
           else ""),
        "table:loading": table(
            ["Revision", "Unit", "Space", "Rated kVA", "Output kVA", "Loading, %", "Current, %",
             "Voltage, pu", "Fault, kA", "Result"],
            [[r["revision"], r["transformer"], r["space"], f"{r['rated_kva']:,.0f}",
              f"{r['output_kva']:,.0f}", f"{r['loading_pct']:.1f}", f"{r['current_pct']:.1f}",
              f"{r['v_min_pu']:.3f}", f"{r['fault_ka']:.1f}",
              r["result"] if r["result"] == "pass" else f"**{r['result']}**"]
             for r in df.to_dicts()]),
        "table:findings": table(
            ["Severity", "Files", "Item", "Finding"],
            [[f"**{s}**" if s == "blocking" else s, ", ".join(files), item, msg]
             for (s, _, item, msg), files in sorted(where.items(), key=lambda kv: kv[0][0])]),
        "rows:inventory": "\n".join(f"| `{c}` | {n} | {cur['counts'][c]} |"
                                    for c, n in src["counts"].items()),
    }
    draw_oneline(read(MODELS["A"]), rev["A"], changes,
                 f"Figure 1. Revision A overloads {chg['item']}; the other three have room")
    before_after(df)

    out = re.sub(r"\{\{([\w:]+)\}\}", lambda m: str(v.get(m[1], m[0])), TEMPLATE.read_text())
    left = sorted(set(re.findall(r"\{\{([\w:]+)\}\}", out)))
    if left:
        raise SystemExit(f"unfilled placeholders: {left}")
    REPORT.write_text(out)
    print(REPORT.relative_to(REPO))


if __name__ == "__main__":
    main()
