"""Draw the figures and fill the report and one-page summary from saved results.
    uv run python src/build_report.py            # --no-png skips the one-page picture

The build fails if a {{placeholder}} is left, or if the inputs changed since run_study.py ran.
Conclusions come from conclusions.py, so they follow the results. A figure that cannot be drawn is
deleted rather than left showing something else.
"""

import json
import re
import sys
from collections import Counter
from importlib.metadata import version
from math import hypot

import polars as pl

import conclusions as say
from fig_oneline import draw as draw_oneline
from fig_results import by_revision, source_strength
from ifc_network import CONFIG, REPO, read
from onepager import render
from run_study import MODELS, RESULTS, REVISIONS, STEPS, fingerprint
from screens import FAIL, INDETERMINATE, PASS
from style import FIGURES

TOLERANCE = {"loading_pct": 0.05, "current_pct": 0.05, "v_min_pu": 5e-4, "fault_ka": 0.05}
LABEL = {"loading_pct": ("Loading, % of nameplate", ".1f"),
         "current_pct": ("Current, % of rated", ".1f"),
         "v_min_pu": ("480 V bus, pu", ".4f"),
         "fault_ka": ("Fault current at 480 V, kA", ".1f")}
SOURCE = {"original": "Original BIM", "enrichment": "Electrical enrichment",
          "assumption": "Engineering assumption"}
FIGURE = {1: "fig1_oneline.png", 2: "fig2_revisions.png", 3: "fig3_source_strength.png"}


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def bullets(items):
    return "\n".join(f"- {x}" for x in items if x)


def number(s):
    try:
        return f"{float(s):,.5g}" if abs(float(s)) < 1000 else f"{float(s):,.0f}"
    except (TypeError, ValueError):
        return s or "—"


def show(value, f, unit=""):
    return "—" if value is None else f"{value:{f}}{unit}"


def mark(outcome):
    return outcome if outcome == PASS else f"**{outcome}**"


def fill(template, values):
    out = re.sub(r"\{\{([\w:]+)\}\}", lambda m: str(values.get(m[1], m[0])), template)
    left = sorted(set(re.findall(r"\{\{([\w:]+)\}\}", out)))
    if left:
        raise SystemExit(f"unfilled placeholders: {left}")
    return out


def spread(values, f="g"):
    """Distinct values, smallest first: '5.73' or '5.73 or 7'."""
    return " or ".join(f"{v:{f}}" for v in sorted({v for v in values if v is not None}))


def props(nets, kind, key):
    """A property's values across every revision that could be solved."""
    return [x.props[key] for n in nets.values() if not n.blocking for x in n.of(kind)]


def transformers(net):
    """'T1 3 MVA, T2, T3 and T4 4 MVA; 5.73 %', read from the model."""
    if net.blocking:
        return "—"
    sizes, z = {}, []
    for t in net.of("transformer"):
        sizes.setdefault(t.props["RatedKVA"] / 1e3, []).append(t.name)
        z.append(round(hypot(t.props["Rpct"], t.props["Xpct"]), 2))
    text = (f"{next(iter(sizes)):g} MVA" if len(sizes) == 1
            else ", ".join(f"{say.join(n)} {s:g} MVA" for s, n in sizes.items()))
    return f"{text}, {spread(z, '.2f')} %"


def impact_rows(rev):
    """Results that moved at each step, with identical transformers on one row."""
    rows = {}
    for a, b in STEPS:
        for n in sorted(rev[a].keys() & rev[b].keys()):
            for col, (label, f) in LABEL.items():
                x, y = rev[a][n][col], rev[b][n][col]
                if None not in (x, y) and abs(x - y) > TOLERANCE[col]:
                    rows.setdefault((f"{a} → {b}", label, f"{x:{f}}", f"{y:{f}}"), []).append(n)
    return [[s, ", ".join(names), label, x, y] for (s, label, x, y), names in rows.items()]


