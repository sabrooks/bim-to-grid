"""Reading two Revit exports by other authors, checked against totals Revit itself calculated."""

import ifcopenshell
import pytest
from ifcopenshell.util.element import get_psets

from ifc_network import CONFIG, REPO, read
from revit_reader import SF_PER_M2, depth, line_volts, read_revit

FILES = {k: REPO / v for k, v in CONFIG["independent"].items()}


@pytest.fixture(scope="module", params=FILES)
def model(request):
    return request.param, read_revit(FILES[request.param])


def test_every_panel_matches_revit(model):
    name, x = model
    assert len(x.panels) == {"Duplex": 2, "Clinic": 30}[name]
    for p in x.panels.values():
        assert p.total_kva == pytest.approx(p.revit_kva, abs=1e-6)


def test_unit_error_is_detected_not_assumed(model):
    assert model[1].unit_factor == pytest.approx(SF_PER_M2, rel=1e-6)
    assert any("ft2/m2" in f for f in model[1].findings)


def test_hierarchy():
    x = read_revit(FILES["Clinic"])
    assert depth(x) == 3
    assert x.panels["L41B"].supply == "F42B" and x.panels["F42B"].supply == "MS2"
    assert x.panels["MS2"].total_kva == pytest.approx(242.504, abs=1e-3)


def test_study_reader_blocks_instead_of_guessing(model):
    net = read(FILES[model[0]])
    assert [f.check for f in net.blocking] == ["network"]
    assert net.inventory["counts"]["IfcRelConnectsPorts"] == 0


def test_a_moved_load_breaks_the_match(tmp_path):
    """The comparison can fail: reassign one load and two panels stop matching."""
    m = ifcopenshell.open(str(FILES["Duplex"]))
    loads = ((e, get_psets(e).get("Electrical - Loads", {})) for e in m.by_type("IfcElement"))
    e = next(e for e, s in loads if s.get("Apparent Load") and s.get("Panel"))
    sets = [r.RelatingPropertyDefinition for r in e.IsDefinedBy
            if r.is_a("IfcRelDefinesByProperties")]
    ps, panel = next((s, p) for s in sets if s.is_a("IfcPropertySet")
                     for p in s.HasProperties if p.Name == "Panel")
    other = {"Unit A Panelboard": "Unit B Panelboard", "Unit B Panelboard": "Unit A Panelboard"}
    new = m.create_entity("IfcPropertySingleValue", "Panel", None, m.create_entity(
        "IfcText", other[panel.NominalValue.wrappedValue]), None)
    ps.HasProperties = [new if p == panel else p for p in ps.HasProperties]
    m.write(str(tmp_path / "x.ifc"))
    x = read_revit(tmp_path / "x.ifc")
    assert all(abs(p.total_kva - p.revit_kva) > 1e-3 for p in x.panels.values())


def test_line_volts():
    assert line_volts("Distribution System: 120/208 Wye") == 208
    assert line_volts("Distribution System: 480/277 Wye") == 480
