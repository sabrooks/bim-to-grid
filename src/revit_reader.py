"""Rebuild a panel hierarchy from a Revit electrical export, and check it against Revit's totals.

Revit's IFC2x3 export has no electrical ports or circuits. Circuiting survives only as text in
property sets: each load names its Panel, and each panel names what it is Supplied From. Revit
also exports the connected load it calculated for every panel, which gives an answer to check
against that this project did not produce.

    uv run python src/revit_reader.py
"""

import re
from dataclasses import dataclass, field
from math import sqrt
from pathlib import Path
from statistics import median

import ifcopenshell
import polars as pl
from ifcopenshell.util.element import get_psets

from ifc_network import CONFIG, REPO, read

SF_PER_M2 = 1 / 0.3048**2           # Revit's internal unit of power is kg ft2/s3, not W


@dataclass
class Panel:
    name: str
    guid: str
    ifc_class: str
    supply: str
    volts: float
    revit_kva: float
    revit_amps: float
    loads: int = 0
    load_kva: float = 0.0           # loads connected directly to this panel
    total_kva: float = 0.0          # with everything downstream


@dataclass
class RevitModel:
    file: str
    schema: str
    authoring: str
    unit_factor: float              # exported value / VA
    elements: int
    port_connections: int
    panels: dict[str, Panel] = field(default_factory=dict)
    unassigned: int = 0
    unassigned_kva: float = 0.0
    findings: list[str] = field(default_factory=list)


def line_volts(system: str) -> float:
    """Line-to-line volts from a name such as 'Distribution System: 120/208 Wye'."""
    return max((float(v) for v in re.findall(r"\d+", system or "")), default=0.0)


def read_revit(path) -> RevitModel:
    m = ifcopenshell.open(str(path))
    panels, loads, factors = {}, [], []
    elements = m.by_type("IfcElement")
    findings = []
    for e in elements:
        ps = get_psets(e)
        schedule = ps.get("Electrical - Loads", {})
        if "Total Connected" not in schedule:
            # Equipment carries Apparent Load; receptacles carry Load.
            va = schedule.get("Apparent Load", ps.get("Electrical", {}).get("Load"))
            loads.append((schedule.get("Panel") or "", va or 0.0))
            continue
        circuit = ps.get("Electrical - Circuiting", {})
        name = ps.get("General", {}).get("Panel Name") or e.GlobalId
        if name in panels:
            findings.append(f"Panel name {name} is used more than once")
        p = Panel(name, e.GlobalId, e.is_a(), circuit.get("Supply From") or "",
                  line_volts(circuit.get("Distribution System")), schedule["Total Connected"],
                  schedule.get("Total Connected Current") or 0.0)
        panels[name] = p
        if p.revit_amps and p.volts:
            factors.append(p.revit_kva / (sqrt(3) * p.volts * p.revit_amps))

    # Amps are exported correctly, so VA = sqrt(3) V I reveals the unit of the exported power.
    factor = median(factors) if factors else 1.0
    if max(factors, default=1.0) - min(factors, default=1.0) > 1e-3 * factor:
        findings.append("Panels disagree on the unit of exported power")
    if abs(factor - 1) > 1e-3:
        note = ", the ft2/m2 factor" if abs(factor - SF_PER_M2) < 1e-3 else ""
        findings.append(f"Exported power is {factor:.3f} times the value in VA{note}")
    for p in panels.values():
        p.revit_kva /= factor * 1e3
    header = m.header.file_name
    model = RevitModel(Path(path).name, m.schema, header.preprocessor_version or "", factor,
                       len(elements), len(m.by_type("IfcRelConnectsPorts")), panels,
                       findings=findings)
    for name, va in loads:
        kva = va / factor / 1e3
        if name in panels:
            panels[name].loads += 1
            panels[name].load_kva += kva
        else:
            model.unassigned += 1
            model.unassigned_kva += kva

    def total(p, above=()):
        if p.name in above:
            raise ValueError(f"{model.file}: supply loop at {p.name}")
        return p.load_kva + sum(total(q, (*above, p.name))
                                for q in panels.values() if q.supply == p.name)
    for p in panels.values():
        p.total_kva = total(p)
        if p.supply and p.supply not in panels:
            findings.append(f"{p.name} is supplied from {p.supply}, which is not in the file")
    if model.unassigned:
        findings.append(f"{model.unassigned} elements name no panel ({model.unassigned_kva:.2f} kVA)")
    roots = [p.name for p in panels.values() if not p.supply]
    findings.append(f"No upstream supply for {', '.join(sorted(roots))}")
    return model


def depth(model: RevitModel) -> int:
    def level(p):
        return 1 + (level(model.panels[p.supply]) if p.supply in model.panels else 0)
    return max((level(p) for p in model.panels.values()), default=0)


def missing_for_study(path) -> list[str]:
    """Why the study cannot solve this file, using the same reader as the revisions."""
    return [f.message for f in read(path).blocking]


def main():
    panel_rows, summary = [], []
    for name, rel in CONFIG["independent"].items():
        x = read_revit(REPO / rel)
        panel_rows += [{"model": name} | vars(p) | {"difference_va": 1e3 * (
            p.total_kva - p.revit_kva)} for p in x.panels.values()]
        summary.append({
            "model": name, "file": x.file, "schema": x.schema, "authoring": x.authoring,
            "elements": x.elements, "port_connections": x.port_connections,
            "panels": len(x.panels), "levels": depth(x),
            "loads": sum(p.loads for p in x.panels.values()),
            "connected_kva": sum(p.total_kva for p in x.panels.values() if not p.supply),
            "unit_factor": x.unit_factor,
            "max_difference_va": max(abs(p.total_kva - p.revit_kva) * 1e3
                                     for p in x.panels.values()),
            "blocking": "; ".join(missing_for_study(REPO / rel)),
            "findings": "; ".join(x.findings)})
        print(f"{x.file}: {len(x.panels)} panels, largest difference from Revit "
              f"{summary[-1]['max_difference_va']:.3f} VA")
    out = REPO / "results"
    order = ["model", "name"]
    pl.DataFrame(panel_rows).sort(order).with_columns(pl.selectors.float().round(6)).write_csv(
        out / "revit_panels.csv")
    pl.DataFrame(summary).with_columns(pl.selectors.float().round(6)).write_csv(
        out / "revit_summary.csv")


if __name__ == "__main__":
    main()
