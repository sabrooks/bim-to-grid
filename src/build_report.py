"""Draw the figures and fill the report and one-page summary from saved results.
    uv run python src/build_report.py

Every {{placeholder}} in a template must be filled; the build fails if any is left.
"""

import json
import re
from collections import Counter
from importlib.metadata import version
from math import inf

import polars as pl

from fig_oneline import draw as draw_oneline
from fig_results import by_revision, source_strength
from ifc_network import CONFIG, REPO, read
from onepager import render
from options import fault_ka
from run_study import MODELS, RESULTS, REVISIONS, STEPS

TOLERANCE = {"loading_pct": 0.05, "current_pct": 0.05, "v_min_pu": 5e-4, "fault_ka": 0.05}
LABEL = {"loading_pct": ("Loading, % of nameplate", ".1f"),
         "current_pct": ("Current, % of rated", ".1f"),
         "v_min_pu": ("480 V bus, pu", ".4f"),
         "fault_ka": ("Fault current at 480 V, kA", ".1f")}
SOURCE = {"original": "Original BIM", "enrichment": "Electrical enrichment",
          "assumption": "Engineering assumption"}


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def number(s):
    try:
        return f"{float(s):,.5g}" if abs(float(s)) < 1000 else f"{float(s):,.0f}"
    except (TypeError, ValueError):
        return s or "—"


def fill(template, values):
    out = re.sub(r"\{\{([\w:]+)\}\}", lambda m: str(values.get(m[1], m[0])), template)
    left = sorted(set(re.findall(r"\{\{([\w:]+)\}\}", out)))
    if left:
        raise SystemExit(f"unfilled placeholders: {left}")
    return out


def check_story(changes, designs):
    """The prose describes one upsized transformer, then an impedance change to all four that
    clears both screens. Stop if the models no longer say that."""
    edits = [(c["step"], c["item"], c["field"]) for c in changes]
    want = [("A-B", "T1", "RatedKVA")] + [("B-C", f"T{i}", "Xpct") for i in range(1, 5)]
    state = {n: (d["overloaded"], d["over_board"]) for n, d in designs.items()}
    if sorted(edits) != sorted(want) or state != {
            "A": (1, 3), "B": (0, 4), "B+": (0, 0), "C": (0, 0)}:
        raise SystemExit(f"the templates no longer fit the results: {edits}, {state}")


def impact_rows(rev):
    """Results that moved at each step, with identical transformers on one row."""
    rows = {}
    for a, b in STEPS:
        for n in sorted(rev[a].keys() & rev[b].keys()):
            for col, (label, f) in LABEL.items():
                x, y = rev[a][n][col], rev[b][n][col]
                if abs(x - y) > TOLERANCE[col]:
                    rows.setdefault((f"{a} → {b}", label, f"{x:{f}}", f"{y:{f}}"), []).append(n)
    return [[step, ", ".join(names), label, x, y] for (step, label, x, y), names in rows.items()]


def provenance_rows(prov):
    """One row per parameter, with its values across equipment and revisions."""
    fixed = [["Spaces, areas, equipment inventory, system membership", "As published",
              SOURCE["original"], "`northbridge_data_hall.ifc`"]]
    unit = {"LineKV": "kV", "RatedKVA": "kVA", "SecondaryKV": "kV", "KW": "kW", "Rpct": "%",
            "Xpct": "%", "FaultMVA": "MVA"}
    rows = []
    for key in CONFIG["provenance"]:
        d = prov.filter(pl.col("parameter") == key)
        if key == "RoomGuid":
            values = "One per load"
        elif key == "supply":
            values = "Board → transformer → load"
        else:
            values = " or ".join(number(x) for x in sorted(d["value"].unique(), key=float))
            values += f" {unit.get(key, '')}".rstrip()
        rows.append([f"`{key}`", values, SOURCE[d["source"][0]], d["basis"][0]])
    a = CONFIG["assumed"]
    rows += [["Frequency", f"{a['frequency_hz']} Hz", SOURCE["assumption"], "Not in the IFC"],
             ["Transformer connection", "Delta to grounded wye", SOURCE["assumption"],
              "Not in the IFC"],
             ["Switchboard rating", "65 or 100 kA", SOURCE["assumption"],
              "Illustrative; not in the IFC"]]
    return fixed + sorted(rows, key=lambda r: r[2], reverse=False)


