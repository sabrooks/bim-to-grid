"""Read the electrical network out of an IFC file and report everything wrong with it.

Only relationships are used: system membership, the Study_Electrical property set and port
connections. Nothing is inferred from names, order or position.
"""

import math
import tomllib
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import ifcopenshell
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.system import (
    get_connected_port,
    get_element_systems,
    get_port_element,
    get_ports,
)

REPO = Path(__file__).resolve().parents[1]
CONFIG = tomllib.loads((REPO / "cases.toml").read_text())
PSET = "Study_Electrical"
SF_PER_M2 = 10.7639

KINDS = {"IfcElectricDistributionBoard": "board", "IfcTransformer": "transformer",
         "IfcElectricAppliance": "load"}
REQUIRED = {"board": ("LineKV", "FaultMVA", "SourceXR"),
            "transformer": ("RatedKVA", "SecondaryKV", "Rpct", "Xpct"),
            "load": ("KW", "PF")}
FED_FROM = {"board": None, "transformer": "board", "load": "transformer"}


@dataclass
class Item:
    guid: str
    name: str
    kind: str
    props: dict
    parent: str | None = None       # GlobalId of the equipment that feeds this one
    space: str | None = None        # GlobalId of the IfcSpace a load serves


@dataclass
class Finding:
    severity: str                   # "blocking" stops the solve, "review" does not
    check: str
    item: str
    message: str


@dataclass
class Network:
    file: str
    inventory: dict = field(default_factory=dict)
    items: dict[str, Item] = field(default_factory=dict)
    spaces: dict[str, str] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)

    @property
    def blocking(self):
        return [f for f in self.findings if f.severity == "blocking"]

    def of(self, kind):
        return sorted((x for x in self.items.values() if x.kind == kind), key=lambda x: x.name)

    def fed_by(self, guid):
        return sorted((x for x in self.items.values() if x.parent == guid), key=lambda x: x.name)


def by_type(m, ifc_class):
    """Like m.by_type, but empty when the file's schema has no such class (IFC2x3)."""
    try:
        return m.by_type(ifc_class)
    except RuntimeError:
        return ()


def power_systems(m):
    return [s for s in by_type(m, "IfcDistributionSystem")
            if s.Name == "Power" and s.PredefinedType == "ELECTRICAL"]


def inventory(m) -> dict:
    """What the file holds, including which systems own its port connections."""
    owners = Counter()
    for rel in m.by_type("IfcRelConnectsPorts"):
        element = get_port_element(rel.RelatingPort)
        systems = get_element_systems(element) if element else []
        owners[systems[0].Name if systems else "none"] += 1
    counts = {c: len(by_type(m, c)) for c in (
        "IfcSpace", "IfcDistributionSystem", "IfcDistributionPort", "IfcRelConnectsPorts",
        "IfcCableCarrierSegment", "IfcTransformer", "IfcElectricDistributionBoard",
        "IfcElectricAppliance")}
    return {"schema": m.schema, "counts": counts, "connections": dict(owners)}


def read(path) -> Network:
    """Extract the network. Problems are collected, not raised, so one pass lists them all."""
    m = ifcopenshell.open(str(path))
    net = Network(Path(path).name, inventory(m))
    net.spaces = {s.GlobalId: s.LongName or s.Name for s in m.by_type("IfcSpace")}

    def flag(severity, check, item, message):
        net.findings.append(Finding(severity, check, item, message))

    members = {x for s in power_systems(m) for r in s.IsGroupedBy for x in r.RelatedObjects}
    elements = {}
    for e in sorted(members, key=lambda e: e.id()):
        props = get_pset(e, PSET)
        kind = KINDS.get(e.is_a())
        if props is None or kind is None:
            severity = "blocking" if kind else "review"
            flag(severity, "properties", e.Name or e.GlobalId,
                 f"{e.is_a()} in the Power system " + (f"has no {PSET} data" if props is None
                                                       else "is not a supported type"))
            continue
        props = {k: v for k, v in props.items() if k != "id"}
        elements[e.GlobalId] = e
        net.items[e.GlobalId] = Item(e.GlobalId, e.Name or "", kind, props,
                                     space=props.get("RoomGuid"))
    if not net.items:
        flag("blocking", "network", net.file, "No electrical network: the Power system holds no "
             "board, transformer or load with study data")
        return net

    _check_properties(net, flag)
    _trace_ports(net, elements, flag)
    _check_paths(net, flag)
    _check_spaces(net, m, flag)
    if any(e.ObjectPlacement is None for e in elements.values()):
        n = sum(e.ObjectPlacement is None for e in elements.values())
        flag("review", "geometry", "Power system",
             f"{n} of {len(elements)} items have no position, so cable lengths cannot be derived")
    flag("review", "ratings", "480 V buses", "No switchboard or short-circuit rating in the model, "
         "so available fault current cannot be judged")
    return net


