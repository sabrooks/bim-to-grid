"""Revision C, the design comparison and parameter sources."""

from math import hypot, inf

import pytest

from compare import compare
from ifc_network import CONFIG, REPO, read
from options import evaluate, fault_ka, smallest_z_pct, source_limit_mva
from powerflow import fault_ka as dss_fault_ka
from powerflow import load_flow, write_dss
from provenance import trace


@pytest.fixture(scope="module")
def nets():
    return {k: read(REPO / v) for k, v in CONFIG["models"].items()}


@pytest.fixture(scope="module")
def designs(nets, tmp_path_factory):
    rows = []
    for k in "ABC":
        path = tmp_path_factory.mktemp(k) / "m.dss"
        write_dss(nets[k], path)
        ka = dss_fault_ka(nets[k], path)
        rows += [{"revision": k} | r | {"fault_ka": ka[r["transformer"]]}
                 for r in load_flow(nets[k], path)]
        for tx in nets[k].of("transformer"):
            assert fault_ka(tx.props, 350, 10) == pytest.approx(ka[tx.name], rel=1e-4)
    return {d["design"]: d for d in evaluate(nets, rows)}


def test_revision_c_changes_only_impedance_on_all_four(nets):
    rows = compare(nets["B"], nets["C"])
    assert {(r["item"], r["field"]) for r in rows} == {(f"T{i}", "Xpct") for i in range(1, 5)}
    for tx in nets["C"].of("transformer"):
        assert hypot(tx.props["Rpct"], tx.props["Xpct"]) == pytest.approx(7.0, abs=1e-4)


def test_design_screens(designs):
    state = {n: (d["loading_fails"], d["fault_duty_fails"], d["outcome"]) for n, d in designs.items()}
    assert state == {"A": (1, 3, "FAIL"), "B": (0, 4, "FAIL"), "B+": (0, 0, "PASS"),
                     "C": (0, 0, "PASS")}
    assert designs["B"]["max_fault_ka"] == pytest.approx(70.0, abs=0.05)
    assert designs["C"]["max_fault_ka"] == pytest.approx(59.1, abs=0.05)


def test_limits_sit_exactly_on_the_board_rating(nets, designs):
    tx = nets["C"].of("transformer")[0].props
    assert fault_ka(tx, designs["C"]["source_limit_mva"], 10) == pytest.approx(65)
    z = smallest_z_pct(tx, 350, 10, 65)
    x = (z**2 - tx["Rpct"] ** 2) ** 0.5
    assert fault_ka(tx | {"Xpct": x}, 350, 10) == pytest.approx(65)
    b = nets["B"].of("transformer")[0].props
    assert source_limit_mva(b, 10, 100) is None and fault_ka(b, inf, 10) < 100


def test_every_parameter_has_a_source(nets):
    for k in "ABC":
        rows = trace(k, nets[k], nets["source"])
        assert {r["source"] for r in rows} == {"enrichment", "assumption"}
        assert len(rows) == 3 + 4 * 5 + 4 * 4


def test_undeclared_parameter_is_an_error(nets):
    net = read(REPO / CONFIG["models"]["A"])
    net.of("transformer")[0].props["Mystery"] = 1.0
    with pytest.raises(ValueError, match="T1.Mystery has no source"):
        trace("A", net, nets["source"])


def test_value_found_in_the_published_file_counts_as_original(nets):
    assert {r["source"] for r in trace("A", nets["A"], nets["A"]) if r["parameter"] != "supply"} == {
        "original"}
