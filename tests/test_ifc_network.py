"""Extraction, rejection of bad models, and change detection. Bad models are edits of revision A."""

import ifcopenshell
import pytest
from ifcopenshell.api import pset
from ifcopenshell.util.element import get_pset
from ifcopenshell.util.system import get_ports

from compare import compare, other_products
from ifc_network import PSET, REPO, read
from make_revisions import build
from powerflow import write_dss

SOURCE, A, B = (REPO / "model" / f for f in (
    "northbridge_data_hall.ifc", "rev_A.ifc", "rev_B.ifc"))


def item(m, name):
    return next(e for e in m.by_type("IfcDistributionElement")
                if e.Name == name and get_pset(e, PSET))


def port(e, direction):
    return next(p for p in get_ports(e) if p.FlowDirection == direction)


def set_prop(m, name, **props):
    pset.edit_pset(m, pset=m.by_id(get_pset(item(m, name), PSET)["id"]), properties=props)


@pytest.fixture
def edited(tmp_path):
    """Apply an edit to revision A and read the result back from disk."""
    def run(edit):
        m = ifcopenshell.open(str(A))
        edit(m)
        path = tmp_path / "edited.ifc"
        m.write(str(path))
        return read(path)
    return run


def test_network_comes_from_connections():
    net = read(A)
    assert not net.blocking
    board, = net.of("board")
    assert [t.name for t in net.fed_by(board.guid)] == ["T1", "T2", "T3", "T4"]
    for i, tx in enumerate(net.of("transformer"), start=1):
        load, = net.fed_by(tx.guid)
        assert load.name == f"IT{i}" and net.spaces[load.space] == f"Room 0{i}"


def test_published_model_has_no_network(tmp_path):
    net = read(SOURCE)
    assert [f.check for f in net.blocking] == ["network"]
    assert net.inventory["connections"] == {"HVAC Supply": 32, "Fire Protection": 32}
    with pytest.raises(ValueError, match="No electrical network"):
        write_dss(net, tmp_path / "x.dss")
    assert not (tmp_path / "x.dss").exists()


@pytest.mark.parametrize("name, props, message", [
    ("T1", {"Xpct": None}, "Xpct is missing"),
    ("T1", {"RatedKVA": -1.0}, "RatedKVA is invalid"),
    ("IT2", {"PF": 1.2}, "PF is invalid"),
    ("MV", {"FaultMVA": None}, "FaultMVA is missing"),
    ("IT3", {"RoomGuid": "nowhere"}, "RoomGuid does not match"),
])
def test_bad_properties_block(edited, name, props, message):
    net = edited(lambda m: set_prop(m, name, **props))
    assert any(f.item == name and message in f.message for f in net.blocking)


def test_all_problems_are_listed_at_once(edited):
    def edit(m):
        set_prop(m, "T1", Xpct=None)
        set_prop(m, "IT4", KW=None)
    assert {f.item for f in edited(edit).blocking} == {"T1", "IT4"}


def test_disconnected_load_blocks(edited):
    net = edited(lambda m: m.remove(port(item(m, "T1"), "SOURCE").ConnectedTo[0]))
    assert {(f.item, f.message.split(":")[0]) for f in net.blocking} == {
        ("T1", "Open source port"), ("IT1", "Open sink port"), ("IT1", "No supply")}


def test_duplicate_name_blocks(edited):
    net = edited(lambda m: setattr(item(m, "T2"), "Name", "t1"))
    assert any("more than once" in f.message for f in net.blocking)


def test_load_change_against_program_is_flagged(edited):
    net = edited(lambda m: set_prop(m, "IT1", KW=3500.0))
    assert not net.blocking
    assert any(f.item == "IT1" and f.check == "program" for f in net.findings)


def test_revision_change_is_one_property():
    row, = compare(read(A), read(B))
    assert (row["item"], row["field"], row["old"], row["new"]) == ("T1", "RatedKVA", 3000, 4000)
    rest = other_products(A, B)
    assert rest["edited"] == [row["guid"]] and rest["added"] == rest["removed"] == 0


def test_compare_finds_rename_and_swapped_feeds(edited):
    def edit(m):
        item(m, "T4").Name = "T4X"
        p1, p2 = (port(item(m, t), "SOURCE").ConnectedTo[0] for t in ("T1", "T2"))
        p1.RelatedPort, p2.RelatedPort = p2.RelatedPort, p1.RelatedPort
    found = {(r["item"], r["change"], r["old"], r["new"]) for r in compare(read(A), edited(edit))}
    assert found == {("T4X", "renamed", "T4", "T4X"), ("IT1", "re-fed", "T1", "T2"),
                     ("IT2", "re-fed", "T2", "T1")}


def test_compare_finds_removed_and_added(edited):
    net = edited(lambda m: m.remove(item(m, "IT4")))

    def changes(a, b):
        return {(r["item"], r["change"]) for r in compare(a, b)}

    assert ("IT4", "removed") in changes(read(A), net)
    assert ("IT4", "added") in changes(net, read(A))


def test_rebuild_reproduces_the_committed_revisions(tmp_path):
    build({r: tmp_path / f"{r}.ifc" for r in "ABC"})
    for r in "ABC":
        committed = REPO / "model" / f"rev_{r}.ifc"
        assert (tmp_path / f"{r}.ifc").read_bytes() == committed.read_bytes()
