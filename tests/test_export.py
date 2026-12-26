"""The ETAP export, read back by software this project did not write."""

from math import sqrt

import openpyxl
import pypowsybl.loadflow as lf
import pypowsybl.network as pn
import pytest

from export_psse import write_raw, write_workbook
from ifc_network import REPO, read
from powerflow import DSS, fault_ka, load_flow, write_dss


@pytest.fixture(scope="module", params="ABC")
def case(request, tmp_path_factory):
    net = read(REPO / "model" / f"rev_{request.param}.ifc")
    d = tmp_path_factory.mktemp("export")
    write_dss(net, d / "m.dss")
    write_raw(net, d / "m.raw")
    write_workbook(net, d / "m.xlsx")
    return request.param, net, d, pn.load(str(d / "m.raw"))


def test_load_flow_matches_opendss(case):
    _, net, d, grid = case
    p = lf.Parameters(distributed_slack=False, voltage_init_mode=lf.VoltageInitMode.DC_VALUES)
    assert lf.run_ac(grid, p)[0].status == lf.ComponentStatus.CONVERGED
    buses, loads = grid.get_buses(), grid.get_loads()
    loads.index = loads.index.str.strip()
    rows = load_flow(net, d / "m.dss")
    for i, r in enumerate(rows):
        b = buses.loc[loads.loc[f"B{101 + i}-L1", "bus_id"]]
        assert b.v_mag / 0.48 == pytest.approx(r["v_min_pu"], abs=1e-4)
        DSS.ActiveCircuit.SetActiveBus(f"{r['transformer']}_lv")
        assert b.v_angle == pytest.approx(DSS.ActiveCircuit.ActiveBus.puVmagAngle[1], abs=0.01)


def test_fault_current_from_exported_impedance(case):
    _, net, d, grid = case
    line = grid.get_lines().iloc[0]
    source = complex(line.r, line.x) * (0.48 / 13.8) ** 2
    ka = fault_ka(net, d / "m.dss")
    for i, tx in enumerate(net.of("transformer")):
        t = grid.get_2_windings_transformers().iloc[i]
        z = source + complex(t.r, t.x)
        assert 0.48 / sqrt(3) / abs(z) == pytest.approx(ka[tx.name], rel=1e-4)


def test_workbook_carries_globalids_and_nameplate(case):
    _, net, d, _ = case
    sheet = openpyxl.load_workbook(d / "m.xlsx")["2-Winding Transformer"]
    head, *rows = sheet.iter_rows(values_only=True)
    got = {r[0]: dict(zip(head, r)) for r in rows}
    for tx in net.of("transformer"):
        assert got[tx.name]["IFC GlobalId"] == tx.guid
        assert got[tx.name]["Rated kVA"] == tx.props["RatedKVA"]


def test_committed_export_is_current(case):
    rev, _, d, _ = case
    for kind in ("raw", "xlsx"):
        committed = REPO / "model" / "export" / f"rev_{rev}.{kind}"
        assert (d / f"m.{kind}").read_bytes() == committed.read_bytes()


def test_unsolvable_model_is_not_exported(tmp_path):
    net = read(REPO / "model" / "northbridge_data_hall.ifc")
    with pytest.raises(ValueError, match="not exported"):
        write_raw(net, tmp_path / "x.raw")
