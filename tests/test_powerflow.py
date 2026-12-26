"""Loading, voltage and fault current against the brief and independent hand calculations."""

from cmath import rect
from math import atan, sqrt

import pytest

from ifc_network import REPO, read
from powerflow import fault_ka, load_flow, write_dss


@pytest.fixture(scope="module", params=["A", "B"])
def solved(request, tmp_path_factory):
    net = read(REPO / "model" / f"rev_{request.param}.ifc")
    path = tmp_path_factory.mktemp("dss dir") / "m.dss"
    write_dss(net, path)
    return request.param, net, path, load_flow(net, path)


def test_loading_matches_brief(solved):
    rev, _, _, rows = solved
    want = {"A": [102.0, 76.5, 76.5, 76.5], "B": [76.5] * 4}[rev]
    assert [round(r["loading_pct"], 1) for r in rows] == want
    assert [r["result"] for r in rows] == ["overload" if w > 100 else "pass" for w in want]


def test_load_is_served(solved):
    for r in solved[3]:
        assert r["converged"] and r["served_kw"] == pytest.approx(3000, abs=1e-3)
        assert r["output_kva"] == pytest.approx(3000 / 0.98, abs=1e-3)


def test_fault_current_matches_hand_calculation(solved):
    _, net, path, _ = solved
    ka = fault_ka(net, path)
    for tx in net.of("transformer"):
        mva = tx.props["RatedKVA"] / 1e3
        z = rect(mva / 350, atan(10)) + (0.006 + 0.057j)
        assert ka[tx.name] == pytest.approx(mva / (sqrt(3) * 0.48) / abs(z), rel=1e-4)


def test_voltage_matches_two_bus_solution(tmp_path):
    """One 3 MVA branch alone behind the utility, on a 3 MVA base."""
    net = read(REPO / "model" / "rev_A.ifc")
    keep = net.of("transformer")[0]
    branch = {keep.guid, net.of("board")[0].guid, *(x.guid for x in net.fed_by(keep.guid))}
    net.items = {g: x for g, x in net.items.items() if g in branch}
    path = tmp_path / "one.dss"
    write_dss(net, path)
    z = rect(3 / 350, atan(10)) + (0.006 + 0.057j)
    p, q = 1.0, sqrt(1 / 0.98**2 - 1)
    b = 1 - 2 * (z.real * p + z.imag * q)
    v = sqrt((b + sqrt(b * b - 4 * abs(z) ** 2 * (p * p + q * q))) / 2)
    row, = load_flow(net, path)
    assert row["v_min_pu"] == pytest.approx(v, abs=1e-5)