def main():
    df = pl.read_csv(RESULTS / "loading.csv")
    changes = pl.read_csv(RESULTS / "changes.csv", infer_schema=False).to_dicts()
    findings = pl.read_csv(RESULTS / "findings.csv", infer_schema=False).to_dicts()
    designs = {d["design"]: d for d in pl.read_csv(RESULTS / "designs.csv").to_dicts()}
    prov = pl.read_csv(RESULTS / "provenance.csv", infer_schema=False)
    revit = pl.read_csv(RESULTS / "revit_summary.csv").to_dicts()
    inv = json.loads((RESULTS / "inventory.json").read_text())
    nets = {k: read(MODELS[k]) for k in REVISIONS}
    rev = {k: {r["transformer"]: r for r in df.filter(pl.col("revision") == k).to_dicts()}
           for k in REVISIONS}
    check_story(changes, designs)

    chg = changes[0]
    a, b = rev["A"][chg["item"]], rev["B"][chg["item"]]
    db, dc = designs["B"], designs["C"]
    tx_b = nets["B"].of("transformer")[0].props
    where = {}
    for f in findings:
        key = (f["severity"], f["item"], f["message"])
        where.setdefault(key, []).append({"source": "Published"}.get(f["model"], f["model"]))
    src, cur = inv["models"]["source"], inv["models"]["A"]

    grouped = {}
    for c in changes:
        key = (c["step"], c["field"] or c["change"], c["old"], c["new"])
        grouped.setdefault(key, []).append(c)

    def screen(count, total, what):
        return f"**Fail**, {count} of {total} {what}" if count else "Pass"

    v = {
        "chg_item": chg["item"], "chg_old": number(chg["old"]), "chg_new": number(chg["new"]),
        "t1_a": f"{a['loading_pct']:.1f}", "t1_b": f"{b['loading_pct']:.1f}",
        "amp_a": f"{a['current_pct']:.1f}",
        "amps_a": f"{a['current_pct'] / 100 * a['rated_kva'] / (3**0.5 * 0.48):,.0f}",
        "ka_a": f"{a['fault_ka']:.1f}", "ka_b": f"{b['fault_ka']:.1f}",
        "ka_c": f"{dc['max_fault_ka']:.1f}",
        "ka_rise": f"{100 * (b['fault_ka'] / a['fault_ka'] - 1):.0f}",
        "ka_over": f"{b['fault_ka'] - db['board_ka']:.0f}", "board": f"{db['board_ka']:g}",
        "c_head": f"{dc['board_ka'] - dc['max_fault_ka']:.1f}",
        "c_low": f"{dc['low_z_fault_ka']:.1f}", "c_src": f"{dc['source_limit_mva']:,.0f}",
        "c_src_low": f"{dc['low_z_source_limit_mva']:,.0f}",
        "b_inf": f"{fault_ka(tx_b, inf, 10):.0f}", "z_min": f"{db['smallest_z_pct']:.1f}",
        "v_b": f"{db['min_v_pu']:.3f}", "v_c": f"{dc['min_v_pu']:.3f}",
        "loss_c": f"{dc['loss_kw']:.0f}",
        "kvar_rise": f"{dc['loss_kvar'] - db['loss_kvar']:.0f}",
        "min_b": f"{db['min_fault_x_rated']:.1f}", "min_c": f"{dc['min_fault_x_rated']:.1f}",
        "min_src": f"{CONFIG['sensitivity']['min_source_mva']:g}",
        "tol": f"{CONFIG['sensitivity']['impedance_tol_pct']:g}",
        "vmin": f"{df['v_min_pu'].min():.3f}", "n_prov": prov.height,
        "whole_file": " ".join(
            f"from {s.replace('-', ' to ')}, {len(x['edited'])} of {x['compared']:,} products edited, "
            f"{x['added']} added, {x['removed']} removed{end}"
            for (s, x), end in zip(inv["steps"].items(), (";", "."))),
        "src_conn": src["counts"]["IfcRelConnectsPorts"],
        "src_owners": " and ".join(f"{n} belong to {s}" for s, n in src["connections"].items()),
        "converged": f"{sum(all(r['converged'] for r in x.values()) for x in rev.values())} "
                     f"of {len(rev)}",
        "rv_panels": sum(r["panels"] for r in revit),
        "rv_diff": f"{max(0.001, *(r['max_difference_va'] for r in revit)):.3f}",
        "rv_factor": f"{revit[0]['unit_factor']:.3f}",
        "ifcopenshell": version("ifcopenshell"), "dss_python": version("dss-python"),
        "table:designs": table(
            ["Design", "Transformers", "Board rating", "Loading", "480 V fault current",
             "Loading screen", "Fault-duty screen"],
            [[f"**{d['design']}** {d['label']}",
              {"A": "T1 3 MVA, others 4 MVA, 5.73 %", "B": "4 MVA, 5.73 %",
               "C": "4 MVA, 7.00 %"}[d["revision"]],
              f"{d['board_ka']:g} kA*", f"{d['max_loading_pct']:.1f} %",
              f"{d['max_fault_ka']:.1f} kA",
              screen(d["overloaded"], d["transformers"], "units"),
              screen(d["over_board"], d["transformers"], "buses")] for d in designs.values()])
        + "\n\n\\* Illustrative. Values are the worst of the four transformers.",
        "table:tradeoffs": table(
            ["Check", *(f"{n}" for n in designs)],
            [["Fault current with impedance at low tolerance, kA",
              *(f"{d['low_z_fault_ka']:.1f}" for d in designs.values())],
             ["Utility strength at which the board rating is reached, MVA",
              *(f"{d['source_limit_mva']:,.0f}" if d["source_limit_mva"] else "Never"
                for d in designs.values())],
             ["Lowest 480 V bus, pu", *(f"{d['min_v_pu']:.3f}" for d in designs.values())],
             ["Transformer losses, kW", *(f"{d['loss_kw']:.1f}" for d in designs.values())],
             ["Transformer reactive losses, kvar",
              *(f"{d['loss_kvar']:.0f}" for d in designs.values())],
             ["Minimum fault current, × transformer rated",
              *(f"{d['min_fault_x_rated']:.1f}" for d in designs.values())]]),
        "table:changes": table(
            ["Step", "Items", "Property", "From", "To", "GlobalId"],
            [[s.replace("-", " → "), ", ".join(sorted(c["item"] for c in cs)), f, number(x),
              number(y), "<br>".join(f"`{c['guid']}`" for c in sorted(cs, key=lambda c: c["item"]))]
             for (s, f, x, y), cs in grouped.items()]),
        "table:impact": table(["Step", "Affected", "Result", "From", "To"], impact_rows(rev)),
        "table:loading": table(
            ["Revision", "Unit", "Rated kVA", "Output kVA", "Loading, %", "Current, %",
             "Voltage, pu", "Fault, kA", "Loading and voltage"],
            [[r["revision"], r["transformer"], f"{r['rated_kva']:,.0f}",
              f"{r['output_kva']:,.0f}", f"{r['loading_pct']:.1f}", f"{r['current_pct']:.1f}",
              f"{r['v_min_pu']:.3f}", f"{r['fault_ka']:.1f}",
              r["result"] if r["result"] == "pass" else f"**{r['result']}**"]
             for r in df.to_dicts()]),
        "table:provenance": table(["Parameter", "Value", "Source", "Basis"],
                                  provenance_rows(prov)),
        "table:findings": table(
            ["Severity", "Files", "Item", "Finding"],
            [[f"**{s}**" if s == "blocking" else s, ", ".join(files), item, msg]
             for (s, item, msg), files in sorted(where.items(), key=lambda kv: kv[0][0])]),
        "table:revit": table(
            ["", *(r["model"] for r in revit)],
            [["Elements", *(f"{r['elements']:,}" for r in revit)],
             ["Port connections", *(r["port_connections"] for r in revit)],
             ["Panels found, levels of hierarchy",
              *(f"{r['panels']}, {r['levels']}" for r in revit)],
             ["Elements assigned to a panel", *(f"{r['loads']:,}" for r in revit)],
             ["Connected load, kVA", *(f"{r['connected_kva']:.1f}" for r in revit)],
             ["Solvable?", *("No" if r["blocking"] else "Yes" for r in revit)]]),
        "rows:inventory": "\n".join(f"| `{c}` | {n} | {cur['counts'][c]} |"
                                    for c, n in src["counts"].items()),
    }
    draw_oneline(nets["A"], rev["A"], db["board_ka"],
                 "Figure 1. As designed, T1 is overloaded and three buses exceed 65 kA")
    by_revision(df, db["board_ka"])
    source_strength(nets, list(designs.values()))
    (REPO / "report.md").write_text(fill((REPO / "report.template.md").read_text(), v))
    print("report.md")
    render(fill, v, nets["B"], rev, list(designs.values()),
           Counter(r["source"] for r in prov.iter_rows(named=True)))


if __name__ == "__main__":
    main()