def provenance_rows(prov):
    """One row per parameter, with its values across equipment and revisions."""
    fixed = [["Spaces, areas, equipment inventory, system membership", "As published",
              SOURCE["original"], "`northbridge_data_hall.ifc`"]]
    unit = {"LineKV": "kV", "RatedKVA": "kVA", "SecondaryKV": "kV", "KW": "kW", "Rpct": "%",
            "Xpct": "%", "FaultMVA": "MVA"}

    def order(x):
        try:
            return (0, float(x))
        except ValueError:
            return (1, 0.0)
    rows = []
    for key in CONFIG["provenance"]:
        d = prov.filter(pl.col("parameter") == key)
        if d.is_empty():
            continue
        if key == "RoomGuid":
            values = "One per load"
        elif key == "supply":
            values = "Board → transformer → load"
        else:
            values = " or ".join(number(x) for x in sorted(d["value"].unique(), key=order))
            values += f" {unit.get(key, '')}".rstrip()
        rows.append([f"`{key}`", values, " and ".join(SOURCE[s] for s in sorted(set(d["source"]))),
                     d["basis"][0]])
    a = CONFIG["assumed"]
    rows += [["Frequency", f"{a['frequency_hz']} Hz", SOURCE["assumption"], "Not in the IFC"],
             ["Transformer connection", "Delta to grounded wye", SOURCE["assumption"],
              "Not in the IFC"],
             ["Switchboard rating", f"{spread(d['board_ka'] for d in CONFIG['designs'])} kA",
              SOURCE["assumption"], "Illustrative; not in the IFC"]]
    return fixed + sorted(rows, key=lambda r: r[2])


def bim_notes(source, findings):
    owners = source["connections"]
    n = source["counts"]["IfcRelConnectsPorts"]
    out = []
    if "Power" not in owners:
        out.append(f"**None of the published model's {n} port connections is electrical.** "
                   + say.join(f"{c} belong to {s}" for s, c in owners.items())
                   + ". Reading them as wiring would give a false network.")
    if any(f["item"] == "Spaces" and "gross building" in f["message"] for f in findings):
        out.append("**The modeled spaces are not the data halls.** Together they cover the whole "
                   "building footprint. The published program gives the halls "
                   f"{CONFIG['program']['data_hall_sf']:,} sf.")
    return out


def title(changes, moved):
    """Name the finding when the results show it; otherwise stay neutral."""
    first = [c for c in changes if c["step"] == "A-B"]
    if (moved and moved["cleared"].get("thermal") and moved["added"].get("fault")
            and {c["field"] for c in first} == {"RatedKVA"}):
        return "When a transformer upgrade creates a fault-duty problem"
    return f"Electrical design review of revisions {say.join(REVISIONS)}"


def draw(n, ready, function, *args):
    """Draw a figure and return its markdown, or delete the old one and say why."""
    if ready:
        function(*args)
        return f"![Figure {n}](figures/{FIGURE[n]})"
    (FIGURES / FIGURE[n]).unlink(missing_ok=True)
    return f"*Figure {n} is not drawn: the revisions it needs are INDETERMINATE.*"


