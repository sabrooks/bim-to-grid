"""Check, translate and solve every IFC file, then compare the revisions.
    uv run python src/run_study.py
"""

import json

import polars as pl

from compare import compare, other_products
from ifc_network import CONFIG, REPO, read
from powerflow import fault_ka, load_flow, write_dss

RESULTS = REPO / "results"
MODELS = {k: REPO / v for k, v in CONFIG["models"].items()}
FINDING_COLS = ["model", "severity", "check", "item", "message"]
CHANGE_COLS = ["guid", "item", "kind", "change", "field", "old", "new"]


def main():
    RESULTS.mkdir(exist_ok=True)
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
    changes = [{c: None if r[c] is None else str(r[c]) for c in CHANGE_COLS}
               for r in compare(nets["A"], nets["B"])]

    pl.DataFrame(rows).with_columns(pl.selectors.float().round(6)).write_csv(
        RESULTS / "loading.csv")
    pl.DataFrame(findings, schema=dict.fromkeys(FINDING_COLS, pl.String)).write_csv(
        RESULTS / "findings.csv")
    pl.DataFrame(changes, schema=dict.fromkeys(CHANGE_COLS, pl.String)).write_csv(
        RESULTS / "changes.csv")
    (RESULTS / "inventory.json").write_text(json.dumps(
        {"models": {k: n.inventory for k, n in nets.items()},
         "A_to_B": other_products(MODELS["A"], MODELS["B"])}, indent=2) + "\n")
    print(f"{len(changes)} electrical change(s) from A to B")


if __name__ == "__main__":
    main()
