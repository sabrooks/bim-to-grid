"""Check, translate and solve every IFC file, then compare the revisions and designs.
    uv run python src/run_study.py

A revision that cannot be solved is INDETERMINATE. Its earlier OpenDSS model and exports are
deleted, so nothing on disk describes a model that no longer exists.
"""

import hashlib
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
S, F, B = pl.String, pl.Float64, pl.Boolean
LOADING = {"revision": S, "transformer": S, "guid": S, "space": S, "rated_kva": F, "demand_kw": F,
           "served_kw": F, "output_kva": F, "loading_pct": F, "current_pct": F, "amps": F,
           "v_min_pu": F, "loss_kw": F, "loss_kvar": F, "solved": B, "loading": S, "current": S,
           "voltage": S, "result": S, "fault_ka": F}
FINDING_COLS = ["model", "severity", "check", "item", "message"]
CHANGE_COLS = ["step", "guid", "item", "kind", "change", "field", "old", "new"]
TRACE_COLS = ["revision", "item", "guid", "parameter", "value", "source", "basis", "stored_in"]


def fingerprint() -> str:
    """Identifies the inputs, so a report is never built from results of different inputs."""
    h = hashlib.sha256()
    for path in (REPO / "cases.toml", *MODELS.values()):
        h.update(path.read_bytes())
    return h.hexdigest()


def outputs(k):
    return (MODELS[k].with_suffix(".dss"), EXPORT / f"rev_{k}.raw", EXPORT / f"rev_{k}.xlsx")


def save(rows, name, schema=None):
    """Write a CSV. With a schema, an empty table still has its columns."""
    pl.DataFrame(rows, schema=schema, infer_schema_length=None).with_columns(
        pl.selectors.float().round(6)).write_csv(RESULTS / name)


def main():
    RESULTS.mkdir(exist_ok=True)
    EXPORT.mkdir(exist_ok=True)
    nets = {k: read(p) for k, p in MODELS.items()}
    findings = [{"model": k} | vars(f) for k, n in nets.items() for f in n.findings]
    rows = []
    for k, net in nets.items():
        dss, raw, workbook = outputs(k)
        for old in (dss, raw, workbook):
            old.unlink(missing_ok=True)
        if net.blocking:
            print(f"{net.file}: INDETERMINATE, {len(net.blocking)} blocking finding(s)")
            continue
        write_dss(net, dss)
        ka = fault_ka(net, dss)
        rows += [{"revision": k} | r | {"fault_ka": ka[r["transformer"]]}
                 for r in load_flow(net, dss)]
        write_raw(net, raw)
        write_workbook(net, workbook)
        print(f"{net.file}: solved, " + ", ".join(
            f"{r['transformer']} {r['loading_pct']:.1f} %" for r in rows if r["revision"] == k))
    changes = [{"step": f"{a}-{b}"} | {c: None if r[c] is None else str(r[c])
                                       for c in CHANGE_COLS[1:]}
               for a, b in STEPS for r in compare(nets[a], nets[b])]
    designs = evaluate(nets, rows)

    save(rows, "loading.csv", LOADING)
    save(findings, "findings.csv", dict.fromkeys(FINDING_COLS, S))
    save(changes, "changes.csv", dict.fromkeys(CHANGE_COLS, S))
    save(designs, "designs.csv")
    save([r for k in REVISIONS for r in trace(k, nets[k], nets["source"])], "provenance.csv",
         dict.fromkeys(TRACE_COLS, S))
    (RESULTS / "inventory.json").write_text(json.dumps(
        {"inputs": fingerprint(), "models": {k: n.inventory for k, n in nets.items()},
         "steps": {f"{a}-{b}": other_products(MODELS[a], MODELS[b]) for a, b in STEPS}},
        indent=2) + "\n")
    for a, b in STEPS:
        print(f"{a} to {b}: {sum(c['step'] == f'{a}-{b}' for c in changes)} electrical change(s)")
    for d in designs:
        print(f"Design {d['design']}: {d['outcome']}" + (f" ({d['reason']})" if d["reason"] else ""))


if __name__ == "__main__":
    main()