def main():
    inv = json.loads((RESULTS / "inventory.json").read_text())
    if inv.get("inputs") != fingerprint():
        raise SystemExit("cases.toml or a model changed since the last study: run src/run_study.py")
    df = pl.read_csv(RESULTS / "loading.csv", infer_schema_length=None)
    changes = pl.read_csv(RESULTS / "changes.csv", infer_schema=False).to_dicts()
    findings = pl.read_csv(RESULTS / "findings.csv", infer_schema=False).to_dicts()
    designs = pl.read_csv(RESULTS / "designs.csv", infer_schema_length=None).to_dicts()
    prov = pl.read_csv(RESULTS / "provenance.csv", infer_schema=False)
    revit = pl.read_csv(RESULTS / "revit_summary.csv").to_dicts()
    panels = pl.read_csv(RESULTS / "revit_panels.csv").to_dicts()
    nets = {k: read(MODELS[k]) for k in REVISIONS}
    rows = df.to_dicts()
    rev = {k: {r["transformer"]: r for r in rows if r["revision"] == k} for k in REVISIONS}
    by_name = {d["design"]: d for d in designs}
    sens, lim = CONFIG["sensitivity"], CONFIG["limits"]
    tol = sens["impedance_tol_pct"]

    # The headline is the first step. The screen is the rating assumed for its new revision.
    board = by_name["B"]["board_ka"]
    moved = say.step(rev["A"], rev["B"], board)
    head = say.headline("A", "B", moved, board)
    source_mva = {k: n.of("board")[0].props["FaultMVA"] for k, n in nets.items() if not n.blocking}
    good = [d for d in designs if d["outcome"] == PASS]

    where, grouped = {}, {}
    for f in findings:
        key = (f["severity"], f["item"], f["message"])
        where.setdefault(key, []).append({"source": "Published"}.get(f["model"], f["model"]))
    for c in changes:
        key = (c["step"], c["field"] or c["change"], c["old"], c["new"])
        grouped.setdefault(key, []).append(c)
    src = inv["models"]["source"]
    cur = inv["models"]["A"]
    sources = Counter(prov["source"])
    matched = sum(abs(p["difference_va"]) <= 1 for p in panels)

    def screen(d, k):
        text = mark(d[k])
        return f"{text}, {d[f'{k}_fails']} of {d['transformers']}" if d[k] == FAIL else text

    def tradeoff(label, key, f):
        return [label, *(show(d[key], f) for d in designs)]

    v = {
        "title": title(changes, moved), "headline": head,
        "movement": say.movement([c for c in changes if c["step"] == "A-B"], rev["A"], rev["B"],
                                 board),
        "bullets:summary": bullets([say.existing("A", moved, rev["A"], board),
                                    say.passing(designs)]),
        "recommendation": say.recommendation(designs),
        "bullets:designs": bullets(
            [say.design_note(d, designs, source_mva.get(d["revision"]), tol) for d in designs]
            + [say.cost(by_name["B"], by_name["C"], sens["min_source_mva"])]),
        "bullets:results": bullets(say.current_note(rows, lim)
                                   or ["No revision was solved, so there are no results."]),
        "bullets:bim": bullets(bim_notes(src, findings)),
        "bullets:revit": bullets(say.revit_notes(revit, panels)),
        "board": f"{board:g}", "n_prov": prov.height, "n_original": sources["original"],
        "n_original_text": sources["original"] or "No",
        "original_line": "**No electrical parameter comes from the original BIM.**"
        if not sources["original"] else f"{sources['original']} come from the original BIM.",
        "whole_file": "; ".join(
            f"from {s.replace('-', ' to ')}, {len(x['edited'])} of {x['compared']:,} products edited, "
            f"{x['added']} added, {x['removed']} removed" for s, x in inv["steps"].items()) + ".",
        "converged": f"{sum(bool(x) and all(r['solved'] for r in x.values()) for x in rev.values())}"
                     f" of {len(rev)}",
        "utility": f"{spread(props(nets, 'board', 'LineKV')) or '—'} kV, "
                   f"{spread(source_mva.values()) or '—'} MVA, "
                   f"X/R = {spread(props(nets, 'board', 'SourceXR')) or '—'}",
        "connection": "Delta to grounded wye",
        "impedances": "; ".join(f"{k}: {transformers(n)}" for k, n in nets.items()),
        "loads": f"{spread(x / 1e3 for x in props(nets, 'load', 'KW')) or '—'} MW each, "
                 f"{spread(props(nets, 'load', 'PF')) or '—'} power factor",
        "lim_loading": f"{lim['loading_pct']:g}", "lim_current": f"{lim['current_pct']:g}",
        "vmin_lim": f"{lim['vmin_pu']:.2f}", "vmax_lim": f"{lim['vmax_pu']:.2f}",
        "pass_title": f"{say.count(len(good), 'design')} pass{'es' if len(good) == 1 else ''} every "
                      "screen",
        "pass_note": " ".join(
            f"<b>{d['design']}:</b> {say.lower_first(say.tolerance(d, tol))}" for d in good)
            + " Motor contribution is not modeled.",
        "src_conn": src["counts"]["IfcRelConnectsPorts"],
        "revit_line": f"In two public Revit exports, the software rebuilt {len(panels)} panels from "
                      f"circuit data. {matched} match Revit's own load totals within 1 VA. Neither "
                      "model held enough data to solve.",
        "ifcopenshell": version("ifcopenshell"), "dss_python": version("dss-python"),
        "table:designs": table(
            ["Design", "Transformers", "Board rating", "Worst loading", "Worst current",
             "Worst fault current", "Loading", "Current", "Voltage", "Fault duty", "Outcome"],
            [[f"**{d['design']}** {d['label']}", transformers(nets[d["revision"]]),
              f"{d['board_ka']:g} kA*", show(d["max_loading_pct"], ".1f", " %"),
              show(d["max_current_pct"], ".1f", " %"), show(d["max_fault_ka"], ".1f", " kA"),
              *(screen(d, k) for k in ("loading", "current", "voltage", "fault_duty")),
              mark(d["outcome"])] for d in designs])
        + "\n\n\\* Illustrative. Values are the worst of the transformers; counts are transformers that "
          "fail.",
        "table:tradeoffs": table(["Check", *(d["design"] for d in designs)], [
            tradeoff("Fault current with impedance at low tolerance, kA", "low_z_fault_ka", ".1f"),
            ["Fault duty at low tolerance", *(mark(d["fault_duty_low_z"]) for d in designs)],
            ["Utility strength at which the board rating is reached, MVA",
             *("—" if d["outcome"] == INDETERMINATE else "Never" if d["source_limit_mva"] is None
               else f"{d['source_limit_mva']:,.0f}" for d in designs)],
            tradeoff("Smallest impedance that passes at nominal, %", "smallest_z_pct", ".1f"),
            tradeoff("Lowest 480 V bus, pu", "min_v_pu", ".3f"),
            tradeoff("Transformer losses, kW", "loss_kw", ".1f"),
            tradeoff("Transformer reactive losses, kvar", "loss_kvar", ".0f"),
            tradeoff("Minimum fault current, × transformer rated", "min_fault_x_rated", ".1f")]),
        "table:changes": table(
            ["Step", "Items", "Property", "From", "To", "GlobalId"],
            [[s.replace("-", " → "), ", ".join(sorted(c["item"] for c in cs)), f, number(x),
              number(y), "<br>".join(f"`{c['guid']}`" for c in sorted(cs, key=lambda c: c["item"]))]
             for (s, f, x, y), cs in grouped.items()]),
        "table:impact": table(["Step", "Affected", "Result", "From", "To"], impact_rows(rev)),
        "table:loading": table(
            ["Revision", "Unit", "Rated kVA", "Output kVA", "Loading, %", "Current, %",
             "Voltage, pu", "Fault, kA", "Loading", "Current", "Voltage"],
            [[r["revision"], r["transformer"], f"{r['rated_kva']:,.0f}",
              f"{r['output_kva']:,.0f}", f"{r['loading_pct']:.1f}", f"{r['current_pct']:.1f}",
              f"{r['v_min_pu']:.3f}", show(r["fault_ka"], ".1f"), mark(r["loading"]),
              mark(r["current"]), mark(r["voltage"])] for r in rows]
            + [[k, "All", *["—"] * 6, *[mark(INDETERMINATE)] * 3] for k in REVISIONS if not rev[k]]),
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
             ["Power flow", *(mark(INDETERMINATE) if r["blocking"] else "Solvable"
                              for r in revit)]]),
        "rows:inventory": "\n".join(f"| `{c}` | {n} | {cur['counts'][c]} |"
                                    for c, n in src["counts"].items()),
    }

    first = next((k for k in REVISIONS if rev[k]), None)
    hot = [n for n, r in rev[first].items() if say.thermal(r) == FAIL] if first else []
    over = sum((r["fault_ka"] or 0) > board for r in rev[first].values()) if first else 0
    v["figure:1"] = draw(
        1, first, draw_oneline, nets.get(first), rev.get(first), board,
        f"Figure 1. Revision {first}: {say.count(len(hot), 'overloaded transformer').lower()}, "
        f"{say.count(over, 'bus').lower().replace('buss', 'buses')} above {board:g} kA")
    names = {d["revision"]: d["label"] for d in reversed(designs)}
    v["figure:2"] = draw(2, first, by_revision, df, board, names,
                         "Loading and fault current by revision")
    v["figure:3"] = draw(3, any(d["revision"] in ("B", "C") and d["outcome"] != INDETERMINATE
                                and d["board_ka"] == board for d in designs),
                         source_strength, nets, designs, board)
    (REPO / "report.md").write_text(fill((REPO / "report.template.md").read_text(), v))
    print("report.md")
    render(fill, v, nets["B"], rev, designs, changes, sources,
           photograph="--no-png" not in sys.argv)


if __name__ == "__main__":
    main()