def _check_properties(net, flag):
    names = Counter(x.name.lower() for x in net.items.values())     # OpenDSS ignores case
    for x in net.items.values():
        if not (x.name.isascii() and x.name.isalnum()):
            flag("blocking", "name", x.name or x.guid, "Name must be letters and digits only")
        if names[x.name.lower()] > 1:
            flag("blocking", "name", x.name, "Name is used more than once")
        for key in REQUIRED[x.kind]:
            v = x.props.get(key)
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
            if not ok or v <= 0 or (key == "PF" and v > 1):
                flag("blocking", "properties", x.name,
                     f"{key} is " + ("missing" if v is None else f"invalid: {v}"))


def _trace_ports(net, elements, flag):
    for guid, element in elements.items():
        name = net.items[guid].name
        for port in get_ports(element):
            other = get_connected_port(port)
            if other is None:
                flag("blocking", "connectivity", name,
                     f"Open {(port.FlowDirection or 'undirected').lower()} port")
                continue
            if port.FlowDirection == "SINK" and other.FlowDirection == "SOURCE":
                continue            # traced from the other end
            if port.FlowDirection != "SOURCE" or other.FlowDirection != "SINK":
                flag("blocking", "connectivity", name, "Connection does not run source to sink")
                continue
            fed = get_port_element(other)
            child = net.items.get(fed.GlobalId) if fed else None
            if child is None:
                flag("blocking", "connectivity", name, "Feeds something outside the network")
            elif child.parent:
                flag("blocking", "connectivity", child.name, "Has more than one supply")
            else:
                child.parent = guid


def _check_paths(net, flag):
    boards = net.of("board")
    if len(boards) != 1:
        flag("blocking", "connectivity", net.file, f"Expected one source board, found {len(boards)}")
    for x in net.items.values():
        want = FED_FROM[x.kind]
        parent = net.items.get(x.parent)
        if want is None and parent:
            flag("blocking", "connectivity", x.name, f"Source board is fed from {parent.name}")
        elif want and parent is None:
            flag("blocking", "connectivity", x.name, f"No supply: expected a {want} upstream")
        elif want and parent.kind != want:
            flag("blocking", "connectivity", x.name,
                 f"Fed from {parent.name}, a {parent.kind}; expected a {want}")
        if x.kind != "load" and not net.fed_by(x.guid):
            flag("review", "connectivity", x.name, "Feeds nothing")


def _check_spaces(net, m, flag):
    """Compare loads with the building's spaces and with the published program."""
    prog = CONFIG["program"]
    served = Counter(x.space for x in net.of("load"))
    for x in net.of("load"):
        if x.space not in net.spaces:
            flag("blocking", "space", x.name, "RoomGuid does not match an IfcSpace in this file")
    for guid, name in net.spaces.items():
        if served[guid] != 1:
            flag("review", "space", name, f"Served by {served[guid]} loads, expected 1")
    if len(net.spaces) != prog["halls"]:
        flag("review", "program", net.file,
             f"{len(net.spaces)} spaces against {prog['halls']} data halls in the program")
    for x in net.of("load"):
        kw = x.props.get("KW")
        if isinstance(kw, (int, float)) and abs(kw / 1e3 - prog["hall_mw"]) > 1e-6:
            flag("review", "program", x.name,
                 f"{kw / 1e3:g} MW against {prog['hall_mw']:g} MW per hall in the program")
    area = sum((get_pset(s, "Qto_SpaceBaseQuantities") or {}).get("NetFloorArea") or 0
               for s in m.by_type("IfcSpace")) * SF_PER_M2
    hall = prog["data_hall_sf"]
    if abs(area - hall) > hall * prog["area_tol_pct"] / 100:
        whole = abs(area - prog["gross_sf"]) <= prog["gross_sf"] * prog["area_tol_pct"] / 100
        flag("review", "program", "Spaces",
             f"Spaces total {area:,.0f} sf against {hall:,} sf of data hall in the program"
             + ("; they match the gross building, so each is a quarter of the floor, not a hall"
                if whole else ""))
