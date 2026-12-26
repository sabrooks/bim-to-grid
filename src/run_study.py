"""Check, translate and solve every IFC file, then compare the revisions.
    uv run python src/run_study.py
"""

import json
from itertools import pairwise

import polars as pl

from compare import compare, other_products
from export_psse import write_raw, write_workbook
from ifc_network import CONFIG, REPO, read
from options import evaluate
from powerflow import fault_ka, load_flow, write_dss
from provenance import trace

RESULTS = REPO / "results"
EXPORT = REPO / "model" / "export"
MODELS = {k: REPO / v for k, v in CONFIG["models"].items()}
REVISIONS = [k for k in MODELS if k != "source"]
STEPS = list(pairwise(REVISIONS))
FINDING_COLS = ["model", "severity", "check", "item", "message"]
CHANGE_COLS = ["step", "guid", "item", "kind", "change", "field", "old", "new"]


def main():
    RESULTS.mkdir(exist_ok=True)
    EXPORT.mkdir(exist_ok=True)
    nets = {k: read(p) for k, p in MODELS.items()}
    findings = [{"model": k} | vars(f) for k, n in nets.items() for f in n.findings]
    rows = []
    for k, net in nets.items():
        if net.blocking:
            print(f"{net.file}: not solved, {len(net.blocking)} blocking finding(s)")
            continue
        dss = MODELS[k].with_suffix(".dss")
        write_dss(net, dss)
        ka = fault_ka(net, dss)
        rows += [{"revision": k} | r | {"fault_ka": ka[r["transformer"]]}
                 for r in load_flow(net, dss)]
        print(f"{net.file}: solved, " + ", ".join(
            f"{r['transformer']} {r['loading_pct']:.1f} %" for r in rows if r["revision"] == k))
        write_raw(net, EXPORT / f"rev_{k}.raw")
        write_workbook(net, EXPORT / f"rev_{k}.xlsx")
    changes = [{"step": f"{a}-{b}"} | {c: None if r[c] is None else str(r[c])
                                       for c in CHANGE_COLS[1:]}
               for a, b in STEPS for r in compare(nets[a], nets[b])]

    pl.DataFrame(rows).with_columns(pl.selectors.float().round(6)).write_csv(
        RESULTS / "loading.csv")
    pl.DataFrame(findings, schema=dict.fromkeys(FINDING_COLS, pl.String)).write_csv(
        RESULTS / "findings.csv")
    pl.DataFrame(changes, schema=dict.fromkeys(CHANGE_COLS, pl.String)).write_csv(
        RESULTS / "changes.csv")
    (RESULTS / "inventory.json").write_text(json.dumps(
        {"models": {k: n.inventory for k, n in nets.items()},
         "steps": {f"{a}-{b}": other_products(MODELS[a], MODELS[b]) for a, b in STEPS}},
        indent=2) + "\n")
    pl.DataFrame(evaluate(nets, rows)).with_columns(pl.selectors.float().round(6)).write_csv(
        RESULTS / "designs.csv")
    pl.DataFrame([r for k in REVISIONS for r in trace(k, nets[k], nets["source"])]).write_csv(
        RESULTS / "provenance.csv")
    for a, b in STEPS:
        print(f"{a} to {b}: {sum(c['step'] == f'{a}-{b}' for c in changes)} electrical change(s)")


if __name__ == "__main__":
    main()
