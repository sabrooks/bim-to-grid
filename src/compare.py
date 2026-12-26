"""Find what changed between two IFC revisions, matching items by GlobalId."""

import ifcopenshell
from ifcopenshell.util.element import get_psets

from ifc_network import Network


def compare(old: Network, new: Network) -> list[dict]:
    """Electrical changes: items added or removed, renamed, re-fed, or with edited properties."""
    def name(net, guid):
        x = net.items.get(guid)
        return x.name if x else None

    rows = []

    def add(guid, change, field, a, b):
        x = new.items.get(guid) or old.items[guid]
        rows.append({"guid": guid, "item": x.name, "kind": x.kind, "change": change,
                     "field": field, "old": a, "new": b})

    for guid in sorted(old.items.keys() | new.items.keys()):
        a, b = old.items.get(guid), new.items.get(guid)
        if a is None or b is None:
            add(guid, "added" if a is None else "removed", None, None, None)
            continue
        if a.name != b.name:
            add(guid, "renamed", "Name", a.name, b.name)
        if a.parent != b.parent:
            add(guid, "re-fed", "supply", name(old, a.parent), name(new, b.parent))
        for key in sorted(a.props.keys() | b.props.keys()):
            if a.props.get(key) != b.props.get(key):
                add(guid, "property", key, a.props.get(key), b.props.get(key))
    return rows


def other_products(old_path, new_path) -> dict:
    """Added, removed and edited products across the whole file, by GlobalId. An edit is a
    different name or property value; geometry is not compared."""
    def snapshot(path):
        m = ifcopenshell.open(str(path))
        return {e.GlobalId: (e.is_a(), e.Name, {
            name: {k: v for k, v in ps.items() if k != "id"}
            for name, ps in get_psets(e).items()}) for e in m.by_type("IfcProduct")}

    a, b = snapshot(old_path), snapshot(new_path)
    both = a.keys() & b.keys()
    return {"compared": len(both), "added": len(b.keys() - a.keys()),
            "removed": len(a.keys() - b.keys()), "edited": sorted(g for g in both if a[g] != b[g])}
