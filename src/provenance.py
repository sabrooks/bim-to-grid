"""Record where every electrical parameter came from.

"original" is established by looking: the equipment must exist in the published file. The other
two classes are declared in cases.toml, and a parameter with no declared source is an error.
"""

from ifc_network import CONFIG, Network

SOURCES = CONFIG["provenance"]


def trace(revision: str, net: Network, published: Network) -> list[dict]:
    rows = []
    for x in sorted(net.items.values(), key=lambda x: (x.kind, x.name)):
        props = {k: v for k, v in x.props.items() if k != "Origin"}
        if x.parent:
            props["supply"] = net.items[x.parent].name
        for key, value in props.items():
            if x.guid in published.items and published.items[x.guid].props.get(key) == value:
                source, basis = "original", published.file
            elif key in SOURCES:
                source, basis = SOURCES[key]
            else:
                raise ValueError(f"{x.name}.{key} has no source in cases.toml [provenance]")
            rows.append({"revision": revision, "item": x.name, "guid": x.guid, "parameter": key,
                         "value": str(value), "source": source, "basis": basis,
                         "stored_in": net.file})
    return rows
