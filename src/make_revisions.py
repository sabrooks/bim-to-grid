"""Write the synthetic electrical revisions into copies of the published IFC file.
    uv run python src/make_revisions.py

This stands in for the electrical designer. Nothing downstream reads the [fixture] values: the
study sees only the IFC files. New GlobalIds are derived from a fixed namespace so a rebuild
gives the same files and the same equipment identity in every revision.
"""

import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid
from ifcopenshell.api import pset, root, system

from ifc_network import CONFIG, PSET, REPO, power_systems

NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, "bim-to-grid/fixture")


def build(out: dict[str, Path]):
    fx = CONFIG["fixture"]
    m = ifcopenshell.open(str(REPO / CONFIG["models"]["source"]))
    last_id = max(e.id() for e in m)
    power = power_systems(m)[0]

    def add(kind, name, **props):
        item = root.create_entity(m, ifc_class=kind, name=name)
        system.assign_system(m, products=[item], system=power)
        ps = pset.add_pset(m, product=item, name=PSET)
        pset.edit_pset(m, pset=ps, properties={"Origin": "Synthetic", **props})
        return item, ps

    def feed(upstream, downstream):
        p, q = (system.add_port(m, element=x) for x in (upstream, downstream))
        p.SystemType = q.SystemType = "ELECTRICAL"
        system.connect_port(m, port1=p, port2=q, direction="SOURCE")

    board, _ = add("IfcElectricDistributionBoard", "MV", **fx["board"])
    psets = {}
    for i, room in enumerate(sorted(m.by_type("IfcSpace"), key=lambda s: s.Name), start=1):
        tx, ps = add("IfcTransformer", f"T{i}", **fx["transformer"])
        psets[tx.Name] = ps
        load, _ = add("IfcElectricAppliance", f"IT{i}", RoomGuid=room.GlobalId, **fx["load"])
        feed(board, tx)
        feed(tx, load)

    new = sorted((e for e in m.by_type("IfcRoot") if e.id() > last_id), key=lambda e: e.id())
    for n, e in enumerate(new):
        e.GlobalId = ifcopenshell.guid.compress(uuid.uuid5(NAMESPACE, f"{e.is_a()}-{n}").hex)

    # IfcOpenShell writes these unordered lists in a different order on each run.
    for rel in (*m.by_type("IfcRelNests"), *power.IsGroupedBy):
        rel.RelatedObjects = sorted(rel.RelatedObjects, key=lambda e: e.id())

    for rev, path in out.items():
        for target, props in fx["edits"][rev].items():
            for ps in psets.values() if target == "*" else [psets[target]]:
                pset.edit_pset(m, pset=ps, properties=dict(props))   # the call empties it
        m.write(str(path))


if __name__ == "__main__":
    build({r: REPO / CONFIG["models"][r] for r in CONFIG["fixture"]["edits"]})
    print("revisions written")
